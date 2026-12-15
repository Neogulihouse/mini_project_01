"""collector: 빗썸 시세를 수집하고 거래량 급증 알림을 만든다.

급등락 알림(주의·경고·위험)은 더미 가격으로 detector가 만든다 (detector/price_alerts.py).
실제 시세(loop·tick)는 대시보드 시세 카드·종목 시세용으로 저장만 한다 (REAL_PRICE_ALERTS=1이면 알림도 만듦).

실행 방법
  python main.py fetch    DB 없이 빗썸 호출 결과만 출력 (연결 확인용)
  python main.py tick    현재가 1회 수집 → latest_prices + 1분 시세(tickers) 저장
  python main.py daily    일 캔들 저장 + 전날 거래량 급증 판정 (loop가 매일 00:05 이후 1번 자동 실행)
  python main.py loop     로컬·쿠버네티스 공통 (쿠버네티스: collector Deployment 1개).
                          1초마다 현재가 → DB latest_prices (대시보드 시세 카드가 이 값을 보여 줌),
                          1분마다 그 값을 tickers에 저장, daily는 하루 1번
  python main.py replay --csv <분별 CSV> --market KRW-DOGE --date 2026-12-05 [--time yesterday|end-now|live --speed 1]
                          실제 과거 1분 데이터(레포 API/ 폴더 CSV)를 재생해 알림을 만든다 (시연용)
  python main.py load-daily-csv --csv <하루 단위 CSV> --market KRW-BTC
                          실제 과거 일 캔들을 daily_candles에 넣는다 (차단 기준 7일 평균용)
"""
import argparse
import csv
import logging
import os
import time
from datetime import datetime, timedelta, timezone

import bithumb
import db
import prices
import rules

KST = timezone(timedelta(hours=9))
MARKETS = os.environ.get("MARKETS", "KRW-BTC,KRW-ETH,KRW-DOGE").split(",")
SUSTAIN_WINDOW = timedelta(minutes=2)  # 직전 수집이 이보다 오래됐으면 지속으로 보지 않는다
SLA = timedelta(minutes=int(os.environ.get("SLA_MINUTES", "30")))  # 알림 처리 기한 (due_at)
# 급등락 알림은 더미 가격(detector/price_alerts.py)으로 만든다. 실제 시세(loop·tick)는 저장만 하고 알림을 만들지 않는다.
# 실제 시세로도 알림을 만들려면 REAL_PRICE_ALERTS=1. replay(과거 CSV 재생, 시연용)는 항상 알림을 만든다.
REAL_PRICE_ALERTS = os.environ.get("REAL_PRICE_ALERTS", "0") == "1"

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
        """INSERT INTO alerts (market, alert_type, level, measured_value, status, detected_at, due_at)
           VALUES (%s, %s, %s, %s, 'OPEN', %s, %s)""",
        (market, alert_type, level, round(measured_value, 2), detected_at,
         detected_at + SLA),
    )
    log.info("알림 생성: %s %s %s %.2f%%", market, alert_type, level, measured_value)
    return cur.lastrowid


# ─────────────────────────────
# 1분 시세 + 급등락 판정
# ─────────────────────────────
def process_tick(cur, market, trade_price, prev_closing_price, rate, at, source, alert=True):
    level = rules.price_level(rate)

    cur.execute(
        """SELECT level, signed_change_rate, collected_at FROM tickers
           WHERE market = %s AND collected_at < %s
           ORDER BY collected_at DESC LIMIT 1""",
        (market, at),
    )
    prev = cur.fetchone()

    # (market, collected_at) UNIQUE: 같은 분을 다시 수집하면 덮어쓴다
    cur.execute(
        """INSERT INTO tickers (market, trade_price, prev_closing_price, signed_change_rate,
                                level, collected_at, source)
           VALUES (%s, %s, %s, %s, %s, %s, %s)
           ON DUPLICATE KEY UPDATE trade_price = VALUES(trade_price),
             prev_closing_price = VALUES(prev_closing_price),
             signed_change_rate = VALUES(signed_change_rate),
             level = VALUES(level), source = VALUES(source)""",
        (market, trade_price, prev_closing_price, rate, level, at, source),
    )

    if alert and prev and at - prev["collected_at"] <= SUSTAIN_WINDOW and rules.is_sustained(
        level, rate, prev["level"], prev["signed_change_rate"]
    ):
        insert_alert_once_per_day(
            cur, market, rules.price_alert_type(rate), level, float(rate) * 100, at
        )


def print_tickers(tickers):
    print(f"{'종목':<10}{'현재가':>16}{'전일 종가':>16}{'변화율':>10}  단계")
    for t in tickers:
        rate = float(t["signed_change_rate"])
        print(f"{t['market']:<10}{float(t['trade_price']):>16,.2f}"
              f"{float(t['prev_closing_price']):>16,.2f}{rate * 100:>+9.2f}%  {rules.price_level(rate)}")


def run_fetch():
    """DB 없이 빗썸을 호출해서 받은 데이터와 판정 결과만 출력한다 (연결 확인용)."""
    print(f"[현재가] {datetime.now(KST):%Y-%m-%d %H:%M:%S} KST  GET /v1/ticker")
    print_tickers(bithumb.get_tickers(MARKETS))
    print("\n[일 캔들] GET /v1/candles/days?count=9  → 전날 거래량 vs 2~8일 전 7일 평균")
    for market in MARKETS:
        candles = bithumb.get_day_candles(market, count=9)
        surged, prev_day, avg7, change_rate = rules.volume_surge(candles)
        print(f"{market:<10} 전날({candles[1]['candle_date_time_kst'][:10]}) {prev_day:,.2f}"
              f" / 7일 평균 {avg7:,.2f} ({change_rate * 100:+.2f}%)"
              f"{'  → 거래량 급증' if surged else ''}")


def save_ticks(tickers, at):
    """현재가 목록을 1분 시세로 DB에 저장한다 (급등락 판정은 REAL_PRICE_ALERTS=1일 때만)."""
    conn = db.get_connection()
    try:
        with conn.cursor() as cur:
            for t in tickers:
                process_tick(
                    cur, t["market"], t["trade_price"], t["prev_closing_price"],
                    t["signed_change_rate"], at, "API", alert=REAL_PRICE_ALERTS,
                )
        conn.commit()
    finally:
        conn.close()


def run_tick():
    at = now_kst_minute()
    tickers = bithumb.get_tickers(MARKETS)
    print_tickers(tickers)
    prices.write_latest(tickers, "bithumb")
    save_ticks(tickers, at)
    log.info("tick 완료: %s (%d종목)", at, len(tickers))


# ─────────────────────────────
# 일 캔들 + 거래량 급증 판정
# ─────────────────────────────
def upsert_daily_candle(cur, market, candle):
    """(market, candle_date_kst) UNIQUE: 이미 있으면 갱신, 없으면 추가."""
    cur.execute(
        """INSERT INTO daily_candles (market, candle_date_kst, prev_closing_price,
                                      candle_acc_trade_price, candle_acc_trade_volume)
           VALUES (%s, %s, %s, %s, %s)
           ON DUPLICATE KEY UPDATE prev_closing_price = VALUES(prev_closing_price),
             candle_acc_trade_price = VALUES(candle_acc_trade_price),
             candle_acc_trade_volume = VALUES(candle_acc_trade_volume)""",
        (
            market,
            candle["candle_date_time_kst"][:10],
            candle["prev_closing_price"],
            candle["candle_acc_trade_price"],
            candle["candle_acc_trade_volume"],
        ),
    )


def run_load_daily_csv(csv_path, market):
    """레포 API/ 폴더의 하루 단위 CSV를 daily_candles에 넣는다 (빗썸 접속 없이 차단 기준을 만들 때)."""
    with open(csv_path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    conn = db.get_connection()
    try:
        with conn.cursor() as cur:
            for row in rows:
                upsert_daily_candle(cur, market, row)
        conn.commit()
    finally:
        conn.close()
    log.info("%s 일 캔들 %d개 적재: %s ~ %s", market, len(rows),
             rows[0]["candle_date_time_kst"], rows[-1]["candle_date_time_kst"])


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
PRICE_INTERVAL = float(os.environ.get("PRICE_INTERVAL_SEC", "1"))  # 현재가를 받아 latest_prices에 쓰는 간격


def loop_step(state):
    """loop의 1회분 (1초마다 호출). state: last_daily, last_minute, fail_streak."""
    now = datetime.now(KST)
    today = now.date()
    if state["last_daily"] != today and now.hour * 60 + now.minute >= 5:
        try:
            run_daily()
            state["last_daily"] = today
        except Exception:
            log.exception("daily 실패")
            state["last_daily"] = today  # 실패해도 그날은 1초마다 다시 시도하지 않음 (재시작하면 다시 함)

    # 1) 현재가 → DB latest_prices (대시보드가 1초마다 읽음)
    try:
        tickers = bithumb.get_tickers(MARKETS)
    except Exception as e:
        state["fail_streak"] += 1
        if state["fail_streak"] in (1, 10) or state["fail_streak"] % 60 == 0:  # 로그 도배 방지
            log.warning("현재가 조회 실패 (%d회 연속): %s", state["fail_streak"], e)
        return
    if state["fail_streak"]:
        log.info("현재가 조회 복구 (%d회 실패 후)", state["fail_streak"])
        state["fail_streak"] = 0
    if prices.write_latest(tickers, "bithumb"):
        state["write_fail"] = 0
    else:
        state["write_fail"] = state.get("write_fail", 0) + 1
        if state["write_fail"] in (1, 10) or state["write_fail"] % 60 == 0:  # 로그 도배 방지
            log.warning("latest_prices 쓰기 실패 (%d회 연속, DB 연결 확인). 다음 초에 다시 씀", state["write_fail"])

    # 2) 분이 바뀌면 그 값을 1분 시세로 DB 저장 + 급등락 판정
    minute = now_kst_minute()
    if state["last_minute"] != minute:
        try:
            save_ticks(tickers, minute)
            state["last_minute"] = minute
            print_tickers(tickers)
            log.info("tick 완료: %s (%d종목)", minute, len(tickers))
        except Exception:
            log.exception("tick 저장 실패")


def run_loop():
    state = {"last_daily": None, "last_minute": None, "fail_streak": 0}
    log.info("loop 시작: %.0f초마다 현재가 → latest_prices, 1분마다 tickers 저장·판정", PRICE_INTERVAL)
    while True:
        started = time.time()
        loop_step(state)
        time.sleep(max(0, PRICE_INTERVAL - (time.time() - started)))


# ─────────────────────────────
# 실제 과거 데이터 재생 (시연용)
# ─────────────────────────────
def run_replay(csv_path, market, target_date, speed, time_mode):
    """레포 API/ 폴더의 1분 CSV(candle_date_time_kst, trade_price)를 재생한다.

    전일 종가 = CSV에서 전날 마지막 1분 가격. source='CSV'로 저장한다.
    가격·변화율은 그대로 두고, 저장하는 시각만 time_mode에 따라 바꾼다.
      original : CSV 원래 시각 그대로
      yesterday: 날짜만 어제로 바꾸고 시각은 그대로 (항상 '최근 7일'에 들어가고 결과가 매번 같음. 테스트용)
      end-now  : 그날 마지막 1분이 지금이 되도록 통째로 옮긴다 (최근 24시간에 잡힘, 미래 시각 없음)
      live     : 처리하는 순간의 현재 시각으로 저장 (--speed 1 이상. 대시보드가 실시간으로 바뀌는 시연용)
    speed: 1분 데이터 1개당 대기 초 (0이면 즉시 전부 처리).
    """
    if time_mode == "live" and speed < 1:
        raise SystemExit("live 모드는 --speed 1 이상이어야 합니다 (시각이 초 단위로 저장되므로)")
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
    if time_mode == "end-now":
        offset = now_kst_minute() - day_rows[-1][0]
    elif time_mode == "yesterday":
        offset = timedelta(days=(datetime.now(KST).date() - timedelta(days=1) - day).days)
    else:
        offset = timedelta(0)

    log.info("재생 시작: %s %s (%d분, 전일 종가 %s, 시각 %s)",
             market, day, len(day_rows), prev_close, time_mode)
    conn = db.get_connection()
    try:
        with conn.cursor() as cur:
            for t, price in day_rows:
                rate = price / prev_close - 1
                at = (datetime.now(KST).replace(microsecond=0, tzinfo=None)
                      if time_mode == "live" else t + offset)
                process_tick(cur, market, price, prev_close, round(rate, 6), at, "CSV")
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
    sub.add_parser("fetch")
    sub.add_parser("tick")
    sub.add_parser("daily")
    sub.add_parser("loop")
    replay = sub.add_parser("replay")
    replay.add_argument("--csv", required=True)
    replay.add_argument("--market", required=True)
    replay.add_argument("--date", required=True, help="재생할 날짜 YYYY-MM-DD")
    replay.add_argument("--speed", type=float, default=0, help="1분 데이터당 대기 초")
    replay.add_argument("--time", dest="time_mode", default="original",
                        choices=["original", "yesterday", "end-now", "live"],
                        help="저장 시각: original(CSV 그대로) / yesterday(날짜만 어제로) / "
                             "end-now(마지막 1분=지금) / live(실시간)")
    load = sub.add_parser("load-daily-csv")
    load.add_argument("--csv", required=True)
    load.add_argument("--market", required=True)
    args = parser.parse_args()

    if args.command == "fetch":
        run_fetch()
    elif args.command == "tick":
        run_tick()
    elif args.command == "daily":
        run_daily()
    elif args.command == "loop":
        run_loop()
    elif args.command == "replay":
        run_replay(args.csv, args.market, args.date, args.speed, args.time_mode)
    elif args.command == "load-daily-csv":
        run_load_daily_csv(args.csv, args.market)


if __name__ == "__main__":
    main()
