"""手势识别器测试：姿态分类与事件回调（使用合成特征，不依赖摄像头）。"""
from __future__ import annotations

import types
import unittest

import game.gesture_recognizer as gr
from game.gesture_recognizer import (
    GestureRecognizer,
    Thresholds,
    classify_pose,
    thresholds_from_config,
)


class FakeHand:
    complete = True


QUALITY_OK = types.SimpleNamespace(ok=True)


class ClassifyTest(unittest.TestCase):
    def setUp(self) -> None:
        self.th = Thresholds(open_thr=1.0, closed_thr=0.5, spread_thr=1.3,
                             together_thr=0.9, pinch_thr=0.3)

    def test_fist(self) -> None:
        self.assertEqual(classify_pose(0.4, 0.5, 0.8, self.th), "fist")

    def test_open(self) -> None:
        # 手指伸展，但指尖没有并到"并拢"阈值 → 普通开掌
        self.assertEqual(classify_pose(1.1, 1.1, 0.8, self.th), "open")

    def test_spread(self) -> None:
        self.assertEqual(classify_pose(1.1, 1.5, 0.8, self.th), "spread")

    def test_spread_only_enabled_while_domain_active(self) -> None:
        # 剑域未展开时，深度张开按开掌处理，避免和松拳混淆
        self.assertEqual(classify_pose(1.1, 1.5, 0.8, self.th,
                                       spread_enabled=False), "open")

    def test_together(self) -> None:
        # 手指伸展 + 指尖靠拢 = 五指并拢伸直
        self.assertEqual(classify_pose(1.1, 0.6, 0.8, self.th), "together")

    def test_together_fingers_not_extended_is_not_together(self) -> None:
        # 并拢但没伸直（d 不够）不算"五指并拢伸直"姿态
        self.assertEqual(classify_pose(0.8, 0.6, 0.8, self.th), "neutral")

    def test_moderate_spread_is_open_not_skill_spread(self) -> None:
        # 超过评估系统的分指阈值、但没到游戏的"深度分指"阈值 → 归为开掌
        self.assertEqual(classify_pose(1.1, 1.35, 0.8, self.th), "open")

    def test_pinch_priority_over_open(self) -> None:
        self.assertEqual(classify_pose(1.1, 0.5, 0.2, self.th), "pinch")

    def test_neutral(self) -> None:
        self.assertEqual(classify_pose(0.8, 0.5, 0.8, self.th), "neutral")

    def test_fist_not_pinch_even_if_thumb_close(self) -> None:
        # 握拳时拇指-食指距离也可能很小，但 d 很低，不应判为捏合
        self.assertEqual(classify_pose(0.3, 0.4, 0.1, self.th), "fist")


class ThresholdTest(unittest.TestCase):
    def test_defaults_from_empty_config(self) -> None:
        th = thresholds_from_config({})
        self.assertFalse(th.calibration_used)
        self.assertGreater(th.open_thr, th.closed_thr)

    def test_calibration_overrides(self) -> None:
        cal = {
            "open_threshold": 0.62, "closed_threshold": 0.40,
            "spread_threshold": 0.80, "together_threshold": 0.67,
            "spread_value": 0.99, "together_value": 0.57,
            "calibration_quality_score": 90.0,
        }
        th = thresholds_from_config({}, cal)
        self.assertTrue(th.calibration_used)
        self.assertAlmostEqual(th.open_thr, 0.62)
        self.assertAlmostEqual(th.spread_thr, 0.80)
        # 深度分指：约 70% 于"完全并拢 → 完全张开"之间
        self.assertGreater(th.skill_spread_thr, th.spread_thr)
        self.assertLess(th.skill_spread_thr, th.spread_full)
        self.assertGreater(th.skill_together_thr, th.together_thr)
        self.assertLess(th.skill_together_thr, th.spread_thr)


class RecognizerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.events = []
        self.orig_features = gr._features
        self.frames = []
        self.spread_on = True
        gr._features = lambda hand: self.frames.pop(0)
        self.recognizer = GestureRecognizer(
            Thresholds(open_thr=1.0, closed_thr=0.5, spread_thr=1.3,
                       together_thr=0.9, pinch_thr=0.3,
                       stable_s=0.16, min_touch_s=0.20),
            on_fist=lambda q, h: self.events.append(("fist", q, h)),
            on_together_enter=lambda q: self.events.append(("together", q)),
            on_seal=lambda target, q: self.events.append(("seal", target, q)),
            on_spread_start=lambda: self.events.append(("spread_start",)),
            spread_gate=lambda: self.spread_on,
        )

    def tearDown(self) -> None:
        gr._features = self.orig_features

    def _feed(self, d: float, s: float, thumb: float, times) -> None:
        for now in times:
            self.frames.append((d, s, {"index": thumb, "middle": 0.9,
                                       "ring": 0.9, "pinky": 0.9}))
            self.recognizer.update(FakeHand(), QUALITY_OK, now)

    def test_fist_cycle_emits_event(self) -> None:
        open_times = [0.00, 0.05, 0.10, 0.20, 0.30]
        self._feed(1.1, 1.1, 0.9, open_times)
        fist_times = [0.40, 0.45, 0.50, 0.55, 0.60, 1.00, 1.60, 2.20, 2.60]
        self._feed(0.4, 0.4, 0.9, fist_times)
        open_times2 = [2.65, 2.70, 2.80, 2.90, 3.00]
        self._feed(1.1, 1.1, 0.9, open_times2)
        fists = [e for e in self.events if e[0] == "fist"]
        self.assertEqual(len(fists), 1)
        self.assertGreater(fists[0][1], 0.3)
        self.assertGreater(fists[0][2], 1.0)

    def test_together_enter_from_open_casts(self) -> None:
        self._feed(1.1, 1.1, 0.9, [0.0, 0.05, 0.1, 0.2, 0.3])   # 开掌
        self._feed(1.1, 0.6, 0.9, [0.4, 0.45, 0.5, 0.6, 0.7])   # 五指并拢
        together = [e for e in self.events if e[0] == "together"]
        self.assertEqual(len(together), 1)
        self.assertGreater(together[0][1], 0.3)

    def test_together_enter_from_spread_casts(self) -> None:
        self._feed(1.1, 1.1, 0.9, [0.0, 0.05, 0.1, 0.2, 0.3])   # 开掌
        self._feed(1.1, 1.5, 0.9, [0.4, 0.5, 0.6, 0.8])         # 深度分指
        self._feed(1.1, 0.6, 0.9, [0.9, 1.0, 1.1, 1.2, 1.3])    # 并拢
        together = [e for e in self.events if e[0] == "together"]
        self.assertEqual(len(together), 1)

    def test_initial_together_pose_does_not_cast(self) -> None:
        # 初始摆位就是五指并拢，不应立刻结阵
        self._feed(1.1, 0.6, 0.9, [0.0, 0.05, 0.1, 0.2, 0.3, 0.5])
        self.assertEqual([e for e in self.events if e[0] == "together"], [])

    def test_no_repeat_cast_while_staying_together(self) -> None:
        self._feed(1.1, 1.1, 0.9, [0.0, 0.05, 0.1, 0.2, 0.3])
        self._feed(1.1, 0.6, 0.9, [0.4, 0.45, 0.5, 0.6, 0.7, 1.0, 1.5, 2.0])
        together = [e for e in self.events if e[0] == "together"]
        self.assertEqual(len(together), 1)

    def test_together_suppressed_after_fist(self) -> None:
        # 握拳后 1 秒内进入并拢不结阵
        self._feed(1.1, 1.1, 0.9, [0.0, 0.05, 0.1, 0.2, 0.3])
        self._feed(0.4, 0.4, 0.9, [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
        self._feed(1.1, 0.6, 0.9, [1.1, 1.2, 1.3, 1.4, 1.5])
        self.assertEqual([e for e in self.events if e[0] == "together"], [])
        # 抑制窗结束后，先回到开掌，再并拢 → 正常结阵
        self._feed(1.1, 1.1, 0.9, [2.2, 2.3, 2.4, 2.5, 2.6])
        self._feed(1.1, 0.6, 0.9, [2.7, 2.8, 2.9, 3.0, 3.1])
        self.assertEqual(len([e for e in self.events if e[0] == "together"]), 1)

    def test_spread_start_event(self) -> None:
        self._feed(1.1, 1.1, 0.9, [0.0, 0.05, 0.1, 0.2, 0.3])
        self._feed(1.1, 1.5, 0.9, [0.4, 0.5, 0.6, 0.8, 1.0])
        starts = [e for e in self.events if e[0] == "spread_start"]
        self.assertEqual(len(starts), 1)

    def test_spread_gate_opens_after_domain(self) -> None:
        # 剑域未展开：深度张开只是开掌，没有 spread_start
        self.spread_on = False
        self._feed(1.1, 1.1, 0.9, [0.0, 0.05, 0.1, 0.2, 0.3])
        self._feed(1.1, 1.5, 0.9, [0.4, 0.5, 0.6, 0.8, 1.0])
        self.assertEqual(self.recognizer.pose, "open")
        self.assertEqual([e for e in self.events if e[0] == "spread_start"], [])
        # 剑域展开后，同姿态才作为分指触发引爆
        self.spread_on = True
        self._feed(1.1, 1.5, 0.9, [1.1, 1.2, 1.3, 1.5])
        self.assertEqual(self.recognizer.pose, "spread")
        self.assertEqual(len([e for e in self.events if e[0] == "spread_start"]), 1)

    def test_fist_release_to_spread_does_not_detonate(self) -> None:
        # 松拳直接张到很深，也不会在出剑抑制窗内误引爆
        self.spread_on = True
        self._feed(1.1, 1.1, 0.9, [0.0, 0.05, 0.1, 0.2, 0.3])
        self._feed(0.4, 0.4, 0.9, [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0])
        self._feed(1.1, 1.5, 0.9, [1.1, 1.2, 1.3, 1.4, 1.5])
        self.assertEqual([e for e in self.events if e[0] == "spread_start"], [])
        # 抑制窗结束后，先回到开掌，再重新张开才引爆
        self._feed(1.1, 1.1, 0.9, [2.4, 2.5, 2.6, 2.7, 2.8])
        self._feed(1.1, 1.5, 0.9, [2.9, 3.0, 3.1, 3.2, 3.3])
        self.assertEqual(len([e for e in self.events if e[0] == "spread_start"]), 1)

    def test_seal_touch_emits_event(self) -> None:
        self._feed(0.9, 0.5, 0.15, [0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5])
        seals = [e for e in self.events if e[0] == "seal"]
        self.assertEqual(len(seals), 1)
        self.assertEqual(seals[0][1], "index")

    def test_no_duplicate_touch_without_release(self) -> None:
        self._feed(0.9, 0.5, 0.15, [0.0, 0.05, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7])
        seals = [e for e in self.events if e[0] == "seal"]
        self.assertEqual(len(seals), 1)

    def _feed_custom(self, d: float, s: float, dists: dict, times) -> None:
        for now in times:
            self.frames.append((d, s, dists.copy()))
            self.recognizer.update(FakeHand(), QUALITY_OK, now)

    def test_first_index_requires_three_frames(self) -> None:
        self.recognizer.seal_context = lambda: (False, "index")
        times = [0.0, 0.033, 0.066]
        self._feed(0.9, 0.5, 0.15, times)
        seals = [e for e in self.events if e[0] == "seal"]
        self.assertEqual(len(seals), 1)
        # 第 1、2 帧不能提前触发
        self.assertEqual(sum(1 for e in self.events if e[0] == "seal"), 1)

    def test_after_first_index_strong_touch_is_immediate(self) -> None:
        context = ["index"]
        self.recognizer.seal_context = lambda: (False, context[0])
        self._feed(0.9, 0.5, 0.15, [0.0, 0.033, 0.066])
        self.assertEqual(len([e for e in self.events if e[0] == "seal"]), 1)
        context[0] = "middle"
        dists = {"index": 0.9, "middle": 0.15, "ring": 0.9, "pinky": 0.9}
        self._feed_custom(0.9, 0.5, dists, [0.10])
        seals = [e for e in self.events if e[0] == "seal"]
        self.assertEqual(len(seals), 2)
        self.assertEqual(seals[1][1], "middle")

    def test_qte_strong_touch_is_immediate(self) -> None:
        self.recognizer.seal_context = lambda: (True, "index")
        self._feed(0.9, 0.5, 0.15, [0.0])
        seals = [e for e in self.events if e[0] == "seal"]
        self.assertEqual(len(seals), 1)
        self.assertEqual(seals[0][1], "index")

    def test_border_touch_requires_two_frames(self) -> None:
        self.recognizer.seal_context = lambda: (False, "middle")
        dists = {"index": 0.9, "middle": 0.25, "ring": 0.9, "pinky": 0.9}
        self._feed_custom(0.9, 0.5, dists, [0.0])
        self.assertEqual([e for e in self.events if e[0] == "seal"], [])
        self._feed_custom(0.9, 0.5, dists, [0.033])
        seals = [e for e in self.events if e[0] == "seal"]
        self.assertEqual(len(seals), 1)

    def test_short_tracking_loss_does_not_reset_touch_progress(self) -> None:
        self.recognizer.seal_context = lambda: (False, "index")
        self._feed(0.9, 0.5, 0.15, [0.0])
        self.recognizer.update(None, QUALITY_OK, 0.033)
        self._feed(0.9, 0.5, 0.15, [0.066, 0.099])
        seals = [e for e in self.events if e[0] == "seal"]
        self.assertEqual(len(seals), 1)


if __name__ == "__main__":
    unittest.main()
