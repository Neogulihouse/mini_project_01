"""실시간 더미 생성기 (내 PC에서 실행): 실제 시세를 바탕으로 더미 가격을 만들어 서버 API로 보내고, 더미 거래도 API로 보낸다.

DB에 직접 접속하지 않는다. RDS는 private이라 PC에서 못 붙으므로 모든 것을 detector API로 보낸다.
  PC(live_dummy) → ALB(또는 localhost:8000) → detector → RDS

실제 시세와 더미 가격은 따로 저장한다 (섞지 않는다).
  실제 시세  : 서버의 collector가 latest_prices(1초)·tickers(1분)에 씀 → 대시보드 시세 카드·종목 시세
  더미 가격  : 이 생성기가 POST /api/dummy/prices로 보냄 → dummy_prices·dummy_tickers
               → 급등락 알림(주의·경고·위험)과 이상거래 차단 판정

  [시세 엔진]  더미 가격 = 실제 전일 종가(GET /api/dummy/state) x (1 ± 8~25%)
               종목마다 변화율이 주의(9~14%) / 경고(16~19%) / 위험(21~24.5%) 구간을 번갈아 오간다
               - 1초마다: POST /api/dummy/prices (서버가 dummy_prices에 덮어씀, 차단 판정이 이 값을 읽음)
               - 1분마다: 같은 요청에 minute=true → dummy_tickers에도 1줄 (이력)
                          서버가 이 1분 이력으로 급등락 알림을 만든다 (같은 단계 2회 연속, 하루 1번)
               - 30초마다 실제 전일 종가를 다시 읽는다 (KST 0시에 바뀜)
  [거래 엔진]  POST /api/trades로 거래를 계속 보낸다 (가격은 안 보냄, 서버가 dummy_prices를 읽음)
               - 일반 사용자: 7일 평균 일 거래대금의 0.0001%~0.01% 소액 (초당 --rate 건)
               - 큰손(user_001~006): --whale-interval 초마다 한 명이 더미 위험 단계 종목에서 연속 거래 → 차단
                 (위험 단계가 아니면 1%를 넘어도 통과하는 걸 보여 주려고 가끔 경고 단계 종목에서도 거래)

실행
  로컬:  창 A  python run_backend.py
         창 B  python dummy\\live_dummy.py
  AWS :  set DUMMY_TOKEN=(서버 Secret dummy-token과 같은 값)
         python dummy\\live_dummy.py --api http://<ALB 주소>
  확인:  <주소>/api/dummy/prices   (지금 더미 가격·단계)
  사용자(user_001~100)가 서버 DB에 있어야 한다 (로컬: dummy\\seed_users.py, AWS: CD 레포 scripts/cd.py init-db).

옵션: --api http://localhost:8000  --token (또는 환경변수 DUMMY_TOKEN)
      --rate 2  --whale-interval 30  --whales 6  --users 100
      --ramp-min 3  --hold-min 6   (단계가 바뀌는 속도·유지 시간)
      --flip  (가끔 상승↔하락 방향을 바꿈. 범위 밖(0 근처)을 지나지 않고 바로 반대편으로 넘어감)
      --no-price (시세 엔진 끄기)  --no-trades (거래 엔진 끄기)  --seed  --duration 초
      --keep  (시작할 때 이전 더미 데이터를 지우지 않음)
      --quiet (거래 1건씩 찍는 로그를 끄고 큰손·차단·1분 요약만 보기)

시작할 때 이전에 만든 더미 데이터를 모두 지우고 새로 시작한다 (POST /api/dummy/reset, --keep이면 안 지움).
  지우는 것: dummy_prices, dummy_tickers, trades(거래), blocks(차단), 차단 알림(BLOCK)·더미 급등락 알림과 그 처리 이력
  남기는 것: 실제 시세, 거래량 알림, replay로 만든 알림, 일 캔들, 사용자(users), 담당자
"""
import argparse
import logging
import math
import os
import random
import threading
import time
from collections import Counter
from datetime import datetime

import requests

LEVEL_KO = {"NORMAL": "정상", "CAUTION": "주의", "WARNING": "경고", "DANGER": "위험"}
MAX_RATE = 0.25                     # 더미 가격 변화율 상한 (±25%)
MIN_RATE = 0.08                     # 더미 가격 변화율 하한 (±8%, 주의 기준)
# 단계별 목표 구간 (기준 경계 8·15·20% 바로 근처는 피해서 단계가 들쭉날쭉하지 않게)
BANDS = {"CAUTION": (0.09, 0.14), "WARNING": (0.16, 0.19), "DANGER": (0.21, 0.245)}
NORMAL_RATIO = (0.000001, 0.0001)   # 일반 사용자 거래: 7일 평균의 0.0001% ~ 0.01%
# 단계 기준 (서버 collector/rules.py, detector/blocking.py와 같은 값). 로그 표시용이고 판정은 서버가 한다
LEVELS = [(0.20, "DANGER"), (0.15, "WARNING"), (0.08, "CAUTION")]


def price_level(rate):
    r = abs(float(rate))
    for th, lv in LEVELS:
        if r >= th:
            return lv
    return "NORMAL"


def smoothstep(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def pick_peak(rng, exclude=None):
    """주의·경고·위험 구간 중 하나(exclude 단계 제외)를 골라 그 안의 변화율 크기를 돌려준다."""
    band = rng.choice([b for b in BANDS if b != exclude])
    return rng.uniform(*BANDS[band])


def round_price(p):
    if p >= 1_000_000:
        return float(round(p / 1000) * 1000)
    if p >= 1000:
        return float(round(p))
    return round(p, 2)


stop = threading.Event()
print_lock = threading.Lock()


def say(msg):
    with print_lock:
        print(msg, flush=True)


# ─────────────────────────────
# 시세 엔진
# ─────────────────────────────
class PriceEngine:
    """한 종목의 더미 변화율을 1초 단위로 만든다. 주의·경고·위험 구간을 번갈아 오가며 ±8~25% 안에 머문다.

    변화율은 '실제 전일 종가' 대비다. 더미 가격 = prev x (1 + 변화율).
    """

    def __init__(self, market, prev, rate, rng, args):
        self.market, self.prev, self.rng, self.args = market, prev, rng, args
        self.wiggle = 0.0
        self.elapsed, self.total = 0.0, 1.0
        if MIN_RATE <= abs(rate) <= MAX_RATE:  # 이어서 시작 (직전에 쓰던 더미 가격)
            self.base = rate
        else:                                 # 처음이면 임의 구간 안에서 바로 시작
            self.base = rng.choice([-1, 1]) * pick_peak(rng)
        self.start = self.target = self.base
        self.phase = "hold"
        self.timer = rng.uniform(20, 90)

    def _band_peak(self, sign, current_abs):
        """지금 단계가 아닌 다른 구간(주의·경고·위험 중)으로 간다."""
        return sign * pick_peak(self.rng, exclude=price_level(current_abs))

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
            self.base = self.start + (self.target - self.start) * smoothstep(self.elapsed / self.total)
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
        rate = sign * max(MIN_RATE, min(MAX_RATE, abs(rate)))    # 항상 ±8~25% 안
        price = round_price(self.prev * (1 + rate))
        return price, round(price / self.prev - 1, 6)


def load_state(api):
    """GET /api/dummy/state → {market: {prev_closing_price, real_updated_at, dummy_price, dummy_prev_closing_price}}."""
    return {r["market"]: r for r in api.get("/api/dummy/state")}


def init_engines(api, rng, args):
    engines = {}
    today = datetime.now().strftime("%Y-%m-%d")
    for m, st in load_state(api).items():
        prev = st.get("prev_closing_price")
        if not prev:
            raise SystemExit(f"{m}: 서버에 실제 시세가 없습니다. 서버의 collector(실시간 수집)가 돌고 있는지 확인하세요.")
        if not (st.get("real_updated_at") or "").startswith(today):
            say(f"[시세] 경고: {m} 실제 시세가 오늘 것이 아니에요 (마지막 {st.get('real_updated_at')}). 서버 collector 확인")
        # 직전에 쓰던 더미 가격이 있고 기준(전일 종가)이 같으면 그 변화율에서 이어간다
        rate = 0.0
        if st.get("dummy_price") and abs((st.get("dummy_prev_closing_price") or 0) - prev) < 1e-9:
            rate = st["dummy_price"] / prev - 1
        engines[m] = PriceEngine(m, prev, rate, random.Random(rng.random()), args)
    return engines


def price_loop(args, rng, levels):
    """levels: 종목 → 지금 더미 단계 (거래 엔진의 큰손이 종목을 고를 때 씀)."""
    api = Api(args.api, args.token)
    engines = init_engines(api, rng, args)
    say("[시세] 더미 시작: " + ", ".join(
        f"{m} {e.base * 100:+.1f}% (전일 종가 {e.prev:,g})" for m, e in engines.items())
        + f"  (1초마다 POST {args.api}/api/dummy/prices)")
    last_minute, last_prev_check, fails = None, time.time(), 0
    while not stop.is_set():
        t0 = time.time()
        try:
            now_min = datetime.now().replace(second=0, microsecond=0)
            if t0 - last_prev_check >= 30:          # 실제 전일 종가가 바뀌었는지 (KST 0시)
                last_prev_check = t0
                for m, st in load_state(api).items():
                    e, prev = engines.get(m), st.get("prev_closing_price")
                    if e and prev and abs(prev - e.prev) > 1e-9:
                        e.set_prev(prev)
                        say(f"[시세] {m} 실제 전일 종가가 바뀌어 기준을 갱신했어요: {prev:,g}")
            rows = []
            for m, e in engines.items():
                price, rate = e.step()
                lv = price_level(rate)
                levels[m] = lv
                rows.append((m, price, e.prev, rate, lv))
            minute = now_min != last_minute
            api.post("/api/dummy/prices", {
                "prices": [{"market": m, "dummy_price": price, "prev_closing_price": prev}
                           for m, price, prev, _, _ in rows],
                "minute": minute})
            if fails:
                say(f"[시세] 서버 전송 복구 ({fails}회 실패 후)")
                fails = 0
            if minute:
                last_minute = now_min
                say(f"[시세] {now_min:%H:%M} 더미 " + " | ".join(
                    f"{m[4:]} {rate * 100:+.1f}% {LEVEL_KO[lv]}" for m, _, _, rate, lv in rows))
        except Exception as ex:  # 서버가 잠깐 안 돼도 다음 초에 다시 시도
            fails += 1
            if fails in (1, 10) or fails % 60 == 0:
                say(f"[시세 오류] {ex!r} ({fails}회 연속, 서버 주소·토큰 확인)")
        stop.wait(max(0.0, 1.0 - (time.time() - t0)))


def reset_dummy_data(args):
    """이전에 만든 더미 데이터를 모두 지운다 (서버 POST /api/dummy/reset)."""
    res = Api(args.api, args.token).post("/api/dummy/reset", {})
    say("[초기화] 이전 더미 데이터 삭제: " + ", ".join(f"{k} {v}" for k, v in res["deleted"].items()))


# ─────────────────────────────
# 거래 엔진 (API만 사용)
# ─────────────────────────────
class Api:
    def __init__(self, base, token=None):
        self.base = base.rstrip("/")
        self.s = requests.Session()
        if token:
            # 서버 DUMMY_TOKEN과 같아야 더미 가격 저장·초기화가 된다
            self.s.headers["X-Dummy-Token"] = token

    def post(self, path, body):
        r = self.s.post(f"{self.base}{path}", timeout=5, json=body)
        if r.status_code != 200:
            raise RuntimeError(f"{path} {r.status_code} {r.text[:150]}")
        return r.json()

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
    api = Api(args.api, args.token)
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
    api = Api(args.api, args.token)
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
            ratio = math.exp(rng.uniform(math.log(NORMAL_RATIO[0]), math.log(NORMAL_RATIO[1])))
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
    ap = argparse.ArgumentParser(description="실시간 더미 생성기 (더미 가격 ±15~25%·더미 거래 → 서버 API 전송)")
    ap.add_argument("--api", default="http://localhost:8000", help="서버 주소 (AWS: http://<ALB 주소>)")
    ap.add_argument("--token", default=os.environ.get("DUMMY_TOKEN"),
                    help="서버 DUMMY_TOKEN과 같은 값 (기본: 환경변수 DUMMY_TOKEN). 로컬 서버는 비워도 됨")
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
    if not args.keep:
        try:
            reset_dummy_data(args)
        except Exception as ex:
            raise SystemExit(f"[초기화 실패] {ex}\n  서버가 켜져 있는지(--api), 토큰이 맞는지(--token / DUMMY_TOKEN) 확인하세요.")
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
