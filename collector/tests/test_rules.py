"""rules.py 단위 테스트. 실행: collector 폴더에서 python -m unittest discover tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import collector.rules as rules  # noqa: E402


class PriceLevelTest(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(rules.price_level(0.03), "NORMAL")
        self.assertEqual(rules.price_level(0.08), "CAUTION")
        self.assertEqual(rules.price_level(-0.0901), "CAUTION")
        self.assertEqual(rules.price_level(0.152), "WARNING")
        self.assertEqual(rules.price_level(-0.213), "DANGER")

    def test_direction(self):
        self.assertEqual(rules.price_alert_type(0.21), "PRICE_UP")
        self.assertEqual(rules.price_alert_type(-0.21), "PRICE_DOWN")

    def test_sustained(self):
        self.assertTrue(rules.is_sustained("CAUTION", 0.085, "CAUTION", 0.082))
        self.assertFalse(rules.is_sustained("CAUTION", 0.085, "NORMAL", 0.05))    # 처음 넘음
        self.assertFalse(rules.is_sustained("CAUTION", 0.085, "CAUTION", -0.085))  # 방향 다름
        self.assertFalse(rules.is_sustained("NORMAL", 0.01, "NORMAL", 0.01))
        self.assertFalse(rules.is_sustained("CAUTION", 0.085, None, None))       # 직전 없음


class VolumeSurgeTest(unittest.TestCase):
    @staticmethod
    def candles(volumes):
        return [{"candle_acc_trade_volume": v} for v in volumes]

    def test_surge(self):
        # [0] 오늘 999(무시), [1] 전날 130, [2]~[8] 평균 100 → +30%
        surged, prev_day, avg7, rate = rules.volume_surge(self.candles([999, 130] + [100] * 7))
        self.assertTrue(surged)
        self.assertAlmostEqual(rate, 0.30)

    def test_no_surge(self):
        surged, *_ = rules.volume_surge(self.candles([999, 119] + [100] * 7))
        self.assertFalse(surged)

    def test_needs_nine(self):
        with self.assertRaises(ValueError):
            rules.volume_surge(self.candles([1] * 8))


if __name__ == "__main__":
    unittest.main()
