"""detector: 거래 접수(이상거래 차단) + 대시보드 API.

실행: uvicorn main:app --host 0.0.0.0 --port 8000
  - API 문서: http://localhost:8000/docs
  - 대시보드 화면: http://localhost:8000/  (레포의 dashboard/ 폴더를 같이 서빙, 로컬 실행용)

대시보드가 부르는 API는 dashboard.py에 있다 (프런트가 기준).
"""
import logging
import os
import socket
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import blocking
import dashboard
import dummy_api
import migrate
from db import get_connection, get_db

KST = timezone(timedelta(hours=9))
POD_NAME = os.environ.get("HOSTNAME") or socket.gethostname()  # 쿠버네티스 Pod 이름
# 로컬에서 대시보드 화면도 이 서버가 보여 준다. 쿠버네티스에서는 nginx가 맡으므로 폴더가 없으면 건너뛴다.
DASHBOARD_DIR = Path(os.environ.get("DASHBOARD_DIR", Path(__file__).resolve().parent.parent / "dashboard"))

app = FastAPI(title="우상향 가즈아!! detector", version="0.2.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("CORS_ORIGINS", "*").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Pod-Name"],
)


@app.middleware("http")
async def add_pod_header(request, call_next):
    """어떤 Pod가 응답했는지 헤더로 알려준다 (HPA로 Pod가 늘어나는 걸 보여줄 때 사용)."""
    response = await call_next(request)
    response.headers["X-Pod-Name"] = POD_NAME
    return response


def now_kst():
    return datetime.now(KST).replace(microsecond=0, tzinfo=None)


@app.on_event("startup")
def prepare_dummy_schema():
    """예전 DB에 더미 가격 테이블·trades 더미 컬럼이 없으면 추가한다. DB가 꺼져 있어도 서버는 뜬다."""
    try:
        conn = get_connection()
        try:
            added = migrate.ensure_dummy_schema(conn)
        finally:
            conn.close()
        if added:
            logging.getLogger("uvicorn.error").info("더미 가격 저장소 추가: %s", ", ".join(added))
    except Exception as e:  # noqa: BLE001
        logging.getLogger("uvicorn.error").warning("더미 가격 저장소 확인 실패 (DB 확인 필요): %r", e)


# ─────────────────────────────
# 상태 확인
# ─────────────────────────────
@app.get("/health")
def health():
    """쿠버네티스 liveness/readiness probe용. DB는 확인하지 않는다."""
    return {"status": "ok", "pod": POD_NAME}


@app.get("/health/db")
def health_db(conn=Depends(get_db)):
    with conn.cursor() as cur:
        cur.execute("SELECT 1 AS ok")
        cur.fetchone()
    return {"status": "ok", "pod": POD_NAME}


# ─────────────────────────────
# 거래 접수 (이상거래 차단)
# ─────────────────────────────
class TradeIn(BaseModel):
    user_id: int
    market: str = Field(examples=["KRW-BTC"])
    ask_bid: Literal["ASK", "BID"]
    trade_amount: Decimal = Field(gt=0, description="거래 금액 (원)")
    traded_at: Optional[datetime] = Field(
        None, description="거래 시각 (KST). 비우면 서버 현재 시각. 더미 데이터 재생용"
    )


@app.post("/api/trades")
def create_trade(trade: TradeIn, conn=Depends(get_db)):
    at = (trade.traded_at.replace(tzinfo=None, microsecond=0)
          if trade.traded_at else now_kst())
    try:
        with conn.cursor() as cur:
            # 같은 사용자의 동시 요청을 순서대로 처리하기 위해 사용자 행을 잠근다
            cur.execute("SELECT user_id, user_name FROM users WHERE user_id = %s FOR UPDATE",
                        (trade.user_id,))
            user = cur.fetchone()
            if not user:
                raise HTTPException(404, f"user_id {trade.user_id} 없음")
            cur.execute("SELECT market FROM markets WHERE market = %s", (trade.market,))
            if not cur.fetchone():
                raise HTTPException(404, f"market {trade.market} 없음")

            result = blocking.process_trade(cur, user, trade.market, trade.ask_bid,
                                            trade.trade_amount, at)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    result["pod"] = POD_NAME
    return result


@app.get("/api/trades")
def list_trades(limit: int = Query(50, le=500), user_id: Optional[int] = None,
                status: Optional[Literal["ACCEPTED", "REJECTED"]] = None,
                conn=Depends(get_db)):
    where, params = [], []
    if user_id is not None:
        where.append("t.user_id = %s"); params.append(user_id)
    if status:
        where.append("t.status = %s"); params.append(status)
    sql = """SELECT t.trade_id, t.user_id, u.user_name, t.market, t.ask_bid, t.trade_amount,
                    t.traded_at, t.status, t.reject_reason,
                    t.dummy_price, t.dummy_change_rate, t.dummy_level
             FROM trades t JOIN users u ON u.user_id = t.user_id"""
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY t.traded_at DESC, t.trade_id DESC LIMIT %s"
    with conn.cursor() as cur:
        cur.execute(sql, (*params, limit))
        return cur.fetchall()


# ─────────────────────────────
# 1분 시세 원본 (차트·디버깅용)
# ─────────────────────────────
@app.get("/api/markets/{market}/tickers")
def market_tickers(market: str, minutes: int = Query(60, ge=1, le=1440), conn=Depends(get_db)):
    """종목의 최근 N분 시세 (가장 최근 수집 시각 기준). 시간 오름차순."""
    with conn.cursor() as cur:
        cur.execute("SELECT MAX(collected_at) AS last FROM tickers WHERE market = %s", (market,))
        last = cur.fetchone()["last"]
        if last is None:
            return []
        cur.execute(
            """SELECT trade_price, signed_change_rate, level, collected_at FROM tickers
               WHERE market = %s AND collected_at > %s ORDER BY collected_at""",
            (market, last - timedelta(minutes=minutes)),
        )
        return cur.fetchall()


# ─────────────────────────────
# 더미 가격 (차단 판정용, 대시보드에는 안 나옴. 확인·디버깅용)
# ─────────────────────────────
@app.get("/api/dummy/prices")
def dummy_prices(conn=Depends(get_db)):
    """종목별 지금 더미 가격과 판정 단계. fresh=false면 오래된 값이라 판정에 안 쓴다."""
    now = now_kst()
    out = []
    with conn.cursor() as cur:
        cur.execute("SELECT market, dummy_price, prev_closing_price, updated_at FROM dummy_prices ORDER BY market")
        for r in cur.fetchall():
            rate = Decimal(r["dummy_price"]) / Decimal(r["prev_closing_price"]) - 1
            age = (now - r["updated_at"]).total_seconds()
            out.append({
                "market": r["market"], "dummy_price": float(r["dummy_price"]),
                "prev_closing_price": float(r["prev_closing_price"]),
                "change_pct": round(float(rate) * 100, 2), "level": blocking.level_of(rate),
                "updated_at": dashboard.iso(r["updated_at"]), "age_sec": int(age),
                "fresh": abs(age) <= blocking.DUMMY_MAX_AGE.total_seconds(),
            })
    return out


# ─────────────────────────────
# 대시보드 API + 화면
# ─────────────────────────────
app.include_router(dashboard.router)
app.include_router(dummy_api.router)

# 반드시 맨 마지막: 위 API에 걸리지 않은 주소만 dashboard/ 파일로 응답한다
if DASHBOARD_DIR.is_dir():
    app.mount("/", StaticFiles(directory=DASHBOARD_DIR, html=True), name="dashboard")
