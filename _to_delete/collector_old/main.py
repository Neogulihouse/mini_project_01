"""collector: 빗썸 시세를 수집하고 급등락·거래량 급증 알림을 만든다.

실행 방법
  python main.py tick     현재가 1회 수집 + 급등락 판정 (쿠버네티스 CronJob: 1분마다)
  python main.py daily    일 캔들 저장 + 전날 거래량 급증 판정 (CronJob: 매일 00:05 KST)
  python main.py loop     로컬 테스트용. tick을 1분마다, daily를 하루 1번 계속 실행
  python main.py replay --csv <분별 CSV> --market KRW-DOGE --date 2026-12-05
                          실제 과거 1분 데이터(레포 API/ 폴더 CSV)를 재생해 알림을 만든다 (시연용)
"""
import argparse
import csv
import logging
import os
import time
from datetime import datetime, timedelta, timezone

import bithumb
import db
import rules

KST = timezone(timedelta(hours=9))
MARKETS = os.environ.get("MARKETS", "KRW-BTC,KRW-ETH,KRW-DOGE").split(",")
SUSTAIN_WINDOW = timedelta(minutes=2)  # 직전 수집이 이보다 오래됐으면 지속으로 보지 않는다

log = logging.getLogger("collector")


def now_kst_minute():
    """KST 현재 시각을 분 단위로 자른 값 (DB에는 시간대 없이 KST로 저장)."""
    return datetime.now(KST).replace(second=0, microsecond=0, tzinfo=None)


# ─────────────────────────────
# 알림
# ─────────────────────────────
def insert_alert_once_per_day(cur, market, alert_type, level, measured_value, detected_at):
    """같은 날 같은 종목·유형·단계 알림이 이미 있으면 만들지 않는다."""
    day_start = detected_at.replace(hour=0, minute=0, second=0, microsecond=0)
    cur.execute(
        """SELECT alert_id FROM alerts
           WHERE market = %s AND alert_type = %s AND level = %s
             AND detected_at >= %s AND detected_at < %s
           LIMIT 1""",
        (market, alert_type, level, day_start, day_start + timedelta(days=1)),
    )
    if cur.fetchone():
        return None
    cur.execute(
        """INSERT INTO alerts (market, alert_type, level, measured_value, status, detected_at)
           VALUES (%s, %s, %s, %s, 'OPEN', %s)""",
        (market, alert_type, level, round(measured_value, 2), detected_at),
    )
    log.info("알림 생성: %s %s %s %.2f%%", market, alert_type, level, measured_value)
    return cur.lastrowid


# ─────────────────────────────
# 1분 시세 + 급등락 판정
# ─────────────────────────────
def process_tick(cur, market, trade_price, prev_closing_price, rate, at, source):
    level = rules.price_level(rate)

    cur.execute(
        """SELECT level, signed_change_rate, collected_at FROM tickers
           WHERE market = %s AND collected_at < %s
           ORDER BY collected_at DESC LIMIT 1""",
        (market, at),
    )
    prev = cur.fetchone()

    cur.execute(
        """INSERT INTO tickers (market, trade_price, prev_closing_price, signed_change_rate,
                                level, collected_at, source)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (market, trade_price, prev_closing_price, rate, level, at, source),
    )

    if prev and at - prev["collected_at"] <= SUSTAIN_WINDOW and rules.is_sustained(
        level, rate, prev["level"], prev["signed_change_rate"]
    ):
        insert_alert_once_per_day(
            cur, market, rules.price_alert_type(rate), level, float(rate) * 100, at
        )


def run_tick():
    at = now_kst_minute()
    tickers = bithumb.get_tickers(MARKETS)
    conn = db.get_connection()
    try:
        with conn.cursor() as cur:
            for t in tickers:
                process_tick(
                    cur, t["market"], t["trade_price"], t["prev_closing_price"],
                    t["signed_change_rate"], at, "API",
                )
        conn.commit()
        log.info("tick 완료: %s (%d종목)", at, len(tickers))
    finally:
        conn.close()


# ─────────────────────────────
# 일 캔들 + 거래량 급증 판정
# ─────────────────────────────
def upsert_daily_candle(cur, market, candle):
    """같은 종목·날짜가 이미 있으면 갱신, 없으면 추가 (재실행해도 중복 행이 생기지 않게)."""
    candle_date = candle["candle_date_time_kst"][:10]
    values = (
        candle["prev_closing_price"],
        candle["candle_acc_trade_price"],
        candle["candle_acc_trade_volume"],
    )
    cur.execute(
        "SELECT id FROM daily_candles WHERE market = %s AND candle_date_kst = %s LIMIT 1",
        (market, candle_date),
    )
    row = cur.fetchone()
    if row:
        cur.execute(
            """UPDATE daily_candles
               SET prev_closing_price = %s, candle_acc_trade_price = %s, candle_acc_trade_volume = %s
               WHERE id = %s""",
            (*values, row["id"]),
        )
    else:
        cur.execute(
            """INSERT INTO daily_candles (market, candle_date_kst, prev_closing_price,
                                          candle_acc_trade_price, candle_acc_trade_volume)
               VALUES (%s, %s, %s, %s, %s)""",
            (market, candle_date, *values),
        )


def run_daily():
    at = datetime.now(KST).replace(microsecond=0, tzinfo=None)
    conn = db.get_connection()
    try:
        with conn.cursor() as cur:
            for market in MARKETS:
                candles = bithumb.get_day_candles(market, count=9)
                for candle in candles[1:]:  # [0]은 진행 중인 오늘이라 저장하지 않는다
                    upsert_daily_candle(cur, market, candle)

                surged, prev_day, avg7, change_rate = rules.volume_surge(candles)
                log.info("%s 전날 거래량 %.2f / 7일 평균 %.2f (%+.2f%%)",
                         market, prev_day, avg7, change_rate * 100)
                if surged:
                    insert_alert_once_per_day(
                        cur, market, "VOLUME", rules.VOLUME_LEVEL, change_rate * 100, at
                    )
        conn.commit()
    finally:
        conn.close()


# ─────────────────────────────
# 로컬 테스트용 반복 실행
# ─────────────────────────────
def run_loop():
    last_daily = None
    while True:
        started = time.time()
        today = datetime.now(KST).date()
        if last_daily != today and datetime.now(KST).hour * 60 + datetime.now(KST).minute >= 5:
            try:
                run_daily()
                last_daily = today
            except Exception:
                log.exception("daily 실패")
        try:
            run_tick()
        except Exception:
            log.exception("tick 실패")
        time.sleep(max(0, 60 - (time.time() - started)))


# ─────────────────────────────
# 실제 과거 데이터 재생 (시연용)
# ─────────────────────────────
def run_replay(csv_path, market, target_date, speed, shift_to_today):
    """레포 API/ 폴더의 1분 CSV(candle_date_time_kst, trade_price)를 재생한다.

    전일 종가 = CSV에서 전날 마지막 1분 가격. source='CSV'로 저장한다.
    shift_to_today=True면 시각을 오늘 날짜로 옮겨 저장한다 (대시보드 '최근 7일'에 잡히게).
    speed: 1분 데이터 1개당 대기 초 (0이면 즉시 전부 처리).
    """
    with open(csv_path, encoding="utf-8-sig") as f:
        rows = [(datetime.strptime(r["candle_date_time_kst"], "%Y-%m-%d %H:%M:%S"),
                 float(r["trade_price"])) for r in csv.DictReader(f)]
    rows.sort()

    day = datetime.strptime(target_date, "%Y-%m-%d").date()
    prev_rows = [p for t, p in rows if t.date() == day - timedelta(days=1)]
    if not prev_rows:
        raise SystemExit(f"{day - timedelta(days=1)} 데이터가 없어 전일 종가를 구할 수 없습니다")
    prev_close = prev_rows[-1]
    day_rows = [(t, p) for t, p in rows if t.date() == day]
    offset = (datetime.now(KST).date() - day) if shift_to_today else timedelta(0)

    log.info("재생 시작: %s %s (%d분, 전일 종가 %s)", market, day, len(day_rows), prev_close)
    conn = db.get_connection()
    try:
        with conn.cursor() as cur:
            for t, price in day_rows:
                rate = price / prev_close - 1
                process_tick(cur, market, price, prev_close, round(rate, 6), t + offset, "CSV")
                conn.commit()
                if speed > 0:
                    time.sleep(speed)
    finally:
        conn.close()
    log.info("재생 완료")


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="빗썸 시세 수집기")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("tick")
    sub.add_parser("daily")
    sub.add_parser("loop")
    replay = sub.add_parser("replay")
    replay.add_argument("--csv", required=True)
    replay.add_argument("--market", required=True)
    replay.add_argument("--date", required=True, help="재생할 날짜 YYYY-MM-DD")
    replay.add_argument("--speed", type=float, default=0, help="1분 데이터당 대기 초")
    replay.add_argument("--shift-to-today", action="store_true")
    args = parser.parse_args()

    if args.command == "tick":
        run_tick()
    elif args.command == "daily":
        run_daily()
    elif args.command == "loop":
        run_loop()
    elif args.command == "replay":
        run_replay(args.csv, args.market, args.date, args.speed, args.shift_to_today)


if __name__ == "__main__":
    main()
