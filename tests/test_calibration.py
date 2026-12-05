"""标定阈值公式与档案字段测试。"""
import unittest

from app.calibration import CalibrationSession
from app.landmarks import HandLandmarks, Landmark


class ManualClock:
    def __init__(self, start: float = 0.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class TestCalibration(unittest.TestCase):
    def setUp(self):
        self.s = CalibrationSession(ratio_open=0.7, ratio_closed=0.3)

    def test_threshold_formula(self):
        self.s.step_results = {
            "open_hand": {"mean": 1.0, "quality": 90.0},
            "closed_fist": {"mean": 0.2, "quality": 90.0},
            "spread": {"mean": 1.0, "quality": 90.0},
            "together": {"mean": 0.3, "quality": 90.0},
        }
        thr = self.s.compute_thresholds()
        self.assertAlmostEqual(thr["open_threshold"], 0.2 + 0.7 * 0.8, places=9)
        self.assertAlmostEqual(thr["closed_threshold"], 0.2 + 0.3 * 0.8, places=9)
        self.assertAlmostEqual(thr["spread_threshold"], 0.3 + 0.7 * 0.7, places=9)
        self.assertAlmostEqual(thr["together_threshold"], 0.3 + 0.3 * 0.7, places=9)

    def test_overall_quality_is_min(self):
        self.s.step_results = {
            "open_hand": {"quality": 95.0},
            "closed_fist": {"quality": 60.0},
            "spread": {"quality": 80.0},
            "together": {"quality": 90.0},
        }
        self.assertEqual(self.s.overall_quality(), 60.0)
        self.assertTrue(self.s.needs_redo)

    def test_profile_fields(self):
        self.s.step_results = {
            "open_hand": {"mean": 1.0, "quality": 90.0},
            "closed_fist": {"mean": 0.2, "quality": 90.0},
            "spread": {"mean": 1.0, "quality": 90.0},
            "together": {"mean": 0.3, "quality": 90.0},
        }
        profile = self.s.to_profile("P001", "Right", "ok")
        self.assertEqual(profile["patient_id"], "P001")
        self.assertEqual(profile["hand_side"], "Right")
        self.assertIn("open_threshold", profile)
        # 拇指对指留 P2，占位为 None
        self.assertIsNone(profile["thumb_index_threshold"])
        self.assertIsNone(profile["thumb_pinky_threshold"])

    def test_profile_stores_endpoint_values(self):
        self.s.step_results = {
            "open_hand": {"mean": 1.0, "quality": 90.0},
            "closed_fist": {"mean": 0.2, "quality": 90.0},
            "spread": {"mean": 1.0, "quality": 90.0},
            "together": {"mean": 0.3, "quality": 90.0},
        }
        profile = self.s.to_profile("P001", "Right", "ok")
        self.assertAlmostEqual(profile["open_value"], 1.0)
        self.assertAlmostEqual(profile["closed_value"], 0.2)
        self.assertAlmostEqual(profile["spread_value"], 1.0)
        self.assertAlmostEqual(profile["together_value"], 0.3)

    def test_summarize(self):
        r = self.s._summarize([1.0, 1.0, 1.0])
        self.assertEqual(r["mean"], 1.0)
        self.assertEqual(r["std"], 0.0)
        self.assertEqual(r["quality"], 100.0)

    def test_prepare_phase_blocks_collection(self):
        clock = ManualClock()
        session = CalibrationSession(
            hold_seconds=3.0,
            prepare_seconds=2.0,
            clock=clock,
        )
        hand = HandLandmarks(points=[Landmark(0.5, 0.5) for _ in range(21)])

        self.assertTrue(session.preparing)
        self.assertFalse(session.feed(hand))
        self.assertEqual(session.samples, [])

        clock.advance(1.9)
        self.assertFalse(session.feed(hand))
        self.assertEqual(session.samples, [])

        clock.advance(0.1)
        self.assertFalse(session.feed(hand))
        self.assertFalse(session.preparing)
        self.assertEqual(len(session.samples), 1)

        clock.advance(2.9)
        self.assertFalse(session.feed(hand))
        self.assertEqual(len(session.samples), 2)

        clock.advance(0.1)
        self.assertTrue(session.feed(hand))
        self.assertEqual(len(session.samples), 3)

        self.assertTrue(session.next_step())
        self.assertTrue(session.preparing)
        self.assertEqual(session.current_index, 1)
        self.assertEqual(session.samples, [])
        self.assertFalse(session.feed(hand))
        self.assertEqual(session.samples, [])


if __name__ == "__main__":
    unittest.main()
