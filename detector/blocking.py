"""이상거래 차단 판정.

규칙: 위험 단계(전일 종가 대비 ±20%) 종목에서
      사용자 1명의 당일(KST 0시~) 그 종목 누적 거래대금이
      그 종목 7일 평균 일 거래대금의 1% 이상이 되면 그 사용자의 거래를 10분 차단한다.
      - 종목 단계 = 거래 시각 직전 그 종목의 마지막 1분 시세 단계 (tickers.level)
      - 위험 단계가 아닌 종목은 누적이 1%를 넘어도 통과 (누적은 계속 쌓인다)
      - 종목 전체 거래 정지는 없다. 차단 중에는 그 사용자의 모든 종목 거래가 거절된다.
"""
import os
from datetime import timedelta
from decimal import Decimal

BLOCK_RATIO = Decimal("0.01")      # 7일 평균 일 거래대금의 1%
BLOCK_DURATION = timedelta(minutes=10)
SLA = timedelta(minutes=int(os.environ.get("SLA_MINUTES", "30")))  # 알림 처리 기한 (due_at)
AVG_DAYS = 7
# [미결정] 차단 알림의 단계 라벨. 정해지면 이 값만 바꾼다.
BLOCK_ALERT_LEVEL = "DANGER"
BLOCK_MARKET_LEVEL = "DANGER"  # 이 단계 종목에서만 차단한다


def day_start(at):
    return at.replace(hour=0, minute=0, second=0, microsecond=0)


def find_active_block(cur, user_id, at):
    cur.execute(
        """SELECT block_id, market, ended_at FROM blocks
           WHERE user_id = %s AND started_at <= %s AND ended_at > %s
           ORDER BY ended_at DESC LIMIT 1""",
        (user_id, at, at),
    )
    return cur.fetchone()


def avg_daily_trade_price(cur, market, at):
    """오늘 이전 최근 7개 일 캔들의 평균 거래대금. 캔들이 없으면 None."""
    cur.execute(
        """SELECT AVG(candle_acc_trade_price) AS avg_price, COUNT(*) AS days FROM (
             SELECT candle_acc_trade_price FROM daily_candles
             WHERE market = %s AND candle_date_kst < %s
             ORDER BY candle_date_kst DESC LIMIT %s
           ) recent""",
        (market, at.date(), AVG_DAYS),
    )
    row = cur.fetchone()
    if not row or not row["days"]:
        return None, 0
    return Decimal(row["avg_price"]), row["days"]


def market_level(cur, market, at):
    """거래 시각 직전 그 종목의 마지막 1분 시세 단계. 시세가 없으면 None."""
    cur.execute(
        """SELECT level FROM tickers WHERE market = %s AND collected_at <= %s
           ORDER BY collected_at DESC LIMIT 1""",
        (market, at),
    )
    row = cur.fetchone()
    return row["level"] if row else None


def today_accepted_amount(cur, user_id, market, at):
    cur.execute(
        """SELECT COALESCE(SUM(trade_amount), 0) AS total FROM trades
           WHERE user_id = %s AND market = %s AND status = 'ACCEPTED'
             AND traded_at >= %s AND traded_at <= %s""",
        (user_id, market, day_start(at), at),
    )
    return Decimal(cur.fetchone()["total"])


def insert_trade(cur, user_id, market, ask_bid, amount, at, status, reason=None):
    cur.execute(
        """INSERT INTO trades (user_id, market, ask_bid, trade_amount, traded_at, status, reject_reason)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (user_id, market, ask_bid, amount, at, status, reason),
    )
    return cur.lastrowid


def process_trade(cur, user, market, ask_bid, amount, at):
    """거래 1건을 판정하고 DB에 기록한다. 호출한 쪽에서 commit 한다.

    user: users 행 (FOR UPDATE로 잠근 상태여야 같은 사용자의 동시 요청이 순서대로 처리된다)
    """
    user_id, user_name = user["user_id"], user["user_name"]
    amount = Decimal(str(amount))
    result = {"user_id": user_id, "user_name": user_name, "market": market,
              "ask_bid": ask_bid, "trade_amount": amount, "traded_at": at,
              "blocked": False, "message": None, "block": None,
              "today_amount": None, "threshold_amount": None, "ratio_pct": None,
              "market_level": None}

    # 1) 이미 차단 중이면 거절
    active = find_active_block(cur, user_id, at)
    if active:
        reason = f"차단 중 ({active['ended_at']:%H:%M:%S}까지)"
        result.update(
            trade_id=insert_trade(cur, user_id, market, ask_bid, amount, at, "REJECTED", reason),
            status="REJECTED", blocked=True, reject_reason=reason,
            message=f"{user_name}의 거래가 차단되었습니다.",
            block={"block_id": active["block_id"], "market": active["market"],
                   "ended_at": active["ended_at"]},
        )
        return result

    # 2) 기준 금액 = 7일 평균 일 거래대금 x 1%
    avg_price, days = avg_daily_trade_price(cur, market, at)
    new_total = today_accepted_amount(cur, user_id, market, at) + amount
    result["today_amount"] = new_total

    if avg_price is None or avg_price <= 0:
        # 일 캔들이 없으면 판정할 수 없으므로 통과시킨다 (collector daily 또는 load-daily-csv 필요)
        result.update(
            trade_id=insert_trade(cur, user_id, market, ask_bid, amount, at, "ACCEPTED"),
            status="ACCEPTED", reject_reason=None,
        )
        return result

    threshold = avg_price * BLOCK_RATIO
    ratio_pct = new_total / avg_price * 100
    result.update(threshold_amount=threshold, ratio_pct=round(ratio_pct, 4), avg_days=days)

    level = market_level(cur, market, at)
    result["market_level"] = level
    # 위험 단계 종목이 아니면 기준을 넘어도 통과
    if new_total < threshold or level != BLOCK_MARKET_LEVEL:
        result.update(
            trade_id=insert_trade(cur, user_id, market, ask_bid, amount, at, "ACCEPTED"),
            status="ACCEPTED", reject_reason=None,
        )
        return result

    # 3) 기준 도달 → 이 거래는 거절, BLOCK 알림 + 10분 차단
    cur.execute(
        """INSERT INTO alerts (market, user_id, alert_type, level, measured_value, status,
                               detected_at, due_at)
           VALUES (%s, %s, 'BLOCK', %s, %s, 'OPEN', %s, %s)""",
        (market, user_id, BLOCK_ALERT_LEVEL, round(ratio_pct, 4), at, at + SLA),
    )
    alert_id = cur.lastrowid
    ended_at = at + BLOCK_DURATION
    cur.execute(
        """INSERT INTO blocks (user_id, market, alert_id, today_amount, threshold_amount,
                               started_at, ended_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (user_id, market, alert_id, new_total, threshold, at, ended_at),
    )
    block_id = cur.lastrowid
    reason = f"대량 거래 차단 (위험 단계 종목, 당일 누적 {new_total:,.0f}원 ≥ 기준 {threshold:,.0f}원)"
    result.update(
        trade_id=insert_trade(cur, user_id, market, ask_bid, amount, at, "REJECTED", reason),
        status="REJECTED", blocked=True, reject_reason=reason,
        message=f"{user_name}의 거래가 차단되었습니다.",
        block={"block_id": block_id, "alert_id": alert_id, "market": market, "ended_at": ended_at},
    )
    return result


def release_blocks(cur, user_id, market, at):
    """진행 중인 차단을 지금 끝낸다 (수동 해제). market이 None이면 그 사용자의 모든 차단.

    blocks에 해제 사유 컬럼이 없으므로, 10분을 다 채우지 않고 끝난 차단을 '수동 해제'로 본다.
    반환: 해제한 차단 행 목록
    """
    sql = """SELECT block_id, market, alert_id FROM blocks
             WHERE user_id = %s AND started_at <= %s AND ended_at > %s"""
    params = [user_id, at, at]
    if market:
        sql += " AND market = %s"
        params.append(market)
    cur.execute(sql + " FOR UPDATE", params)
    rows = cur.fetchall()
    for r in rows:
        cur.execute("UPDATE blocks SET ended_at = %s WHERE block_id = %s", (at, r["block_id"]))
    return rows
