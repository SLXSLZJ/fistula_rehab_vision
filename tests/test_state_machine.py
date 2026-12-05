"""状态机去抖/冷却/丢失冻结测试。"""
import unittest

from app.state_machine import StateMachine, StateMachineConfig

from helpers import ManualClock


class TestStateMachine(unittest.TestCase):
    def setUp(self):
        self.clock = ManualClock(0.0)
        self.cfg = StateMachineConfig(
            min_hold_time=0.3, cooldown_time=0.2,
            max_action_time=10.0, lost_hand_pause_seconds=2.0,
        )
        self.sm = StateMachine(self.cfg, clock=self.clock)

    def test_state_needs_hold_time(self):
        # 首帧不确认
        self.assertIsNone(self.sm.confirm_state("A"))
        self.clock.advance(0.4)
        self.assertEqual(self.sm.confirm_state("A"), "A")

    def test_single_frame_no_confirm(self):
        # 状态每帧切换、时间不推进 → 永不确认
        for _ in range(10):
            self.assertIsNone(self.sm.confirm_state("A"))
            self.assertIsNone(self.sm.confirm_state("B"))

    def test_lost_hand_freeze(self):
        self.sm.note_hand_seen()
        self.assertFalse(self.sm.note_hand_lost())
        self.clock.advance(2.5)
        self.assertTrue(self.sm.note_hand_lost())
        self.assertTrue(self.sm.frozen)

    def test_cooldown(self):
        self.sm.mark_counted()
        self.assertTrue(self.sm.in_cooldown())
        self.clock.advance(0.3)
        self.assertFalse(self.sm.in_cooldown())


if __name__ == "__main__":
    unittest.main()
