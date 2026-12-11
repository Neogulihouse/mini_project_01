"""detector 통합 테스트. 실제 DB가 필요하다 (빈 테스트 DB 사용 권장, 데이터를 지운다).

준비: db/schema.sql, db/seed.sql 실행 → collector의 load-daily-csv로 레포 API/ 일 캔들 적재
실행: detector 폴더에서  python -m unittest tests.test_api
     (DB_HOST, DB_USER, DB_PASSWORD, DB_NAME 환경변수)
"""
import os
import sys
import unittest
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fastapi.testclient import TestClient  # noqa: E402

import db  # noqa: E402
from detector.main import app, now_kst  # noqa: E402

client = TestClient(app)


def reset_user_data():
    conn = db.get_connection()
    with conn.cursor() as cur:
        cur.execute("DELETE FROM blocks")
        cur.execute("DELETE FROM alerts WHERE alert_type = 'BLOCK'")
        cur.execute("DELETE FROM trades")
        cur.execute("INSERT IGNORE INTO users (user_id, user_name) VALUES (1, 'user_001'), (2, 'user_002')")
        cur.execute("SELECT AVG(x) AS a FROM (SELECT candle_acc_trade_price AS x FROM daily_candles "
                    "WHERE market='KRW-BTC' AND candle_date_kst < CURDATE() "
                    "ORDER BY candle_date_kst DESC LIMIT 7) t")
        avg = cur.fetchone()["a"]
    conn.commit()
    conn.close()
    if avg is None:
        raise unittest.SkipTest("KRW-BTC 일 캔들이 없습니다. load-daily-csv 먼저 실행")
    return float(avg)


class TradeBlockTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.avg = reset_user_data()
        cls.threshold = cls.avg * 0.01
        cls.t0 = now_kst().replace(hour=12, minute=0, second=0)

    def post(self, user_id, amount, at, market="KRW-BTC"):
        r = client.post("/api/trades", json={
            "user_id": user_id, "market": market, "ask_bid": "BID",
            "trade_amount": amount, "traded_at": at.isoformat()})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_flow(self):
        t0, th = self.t0, self.threshold
        # 기준의 60% → 통과
        r = self.post(1, round(th * 0.6), t0)
        self.assertEqual(r["status"], "ACCEPTED")
        # 누적 120% → 거절 + 차단 시작
        r = self.post(1, round(th * 0.6), t0 + timedelta(minutes=1))
        self.assertEqual(r["status"], "REJECTED")
        self.assertTrue(r["blocked"])
        self.assertEqual(r["message"], "user_001의 거래가 차단되었습니다.")
        self.assertGreaterEqual(float(r["ratio_pct"]), 1.0)
        # 차단 중에는 다른 종목·작은 금액도 거절
        r = self.post(1, 1000, t0 + timedelta(minutes=5), market="KRW-ETH")
        self.assertEqual(r["status"], "REJECTED")
        self.assertIn("차단 중", r["reject_reason"])
        # 10분 뒤에는 작은 금액 통과
        r = self.post(1, 1000, t0 + timedelta(minutes=11, seconds=1))
        self.assertEqual(r["status"], "ACCEPTED")
        # 다른 사용자는 영향 없음
        r = self.post(2, 1000, t0 + timedelta(minutes=2))
        self.assertEqual(r["status"], "ACCEPTED")

    def test_unknown(self):
        r = client.post("/api/trades", json={"user_id": 9999, "market": "KRW-BTC",
                                             "ask_bid": "BID", "trade_amount": 1})
        self.assertEqual(r.status_code, 404)


class DashboardTest(unittest.TestCase):
    def test_endpoints(self):
        for path in ["/health", "/health/db", "/api/dashboard/summary", "/api/alerts",
                     "/api/stats/levels", "/api/stats/daily", "/api/markets",
                     "/api/markets/KRW-BTC/tickers", "/api/blocks", "/api/trades"]:
            r = client.get(path)
            self.assertEqual(r.status_code, 200, f"{path}: {r.text}")
            self.assertIn("X-Pod-Name", r.headers)
        self.assertEqual(len(client.get("/api/stats/daily").json()), 7)


if __name__ == "__main__":
    unittest.main()
