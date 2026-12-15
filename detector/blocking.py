"""이상거래 차단 판정.

규칙: 더미 가격이 위험 단계(전일 종가 대비 ±20%)인 종목에서
      사용자 1명의 당일(KST 0시~) 그 종목 누적 거래대금이
      그 종목 7일 평균 일 거래대금의 1% 이상이 되면 그 사용자의 거래를 10분 차단한다.
      - 종목 단계 = 더미 가격의 전일 종가 대비 변동률로 서버가 계산한다 (dummy_price_at)
        실제 시세(tickers)는 대시보드·급등락 알림 전용이라 차단 판정에 쓰지 않는다.
      - 더미 가격이 없거나 오래됐으면(생성기가 꺼짐) 위험 단계로 보지 않는다 → 통과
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
# 차단은 서버가 바로 조치하므로 BLOCK 알림은 '조치 완료'로 만든다 (담당자·처리 이력 이름)
SYSTEM_ACTOR = "시스템"
# 더미 가격 유효 시간: dummy_prices가 거래 시각과 이만큼 넘게 차이 나면 오래된 값으로 본다
DUMMY_MAX_AGE = timedelta(seconds=int(os.environ.get("DUMMY_MAX_AGE_SEC", "10")))
# dummy_prices가 오래됐을 때 dummy_tickers(1분 이력)에서 거래 시각 직전 이 시간 안의 값을 쓴다
DUMMY_TICK_MAX_GAP = timedelta(minutes=2)
# 단계 기준 (collector/rules.py와 같은 값): 변동률 절댓값이 이 이상이면 그 단계
LEVEL_THRESHOLDS = [(Decimal("0.20"), "DANGER"), (Decimal("0.15"), "WARNING"), (Decimal("0.08"), "CAUTION")]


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


def level_of(change_rate):
    """전일 종가 대비 변동률(0.215 = 21.5%) → 단계."""
    r = abs(Decimal(str(change_rate)))
    for limit, level in LEVEL_THRESHOLDS:
        if r >= limit:
            return level
    return "NORMAL"


def dummy_price_at(cur, market, at):
    """거래 시각 at에 판정에 쓸 더미 가격. 없으면 None.

    1) dummy_prices(지금 값)의 갱신 시각이 at과 10초 이내면 그 값
    2) 아니면 dummy_tickers(1분 이력)에서 at 직전 2분 안의 마지막 값 (과거 시각 거래 재생용)
    단계는 저장된 level 대신 더미 가격 ÷ 전일 종가로 다시 계산한다.
    반환: {"price", "prev", "rate", "level"}
    """
    cur.execute("SELECT dummy_price, prev_closing_price, updated_at FROM dummy_prices WHERE market = %s",
                (market,))
    row = cur.fetchone()
    if not (row and abs(row["updated_at"] - at) <= DUMMY_MAX_AGE):
        cur.execute(
            """SELECT dummy_price, prev_closing_price FROM dummy_tickers
               WHERE market = %s AND collected_at <= %s AND collected_at > %s
               ORDER BY collected_at DESC LIMIT 1""",
            (market, at, at - DUMMY_TICK_MAX_GAP),
        )
        row = cur.fetchone()
    if not row or not row["prev_closing_price"]:
        return None
    price, prev = Decimal(row["dummy_price"]), Decimal(row["prev_closing_price"])
    rate = price / prev - 1
    return {"price": price, "prev": prev, "rate": round(rate, 6), "level": level_of(rate)}


def today_accepted_amount(cur, user_id, market, at):
    cur.execute(
        """SELECT COALESCE(SUM(trade_amount), 0) AS total FROM trades
           WHERE user_id = %s AND market = %s AND status = 'ACCEPTED'
             AND traded_at >= %s AND traded_at <= %s""",
        (user_id, market, day_start(at), at),
    )
    return Decimal(cur.fetchone()["total"])


def insert_trade(cur, user_id, market, ask_bid, amount, at, status, reason=None, dummy=None):
    d = dummy or {}
    cur.execute(
        """INSERT INTO trades (user_id, market, ask_bid, trade_amount, traded_at, status, reject_reason,
                               dummy_price, dummy_change_rate, dummy_level)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
        (user_id, market, ask_bid, amount, at, status, reason,
         d.get("price"), d.get("rate"), d.get("level")),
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
              "market_level": None, "dummy_price": None, "dummy_change_pct": None}

    # 판정에 쓸 더미 가격 (모든 거래에 같이 기록해서 나중에 원인을 추적할 수 있게)
    dummy = dummy_price_at(cur, market, at)
    if dummy:
        result.update(market_level=dummy["level"], dummy_price=dummy["price"],
                      dummy_change_pct=round(dummy["rate"] * 100, 2))

    # 1) 이미 차단 중이면 거절
    active = find_active_block(cur, user_id, at)
    if active:
        reason = f"차단 중 ({active['ended_at']:%H:%M:%S}까지)"
        result.update(
            trade_id=insert_trade(cur, user_id, market, ask_bid, amount, at, "REJECTED", reason, dummy),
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
            trade_id=insert_trade(cur, user_id, market, ask_bid, amount, at, "ACCEPTED", dummy=dummy),
            status="ACCEPTED", reject_reason=None,
        )
        return result

    threshold = avg_price * BLOCK_RATIO
    ratio_pct = new_total / avg_price * 100
    result.update(threshold_amount=threshold, ratio_pct=round(ratio_pct, 4), avg_days=days)

    level = dummy["level"] if dummy else None
    # 더미 가격이 위험 단계가 아니면(또는 더미 가격이 없으면) 기준을 넘어도 통과
    if new_total < threshold or level != BLOCK_MARKET_LEVEL:
        result.update(
            trade_id=insert_trade(cur, user_id, market, ask_bid, amount, at, "ACCEPTED", dummy=dummy),
            status="ACCEPTED", reject_reason=None,
        )
        return result

    # 3) 기준 도달 → 이 거래는 거절, BLOCK 알림 + 10분 차단
    #    차단 자체가 조치이므로 알림은 바로 '조치 완료'(RESOLVED)로 닫는다
    cur.execute(
        """INSERT INTO alerts (market, user_id, alert_type, level, measured_value, status,
                               staff_id, detected_at, due_at, closed_at)
           VALUES (%s, %s, 'BLOCK', %s, %s, 'RESOLVED', %s, %s, %s, %s)""",
        (market, user_id, BLOCK_ALERT_LEVEL, round(ratio_pct, 4), system_staff_id(cur), at, at + SLA, at),
    )
    alert_id = cur.lastrowid
    cur.execute("INSERT INTO alert_history (alert_id, action, actor, created_at) "
                "VALUES (%s, '자동 차단 (조치 완료)', %s, %s)", (alert_id, SYSTEM_ACTOR, at))
    ended_at = at + BLOCK_DURATION
    cur.execute(
        """INSERT INTO blocks (user_id, market, alert_id, today_amount, threshold_amount,
                               started_at, ended_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (user_id, market, alert_id, new_total, threshold, at, ended_at),
    )
    block_id = cur.lastrowid
    reason = (f"대량 거래 차단 (더미 가격 위험 단계 {dummy['rate'] * 100:+.2f}%, "
              f"당일 누적 {new_total:,.0f}원 ≥ 기준 {threshold:,.0f}원)")
    result.update(
        trade_id=insert_trade(cur, user_id, market, ask_bid, amount, at, "REJECTED", reason, dummy),
        status="REJECTED", blocked=True, reject_reason=reason,
        message=f"{user_name}의 거래가 차단되었습니다.",
        block={"block_id": block_id, "alert_id": alert_id, "market": market, "ended_at": ended_at},
    )
    return result


def system_staff_id(cur):
    """자동 차단 담당자(staff '시스템') id. 없으면 만든다."""
    cur.execute("SELECT staff_id FROM staff WHERE staff_name = %s LIMIT 1", (SYSTEM_ACTOR,))
    row = cur.fetchone()
    if row:
        return row["staff_id"]
    cur.execute("INSERT INTO staff (staff_name) VALUES (%s)", (SYSTEM_ACTOR,))
    return cur.lastrowid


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
