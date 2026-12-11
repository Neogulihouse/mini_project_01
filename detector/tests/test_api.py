"""detector 통합 테스트. 실제 DB가 필요하다 (빈 테스트 DB 사용 권장, 거래·차단·처리 이력을 지운다).

준비: db/schema.sql, db/seed.sql 실행 → collector의 load-daily-csv로 레포 API/ 일 캔들 적재
실행: detector 폴더에서  python -m unittest tests.test_api
     (DB_HOST, DB_USER, DB_PASSWORD, DB_NAME 환경변수)
"""
import os
import sys
import unittest
from datetime import timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from fastapi.testclient import TestClient  # noqa: E402

import db  # noqa: E402
from main import app, now_kst  # noqa: E402

client = TestClient(app)


def reset_user_data():
    conn = db.get_connection()
    with conn.cursor() as cur:
        cur.execute("DELETE FROM alert_history")
        cur.execute("DELETE FROM blocks")
        cur.execute("DELETE FROM alerts WHERE alert_type = 'BLOCK'")
        cur.execute("DELETE FROM trades")
        cur.execute("INSERT IGNORE INTO users (user_id, user_name) VALUES (1, 'user_001'), (2, 'user_002')")
        avgs, levels = {}, {}
        for m in ("KRW-BTC", "KRW-DOGE"):
            cur.execute("SELECT AVG(x) AS a FROM (SELECT candle_acc_trade_price AS x FROM daily_candles "
                        "WHERE market=%s AND candle_date_kst < CURDATE() "
                        "ORDER BY candle_date_kst DESC LIMIT 7) t", (m,))
            avgs[m] = cur.fetchone()["a"]
            cur.execute("SELECT level FROM tickers WHERE market=%s ORDER BY collected_at DESC LIMIT 1", (m,))
            row = cur.fetchone()
            levels[m] = row["level"] if row else None
    conn.commit()
    conn.close()
    if None in avgs.values():
        raise unittest.SkipTest("일 캔들이 없습니다. load-daily-csv 먼저 실행")
    if levels != {"KRW-BTC": "WARNING", "KRW-DOGE": "DANGER"}:
        raise unittest.SkipTest(f"12/5 replay 상태가 필요합니다 (BTC 경고, DOGE 위험). 지금: {levels}")
    return {m: float(v) for m, v in avgs.items()}


class TradeBlockTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        avg = reset_user_data()
        cls.th = {m: v * 0.01 for m, v in avg.items()}

    def post(self, user_id, amount, market="KRW-DOGE", at=None):
        body = {"user_id": user_id, "market": market, "ask_bid": "BID", "trade_amount": amount}
        if at:
            body["traded_at"] = at.isoformat()
        r = client.post("/api/trades", json=body)
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_flow(self):
        th = self.th["KRW-DOGE"]
        # 위험 단계 종목(DOGE): 기준의 60% → 통과
        self.assertEqual(self.post(1, round(th * 0.6))["status"], "ACCEPTED")
        # 누적 120% → 거절 + 차단 시작
        r = self.post(1, round(th * 0.6))
        self.assertEqual(r["status"], "REJECTED")
        self.assertEqual(r["market_level"], "DANGER")
        self.assertEqual(r["message"], "user_001의 거래가 차단되었습니다.")
        # 차단 중에는 다른 종목·작은 금액도 거절
        r = self.post(1, 1000, market="KRW-ETH")
        self.assertIn("차단 중", r["reject_reason"])
        # 다른 사용자는 영향 없음
        self.assertEqual(self.post(2, 1000)["status"], "ACCEPTED")
        # 경고 단계 종목(BTC)은 누적이 1%를 넘어도 통과
        r = self.post(2, round(self.th["KRW-BTC"] * 1.2), market="KRW-BTC")
        self.assertEqual(r["status"], "ACCEPTED")
        self.assertEqual(r["market_level"], "WARNING")
        self.assertGreater(r["ratio_pct"], 1)

        # 대시보드: 진행 중 차단
        active = client.get("/api/blocks/active").json()
        mine = [b for b in active if b["user"] == "user_001"]
        self.assertEqual(mine[0]["market"], "KRW-DOGE") if mine else None
        self.assertEqual(len(mine), 1)
        self.assertGreaterEqual(mine[0]["ratio_pct"], 1.0)
        self.assertTrue(mine[0]["blocked_until"].endswith("+09:00"))

        # 수동 해제 → 이력에 manual, 바로 거래 가능
        r = client.post("/api/blocks/user_001/release", json={"market": "KRW-DOGE"})
        self.assertEqual(r.status_code, 200, r.text)
        hist = client.get("/api/blocks/history").json()
        self.assertEqual(hist[0]["user"], "user_001")
        self.assertEqual(hist[0]["reason"], "manual")
        self.assertEqual(self.post(1, 1000, market="KRW-ETH")["status"], "ACCEPTED")
        self.assertEqual(client.post("/api/blocks/user_001/release", json={}).status_code, 404)

    def test_unknown(self):
        r = client.post("/api/trades", json={"user_id": 9999, "market": "KRW-BTC",
                                             "ask_bid": "BID", "trade_amount": 1})
        self.assertEqual(r.status_code, 404)


class AlertPatchTest(unittest.TestCase):
    def test_status_memo_history(self):
        alerts = client.get("/api/alerts?limit=100").json()
        if not alerts:
            self.skipTest("알림이 없습니다. collector replay 먼저 실행")
        a = alerts[-1]
        r = client.patch(f"/api/alerts/{a['alert_id']}", json={"status": "checking"})
        self.assertEqual(r.status_code, 200, r.text)
        r = client.patch(f"/api/alerts/{a['alert_id']}", json={"status": "done", "memo": "테스트 메모"}).json()
        self.assertEqual(r["status"], "done")
        self.assertEqual(r["memo"], "테스트 메모")
        self.assertIsNotNone(r["assignee"])
        actions = [h["action"] for h in r["history"]]
        self.assertEqual(actions[0], "알림 발생 (자동 감지)")
        self.assertIn("확인 시작", actions)
        self.assertIn("조치 완료", actions)
        # 원래대로
        client.patch(f"/api/alerts/{a['alert_id']}", json={"status": "open", "memo": ""})
        self.assertEqual(client.patch("/api/alerts/ALT-999999", json={"status": "done"}).status_code, 404)
        self.assertEqual(client.patch(f"/api/alerts/{a['alert_id']}", json={"status": "closed"}).status_code, 422)


class DashboardShapeTest(unittest.TestCase):
    """dashboard/js가 기대하는 주소·필드가 있는지 확인한다."""

    def get(self, path):
        r = client.get(path)
        self.assertEqual(r.status_code, 200, f"{path}: {r.text}")
        self.assertIn("X-Pod-Name", r.headers)
        return r.json()

    def test_shapes(self):
        s = self.get("/api/summary")
        for k in ["week_alerts", "week_alerts_delta_pct", "blocked_users", "blocked_users_delta",
                  "false_positive_rate", "false_positive_delta_pp", "sla_rate", "sla_target"]:
            self.assertIn(k, s)

        m = self.get("/api/markets")
        self.assertTrue({"market", "name", "trade_price", "prev_closing_price",
                         "signed_change_rate", "stage"} <= set(m[0]))

        alerts = self.get("/api/alerts?limit=10")
        self.assertIsInstance(alerts, list)
        if alerts:
            a = alerts[0]
            self.assertTrue(a["alert_id"].startswith("ALT-"))
            self.assertTrue({"type", "stage", "value", "status", "created_at", "detail",
                             "assignee", "history", "memo"} <= set(a))

        daily = self.get("/api/alerts/daily?days=7")
        self.assertEqual(len(daily), 7)
        self.assertEqual(set(daily[0]), {"date", "count"})
        self.assertEqual(set(self.get("/api/alerts/stages")), {"caution", "warning", "danger", "volume"})

        st = self.get("/api/stats?days=7")
        self.assertEqual(set(st), {"kpi", "daily", "by_type", "by_market", "fp_trend"})
        self.assertEqual(len(st["daily"]), 7)

        cases = self.get("/api/cases")
        if cases:
            c = cases[0]
            self.assertTrue(c["case_id"].startswith("CASE-"))
            self.assertEqual(self.get(f"/api/cases/{c['case_id']}")["case_id"], c["case_id"])

        h = self.get("/api/markets/KRW-BTC/history?days=7")
        self.assertEqual(len(h), 7)
        self.assertTrue({"date", "open", "close", "volume", "trade_value"} <= set(h[0]))

        infra = self.get("/api/infra/status")
        self.assertEqual(set(infra), {"services", "collector", "hpa", "pods", "platform"})

        for path in ["/health", "/health/db", "/api/blocks/active", "/api/blocks/history?limit=20",
                     "/api/trades", "/api/markets/KRW-BTC/tickers"]:
            self.get(path)


if __name__ == "__main__":
    unittest.main()
