"""더미 거래 생성기: detector API(POST /api/trades)로 거래를 계속 보낸다.

DB에 직접 쓰지 않고 API만 쓰므로 클러스터 밖(내 PC)에서 ALB 주소로 돌릴 수 있다.
거래 금액은 /api/markets의 실제 7일 평균 일 거래대금을 기준으로 정한다.

  일반 사용자: 7일 평균의 0.0001% ~ 0.01% (로그 균등). 하루 종일 거래해도 차단 기준(1%)에 거의 안 닿는다
  큰손(whale): 7일 평균의 0.2% ~ 0.4%. 3~5번 거래하면 차단된다

실행 예:
  python generate_trades.py --api http://localhost:8000 --users 100 --whales 3 --rate 2 --duration 300
"""
import argparse
import math
import random
import time
from collections import Counter

import requests

NORMAL_RANGE = (0.000001, 0.0001)
WHALE_RANGE = (0.002, 0.004)


def log_uniform(low, high):
    return math.exp(random.uniform(math.log(low), math.log(high)))


def load_markets(api):
    markets = requests.get(f"{api}/api/markets", timeout=5).json()
    usable = {m["market"]: float(m["avg_trade_price_7d"])
              for m in markets if m.get("avg_trade_price_7d")}
    if not usable:
        raise SystemExit("7일 평균 거래대금이 있는 종목이 없습니다. "
                         "collector daily 또는 load-daily-csv를 먼저 실행하세요.")
    return usable


def main():
    parser = argparse.ArgumentParser(description="더미 거래 생성기")
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--users", type=int, default=100, help="user_id 1~N 사용 (seed_users.py로 생성)")
    parser.add_argument("--whales", type=int, default=3, help="큰손 수 (user_id 1~W)")
    parser.add_argument("--whale-share", type=float, default=0.1, help="전체 거래 중 큰손 거래 비율")
    parser.add_argument("--rate", type=float, default=2.0, help="초당 거래 수")
    parser.add_argument("--duration", type=int, default=0, help="실행 초 (0이면 Ctrl+C까지)")
    parser.add_argument("--seed", type=int, default=None, help="난수 고정 (재현용)")
    args = parser.parse_args()

    if args.seed is not None:
        random.seed(args.seed)
    api = args.api.rstrip("/")
    avg = load_markets(api)
    print("기준 7일 평균 일 거래대금:",
          ", ".join(f"{m} {v / 1e8:,.0f}억" for m, v in avg.items()))

    whales = list(range(1, args.whales + 1))
    normals = list(range(args.whales + 1, args.users + 1))
    counts, pods = Counter(), Counter()
    session = requests.Session()
    started = time.time()
    interval = 1 / args.rate

    try:
        while not args.duration or time.time() - started < args.duration:
            tick = time.time()
            market = random.choice(list(avg))
            if whales and (not normals or random.random() < args.whale_share):
                user_id, ratio = random.choice(whales), log_uniform(*WHALE_RANGE)
            else:
                user_id, ratio = random.choice(normals), log_uniform(*NORMAL_RANGE)
            amount = round(avg[market] * ratio)
            body = {"user_id": user_id, "market": market,
                    "ask_bid": random.choice(["ASK", "BID"]), "trade_amount": amount}
            try:
                r = session.post(f"{api}/api/trades", json=body, timeout=5)
                pods[r.headers.get("X-Pod-Name", "?")] += 1
                if r.status_code != 200:
                    counts["ERROR"] += 1
                    print(f"[오류 {r.status_code}] {r.text[:200]}")
                else:
                    res = r.json()
                    counts[res["status"]] += 1
                    if res["blocked"] and res.get("block", {}).get("alert_id"):
                        print(f"[차단] {res['message']} {market} 누적 "
                              f"{float(res['today_amount']) / 1e8:,.2f}억 "
                              f"({float(res['ratio_pct']):.2f}%) ~{res['block']['ended_at']}")
            except requests.RequestException as e:
                counts["ERROR"] += 1
                print(f"[연결 실패] {e}")
            time.sleep(max(0, interval - (time.time() - tick)))
    except KeyboardInterrupt:
        pass

    print(f"\n결과: {dict(counts)}")
    print(f"응답한 Pod: {dict(pods)}")


if __name__ == "__main__":
    main()
