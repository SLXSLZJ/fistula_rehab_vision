"""动作周期计数与原始状态判定测试。"""
import unittest

from app.exercise_base import Exercise
from app.features import fingertip_to_palm_norm, spread_score_norm
from app.finger_spread import FingerSpread
from app.fist_open_close import FistOpenClose
from app.state_machine import StateMachineConfig

from helpers import ManualClock, build_hand, make_hand


class FakeExercise(Exercise):
    START_STATE = "A"
    END_STATE = "B"
    HOLD_STATE = "B"

    def __init__(self, config, state_config, clock):
        super().__init__("fake", config, state_config, clock=clock)
        self.raw = "A"

    def _raw_state(self, hand):
        return self.raw

    def feature_value(self, hand):
        return 1.0 if self.raw == "B" else 0.0


def _cfg(**kw):
    d = dict(min_hold_time=0.3, cooldown_time=0.0, max_action_time=10.0, lost_hand_pause_seconds=2.0)
    d.update(kw)
    return StateMachineConfig(**d)


class TestCycleCounting(unittest.TestCase):
    def setUp(self):
        self.clock = ManualClock(0.0)
        self.ex = FakeExercise({}, _cfg(), self.clock)
        self.hand = make_hand({i: (0.4 + 0.01 * i, 0.5) for i in range(21)})

    def _hold(self, state, dt=0.4):
        """让某原始状态稳定持续 dt 秒。"""
        self.ex.raw = state
        self.ex.process(self.hand)
        self.clock.advance(dt)
        self.ex.process(self.hand)

    def test_full_cycle_counts_once(self):
        self._hold("A")
        self._hold("B")
        self._hold("A")
        self.assertEqual(self.ex.valid_count, 1)

    def test_brief_hand_loss_does_not_break_cycle(self):
        # 到达 B 后仅短暂丢一帧，再回到 A 应正常计数（不打断周期）
        self._hold("A")
        self._hold("B")
        self.ex.process(None)   # 短暂丢帧：不触发复位
        self._hold("A")
        self.assertEqual(self.ex.valid_count, 1)

    def test_sustained_hand_loss_resets_cycle(self):
        # 到达 B 后持续丢失 >2s，再回到 A 不应计数（周期作废）
        self._hold("A")
        self._hold("B")
        self.ex.process(None)
        self.clock.advance(2.5)
        self.ex.process(None)   # 持续丢失触发冻结复位
        self._hold("A")
        self.assertEqual(self.ex.valid_count, 0)

    def test_single_frame_not_counted(self):
        # 时间不推进，状态来回切换 → 不计数
        for state in ["A", "B", "A", "B", "A"]:
            self.ex.raw = state
            self.ex.process(self.hand)
        self.assertEqual(self.ex.valid_count, 0)

    def test_too_slow_counts_invalid(self):
        ex = FakeExercise({}, _cfg(max_action_time=0.3), self.clock)
        ex.raw = "A"
        ex.process(self.hand)
        self.clock.advance(0.4)
        ex.process(self.hand)          # 确认 A
        ex.raw = "B"
        ex.process(self.hand)
        self.clock.advance(0.4)
        ex.process(self.hand)          # 确认 B
        ex.raw = "A"
        ex.process(self.hand)
        self.clock.advance(0.4)
        ex.process(self.hand)          # 确认 A → 周期完成，但超时
        self.assertEqual(ex.valid_count, 0)
        self.assertEqual(ex.invalid_count, 1)


class TestRawStates(unittest.TestCase):
    def test_fist_raw_state_open_closed(self):
        open_hand = build_hand(tip_extension=0.4, tip_spread=0.3)
        closed_hand = build_hand(tip_extension=0.1, tip_spread=0.05)
        d_open = fingertip_to_palm_norm(open_hand)
        d_closed = fingertip_to_palm_norm(closed_hand)
        self.assertGreater(d_open, d_closed)
        mid = (d_open + d_closed) / 2
        ex = FistOpenClose({"open_threshold": mid, "closed_threshold": mid}, _cfg())
        self.assertEqual(ex._raw_state(open_hand), "OPEN")
        self.assertEqual(ex._raw_state(closed_hand), "CLOSED")

    def test_fist_half_state(self):
        ex = FistOpenClose({"open_threshold": 1.2, "closed_threshold": 0.8}, _cfg())
        half_hand = build_hand(tip_extension=0.27, tip_spread=0.2)
        d = fingertip_to_palm_norm(half_hand)
        self.assertLess(d, 1.2)
        self.assertGreater(d, 0.8)
        self.assertEqual(ex._raw_state(half_hand), "HALF")

    def test_spread_raw_state(self):
        spread = build_hand(tip_extension=0.3, tip_spread=0.5)
        together = build_hand(tip_extension=0.3, tip_spread=0.05)
        s_spread = spread_score_norm(spread)
        s_together = spread_score_norm(together)
        self.assertGreater(s_spread, s_together)
        mid = (s_spread + s_together) / 2
        ex = FingerSpread({"spread_threshold": mid, "together_threshold": mid}, _cfg())
        self.assertEqual(ex._raw_state(spread), "SPREAD")
        self.assertEqual(ex._raw_state(together), "TOGETHER")

    def test_calibration_overrides_thresholds(self):
        ex = FistOpenClose({"open_threshold": 1.25, "closed_threshold": 0.85}, _cfg())
        ex.apply_calibration({"open_threshold": 0.9, "closed_threshold": 0.5})
        self.assertEqual(ex.open_threshold, 0.9)
        self.assertEqual(ex.closed_threshold, 0.5)

    def test_fist_four_threshold_hysteresis(self):
        ex = FistOpenClose({
            "open_threshold": 1.04,
            "open_exit_threshold": 0.99,
            "closed_threshold": 0.50,
            "closed_exit_threshold": 0.55,
        }, _cfg())
        open_hand = build_hand(tip_extension=0.30, tip_spread=0.20)
        hold_open = build_hand(tip_extension=0.27, tip_spread=0.20)
        half_hand = build_hand(tip_extension=0.25, tip_spread=0.20)
        closed_hand = build_hand(tip_extension=0.05, tip_spread=0.20)
        hold_closed = build_hand(tip_extension=0.08, tip_spread=0.20)

        self.assertEqual(ex._raw_state(open_hand), "OPEN")
        self.assertEqual(ex._raw_state(hold_open), "OPEN")
        self.assertEqual(ex._raw_state(half_hand), "HALF")
        self.assertEqual(ex._raw_state(closed_hand), "CLOSED")
        self.assertEqual(ex._raw_state(hold_closed), "CLOSED")
        self.assertEqual(ex._raw_state(half_hand), "HALF")

    def test_invalid_calibration_does_not_override_defaults(self):
        ex = FistOpenClose({
            "open_threshold": 1.04,
            "open_exit_threshold": 0.99,
            "closed_threshold": 0.50,
            "closed_exit_threshold": 0.55,
        }, _cfg())
        ex.apply_calibration({"open_threshold": 1.0792, "closed_threshold": 1.078})
        self.assertEqual(ex.open_threshold, 1.04)
        self.assertEqual(ex.closed_threshold, 0.50)


if __name__ == "__main__":
    unittest.main()
