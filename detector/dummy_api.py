"""더미 가격 API: PC의 더미 생성기(dummy/live_dummy.py)가 DB 대신 이 API로 더미 가격을 보낸다.

RDS는 private이라 PC에서 직접 접속할 수 없다 → PC → ALB → detector → RDS 경로로 보낸다 (거래 POST /api/trades와 같은 길).

  GET  /api/dummy/prices   지금 더미 가격과 판정 단계 (확인용, 토큰 없이)
  GET  /api/dummy/state    종목별 실제 전일 종가 + 지금 더미 가격 (생성기가 시작할 때 기준값으로 씀)
  POST /api/dummy/prices   더미 가격 저장 (1초마다). minute=true면 1분 이력(dummy_tickers)에도 저장
  POST /api/dummy/reset    이전 더미 데이터(더미 가격·거래·차단·차단 알림·더미 급등락 알림) 삭제

급등락 알림(주의·경고·위험)도 더미 가격으로 만든다: minute=true로 저장할 때 price_alerts.check_minute.
대시보드 시세 카드·종목 시세는 실제 빗썸 시세 그대로다.

쓰기(POST)는 X-Dummy-Token 헤더가 환경변수 DUMMY_TOKEN과 같아야 한다.
DUMMY_TOKEN이 비어 있으면(로컬 실행) 토큰 없이 허용한다. 쿠버네티스에서는 Secret dummy-token으로 넣는다.
"""
import hmac
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field

import blocking
import price_alerts
from db import get_db

KST = timezone(timedelta(hours=9))
router = APIRouter(prefix="/api/dummy", tags=["dummy"])

# 더미 가격 급등락 알림 = detected_at이 같은 종목의 1분 이력(dummy_tickers) 시각과 같은 PRICE 알림
# (price_alerts.check_minute가 그렇게 넣는다). dummy_tickers를 지우기 전에 찾아야 한다.
DUMMY_PRICE_ALERT = ("a.alert_type IN ('PRICE_UP','PRICE_DOWN') AND EXISTS (SELECT 1 FROM dummy_tickers dt "
                     "WHERE dt.market = a.market AND dt.collected_at = a.detected_at)")

# 실제 시세는 손대지 않고, 더미 생성기가 만든 것만 지운다 (외래 키 순서대로)
RESET_STEPS = [
    ("차단 알림 처리 이력", "DELETE h FROM alert_history h JOIN alerts a ON a.alert_id = h.alert_id "
                            "WHERE a.alert_type = 'BLOCK'"),
    ("차단", "DELETE FROM blocks"),
    ("차단 알림", "DELETE FROM alerts WHERE alert_type = 'BLOCK'"),
    ("더미 급등락 알림 처리 이력", "DELETE h FROM alert_history h JOIN alerts a ON a.alert_id = h.alert_id "
                                   f"WHERE {DUMMY_PRICE_ALERT}"),
    ("더미 급등락 알림", f"DELETE a FROM alerts a WHERE {DUMMY_PRICE_ALERT}"),
    ("거래", "DELETE FROM trades"),
    ("더미 1분 이력", "DELETE FROM dummy_tickers"),
    ("더미 현재가", "DELETE FROM dummy_prices"),
]


def now_kst():
    return datetime.now(KST).replace(microsecond=0, tzinfo=None)


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%S+09:00") if dt else None


def check_token(x_dummy_token: Optional[str] = Header(None)):
    expected = os.environ.get("DUMMY_TOKEN", "")
    if not expected:
        return  # 로컬 실행: 토큰 검사 안 함
    if not x_dummy_token or not hmac.compare_digest(x_dummy_token, expected):
        raise HTTPException(401, "X-Dummy-Token이 없거나 틀렸습니다")


class DummyPrice(BaseModel):
    market: str
    dummy_price: Decimal = Field(gt=0)
    prev_closing_price: Decimal = Field(gt=0, description="실제 전일 종가 (GET /api/dummy/state의 값)")


class DummyPricesIn(BaseModel):
    prices: list[DummyPrice]
    minute: bool = Field(False, description="true면 1분 이력(dummy_tickers)에도 저장")


@router.get("/prices")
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
                "updated_at": iso(r["updated_at"]), "age_sec": int(age),
                "fresh": abs(age) <= blocking.DUMMY_MAX_AGE.total_seconds(),
            })
    return out


@router.get("/state")
def dummy_state(conn=Depends(get_db)):
    """종목별 실제 전일 종가(기준값)와 지금 더미 가격.

    실제 전일 종가: latest_prices(1초) → tickers(1분) → daily_candles 순서로 찾는다.
    real_updated_at이 오늘이 아니면 실제 수집(collector)이 멈춘 것이다.
    """
    out = []
    with conn.cursor() as cur:
        cur.execute("SELECT market FROM markets ORDER BY market")
        for m in [r["market"] for r in cur.fetchall()]:
            prev, at = None, None
            cur.execute("SELECT prev_closing_price, updated_at FROM latest_prices WHERE market = %s", (m,))
            row = cur.fetchone()
            if row:
                prev, at = row["prev_closing_price"], row["updated_at"]
            else:
                cur.execute("SELECT prev_closing_price, collected_at FROM tickers WHERE market = %s "
                            "ORDER BY collected_at DESC LIMIT 1", (m,))
                row = cur.fetchone()
                if row:
                    prev, at = row["prev_closing_price"], row["collected_at"]
                else:
                    cur.execute("SELECT prev_closing_price FROM daily_candles WHERE market = %s "
                                "ORDER BY candle_date_kst DESC LIMIT 1", (m,))
                    row = cur.fetchone()
                    prev = row["prev_closing_price"] if row else None
            cur.execute("SELECT dummy_price, prev_closing_price FROM dummy_prices WHERE market = %s", (m,))
            d = cur.fetchone()
            out.append({
                "market": m,
                "prev_closing_price": float(prev) if prev is not None else None,
                "real_updated_at": iso(at),
                "dummy_price": float(d["dummy_price"]) if d else None,
                "dummy_prev_closing_price": float(d["prev_closing_price"]) if d else None,
            })
    return out


@router.post("/prices", dependencies=[Depends(check_token)])
def save_dummy_prices(body: DummyPricesIn, conn=Depends(get_db)):
    """더미 가격 저장. 시각과 단계는 서버가 정한다 (PC 시계가 틀려도 판정이 어긋나지 않게)."""
    now = now_kst()
    rows = []
    for p in body.prices:
        rate = round(p.dummy_price / p.prev_closing_price - 1, 6)
        rows.append((p.market, p.dummy_price, p.prev_closing_price, rate, blocking.level_of(rate)))
    try:
        with conn.cursor() as cur:
            cur.executemany(
                """INSERT INTO dummy_prices (market, dummy_price, prev_closing_price, change_rate, level, updated_at)
                   VALUES (%s, %s, %s, %s, %s, %s)
                   ON DUPLICATE KEY UPDATE dummy_price = VALUES(dummy_price),
                     prev_closing_price = VALUES(prev_closing_price), change_rate = VALUES(change_rate),
                     level = VALUES(level), updated_at = VALUES(updated_at)""",
                [(*r, now) for r in rows])
            created = []
            if body.minute:
                minute_at = now.replace(second=0)
                cur.executemany(
                    """INSERT INTO dummy_tickers (market, dummy_price, prev_closing_price, change_rate, level,
                                                  collected_at)
                       VALUES (%s, %s, %s, %s, %s, %s)
                       ON DUPLICATE KEY UPDATE dummy_price = VALUES(dummy_price),
                         prev_closing_price = VALUES(prev_closing_price), change_rate = VALUES(change_rate),
                         level = VALUES(level)""",
                    [(*r, minute_at) for r in rows])
                # 급등락 알림(주의·경고·위험)은 더미 가격 1분 이력으로 만든다
                created = price_alerts.check_minute(cur, rows, minute_at)
        conn.commit()
    except Exception as e:
        conn.rollback()
        # 없는 종목 등 (외래 키 오류)
        raise HTTPException(400, f"저장 실패: {e}") from e
    return {"saved": len(rows), "minute": body.minute, "at": iso(now),
            "levels": {r[0]: r[4] for r in rows}, "alerts_created": len(created)}


@router.post("/reset", dependencies=[Depends(check_token)])
def reset_dummy(conn=Depends(get_db)):
    """이전 더미 데이터(더미 가격·거래·차단·차단 알림·더미 가격 급등락 알림)를 모두 지운다.
    실제 시세·거래량 알림·replay로 만든 알림·사용자는 그대로 둔다."""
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
