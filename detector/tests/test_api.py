"""detector 통합 테스트. 실제 DB가 필요하다 (빈 테스트 DB 사용 권장, 거래·차단·처리 이력을 지운다).

준비: db/schema.sql, db/seed.sql 실행 → collector의 load-daily-csv로 레포 API/ 일 캔들 적재
     (차단 판정용 더미 가격 dummy_prices는 테스트가 직접 넣는다: DOGE -21.5% 위험, BTC -16.5% 경고)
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
import migrate  # noqa: E402
from main import app, now_kst  # noqa: E402

client = TestClient(app)


def setUpModule():
    """서버 시작 때 하는 것과 같이 더미·실시간 시세 테이블을 맞춘다 (예전 DB여도 테스트가 돌게)."""
    conn = db.get_connection()
    migrate.ensure_dummy_schema(conn)
    conn.close()


DUMMY_RATES = {"KRW-DOGE": -0.215, "KRW-BTC": -0.165}   # 위험 / 경고


def set_dummy(cur, market, rate, updated_at, prev=1000):
    cur.execute(
        """INSERT INTO dummy_prices (market, dummy_price, prev_closing_price, change_rate, level, updated_at)
           VALUES (%s, %s, %s, %s, 'NORMAL', %s)
           ON DUPLICATE KEY UPDATE dummy_price = VALUES(dummy_price), prev_closing_price = VALUES(prev_closing_price),
             change_rate = VALUES(change_rate), updated_at = VALUES(updated_at)""",
        (market, round(prev * (1 + rate), 8), prev, rate, updated_at))


def set_dummies(updated_at=None):
    """DOGE 위험, BTC 경고, ETH 더미 없음. 판정은 서버가 가격 ÷ 전일 종가로 다시 계산한다."""
    conn = db.get_connection()
    with conn.cursor() as cur:
        cur.execute("DELETE FROM dummy_prices")
        cur.execute("DELETE FROM dummy_tickers")
        for m, rate in DUMMY_RATES.items():
            set_dummy(cur, m, rate, updated_at or now_kst())
    conn.commit()
    conn.close()


def reset_user_data():
    conn = db.get_connection()
    migrate.ensure_dummy_schema(conn)
    with conn.cursor() as cur:
        cur.execute("DELETE FROM alert_history")
        cur.execute("DELETE FROM blocks")
        cur.execute("DELETE FROM alerts WHERE alert_type = 'BLOCK'")
        cur.execute("DELETE FROM trades")
        cur.execute("INSERT IGNORE INTO users (user_id, user_name) VALUES "
                    "(1, 'user_001'), (2, 'user_002'), (3, 'user_003')")
        avgs = {}
        for m in ("KRW-BTC", "KRW-DOGE"):
            cur.execute("SELECT AVG(x) AS a FROM (SELECT candle_acc_trade_price AS x FROM daily_candles "
                        "WHERE market=%s AND candle_date_kst < CURDATE() "
                        "ORDER BY candle_date_kst DESC LIMIT 7) t", (m,))
            avgs[m] = cur.fetchone()["a"]
    conn.commit()
    conn.close()
    if None in avgs.values():
        raise unittest.SkipTest("일 캔들이 없습니다. load-daily-csv 먼저 실행")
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
        set_dummies()
        th = self.th["KRW-DOGE"]
        # 더미 가격 위험 단계 종목(DOGE): 기준의 60% → 통과
        r = self.post(1, round(th * 0.6))
        self.assertEqual(r["status"], "ACCEPTED")
        self.assertEqual(r["market_level"], "DANGER")
        self.assertEqual(r["dummy_change_pct"], -21.5)
        # 누적 120% → 거절 + 차단 시작
        r = self.post(1, round(th * 0.6))
        self.assertEqual(r["status"], "REJECTED")
        self.assertEqual(r["market_level"], "DANGER")
        self.assertIn("더미 가격 위험 단계 -21.50%", r["reject_reason"])
        self.assertEqual(r["message"], "user_001의 거래가 차단되었습니다.")
        # 차단 중에는 다른 종목·작은 금액도 거절
        r = self.post(1, 1000, market="KRW-ETH")
        self.assertIn("차단 중", r["reject_reason"])
        # 다른 사용자는 영향 없음
        self.assertEqual(self.post(2, 1000)["status"], "ACCEPTED")
        # 더미 가격 경고 단계 종목(BTC)은 누적이 1%를 넘어도 통과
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

    def test_stale_and_history(self):
        """더미 가격이 오래되면 위험으로 안 보고 통과, 1분 이력(dummy_tickers)이 있으면 그걸로 판정."""
        th = self.th["KRW-DOGE"]
        now = now_kst()
        set_dummies(updated_at=now - timedelta(minutes=5))       # 생성기가 5분 전에 멈춘 상태
        r = self.post(3, round(th * 1.5))
        self.assertEqual(r["status"], "ACCEPTED")
        self.assertIsNone(r["market_level"])
        self.assertGreater(r["ratio_pct"], 1)
        # 거래 시각 30초 전 1분 이력이 위험 단계 → 차단
        conn = db.get_connection()
        with conn.cursor() as cur:
            cur.execute("""INSERT INTO dummy_tickers (market, dummy_price, prev_closing_price, change_rate,
                                                      level, collected_at)
                           VALUES ('KRW-DOGE', 778, 1000, -0.222, 'DANGER', %s)""", (now - timedelta(seconds=30),))
        conn.commit()
        conn.close()
        r = self.post(3, 1000, at=now)
        self.assertEqual(r["status"], "REJECTED")
        self.assertEqual(r["market_level"], "DANGER")
        trades = client.get("/api/trades?user_id=3&limit=1").json()
        self.assertEqual(trades[0]["dummy_level"], "DANGER")
        self.assertEqual(float(trades[0]["dummy_price"]), 778)
        client.post("/api/blocks/user_003/release", json={})
        set_dummies()

    def test_dummy_prices_api(self):
        set_dummies()
        d = {x["market"]: x for x in client.get("/api/dummy/prices").json()}
        self.assertEqual(d["KRW-DOGE"]["level"], "DANGER")
        self.assertEqual(d["KRW-BTC"]["level"], "WARNING")
        self.assertTrue(d["KRW-DOGE"]["fresh"])

    def test_dummy_api_write(self):
        """PC 더미 생성기가 쓰는 API: 토큰 확인, 저장(단계는 서버가 계산), state, reset."""
        os.environ["DUMMY_TOKEN"] = "test-token"
        try:
            body = {"prices": [{"market": "KRW-DOGE", "dummy_price": 780, "prev_closing_price": 1000}], "minute": True}
            self.assertEqual(client.post("/api/dummy/prices", json=body).status_code, 401)
            self.assertEqual(client.post("/api/dummy/prices", json=body,
                                         headers={"X-Dummy-Token": "wrong"}).status_code, 401)
            r = client.post("/api/dummy/prices", json=body, headers={"X-Dummy-Token": "test-token"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()["levels"]["KRW-DOGE"], "DANGER")
            d = {x["market"]: x for x in client.get("/api/dummy/prices").json()}
            self.assertEqual(d["KRW-DOGE"]["change_pct"], -22.0)
            self.assertTrue(d["KRW-DOGE"]["fresh"])
            st = {x["market"]: x for x in client.get("/api/dummy/state").json()}
            self.assertEqual(st["KRW-DOGE"]["dummy_price"], 780.0)
            self.assertIsNotNone(st["KRW-BTC"]["prev_closing_price"])
            # 없는 종목은 400
            bad = {"prices": [{"market": "KRW-XXX", "dummy_price": 1, "prev_closing_price": 1}]}
            self.assertEqual(client.post("/api/dummy/prices", json=bad,
                                         headers={"X-Dummy-Token": "test-token"}).status_code, 400)
            r = client.post("/api/dummy/reset", json={}, headers={"X-Dummy-Token": "test-token"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertIn("거래", r.json()["deleted"])
            self.assertEqual(client.get("/api/dummy/prices").json(), [])
        finally:
            os.environ.pop("DUMMY_TOKEN", None)
            set_dummies()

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


class LatestPriceTest(unittest.TestCase):
    """대시보드 시세 카드: collector loop가 1초마다 쓰는 latest_prices를 /api/markets가 보여 준다."""

    def test_latest_prices(self):
        conn = db.get_connection()
        migrate.ensure_dummy_schema(conn)
        with conn.cursor() as cur:
            cur.execute("SET time_zone = '+09:00'")
            cur.execute("""INSERT INTO latest_prices (market, trade_price, prev_closing_price, signed_change_rate,
                                                      source, updated_at)
                           VALUES ('KRW-BTC', 123456789, 100000000, 0.234568, 'test', %s)
                           ON DUPLICATE KEY UPDATE trade_price = VALUES(trade_price),
                             prev_closing_price = VALUES(prev_closing_price),
                             signed_change_rate = VALUES(signed_change_rate), updated_at = VALUES(updated_at)""",
                        (now_kst(),))
        conn.commit()
        m = {x["market"]: x for x in client.get("/api/markets").json()}
        self.assertEqual(m["KRW-BTC"]["source"], "LIVE")
        self.assertEqual(m["KRW-BTC"]["trade_price"], 123456789.0)
        self.assertEqual(m["KRW-BTC"]["stage"], "danger")
        # 10초 넘게 안 바뀌면 1분 시세(tickers)로 돌아간다
        with conn.cursor() as cur:
            cur.execute("UPDATE latest_prices SET updated_at = %s WHERE market = 'KRW-BTC'",
                        (now_kst() - timedelta(minutes=1),))
        conn.commit()
        conn.close()
        m = {x["market"]: x for x in client.get("/api/markets").json()}
        self.assertNotEqual(m["KRW-BTC"]["source"], "LIVE")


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
        self.assertEqual(set(infra), {"services", "collector", "hpa", "pods", "platform", "k8s_live"})
        self.assertFalse(infra["k8s_live"])  # 로컬 테스트는 쿠버네티스 밖

        for path in ["/health", "/health/db", "/api/blocks/active", "/api/blocks/history?limit=20",
                     "/api/trades", "/api/markets/KRW-BTC/tickers", "/api/dummy/prices"]:
            self.get(path)


if __name__ == "__main__":
    unittest.main()
