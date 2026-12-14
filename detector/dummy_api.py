"""더미 저장소 API (A 방식): PC의 더미 생성기(dummy/live_dummy.py)가 RDS에 직접 쓰지 않고 이 API로 보낸다.

  GET  /api/dummy/state    종목별 실제 전일 종가와 지금 더미 가격 (생성기 시작·30초마다 확인)
  POST /api/dummy/prices   1초마다 더미 가격 저장 (minute=true면 1분 이력도 저장)
  POST /api/dummy/reset    이전 더미 데이터 삭제 (실제 시세·알림·사용자는 남김)

보호: 요청 헤더 X-Dummy-Token 이 서버 환경변수 DUMMY_TOKEN과 같아야 한다. DUMMY_TOKEN이 없으면 전부 막는다.
"""
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Literal

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

from db import get_db

KST = timezone(timedelta(hours=9))
DUMMY_TOKEN = os.environ.get("DUMMY_TOKEN", "")

router = APIRouter(prefix="/api/dummy", tags=["dummy"])

RESET_STEPS = [
    # 외래 키 순서: 처리 이력 → 차단 → 차단 알림 → 거래 → 더미 가격
    ("차단 알림 처리 이력", "DELETE h FROM alert_history h JOIN alerts a ON a.alert_id = h.alert_id "
                            "WHERE a.alert_type = 'BLOCK'"),
    ("차단", "DELETE FROM blocks"),
    ("차단 알림", "DELETE FROM alerts WHERE alert_type = 'BLOCK'"),
    ("거래", "DELETE FROM trades"),
    ("더미 1분 이력", "DELETE FROM dummy_tickers"),
    ("더미 현재가", "DELETE FROM dummy_prices"),
]


def require_token(x_dummy_token: str = Header(default="")):
    if not DUMMY_TOKEN:
        raise HTTPException(503, "서버에 DUMMY_TOKEN이 설정되지 않아 더미 API를 쓸 수 없어요")
    if x_dummy_token != DUMMY_TOKEN:
        raise HTTPException(403, "토큰이 맞지 않아요")


def now_kst():
    return datetime.now(KST).replace(microsecond=0, tzinfo=None)


class DummyRow(BaseModel):
    market: str
    dummy_price: Decimal = Field(gt=0)
    prev_closing_price: Decimal = Field(gt=0)
    change_rate: float
    level: Literal["NORMAL", "CAUTION", "WARNING", "DANGER"]


class DummyBatch(BaseModel):
    rows: List[DummyRow] = Field(min_length=1, max_length=50)
    minute: bool = False


UPSERT_NOW = """INSERT INTO dummy_prices (market, dummy_price, prev_closing_price, change_rate, level, updated_at)
VALUES (%s, %s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE dummy_price = VALUES(dummy_price), prev_closing_price = VALUES(prev_closing_price),
  change_rate = VALUES(change_rate), level = VALUES(level), updated_at = VALUES(updated_at)"""
UPSERT_MINUTE = """INSERT INTO dummy_tickers (market, dummy_price, prev_closing_price, change_rate, level, collected_at)
VALUES (%s, %s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE dummy_price = VALUES(dummy_price), prev_closing_price = VALUES(prev_closing_price),
  change_rate = VALUES(change_rate), level = VALUES(level)"""


def real_prev_close(cur, market):
    """실제 전일 종가: collector가 쓴 tickers의 마지막 값, 없으면 일 캔들."""
    cur.execute("SELECT prev_closing_price, collected_at FROM tickers WHERE market = %s "
                "ORDER BY collected_at DESC LIMIT 1", (market,))
    row = cur.fetchone()
    if row:
        return float(row["prev_closing_price"]), row["collected_at"]
    cur.execute("SELECT prev_closing_price AS p FROM daily_candles WHERE market = %s "
                "ORDER BY candle_date_kst DESC LIMIT 1", (market,))
    c = cur.fetchone()
    return (float(c["p"]), None) if c else (None, None)


@router.get("/state", dependencies=[Depends(require_token)])
def dummy_state(conn=Depends(get_db)):
    out = []
    with conn.cursor() as cur:
        cur.execute("SELECT market FROM markets ORDER BY market")
        markets = [r["market"] for r in cur.fetchall()]
        for m in markets:
            prev, at = real_prev_close(cur, m)
            cur.execute("SELECT dummy_price, prev_closing_price FROM dummy_prices WHERE market = %s", (m,))
            d = cur.fetchone()
            out.append({
                "market": m,
                "real_prev_close": prev,
                "real_checked_at": at.isoformat() if at else None,
                "dummy_price": float(d["dummy_price"]) if d else None,
                "dummy_prev_close": float(d["prev_closing_price"]) if d else None,
            })
    return out


@router.post("/prices", dependencies=[Depends(require_token)])
def save_dummy_prices(batch: DummyBatch, conn=Depends(get_db)):
    now = now_kst()
    now_min = now.replace(second=0)
    try:
        with conn.cursor() as cur:
            cur.executemany(UPSERT_NOW, [
                (r.market, r.dummy_price, r.prev_closing_price, r.change_rate, r.level, now)
                for r in batch.rows])
            if batch.minute:
                cur.executemany(UPSERT_MINUTE, [
                    (r.market, r.dummy_price, r.prev_closing_price, r.change_rate, r.level, now_min)
                    for r in batch.rows])
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {"saved": len(batch.rows), "minute": batch.minute, "at": now.isoformat()}


@router.post("/reset", dependencies=[Depends(require_token)])
def reset_dummy(conn=Depends(get_db)):
    counts = {}
    try:
        with conn.cursor() as cur:
            for name, sql in RESET_STEPS:
                cur.execute(sql)
                counts[name] = cur.rowcount
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    return {"deleted": counts}
