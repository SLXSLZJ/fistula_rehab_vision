"""拇指对指动作测试。"""
import unittest

from app.state_machine import StateMachineConfig
from app.thumb_opposition import ThumbOpposition

from helpers import ManualClock, make_hand


def _cfg(**kw):
    d = dict(min_hold_time=0.3, cooldown_time=0.0, max_action_time=10.0, lost_hand_pause_seconds=2.0)
    d.update(kw)
    return StateMachineConfig(**d)


def thumb_hand(thumb=(0.10, 0.80), index=(0.40, 0.30), middle=(0.50, 0.28),
               ring=(0.60, 0.30), pinky=(0.70, 0.35)):
    """手腕/中指MCP固定出 scale=0.3，其余关键点按需设置。"""
    return make_hand({
        0: (0.50, 0.90),
        9: (0.50, 0.60),
        4: thumb,
        8: index,
        12: middle,
        16: ring,
        20: pinky,
    })


class TestThumbRawState(unittest.TestCase):
    def test_touch_index_detected(self):
        ex = ThumbOpposition({"touch_threshold": 0.35}, _cfg())
        hand = thumb_hand(thumb=(0.40, 0.30), index=(0.40, 0.30))
        self.assertEqual(ex._raw_state(hand), "TOUCH_INDEX")

    def test_release_when_far(self):
        ex = ThumbOpposition({"touch_threshold": 0.35}, _cfg())
        hand = thumb_hand(thumb=(0.10, 0.80))
        self.assertEqual(ex._raw_state(hand), "RELEASE")

    def test_calibration_overrides_single_finger_threshold(self):
        ex = ThumbOpposition({"touch_threshold": 0.35}, _cfg())
        ex.apply_calibration({"thumb_index_threshold": 0.10})
        # 拇指与食指距离约 0.2/0.3=0.67：默认 0.35 阈值会判触碰，
        # 个体化阈值收紧到 0.10 后应判为未触碰。
        hand = thumb_hand(thumb=(0.40, 0.45), index=(0.40, 0.30))
        self.assertGreater(ex._raw_state(hand), "")
        self.assertEqual(ex._raw_state(hand), "RELEASE")


class TestThumbSequence(unittest.TestCase):
    def setUp(self):
        self.clock = ManualClock(0.0)
        self.ex = ThumbOpposition(
            {
                "touch_threshold": 0.35,
                "min_touch_time": 0.3,
                "target_groups": 5,
                "sequence": ["index", "middle", "ring", "pinky"],
            },
            _cfg(),
            clock=self.clock,
        )

    def _hold(self, hand, dt=0.4):
        self.ex.process(hand)
        self.clock.advance(dt)
        self.ex.process(hand)

    def _release(self):
        self._hold(thumb_hand(thumb=(0.10, 0.80)))

    def _touch(self, finger):
        tips = {
            "index": (0.40, 0.30),
            "middle": (0.50, 0.28),
            "ring": (0.60, 0.30),
            "pinky": (0.70, 0.35),
        }
        hand = thumb_hand(thumb=tips[finger], **{finger: tips[finger]})
        self._hold(hand)

    def test_full_sequence_counts_one_group(self):
        self._release()
        for finger in ["index", "middle", "ring", "pinky"]:
            self._touch(finger)
            self._release()
        self.assertEqual(self.ex.valid_count, 1)
        self.assertEqual(self.ex.sequence_error_count, 0)

    def test_wrong_order_not_counted(self):
        self._release()
        self._touch("middle")   # 期望食指，触碰中指
        self.assertEqual(self.ex.valid_count, 0)
        self.assertEqual(self.ex.wrong_touch_count, 1)
        self.assertEqual(self.ex.sequence_error_count, 1)
        self.assertEqual(self.ex._seq_index, 0)

    def test_touch_without_release_not_advanced(self):
        self._release()
        self._touch("index")
        self._touch("middle")   # 未先松开
        self.assertEqual(self.ex.valid_count, 0)
        self.assertEqual(self.ex._seq_index, 1)

    def test_hand_loss_mid_sequence_is_invalid(self):
        self._release()
        self._touch("index")
        self._release()
        self.ex.process(None)
        self.clock.advance(2.5)
        self.ex.process(None)   # 连续丢失触发冻结
        self.assertEqual(self.ex.invalid_count, 1)
        self.assertEqual(self.ex._seq_index, 0)


if __name__ == "__main__":
    unittest.main()
