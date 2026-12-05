"""评分、记录、报告、安全问卷测试。"""
import tempfile
import unittest
from pathlib import Path

from app.recorder import COLUMNS, Recorder
from app.report import build_report
from app.safety import SafetyQuestionnaire
from app.scoring import amplitude_score, reference_range_for, score_exercise
from app.exercise_base import Exercise
from app.state_machine import StateMachineConfig


class _Fake(Exercise):
    START_STATE = "A"
    END_STATE = "B"
    HOLD_STATE = "B"

    def _raw_state(self, hand):
        return "A"

    def feature_value(self, hand):
        return 0.0


class TestScoring(unittest.TestCase):
    def test_score_in_range(self):
        ex = _Fake("x", {}, StateMachineConfig())
        ex.valid_count = 5
        ex.invalid_count = 0
        ex.cycle_durations = [1.0, 1.0, 1.0]
        r = score_exercise(ex, detection_success_rate=0.95)
        self.assertGreaterEqual(r["overall"], 0)
        self.assertLessEqual(r["overall"], 100)

    def test_reference_range_prefers_calibrated_span(self):
        ex = _Fake("x", {}, StateMachineConfig())
        ex.reference_span = 0.8
        self.assertAlmostEqual(reference_range_for(ex), 0.8)

    def test_amplitude_discriminates_with_full_span(self):
        # 参考幅度 = 全跨度 1.0：做一半得 50 分，做全得 100 分
        ex = _Fake("x", {}, StateMachineConfig())
        ex.reference_span = 1.0
        ex._min_feat = 0.0
        ex._max_feat = 0.5
        self.assertAlmostEqual(amplitude_score(ex, 1.0), 50.0)
        ex._max_feat = 1.0
        self.assertAlmostEqual(amplitude_score(ex, 1.0), 100.0)


class TestRecorder(unittest.TestCase):
    def test_append_creates_header(self):
        with tempfile.TemporaryDirectory() as d:
            rec = Recorder(str(Path(d) / "records.csv"))
            rec.append({"patient_id": "P1", "valid_count": 3})
            rows = rec.read_all()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["patient_id"], "P1")

    def test_columns_complete(self):
        for col in ["record_id", "patient_id", "session_id", "action_quality_score",
                    "image_quality_score", "post_pain_score"]:
            self.assertIn(col, COLUMNS)


class TestReport(unittest.TestCase):
    def test_report_contains_disclaimer(self):
        text = build_report({"patient_id": "P1", "exercise_type": "握拳/松拳"})
        self.assertIn("单次训练报告", text)
        self.assertIn("P1", text)
        self.assertIn("不能替代", text)


class TestSafety(unittest.TestCase):
    def test_abnormal_detection(self):
        q = SafetyQuestionnaire()
        self.assertFalse(q.has_abnormal())
        q.answer("pre_pain", True)
        self.assertTrue(q.has_abnormal())

    def test_doctor_not_allowed_is_abnormal(self):
        q = SafetyQuestionnaire()
        q.answer("doctor_allowed_training", False)
        self.assertTrue(q.has_abnormal())


if __name__ == "__main__":
    unittest.main()
