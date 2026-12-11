"""접속 폭주 시연용 Locust 부하 테스트.

대시보드 화면이 실제로 부르는 API(조회 위주)와 거래 요청을 섞어서 보낸다.
실행: locust -f locustfile.py --host http://<ALB 주소>   → http://localhost:8089 에서 사용자 수 지정
     (헤드리스) locust -f locustfile.py --host http://localhost:8000 --headless -u 200 -r 20 -t 3m

테스트가 끝나면 응답한 Pod별 요청 수를 출력한다 (HPA로 Pod가 늘어난 걸 확인).
"""
import random
from collections import Counter

from locust import HttpUser, between, events, task

MARKETS = ["KRW-BTC", "KRW-ETH", "KRW-DOGE"]
USER_COUNT = 100       # seed_users.py --count 와 맞춘다
pod_counter = Counter()


class DashboardViewer(HttpUser):
    wait_time = between(0.5, 2)

    def on_start(self):
        # 차단 기준을 피하려고 일반 사용자 규모(7일 평균의 0.0001%~0.001%) 금액만 쓴다
        self.avg = {}
        r = self.client.get("/api/markets", name="/api/markets")
        if r.ok:
            self.avg = {m["market"]: float(m["avg_trade_price_7d"])
                        for m in r.json() if m.get("avg_trade_price_7d")}

    def _get(self, path, name=None):
        with self.client.get(path, name=name or path, catch_response=True) as r:
            pod_counter[r.headers.get("X-Pod-Name", "?")] += 1
            if not r.ok:
                r.failure(f"{r.status_code}")

    @task(5)
    def dashboard(self):
        # 대시보드 첫 화면 (dashboard/js/api.js loadAll과 같은 묶음)
        self._get("/api/summary")
        self._get("/api/alerts?limit=10")
        self._get("/api/alerts/daily?days=7")
        self._get("/api/alerts/stages")
        self._get("/api/blocks/active")

    @task(3)
    def alerts(self):
        self._get("/api/alerts?limit=100")

    @task(2)
    def stats(self):
        self._get("/api/stats?days=7")

    @task(2)
    def markets(self):
        self._get("/api/markets")
        market = random.choice(MARKETS)
        self._get(f"/api/markets/{market}/history?days=7", name="/api/markets/[market]/history")

    @task(1)
    def trade(self):
        market = random.choice(list(self.avg) or MARKETS)
        amount = round(self.avg.get(market, 1e10) * random.uniform(0.000001, 0.00001))
        with self.client.post("/api/trades", name="/api/trades", catch_response=True, json={
            "user_id": random.randint(1, USER_COUNT), "market": market,
            "ask_bid": random.choice(["ASK", "BID"]), "trade_amount": amount,
        }) as r:
            pod_counter[r.headers.get("X-Pod-Name", "?")] += 1
            if not r.ok:
                r.failure(f"{r.status_code}")


@events.test_stop.add_listener
def print_pods(**_):
    print("\n응답한 Pod별 요청 수:")
    for pod, n in pod_counter.most_common():
        print(f"  {pod}: {n}")
