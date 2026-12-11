"""detector: 거래 접수(이상거래 차단) + 대시보드 조회 API.

실행: uvicorn main:app --host 0.0.0.0 --port 8000
문서: http://localhost:8000/docs
"""
import os
import socket
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

import detector.blocking as blocking
from db import get_db

KST = timezone(timedelta(hours=9))
POD_NAME = os.environ.get("HOSTNAME") or socket.gethostname()  # 쿠버네티스 Pod 이름

ALERT_TYPES = ["PRICE_UP", "PRICE_DOWN", "VOLUME", "BLOCK"]
LEVELS = ["INFO", "CAUTION", "WARNING", "DANGER"]

app = FastAPI(title="우상향 가즈아!! detector", version="0.1.0")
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


def alert_code(alert_id):
    return f"ALT-{alert_id:04d}"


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
                    t.traded_at, t.status, t.reject_reason
             FROM trades t JOIN users u ON u.user_id = t.user_id"""
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY t.traded_at DESC, t.trade_id DESC LIMIT %s"
    with conn.cursor() as cur:
        cur.execute(sql, (*params, limit))
        return cur.fetchall()


# ─────────────────────────────
# 대시보드: 상단 카드
# ─────────────────────────────
@app.get("/api/dashboard/summary")
def dashboard_summary(conn=Depends(get_db)):
    now = now_kst()
    today = blocking.day_start(now)
    week_start = today - timedelta(days=6)          # 최근 7일 = 오늘 포함 7일
    prev_week_start = week_start - timedelta(days=7)
    with conn.cursor() as cur:
        cur.execute(
            """SELECT alert_type, COUNT(*) AS n FROM alerts
               WHERE detected_at >= %s AND detected_at <= %s GROUP BY alert_type""",
            (today, now),
        )
        today_by_type = {t: 0 for t in ALERT_TYPES}
        today_by_type.update({r["alert_type"]: r["n"] for r in cur.fetchall()})

        cur.execute(
            """SELECT
                 SUM(detected_at >= %s) AS this_week,
                 SUM(detected_at <  %s) AS prev_week
               FROM alerts WHERE detected_at >= %s AND detected_at <= %s""",
            (week_start, week_start, prev_week_start, now),
        )
        week = cur.fetchone()

        cur.execute(
            """SELECT COUNT(*) AS blocks_today, COUNT(DISTINCT user_id) AS users_today
               FROM blocks WHERE started_at >= %s AND started_at <= %s""",
            (today, now),
        )
        blocks_today = cur.fetchone()

        cur.execute(
            """SELECT COUNT(DISTINCT user_id) AS n FROM blocks
               WHERE started_at <= %s AND ended_at > %s""",
            (now, now),
        )
        active_users = cur.fetchone()["n"]

        cur.execute("SELECT COUNT(*) AS n FROM alerts WHERE status = 'OPEN'")
        open_alerts = cur.fetchone()["n"]

    return {
        "as_of": now,
        "alerts_today": sum(today_by_type.values()),
        "alerts_today_by_type": today_by_type,
        "alerts_this_week": int(week["this_week"] or 0),
        "alerts_prev_week": int(week["prev_week"] or 0),
        "open_alerts": open_alerts,
        # [미결정] 차단 사용자 카드에 인원/건수 중 무엇을 보여줄지 → 둘 다 내려준다
        "blocked_users_today": blocks_today["users_today"],
        "blocks_today": blocks_today["blocks_today"],
        "blocked_users_now": active_users,
    }


# ─────────────────────────────
# 대시보드: 알림 목록 (알림·사건 통합)
# ─────────────────────────────
@app.get("/api/alerts")
def list_alerts(limit: int = Query(20, le=200), offset: int = Query(0, ge=0),
                alert_type: Optional[Literal["PRICE_UP", "PRICE_DOWN", "VOLUME", "BLOCK"]] = None,
                level: Optional[Literal["INFO", "CAUTION", "WARNING", "DANGER"]] = None,
                market: Optional[str] = None, days: Optional[int] = Query(None, ge=1, le=90),
                conn=Depends(get_db)):
    where, params = [], []
    if alert_type:
        where.append("a.alert_type = %s"); params.append(alert_type)
    if level:
        where.append("a.level = %s"); params.append(level)
    if market:
        where.append("a.market = %s"); params.append(market)
    if days:
        where.append("a.detected_at >= %s")
        params.append(blocking.day_start(now_kst()) - timedelta(days=days - 1))
    where_sql = (" WHERE " + " AND ".join(where)) if where else ""

    with conn.cursor() as cur:
        cur.execute(f"SELECT COUNT(*) AS n FROM alerts a{where_sql}", params)
        total = cur.fetchone()["n"]
        cur.execute(
            f"""SELECT a.alert_id, a.market, m.korean_name, m.symbol, a.user_id, u.user_name,
                       a.alert_type, a.level, a.measured_value, a.status, a.detected_at
                FROM alerts a
                JOIN markets m ON m.market = a.market
                LEFT JOIN users u ON u.user_id = a.user_id
                {where_sql}
                ORDER BY a.detected_at DESC, a.alert_id DESC
                LIMIT %s OFFSET %s""",
            (*params, limit, offset),
        )
        items = cur.fetchall()
    for item in items:
        item["alert_code"] = alert_code(item["alert_id"])
    return {"total": total, "items": items}


# ─────────────────────────────
# 대시보드: 통계 (도넛, 일별 차트)
# ─────────────────────────────
@app.get("/api/stats/levels")
def stats_levels(days: int = Query(7, ge=1, le=90), conn=Depends(get_db)):
    """최근 N일 알림을 유형·단계별로 센다. 도넛에 무엇을 넣을지는 프런트에서 고른다."""
    since = blocking.day_start(now_kst()) - timedelta(days=days - 1)
    with conn.cursor() as cur:
        cur.execute(
            """SELECT alert_type, level, COUNT(*) AS n FROM alerts
               WHERE detected_at >= %s GROUP BY alert_type, level""",
            (since,),
        )
        rows = cur.fetchall()
    by_level = {lv: 0 for lv in LEVELS}
    for r in rows:
        by_level[r["level"]] += r["n"]
    return {"since": since, "by_level": by_level,
            "by_type_level": [{"alert_type": r["alert_type"], "level": r["level"], "count": r["n"]}
                              for r in rows]}


@app.get("/api/stats/daily")
def stats_daily(days: int = Query(7, ge=1, le=90), conn=Depends(get_db)):
    """최근 N일(오늘 포함) 날짜별·유형별 알림 수. 알림이 없는 날도 0으로 채운다."""
    today = blocking.day_start(now_kst())
    since = today - timedelta(days=days - 1)
    with conn.cursor() as cur:
        cur.execute(
            """SELECT DATE(detected_at) AS d, alert_type, COUNT(*) AS n FROM alerts
               WHERE detected_at >= %s GROUP BY d, alert_type""",
            (since,),
        )
        rows = cur.fetchall()
    series = {}
    for i in range(days):
        d = (since + timedelta(days=i)).date()
        series[d] = {"date": d, **{t: 0 for t in ALERT_TYPES}, "total": 0}
    for r in rows:
        if r["d"] in series:
            series[r["d"]][r["alert_type"]] = r["n"]
            series[r["d"]]["total"] += r["n"]
    return list(series.values())


# ─────────────────────────────
# 종목 시세
# ─────────────────────────────
@app.get("/api/markets")
def list_markets(conn=Depends(get_db)):
    """종목별 최신 1분 시세 + 7일 평균 일 거래대금·차단 기준 금액."""
    now = now_kst()
    with conn.cursor() as cur:
        cur.execute(
            """SELECT m.market, m.korean_name, m.symbol,
                      t.trade_price, t.prev_closing_price, t.signed_change_rate,
                      t.level, t.collected_at, t.source
               FROM markets m
               LEFT JOIN tickers t ON t.id = (
                 SELECT id FROM tickers WHERE market = m.market
                 ORDER BY collected_at DESC LIMIT 1)
               ORDER BY m.market"""
        )
        rows = cur.fetchall()
        for r in rows:
            avg_price, days = blocking.avg_daily_trade_price(cur, r["market"], now)
            r["avg_trade_price_7d"] = avg_price
            r["avg_days"] = days
            r["block_threshold"] = avg_price * blocking.BLOCK_RATIO if avg_price else None
    return rows


@app.get("/api/markets/{market}/tickers")
def market_tickers(market: str, minutes: int = Query(60, ge=1, le=1440), conn=Depends(get_db)):
    """종목의 최근 N분 시세 (가장 최근 수집 시각 기준). 차트용, 시간 오름차순."""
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
# 차단
# ─────────────────────────────
@app.get("/api/blocks")
def list_blocks(active: bool = False, limit: int = Query(50, le=500), conn=Depends(get_db)):
    now = now_kst()
    sql = """SELECT b.block_id, b.user_id, u.user_name, b.market, b.alert_id,
                    b.today_amount, b.threshold_amount, b.started_at, b.ended_at,
                    (b.started_at <= %s AND b.ended_at > %s) AS is_active
             FROM blocks b JOIN users u ON u.user_id = b.user_id"""
    params = [now, now]
    if active:
        sql += " WHERE b.started_at <= %s AND b.ended_at > %s"
        params += [now, now]
    sql += " ORDER BY b.started_at DESC LIMIT %s"
    with conn.cursor() as cur:
        cur.execute(sql, (*params, limit))
        rows = cur.fetchall()
    for r in rows:
        r["is_active"] = bool(r["is_active"])
        r["message"] = f"{r['user_name']}의 거래가 차단되었습니다."
    return rows
