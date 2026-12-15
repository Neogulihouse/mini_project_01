"""더미 데이터 생성기: 대시보드 시연용 시세(±15~25%) + 알림 + 거래 + 차단 + 처리 이력.

무엇을 만드나 (최근 N일, 기본 7일, 오늘 포함)
  1) 1분 시세(tickers): 하루에 한 번씩 전일 종가 대비 ±15~25% 움직이는 급등락 (종목·날짜마다 방향·크기가 다름)
     → collector의 process_tick()을 그대로 써서 주의(8%)·경고(15%)·위험(20%) 알림이 규칙대로 생긴다
  2) 거래량 급증 알림(VOLUME): 매일 00:05 무렵, 일부 종목에만
  3) 더미 사용자(user_001~user_100)와 거래: 일반 사용자는 소액, 큰손(user_001~006)은 위험 단계 종목에서 연속 거래
     → detector의 blocking.process_trade()를 그대로 써서 10분 차단·BLOCK 알림이 규칙대로 생긴다
     (위험 단계 종목이면 차단, 경고 단계 종목이면 1%를 넘어도 통과)
  4) 알림 처리 이력: 최근 45분 이전 알림 대부분을 조치 완료/오탐 종결로 처리 (오탐률·SLA 카드가 0%로 비지 않게)
     최근 45분 알림은 미처리로 남겨서 시연 때 화면에서 직접 처리할 수 있다

오늘은 지금 시각까지만 만든다. 마지막 상태(지금)는 고정:
  도지코인 -21.5~24% (위험), 이더리움 +21.5~24% (위험), 비트코인 -16~18% (경고)
  → 위험 단계 종목의 큰손 2명이 지금 막 차단된 상태(진행 중 차단 2건)로 끝난다 (약 7~8분 유지)

실행 (레포 폴더에서, DB_PASSWORD 환경변수가 없으면 물어봄)
  python run_backend.py --collector none      ← 다른 창에서 서버만 켜 둔다 (실시간 수집이 켜져 있으면 시세가 덮어써짐)
  python dummy\\generate_dummy_data.py --clean  ← 기존 시세·알림·거래·차단을 지우고 새로 만든다 (확인 질문 있음)

옵션: --days 7  --seed 2026  --quiet-prob 0.2  --volume-prob 0.35  --trades-per-day 40  --whales 6  --users 100
같은 --seed면 같은 결과가 나온다.
"""
import argparse
import getpass
import importlib.util
import logging
import math
import os
import random
import sys
import time as time_mod
from collections import Counter
from datetime import datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "collector"))
import main as collector  # noqa: E402  (collector/main.py: process_tick, insert_alert_once_per_day, db, rules)


def _load_blocking():
    """detector/blocking.py를 파일 경로로 불러온다 (detector의 db.py와 이름이 겹치지 않게)."""
    spec = importlib.util.spec_from_file_location("detector_blocking", ROOT / "detector" / "blocking.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


blocking = _load_blocking()
rules = collector.rules

MAX_RATE = 0.25                 # 시세가 이 이상 움직이지 않게 막는다
PEAK_RANGE = (0.155, 0.245)     # 급등락 크기: 15.5% ~ 24.5% (경계 근처의 들쭉날쭉을 피하려고 안쪽으로)
HANDLE_AFTER_MIN = 45           # 이 시간보다 오래된 알림만 처리 완료로 만든다
NORMAL_RATIO = (0.000001, 0.0001)   # 일반 사용자 거래: 7일 평균의 0.0001% ~ 0.01% (generate_trades.py와 같음)
WHALE_RATIO = (0.0025, 0.0040)      # 큰손 거래: 0.25% ~ 0.4% (4번 안에 1% 도달)

MEMOS = {
    "PRICE_DOWN": "급락 원인 확인 (뉴스·거래량), 추가 조치 불필요",
    "PRICE_UP": "급등 원인 확인 (뉴스·거래량), 추가 조치 불필요",
    "VOLUME": "거래량 급증 확인, 이벤트성 거래로 판단",
    "BLOCK": "대량 거래 확인, 10분 차단 유지 후 해제",
}


# ─────────────────────────────
# 시세 경로 만들기
# ─────────────────────────────
def smoothstep(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def build_rates(rng, n, peak, ramp_start, ramp_len, hold_len, end_ratio, noise=0.0007):
    """n분 길이의 변화율 목록. 0에서 시작 → peak까지 올라(내려)감 → 한동안 유지 → 하루 끝에 peak*end_ratio로."""
    ramp_end = ramp_start + ramp_len
    hold_end = ramp_end + hold_len
    rates, wiggle = [], 0.0
    for i in range(n):
        if i < ramp_start:
            base = 0.0
        elif i < ramp_end:
            base = peak * smoothstep((i - ramp_start) / ramp_len)
        elif i < hold_end:
            base = peak
        else:
            span = max(1, 1439 - hold_end)
            base = peak * (1 - (1 - end_ratio) * smoothstep((i - hold_end) / span))
        wiggle = 0.92 * wiggle + rng.gauss(0, noise)
        rates.append(max(-MAX_RATE, min(MAX_RATE, base + wiggle)))
    return rates


def pick_peak(rng):
    """15.5~24.5% 중에서 고르되, 위험 기준(20%) 바로 근처는 피한다 (단계가 들쭉날쭉해지는 것 방지)."""
    p = rng.uniform(*PEAK_RANGE)
    if abs(p - 0.20) < 0.006:
        p = 0.19 if rng.random() < 0.5 else 0.21
    return p


def round_price(p):
    if p >= 1_000_000:
        return float(round(p / 1000) * 1000)
    if p >= 1000:
        return float(round(p))
    return round(p, 2)


def runs_of(levels, target):
    """levels에서 target 단계가 이어지는 구간 [(시작 분, 끝 분)] (끝 포함)."""
    out, start = [], None
    for i, lv in enumerate(levels + [None]):
        if lv == target and start is None:
            start = i
        elif lv != target and start is not None:
            out.append((start, i - 1))
            start = None
    return out


# 오늘의 마지막 상태 (고정): 종목 → (방향, 크기 범위)
TODAY_TARGETS = {
    "KRW-DOGE": (-1, (0.215, 0.240)),   # 위험 (하락)
    "KRW-ETH": (+1, (0.215, 0.240)),    # 위험 (상승)
    "KRW-BTC": (-1, (0.160, 0.180)),    # 경고 (하락)
}


def plan_day(rng, market, n, is_today, quiet_prob, prev, di, mi):
    """하루치 계획: 시세 경로와 단계."""
    if is_today:
        sign, (lo, hi) = TODAY_TARGETS.get(market, (rng.choice([-1, 1]), PEAK_RANGE))
        peak = sign * rng.uniform(lo, hi)
        hold = rng.randint(25, 40)
        ramp_len = max(8, min(150, int(n * 0.5)))
        ramp_end = n - 1 - hold
        ramp_start = max(0, ramp_end - ramp_len)
        ramp_len = max(5, ramp_end - ramp_start)
        rates = build_rates(rng, n, peak, ramp_start, ramp_len, hold + 60, 1.0)
        kind = "surge"
    else:
        quiet = rng.random() < quiet_prob
        # 방향: 날짜·종목마다 번갈아 가되 가끔 뒤집어서 상승·하락이 고루 나오게 한다
        sign = (1 if (di + mi) % 2 == 0 else -1) * (-1 if rng.random() < 0.25 else 1)
        peak = sign * (rng.uniform(0.01, 0.06) if quiet else pick_peak(rng))
        ramp_len = rng.randint(90, 240)
        ramp_start = rng.randint(30, 1380 - ramp_len - 60)
        hold = rng.randint(60, 240)
        hold = min(hold, max(30, 1400 - (ramp_start + ramp_len)))
        end_ratio = rng.uniform(0.0, 0.5) if quiet else rng.uniform(0.15, 0.60)
        rates = build_rates(rng, n, peak, ramp_start, ramp_len, hold, end_ratio)
        kind = "quiet" if quiet else "surge"

    prices, final_rates = [], []
    for r in rates:
        price = round_price(prev * (1 + r))
        prices.append(price)
        final_rates.append(round(price / prev - 1, 6))
    levels = [rules.price_level(r) for r in final_rates]
    return {"kind": kind, "peak": peak, "prev": prev, "prices": prices, "rates": final_rates, "levels": levels}


# ─────────────────────────────
# 거래 일정 만들기
# ─────────────────────────────
def whale_events(rng, start_at, whale_id, market, count, gap=(1, 2)):
    """큰손 1명이 start_at부터 1~2분 간격으로 count번 거래."""
    events, t = [], start_at
    for _ in range(count):
        events.append({"at": t + timedelta(seconds=rng.randint(0, 40)), "user": whale_id, "market": market,
                       "side": rng.choice(["ASK", "BID"]), "ratio": rng.uniform(*WHALE_RATIO)})
        t += timedelta(minutes=rng.randint(*gap))
    return events


def plan_trades(rng, d, n, plans, is_today, args, whale_ids, normal_ids, di):
    day0 = datetime.combine(d, time(0, 0))
    events = []
    # 일반 사용자: 하루 종일 소액
    per_day = max(4, int(args.trades_per_day * n / 1440))
    for market in plans:
        for _ in range(per_day):
            m = rng.randint(0, max(0, n - 2))
            events.append({"at": day0 + timedelta(minutes=m, seconds=rng.randint(0, 59)),
                           "user": rng.choice(normal_ids), "market": market, "side": rng.choice(["ASK", "BID"]),
                           "ratio": math.exp(rng.uniform(math.log(NORMAL_RATIO[0]), math.log(NORMAL_RATIO[1])))})

    live_offset = 0
    for mi, (market, plan) in enumerate(plans.items()):
        whale = whale_ids[(di * len(plans) + mi) % len(whale_ids)]
        levels = plan["levels"]
        if is_today:
            last = n - 1
            if levels[last] == "DANGER":
                run = [r for r in runs_of(levels, "DANGER") if r[1] == last]
                if run and run[0][0] <= last - 8:
                    # 지금 막 차단된 상태로 끝낸다: 3번째 거래에서 1% 도달 → 차단 → 4번째는 '차단 중' 거절
                    ev = []
                    for i in range(4):
                        ev.append({"at": day0 + timedelta(minutes=last - 5 - live_offset + i, seconds=rng.randint(0, 40)),
                                   "user": whale, "market": market, "side": rng.choice(["ASK", "BID"]),
                                   "ratio": rng.uniform(0.0035, 0.0045)})
                    events += ev
                    live_offset += 1
            elif levels[last] == "WARNING":
                run = [r for r in runs_of(levels, "WARNING") if r[1] == last]
                if run and run[0][0] <= last - 12:
                    # 경고 단계에서는 1%를 넘어도 통과
                    events += whale_events(rng, day0 + timedelta(minutes=last - 11), whale, market, 5)
            continue

        dangers = [r for r in runs_of(levels, "DANGER") if r[1] - r[0] >= 12]
        if dangers:
            s, e = max(dangers, key=lambda r: r[1] - r[0])
            start = s + rng.randint(1, max(1, e - s - 9))
            events += whale_events(rng, day0 + timedelta(minutes=start), whale, market, 5)
            if e - s >= 120 and rng.random() < 0.5:
                whale2 = whale_ids[(di * len(plans) + mi + 3) % len(whale_ids)]
                start2 = min(e - 9, start + rng.randint(30, 60))
                if start2 > start + 12:
                    events += whale_events(rng, day0 + timedelta(minutes=start2), whale2, market, 5)
        else:
            warns = [r for r in runs_of(levels, "WARNING") if r[1] - r[0] >= 12]
            if warns:
                s, e = max(warns, key=lambda r: r[1] - r[0])
                start = s + rng.randint(1, max(1, e - s - 9))
                events += whale_events(rng, day0 + timedelta(minutes=start), whale, market, 5)

    events = [ev for ev in events if ev["at"] < day0 + timedelta(minutes=n)]
    events.sort(key=lambda ev: ev["at"])
    return events


# ─────────────────────────────
# 알림 처리 이력
# ─────────────────────────────
def apply_handling(cur, rng, now, assignee):
    cur.execute("SELECT staff_id FROM staff WHERE staff_name = %s LIMIT 1", (assignee,))
    row = cur.fetchone()
    if row:
        staff_id = row["staff_id"]
    else:
        cur.execute("INSERT INTO staff (staff_name) VALUES (%s)", (assignee,))
        staff_id = cur.lastrowid

    # BLOCK 알림은 차단과 동시에 조치 완료로 닫히므로 (blocking.process_trade) 아직 열린 알림만 처리한다
    cur.execute("SELECT alert_id, alert_type, detected_at FROM alerts "
                "WHERE detected_at <= %s AND status = 'OPEN' ORDER BY alert_id",
                (now - timedelta(minutes=HANDLE_AFTER_MIN),))
    counts = Counter()
    for a in cur.fetchall():
        r = rng.random()
        if r < 0.74:
            status = "RESOLVED"
        elif r < 0.88:
            status = "FALSE_POSITIVE"
        elif r < 0.93:
            status = "CHECKING"
        else:
            counts["OPEN"] += 1
            continue
        det = a["detected_at"]
        checked = min(now, det + timedelta(minutes=rng.randint(1, 6), seconds=rng.randint(0, 59)))
        closed = None
        cur.execute("INSERT INTO alert_history (alert_id, action, actor, created_at) VALUES (%s, '확인 시작', %s, %s)",
                    (a["alert_id"], assignee, checked))
        memo = None
        if status != "CHECKING":
            on_time = rng.random() < 0.92
            delay = rng.uniform(4, 27) if on_time else rng.uniform(33, 80)
            closed = min(now, max(checked + timedelta(seconds=30), det + timedelta(minutes=delay)))
            action = "조치 완료" if status == "RESOLVED" else "오탐 종결"
            cur.execute("INSERT INTO alert_history (alert_id, action, actor, created_at) VALUES (%s, %s, %s, %s)",
                        (a["alert_id"], action, assignee, closed))
            if status == "FALSE_POSITIVE":
                memo = "일시적 변동으로 판단, 오탐 종결"
            elif rng.random() < 0.4:
                memo = MEMOS[a["alert_type"]]
            if memo:
                cur.execute("INSERT INTO alert_history (alert_id, action, actor, created_at) "
                            "VALUES (%s, '메모 추가', %s, %s)", (a["alert_id"], assignee, closed + timedelta(seconds=20)))
        cur.execute("UPDATE alerts SET status = %s, closed_at = %s, staff_id = %s, memo = %s WHERE alert_id = %s",
                    (status, closed, staff_id, memo, a["alert_id"]))
        counts[status] += 1
    return counts


# ─────────────────────────────
# 메인
# ─────────────────────────────
def clean_tables(conn, cur, assume_yes):
    tables = ["alert_history", "blocks", "cases", "alerts", "trades", "tickers"]
    counts = {}
    for t in tables:
        cur.execute(f"SELECT COUNT(*) AS n FROM {t}")
        counts[t] = cur.fetchone()["n"]
    print("지울 데이터:", ", ".join(f"{t} {n}건" for t, n in counts.items()))
    print("(markets, daily_candles, users, staff는 그대로 둡니다)")
    if not assume_yes and input("정말 지울까요? (y/N): ").strip().lower() != "y":
        raise SystemExit("취소했습니다. 아무것도 지우지 않았어요.")
    cur.execute("SET FOREIGN_KEY_CHECKS = 0")
    for t in tables:
        cur.execute(f"TRUNCATE TABLE {t}")
    cur.execute("SET FOREIGN_KEY_CHECKS = 1")
    conn.commit()
    print("→ 지웠습니다.")


def main():
    logging.basicConfig(level=logging.WARNING)
    ap = argparse.ArgumentParser(description="더미 데이터 생성기 (시세 ±15~25%, 알림, 거래, 차단)")
    ap.add_argument("--days", type=int, default=7, help="만들 일수 (오늘 포함)")
    ap.add_argument("--seed", type=int, default=2026, help="같은 값이면 같은 결과")
    ap.add_argument("--quiet-prob", type=float, default=0.2, help="조용한 날(움직임 ±1~6%%) 비율 (0이면 매일 ±15~25%%)")
    ap.add_argument("--volume-prob", type=float, default=0.35, help="날마다 종목별 거래량 급증 알림이 생길 확률")
    ap.add_argument("--trades-per-day", type=int, default=40, help="종목당 하루 일반 거래 수")
    ap.add_argument("--users", type=int, default=100)
    ap.add_argument("--whales", type=int, default=6, help="큰손 수 (user_id 1~N)")
    ap.add_argument("--assignee", default=os.environ.get("DEFAULT_ASSIGNEE", "진성현"), help="처리한 사람 이름")
    ap.add_argument("--clean", action="store_true", help="기존 시세·알림·거래·차단을 지우고 시작")
    ap.add_argument("--yes", action="store_true", help="--clean 확인 질문 생략")
    args = ap.parse_args()

    if "DB_PASSWORD" not in os.environ:
        os.environ["DB_PASSWORD"] = getpass.getpass("MySQL 비밀번호 (입력해도 화면에 안 보여요): ")
    started = time_mod.time()
    rng = random.Random(args.seed)
    rng_trade = random.Random(args.seed + 1)
    rng_misc = random.Random(args.seed + 2)

    conn = collector.db.get_connection()
    cur = conn.cursor()
    cur.execute("SELECT market FROM markets ORDER BY market")
    markets = [r["market"] for r in cur.fetchall()]
    if not markets:
        raise SystemExit("markets가 비어 있습니다. db/seed.sql을 먼저 넣으세요.")

    # 일 캔들(7일 평균 거래대금·시세 기준가)이 있어야 한다
    anchors, base = {}, {}
    for m in markets:
        cur.execute("SELECT candle_date_kst AS d, prev_closing_price AS p FROM daily_candles WHERE market = %s "
                    "ORDER BY candle_date_kst", (m,))
        rows = cur.fetchall()
        if not rows:
            raise SystemExit(f"{m} 일 캔들이 없습니다. 먼저 collector에서 load-daily-csv(또는 daily)를 실행하세요.")
        anchors[m] = {r["d"]: float(r["p"]) for r in rows}
        base[m] = float(rows[-1]["p"])

    if args.clean:
        clean_tables(conn, cur, args.yes)
    else:
        cur.execute("SELECT (SELECT COUNT(*) FROM tickers) + (SELECT COUNT(*) FROM alerts) + "
                    "(SELECT COUNT(*) FROM trades) AS n")
        if cur.fetchone()["n"]:
            raise SystemExit("tickers·alerts·trades에 이미 데이터가 있어요. 섞이면 결과가 달라지니 "
                             "--clean을 붙여서 지우고 다시 실행하세요.")

    # 더미 사용자
    cur.executemany("INSERT IGNORE INTO users (user_id, user_name, is_dummy) VALUES (%s, %s, 1)",
                    [(i, f"user_{i:03d}") for i in range(1, args.users + 1)])
    conn.commit()
    cur.execute("SELECT user_id, user_name FROM users")
    users = {r["user_id"]: r for r in cur.fetchall()}
    whale_ids = list(range(1, args.whales + 1))
    normal_ids = list(range(args.whales + 1, args.users + 1))

    now = collector.now_kst_minute()
    today = now.date()
    days = [today - timedelta(days=args.days - 1 - i) for i in range(args.days)]
    print(f"더미 데이터 생성: {days[0]} ~ {today} ({args.days}일), 지금 {now:%H:%M}까지, seed {args.seed}")
    print(f"{'날짜':<11}{'종목':<10}{'종류':<7}{'최대':>8}  단계")

    stats = Counter()
    prev_end = {}
    for di, d in enumerate(days):
        is_today = d == today
        n = now.hour * 60 + now.minute + 1 if is_today else 1440
        plans = {}
        for mi, m in enumerate(markets):
            prev = anchors[m].get(d) or prev_end.get(m) or base[m]
            plans[m] = plan_day(rng, m, n, is_today, args.quiet_prob, prev, di, mi)
            prev_end[m] = plans[m]["prices"][-1]
            p = plans[m]
            extreme = max(p["rates"], key=abs)
            top = max((p["levels"]), key=lambda lv: ["NORMAL", "CAUTION", "WARNING", "DANGER"].index(lv))
            print(f"{d!s:<11}{m:<10}{p['kind']:<7}{extreme * 100:>+7.2f}%  {top}")

        events = plan_trades(rng_trade, d, n, plans, is_today, args, whale_ids, normal_ids, di)
        vol_markets = {m for m in markets if rng_misc.random() < args.volume_prob}
        ei = 0
        day0 = datetime.combine(d, time(0, 0))
        for minute in range(n):
            at = day0 + timedelta(minutes=minute)
            for m in markets:
                p = plans[m]
                collector.process_tick(cur, m, p["prices"][minute], p["prev"], p["rates"][minute], at, "CSV")
            if minute == 5:
                for m in sorted(vol_markets):
                    collector.insert_alert_once_per_day(cur, m, "VOLUME", rules.VOLUME_LEVEL,
                                                        rng_misc.uniform(20.5, 65.0), at)
            limit = at + timedelta(minutes=1)
            while ei < len(events) and events[ei]["at"] < limit:
                ev = events[ei]
                ei += 1
                avg, _ = blocking.avg_daily_trade_price(cur, ev["market"], ev["at"])
                if avg is None:
                    stats["평균 없음(건너뜀)"] += 1
                    continue
                amount = max(1000, int(avg * Decimal(str(round(ev["ratio"], 8)))))
                res = blocking.process_trade(cur, users[ev["user"]], ev["market"], ev["side"], amount, ev["at"])
                stats[res["status"]] += 1
                if res["blocked"] and res.get("block", {}).get("alert_id"):
                    stats["차단 발동"] += 1
        conn.commit()
        print(f"  └ {d} 완료 (거래 {len(events)}건)", flush=True)

    handled = apply_handling(cur, rng_misc, now, args.assignee)
    conn.commit()

    # 요약
    print("\n=== 결과 ===")
    cur.execute("SELECT alert_type, level, COUNT(*) AS n FROM alerts GROUP BY alert_type, level ORDER BY alert_type, level")
    for r in cur.fetchall():
        print(f"알림 {r['alert_type']:<10}{r['level']:<8}{r['n']:>4}건")
    cur.execute("SELECT COUNT(*) AS n FROM tickers")
    print(f"1분 시세 {cur.fetchone()['n']:,}건")
    cur.execute("SELECT status, COUNT(*) AS n FROM trades GROUP BY status")
    print("거래", {r["status"]: r["n"] for r in cur.fetchall()}, " 차단 발동", stats["차단 발동"], "건")
    cur.execute("SELECT COUNT(*) AS n FROM blocks WHERE started_at <= %s AND ended_at > %s", (now, now))
    print(f"지금 진행 중인 차단 {cur.fetchone()['n']}건 (10분 뒤 끝남)")
    print("알림 처리 상태", dict(handled))
    print(f"걸린 시간 {time_mod.time() - started:.0f}초")
    conn.close()


if __name__ == "__main__":
    main()
