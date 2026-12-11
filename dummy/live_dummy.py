"""실시간 더미 생성기: 실제 시세를 바탕으로 더미 가격을 만들어 DB 더미 저장소에 쓰고, 거래는 detector API로 보낸다.

실제 시세와 더미 가격은 따로 저장한다 (섞지 않는다).
  실제 시세  : collector(run_backend.py)가 prices/latest.json·tickers에 씀 → 대시보드·급등락 알림
  더미 가격  : 이 생성기가 dummy_prices·dummy_tickers에 씀 → 이상거래 차단 판정에만 사용 (화면에 안 나옴)

  [시세 엔진]  더미 가격 = 실제 전일 종가(tickers의 마지막 prev_closing_price) x (1 ± 15~25%)
               종목마다 변화율이 위험(20% 이상) ↔ 경고(15~20%)를 번갈아 오간다
               - 1초마다: DB dummy_prices에 지금 더미 가격을 덮어씀 (차단 판정이 이 값을 읽음)
               - 1분마다: DB dummy_tickers에 1줄 추가 (이력)
               - 30초마다 실제 전일 종가를 다시 읽는다 (KST 0시에 바뀜)
               - latest.json·tickers는 건드리지 않고, 급등락 알림도 만들지 않는다
  [거래 엔진]  detector API(POST /api/trades)로 거래를 계속 보낸다 (가격은 안 보냄, 서버가 dummy_prices를 읽음)
               - 일반 사용자: 7일 평균 일 거래대금의 0.0001%~0.01% 소액 (초당 --rate 건)
               - 큰손(user_001~006): --whale-interval 초마다 한 명이 더미 위험 단계 종목에서 연속 거래 → 차단
                 (위험 단계가 아니면 1%를 넘어도 통과하는 걸 보여 주려고 가끔 경고 단계 종목에서도 거래)

실행 (창 A: 서버 + 실제 수집 / 창 B: 이 생성기)
  창 A:  python run_backend.py                      (기본값 loop = 실제 빗썸 수집. none 아님)
  창 B:  python dummy\\seed_users.py --count 100      (처음 한 번, 사용자가 없으면 거래가 404)
         python dummy\\live_dummy.py                   (종료: Ctrl+C)
  확인:  http://localhost:8000/api/dummy/prices      (지금 더미 가격·단계)

옵션: --api http://localhost:8000  --rate 2  --whale-interval 30  --whales 6  --users 100
      --ramp-min 3  --hold-min 6   (단계가 바뀌는 속도·유지 시간)
      --flip  (가끔 상승↔하락 방향을 바꿈. 범위 밖(0 근처)을 지나지 않고 바로 반대편으로 넘어감)
      --no-price (시세 엔진 끄기)  --no-trades (거래 엔진 끄기)  --seed  --duration 초
      --keep  (시작할 때 이전 더미 데이터를 지우지 않음)
      --quiet (거래 1건씩 찍는 로그를 끄고 큰손·차단·1분 요약만 보기)

시작할 때 이전에 만든 더미 데이터를 모두 지우고 새로 시작한다 (--keep이면 안 지움).
  지우는 것: dummy_prices, dummy_tickers, trades(거래), blocks(차단), 차단 알림(BLOCK)과 그 처리 이력
  남기는 것: 실제 시세(tickers, latest.json), 급등락·거래량 알림, 일 캔들, 사용자(users), 담당자
시세 엔진은 DB에 직접 쓰므로 DB 접속 정보(DB_HOST 등)가 필요하다. 거래 엔진은 API만 쓰므로 --api에 ALB 주소를 넣어도 된다.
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
from datetime import datetime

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
    """한 종목의 더미 변화율을 1초 단위로 만든다. 위험(≥20%) ↔ 경고(15~20%)를 번갈아 오가며 ±15~25% 안에 머문다.

    변화율은 '실제 전일 종가' 대비다. 더미 가격 = prev x (1 + 변화율).
    """

    def __init__(self, market, prev, rate, rng, args):
        self.market, self.prev, self.rng, self.args = market, prev, rng, args
        self.wiggle = 0.0
        self.elapsed, self.total = 0.0, 1.0
        if 0.15 <= abs(rate) <= MAX_RATE:     # 이어서 시작 (직전에 쓰던 더미 가격)
            self.base = rate
        else:                                 # 처음이면 범위 안의 임의 지점에서 바로 시작 (20% 경계 바로 근처는 피함)
            self.base = rng.choice([-1, 1]) * gdd.pick_peak(rng)
        self.start = self.target = self.base
        self.phase = "hold"
        self.timer = rng.uniform(20, 90)

    def _band_peak(self, sign, current_abs):
        """지금이 위험대(≥20%)면 경고대(16~19%)로, 아니면 위험대(21~24.5%)로."""
        if current_abs >= 0.20:
            return sign * self.rng.uniform(0.16, 0.19)
        return sign * self.rng.uniform(0.21, gdd.PEAK_RANGE[1])

    def _next_target(self):
        sign = 1 if self.base >= 0 else -1
        ramp = self.args.ramp_min * 60 * self.rng.uniform(0.8, 1.2)
        self.start = self.base
        if self.args.flip and self.rng.random() < 0.3:
            # 방향 전환: 0을 지나며 천천히 가면 한동안 범위 밖이 되므로, 반대편 같은 크기로 바로 넘어간다
            self.base = self.start = -self.base
            sign = -sign
        self.target = self._band_peak(sign, abs(self.base))
        self.phase, self.elapsed, self.total = "ramp", 0.0, max(30.0, ramp)

    def set_prev(self, prev):
        """실제 전일 종가가 바뀌면(KST 0시) 기준만 바꾼다. 변화율은 그대로라 범위 안에 머문다."""
        self.prev = prev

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
        rate = self.base + self.wiggle
        sign = 1 if rate >= 0 else -1
        rate = sign * max(0.15, min(MAX_RATE, abs(rate)))    # 항상 ±15~25% 안
        price = gdd.round_price(self.prev * (1 + rate))
        return price, round(price / self.prev - 1, 6)


def real_prev_close(cur, market):
    """실제 전일 종가: collector가 쓴 tickers의 마지막 값. 없으면 일 캔들. (반환: 값, 출처)"""
    cur.execute("SELECT prev_closing_price, collected_at FROM tickers WHERE market = %s "
                "ORDER BY collected_at DESC LIMIT 1", (market,))
    row = cur.fetchone()
    if row:
        return float(row["prev_closing_price"]), row["collected_at"]
    cur.execute("SELECT prev_closing_price AS p FROM daily_candles WHERE market = %s "
                "ORDER BY candle_date_kst DESC LIMIT 1", (market,))
    c = cur.fetchone()
    return (float(c["p"]), None) if c else (None, None)


def init_engines(cur, markets, rng, args):
    engines = {}
    for m in markets:
        prev, at = real_prev_close(cur, m)
        if prev is None:
            raise SystemExit(f"{m}: 실제 시세(tickers)·일 캔들이 없습니다. run_backend.py(실제 수집)를 먼저 켜세요.")
        if at is not None and at.date() != collector.now_kst_minute().date():
            say(f"[시세] 경고: {m} 실제 시세가 오늘 것이 아니에요 (마지막 {at}). run_backend.py 실제 수집이 켜져 있는지 확인")
        # 직전에 쓰던 더미 가격이 있고 기준(전일 종가)이 같으면 그 변화율에서 이어간다
        cur.execute("SELECT dummy_price, prev_closing_price FROM dummy_prices WHERE market = %s", (m,))
        row = cur.fetchone()
        rate = 0.0
        if row and abs(float(row["prev_closing_price"]) - prev) < 1e-9:
            rate = float(row["dummy_price"]) / prev - 1
        engines[m] = PriceEngine(m, prev, rate, random.Random(rng.random()), args)
    return engines


UPSERT_NOW = """INSERT INTO dummy_prices (market, dummy_price, prev_closing_price, change_rate, level, updated_at)
VALUES (%s, %s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE dummy_price = VALUES(dummy_price), prev_closing_price = VALUES(prev_closing_price),
  change_rate = VALUES(change_rate), level = VALUES(level), updated_at = VALUES(updated_at)"""
UPSERT_MINUTE = """INSERT INTO dummy_tickers (market, dummy_price, prev_closing_price, change_rate, level, collected_at)
VALUES (%s, %s, %s, %s, %s, %s)
ON DUPLICATE KEY UPDATE dummy_price = VALUES(dummy_price), prev_closing_price = VALUES(prev_closing_price),
  change_rate = VALUES(change_rate), level = VALUES(level)"""


def price_loop(args, rng, levels):
    """levels: 종목 → 지금 더미 단계 (거래 엔진의 큰손이 종목을 고를 때 씀)."""
    conn = collector.db.get_connection()
    cur = conn.cursor()
    cur.execute("SELECT market FROM markets ORDER BY market")
    markets = [r["market"] for r in cur.fetchall()]
    engines = init_engines(cur, markets, rng, args)
    conn.commit()
    say("[시세] 더미 시작: " + ", ".join(
        f"{m} {e.base * 100:+.1f}% (전일 종가 {e.prev:,g})" for m, e in engines.items())
        + "  (1초마다 dummy_prices, 1분마다 dummy_tickers)")
    last_minute, last_prev_check = None, time.time()
    while not stop.is_set():
        t0 = time.time()
        try:
            now = datetime.now(collector.KST).replace(microsecond=0, tzinfo=None)
            now_min = now.replace(second=0)
            if t0 - last_prev_check >= 30:          # 실제 전일 종가가 바뀌었는지 (KST 0시)
                last_prev_check = t0
                for m, e in engines.items():
                    prev, _ = real_prev_close(cur, m)
                    if prev and abs(prev - e.prev) > 1e-9:
                        e.set_prev(prev)
                        say(f"[시세] {m} 실제 전일 종가가 바뀌어 기준을 갱신했어요: {prev:,g}")
            rows = []
            for m, e in engines.items():
                price, rate = e.step()
                lv = rules.price_level(rate)
                levels[m] = lv
                rows.append((m, price, e.prev, rate, lv))
            cur.executemany(UPSERT_NOW, [(*r, now) for r in rows])
            if now_min != last_minute:
                cur.executemany(UPSERT_MINUTE, [(*r, now_min) for r in rows])
                last_minute = now_min
                say(f"[시세] {now_min:%H:%M} 더미 " + " | ".join(
                    f"{m[4:]} {rate * 100:+.1f}% {LEVEL_KO[lv]}" for m, _, _, rate, lv in rows))
            conn.commit()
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


RESET_STEPS = [
    # (설명, SQL) 외래 키 순서대로: 처리 이력 → 차단 → 차단 알림 → 거래 → 더미 가격
    ("차단 알림 처리 이력", "DELETE h FROM alert_history h JOIN alerts a ON a.alert_id = h.alert_id "
                            "WHERE a.alert_type = 'BLOCK'"),
    ("차단", "DELETE FROM blocks"),
    ("차단 알림", "DELETE FROM alerts WHERE alert_type = 'BLOCK'"),
    ("거래", "DELETE FROM trades"),
    ("더미 1분 이력", "DELETE FROM dummy_tickers"),
    ("더미 현재가", "DELETE FROM dummy_prices"),
]


def reset_dummy_data():
    """이전에 만든 더미 데이터를 모두 지운다. 실제 시세·급등락/거래량 알림·사용자는 그대로 둔다."""
    conn = collector.db.get_connection()
    try:
        cur = conn.cursor()
        counts = []
        for name, sql in RESET_STEPS:
            cur.execute(sql)
            counts.append(f"{name} {cur.rowcount}")
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    say("[초기화] 이전 더미 데이터 삭제: " + ", ".join(counts))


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


def dummy_levels(api):
    """차단 판정이 쓰는 값: 서버가 본 지금 더미 가격 단계 (--no-price로 시세 엔진을 끈 경우)."""
    return {d["market"]: d["level"] for d in api.get("/api/dummy/prices") if d.get("fresh")}


def won(v):
    """금액을 읽기 쉽게: 1.23억 / 45.6만원 / 7,800원."""
    v = float(v)
    if v >= 1e8:
        return f"{v / 1e8:,.2f}억"
    if v >= 1e4:
        return f"{v / 1e4:,.1f}만원"
    return f"{v:,.0f}원"


def trade_log(res, whale=False):
    """거래 1건 로그: 시각 사용자 종목 매수/매도 금액 → 결과 (판정에 쓴 더미 단계·변화율, 당일 누적 비율)."""
    if res.get("market_level"):
        dummy = f"더미 {LEVEL_KO.get(res['market_level'], res['market_level'])} {res['dummy_change_pct']:+.2f}%"
    else:
        dummy = "더미 가격 없음"
    ratio = f", 누적 {float(res['ratio_pct']):.2f}%" if res.get("ratio_pct") is not None else ""
    result = "통과" if res["status"] == "ACCEPTED" else "거절"
    if res["status"] == "REJECTED" and res.get("reject_reason"):
        result += f" ({res['reject_reason'].split(' (')[0]})"
    say(f"[{'큰손 거래' if whale else '거래'}] {str(res['traded_at'])[11:19]} {res['user_name']} "
        f"{res['market'][4:]} {'매수' if res['ask_bid'] == 'BID' else '매도'} {won(res['trade_amount'])} "
        f"→ {result} ({dummy}{ratio})")


def report(res, stats, market, tag="", whale=False, verbose=True):
    stats[res["status"]] += 1
    if verbose:
        trade_log(res, whale)
    if res["blocked"] and res.get("block", {}).get("alert_id"):
        stats["차단 발동"] += 1
        say(f"[차단] {res['message']} {market[4:]} 누적 {float(res['today_amount']) / 1e8:,.2f}억 "
            f"({float(res['ratio_pct']):.2f}%) → {str(res['block']['ended_at'])[11:19]}까지 {tag}")


def whale_burst(args, stats, busy, lock, engine_levels):
    """큰손 1명이 더미 위험(또는 경고) 단계 종목에서 2~3초 간격으로 거래를 이어간다."""
    api = Api(args.api)
    rng = random.Random()
    try:
        avg = load_avg(api)
        blocked = {b["user_id"] for b in api.get("/api/blocks/active")}
        levels = dict(engine_levels) if engine_levels else dummy_levels(api)
        levels = {m: lv for m, lv in levels.items() if m in avg}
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
                report(res, stats, market, f"(더미 단계 {res.get('market_level')}, {res.get('dummy_change_pct')}%)",
                       whale=True, verbose=not args.quiet)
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


def trade_loop(args, rng, levels):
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
                threading.Thread(target=whale_burst, args=(args, stats, busy, lock, levels), daemon=True).start()
                next_whale = t0 + args.whale_interval * rng.uniform(0.7, 1.3)
            market = rng.choice(list(avg))
            ratio = math.exp(rng.uniform(math.log(gdd.NORMAL_RATIO[0]), math.log(gdd.NORMAL_RATIO[1])))
            res = api.trade(rng.choice(normal_ids), market, rng.choice(["ASK", "BID"]),
                            max(1000, int(avg[market] * ratio)))
            report(res, stats, market, verbose=not args.quiet)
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
    ap = argparse.ArgumentParser(description="실시간 더미 생성기 (더미 가격 ±15~25% → DB 더미 저장소 + 거래 API 전송)")
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--rate", type=float, default=2.0, help="일반 거래 초당 건수")
    ap.add_argument("--users", type=int, default=100)
    ap.add_argument("--whales", type=int, default=6, help="큰손 수 (user_id 1~N)")
    ap.add_argument("--whale-interval", type=float, default=30.0, help="큰손 거래 시작 간격(초)")
    ap.add_argument("--ramp-min", type=float, default=3.0, help="위험↔경고 전환에 걸리는 시간(분)")
    ap.add_argument("--hold-min", type=float, default=6.0, help="한 단계를 유지하는 시간(분)")
    ap.add_argument("--flip", action="store_true", help="가끔 상승↔하락 방향을 바꾼다")
    ap.add_argument("--no-price", action="store_true", help="시세 엔진 끄기")
    ap.add_argument("--no-trades", action="store_true", help="거래 엔진 끄기")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--duration", type=int, default=0, help="실행 초 (0이면 Ctrl+C까지)")
    ap.add_argument("--keep", action="store_true", help="시작할 때 이전 더미 데이터를 지우지 않음")
    ap.add_argument("--quiet", action="store_true", help="거래 1건씩 찍는 로그를 끄고 차단·요약만 보기")
    args = ap.parse_args()
    if args.no_price and args.no_trades:
        raise SystemExit("둘 다 끄면 할 일이 없어요.")
    need_db = not args.no_price or not args.keep
    if need_db and "DB_PASSWORD" not in os.environ:
        os.environ["DB_PASSWORD"] = getpass.getpass("MySQL 비밀번호 (입력해도 화면에 안 보여요): ")
    if not args.keep:
        reset_dummy_data()
    rng = random.Random(args.seed)
    levels = {}   # 시세 엔진 → 거래 엔진 (종목별 지금 더미 단계)

    threads = []
    if not args.no_price:
        threads.append(threading.Thread(target=price_loop, args=(args, random.Random(rng.random()), levels), daemon=True))
    if not args.no_trades:
        threads.append(threading.Thread(target=trade_loop, args=(args, random.Random(rng.random()), levels if not args.no_price else None), daemon=True))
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
