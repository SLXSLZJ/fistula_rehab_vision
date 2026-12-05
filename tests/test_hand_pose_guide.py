"""手部摆放引导测试。"""
import unittest

from app.hand_pose_guide import HandPoseGuide

from helpers import hand_with_scale


class TestHandPoseGuide(unittest.TestCase):
    def setUp(self):
        self.guide = HandPoseGuide({"camera": {"recommended_distance_cm": [30, 60]}})

    def test_ok_distance(self):
        r = self.guide.assess(hand_with_scale(0.3))
        self.assertTrue(r.in_frame)
        self.assertTrue(r.centered)
        self.assertEqual(r.distance_level, "ok")
        self.assertTrue(r.ok)

    def test_far_distance(self):
        r = self.guide.assess(hand_with_scale(0.1))
        self.assertEqual(r.distance_level, "far")
        self.assertFalse(r.ok)

    def test_near_distance(self):
        r = self.guide.assess(hand_with_scale(0.7))
        self.assertEqual(r.distance_level, "near")
        self.assertFalse(r.ok)

    def test_no_hand(self):
        r = self.guide.assess(None)
        self.assertFalse(r.ok)
        self.assertTrue(r.hints)


if __name__ == "__main__":
    unittest.main()
