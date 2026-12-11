"""실시간 더미 생성기: 시세는 DB·가격 파일로, 거래는 detector API로 계속 보낸다.

generate_dummy_data.py로 만든 과거 더미 데이터 '다음 순간부터' 이어서 만든다.

  [시세 엔진]  종목마다 변화율이 ±15~25% 사이에서 오르내린다 (위험 20% 위 ↔ 경고 20% 아래를 번갈아)
               - 1초마다: 현재가를 prices/latest.json에 쓴다 → 대시보드 시세 카드가 1초마다 움직임
               - 1분마다: DB tickers에 저장하고 collector의 process_tick()으로 급등락 알림 판정
  [거래 엔진]  detector API(POST /api/trades)로 거래를 계속 보낸다
               - 일반 사용자: 7일 평균 일 거래대금의 0.0001%~0.01% 소액 (초당 --rate 건)
               - 큰손(user_001~006): --whale-interval 초마다 한 명이 위험 단계 종목에서 연속 거래 → 차단
                 (위험 단계가 아니면 1%를 넘어도 통과하는 걸 보여 주려고 가끔 경고 단계 종목에서도 거래)

실행 (창 A: 서버만 켬 / 창 B: 이 생성기)
  창 A:  python run_backend.py --collector none
  창 B:  python dummy\\live_dummy.py                 (종료: Ctrl+C)
  주의: run_backend.py의 실시간 수집(기본값)이 켜져 있으면 진짜 시세가 더미 시세를 덮어쓴다.

옵션: --api http://localhost:8000  --rate 2  --whale-interval 30  --whales 6  --users 100
      --ramp-min 3  --hold-min 6   (단계가 바뀌는 속도·유지 시간)
      --flip  (가끔 방향도 바꿈. 0을 지나므로 20분쯤 걸림 → 새 급등/급락 알림이 생김)
      --no-price (시세 엔진 끄기)  --no-trades (거래 엔진 끄기)  --seed  --duration 초
시세 엔진은 DB에 직접 쓰므로 내 PC에서만 쓴다. 거래 엔진은 API만 쓰므로 --api에 ALB 주소를 넣어도 된다.
"""
import argparse
import getpass
import logging
import math
import os
import random
import sys
import threading
import time
from collections import Counter
from datetime import datetime, timedelta

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generate_dummy_data as gdd  # noqa: E402  (pick_peak, round_price, collector 재사용)

collector = gdd.collector
rules = gdd.rules
LEVEL_KO = {"NORMAL": "정상", "CAUTION": "주의", "WARNING": "경고", "DANGER": "위험"}
MAX_RATE = gdd.MAX_RATE
stop = threading.Event()
print_lock = threading.Lock()


def say(msg):
    with print_lock:
        print(msg, flush=True)


# ─────────────────────────────
# 시세 엔진
# ─────────────────────────────
class PriceEngine:
    """한 종목의 변화율을 1초 단위로 만든다. 위험(≥20%) ↔ 경고(15~20%)를 번갈아 오가며 ±15~25% 안에 머문다."""

    def __init__(self, market, prev, rate, rng, args):
        self.market, self.prev, self.rng, self.args = market, prev, rng, args
        self.base = rate          # 노이즈를 뺀 기준 변화율
        self.wiggle = 0.0
        self.phase = "hold"
        self.timer = rng.uniform(20, 90)
        self.target = rate
        self.start = rate
        self.elapsed = 0.0
        self.total = 1.0
        if abs(rate) < 0.15:      # 시작 지점이 범위 밖이면 바로 범위 안으로 올라간다
            self._next_target(first=True)

    def _band_peak(self, sign, current_abs):
        """지금이 위험대(≥20%)면 경고대(15.5~19%)로, 아니면 위험대(21~24.5%)로."""
        if current_abs >= 0.20:
            return sign * self.rng.uniform(0.16, 0.19)
        return sign * self.rng.uniform(0.21, gdd.PEAK_RANGE[1])

    def _next_target(self, first=False):
        sign = 1 if self.base >= 0 else -1
        if first and abs(self.base) < 0.02:
            sign = self.rng.choice([-1, 1])
        ramp = self.args.ramp_min * 60 * self.rng.uniform(0.8, 1.2)
        if self.args.flip and not first and self.rng.random() < 0.3:
            sign, ramp = -sign, self.args.flip_ramp_min * 60
        self.start = self.base
        self.target = self._band_peak(sign, abs(self.base))
        if first:
            self.target = sign * self.rng.uniform(0.16, 0.24)
        self.phase, self.elapsed, self.total = "ramp", 0.0, max(30.0, ramp)

    def new_day(self, prev):
        """KST 0시: 전일 종가가 바뀌어 변화율이 0에서 다시 시작한다."""
        self.prev, self.base, self.wiggle = prev, 0.0, 0.0
        self._next_target(first=True)

    def step(self, dt=1.0):
        if self.phase == "ramp":
            self.elapsed += dt
            self.base = self.start + (self.target - self.start) * gdd.smoothstep(self.elapsed / self.total)
            if self.elapsed >= self.total:
                self.base, self.phase = self.target, "hold"
                self.timer = self.args.hold_min * 60 * self.rng.uniform(0.7, 1.3)
        else:
            self.timer -= dt
            if self.timer <= 0:
                self._next_target()
        self.wiggle = 0.97 * self.wiggle + self.rng.gauss(0, 0.00025)
        rate = max(-MAX_RATE, min(MAX_RATE, self.base + self.wiggle))
        price = gdd.round_price(self.prev * (1 + rate))
        return price, round(price / self.prev - 1, 6)


def init_engines(cur, markets, today, rng, args):
    engines = {}
    for m in markets:
        cur.execute("SELECT trade_price, prev_closing_price, signed_change_rate, collected_at FROM tickers "
                    "WHERE market = %s ORDER BY collected_at DESC LIMIT 1", (m,))
        row = cur.fetchone()
        if row and row["collected_at"].date() == today:
            prev, rate = float(row["prev_closing_price"]), float(row["signed_change_rate"])
        elif row:
            prev, rate = float(row["trade_price"]), 0.0
        else:
            cur.execute("SELECT prev_closing_price AS p FROM daily_candles WHERE market = %s "
                        "ORDER BY candle_date_kst DESC LIMIT 1", (m,))
            c = cur.fetchone()
            if not c:
                raise SystemExit(f"{m}: 시세·일 캔들이 없습니다. generate_dummy_data.py를 먼저 실행하세요.")
            prev, rate = float(c["p"]), 0.0
        engines[m] = PriceEngine(m, prev, rate, random.Random(rng.random()), args)
    return engines


def price_loop(args, rng):
    conn = collector.db.get_connection()
    cur = conn.cursor()
    cur.execute("SELECT market FROM markets ORDER BY market")
    markets = [r["market"] for r in cur.fetchall()]
    now = collector.now_kst_minute()
    engines = init_engines(cur, markets, now.date(), rng, args)
    say(f"[시세] 시작: " + ", ".join(
        f"{m} {e.base * 100:+.1f}%" for m, e in engines.items()) + "  (1초마다 가격 파일, 1분마다 DB)")
    last_minute, last_day, last_prices = None, now.date(), {}
    while not stop.is_set():
        t0 = time.time()
        try:
            now_min = collector.now_kst_minute()
            if now_min.date() != last_day:
                for m, e in engines.items():
                    e.new_day(last_prices.get(m, e.prev * (1 + e.base)))
                last_day = now_min.date()
                say(f"[시세] 날짜가 바뀌어 전일 종가를 갱신했어요 ({last_day})")
            tickers = []
            for m, e in engines.items():
                price, rate = e.step()
                last_prices[m] = price
                tickers.append({"market": m, "trade_price": price, "prev_closing_price": e.prev,
                                "signed_change_rate": rate})
            collector.prices.write_latest(tickers, "dummy")
            if now_min != last_minute:
                for t in tickers:
                    collector.process_tick(cur, t["market"], t["trade_price"], t["prev_closing_price"],
                                           t["signed_change_rate"], now_min, "CSV")
                conn.commit()
                last_minute = now_min
                say(f"[시세] {now_min:%H:%M} " + " | ".join(
                    f"{t['market'][4:]} {t['signed_change_rate'] * 100:+.1f}% "
                    f"{LEVEL_KO[rules.price_level(t['signed_change_rate'])]}" for t in tickers))
        except Exception as ex:  # DB 연결이 끊겨도 다음 초에 다시 시도
            say(f"[시세 오류] {ex!r} → 재연결 시도")
            try:
                conn.close()
            except Exception:
                pass
            time.sleep(2)
            try:
                conn = collector.db.get_connection()
                cur = conn.cursor()
            except Exception as ex2:
                say(f"[시세 오류] 재연결 실패: {ex2!r}")
        stop.wait(max(0.0, 1.0 - (time.time() - t0)))


# ─────────────────────────────
# 거래 엔진 (API만 사용)
# ─────────────────────────────
class Api:
    def __init__(self, base):
        self.base = base.rstrip("/")
        self.s = requests.Session()

    def get(self, path, **kw):
        r = self.s.get(f"{self.base}{path}", timeout=5, **kw)
        r.raise_for_status()
        return r.json()

    def trade(self, user_id, market, side, amount):
        r = self.s.post(f"{self.base}/api/trades", timeout=5, json={
            "user_id": user_id, "market": market, "ask_bid": side, "trade_amount": amount})
        if r.status_code != 200:
            raise RuntimeError(f"{r.status_code} {r.text[:150]}")
        return r.json()


def load_avg(api):
    """종목 → 7일 평균 일 거래대금."""
    return {m["market"]: float(m["avg_trade_price_7d"]) for m in api.get("/api/markets")
            if m.get("avg_trade_price_7d")}


def db_level(api, market):
    """차단 판정이 쓰는 값: DB의 마지막 1분 시세 단계."""
    ticks = api.get(f"/api/markets/{market}/tickers", params={"minutes": 3})
    return ticks[-1]["level"] if ticks else None


def report(res, stats, market, tag=""):
    stats[res["status"]] += 1
    if res["blocked"] and res.get("block", {}).get("alert_id"):
        stats["차단 발동"] += 1
        say(f"[차단] {res['message']} {market[4:]} 누적 {float(res['today_amount']) / 1e8:,.2f}억 "
            f"({float(res['ratio_pct']):.2f}%) → {str(res['block']['ended_at'])[11:19]}까지 {tag}")


def whale_burst(args, stats, busy, lock):
    """큰손 1명이 위험(또는 경고) 단계 종목에서 2~3초 간격으로 거래를 이어간다."""
    api = Api(args.api)
    rng = random.Random()
    try:
        avg = load_avg(api)
        blocked = {b["user_id"] for b in api.get("/api/blocks/active")}
        levels = {m: db_level(api, m) for m in avg}
        dangers = [m for m, lv in levels.items() if lv == "DANGER"]
        warns = [m for m, lv in levels.items() if lv == "WARNING"]
        if dangers:
            market, kind = rng.choice(dangers), "위험"
        elif warns and rng.random() < 0.5:
            market, kind = rng.choice(warns), "경고"
        else:
            return
        with lock:
            free = [u for u in range(1, args.whales + 1) if u not in blocked and u not in busy]
            if not free:
                return
            user = rng.choice(free)
            busy.add(user)
        try:
            say(f"[큰손] user_{user:03d}가 {market[4:]}({kind} 단계)에서 큰 거래를 시작합니다")
            for _ in range(5):
                if stop.is_set():
                    break
                amount = int(avg[market] * rng.uniform(0.0035, 0.0045))
                res = api.trade(user, market, rng.choice(["ASK", "BID"]), amount)
                report(res, stats, market, f"(시세 단계 {res.get('market_level')})")
                if res["blocked"]:
                    break
                stop.wait(rng.uniform(2, 3))
            else:
                say(f"[통과] user_{user:03d} {market[4:]} ({kind} 단계): 기준을 넘겨도 위험 단계가 아니면 통과")
        finally:
            with lock:
                busy.discard(user)
    except Exception as ex:
        stats["오류"] += 1
        say(f"[큰손 오류] {ex!r}")


def trade_loop(args, rng):
    api = Api(args.api)
    stats, busy, lock = Counter(), set(), threading.Lock()
    normal_ids = list(range(args.whales + 1, args.users + 1))
    avg, last_avg = {}, 0.0
    next_whale = time.time() + min(10.0, args.whale_interval)
    last_report = time.time()
    interval = 1.0 / args.rate
    say(f"[거래] 시작: 초당 {args.rate:g}건, 큰손 {args.whale_interval:g}초마다 → {args.api}")
    while not stop.is_set():
        t0 = time.time()
        try:
            if t0 - last_avg > 30 or not avg:
                avg, last_avg = load_avg(api), t0
            if t0 >= next_whale:
                threading.Thread(target=whale_burst, args=(args, stats, busy, lock), daemon=True).start()
                next_whale = t0 + args.whale_interval * rng.uniform(0.7, 1.3)
            market = rng.choice(list(avg))
            ratio = math.exp(rng.uniform(math.log(gdd.NORMAL_RATIO[0]), math.log(gdd.NORMAL_RATIO[1])))
            res = api.trade(rng.choice(normal_ids), market, rng.choice(["ASK", "BID"]),
                            max(1000, int(avg[market] * ratio)))
            report(res, stats, market)
        except Exception as ex:
            stats["오류"] += 1
            if stats["오류"] in (1, 5) or stats["오류"] % 30 == 0:
                say(f"[거래 오류] {ex!r} (서버가 켜져 있는지 확인)")
        if time.time() - last_report >= 60:
            say(f"[거래] 최근 누적: {dict(stats)}")
            last_report = time.time()
        stop.wait(max(0.0, interval - (time.time() - t0)))
    say(f"[거래] 종료. 결과: {dict(stats)}")


# ─────────────────────────────
def main():
    logging.basicConfig(level=logging.WARNING)
    ap = argparse.ArgumentParser(description="실시간 더미 생성기 (시세 ±15~25% + 거래 API 전송)")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--rate", type=float, default=2.0, help="일반 거래 초당 건수")
    ap.add_argument("--users", type=int, default=100)
    ap.add_argument("--whales", type=int, default=6, help="큰손 수 (user_id 1~N)")
    ap.add_argument("--whale-interval", type=float, default=30.0, help="큰손 거래 시작 간격(초)")
    ap.add_argument("--ramp-min", type=float, default=3.0, help="위험↔경고 전환에 걸리는 시간(분)")
    ap.add_argument("--hold-min", type=float, default=6.0, help="한 단계를 유지하는 시간(분)")
    ap.add_argument("--flip", action="store_true", help="가끔 방향도 바꾼다 (0을 지나므로 느리게)")
    ap.add_argument("--flip-ramp-min", type=float, default=20.0)
    ap.add_argument("--no-price", action="store_true", help="시세 엔진 끄기")
    ap.add_argument("--no-trades", action="store_true", help="거래 엔진 끄기")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--duration", type=int, default=0, help="실행 초 (0이면 Ctrl+C까지)")
    args = ap.parse_args()
    if args.no_price and args.no_trades:
        raise SystemExit("둘 다 끄면 할 일이 없어요.")
    if not args.no_price and "DB_PASSWORD" not in os.environ:
        os.environ["DB_PASSWORD"] = getpass.getpass("MySQL 비밀번호 (입력해도 화면에 안 보여요): ")
    rng = random.Random(args.seed)

    threads = []
    if not args.no_price:
        threads.append(threading.Thread(target=price_loop, args=(args, random.Random(rng.random())), daemon=True))
    if not args.no_trades:
        threads.append(threading.Thread(target=trade_loop, args=(args, random.Random(rng.random())), daemon=True))
    for t in threads:
        t.start()
    say("실시간 더미 생성 중... 종료: Ctrl+C")
    started = time.time()
    try:
        while not stop.wait(0.5):
            if args.duration and time.time() - started >= args.duration:
                break
            if not any(t.is_alive() for t in threads):
                break
    except KeyboardInterrupt:
        pass
    stop.set()
    for t in threads:
        t.join(timeout=5)
    say("종료했어요.")


if __name__ == "__main__":
    main()
