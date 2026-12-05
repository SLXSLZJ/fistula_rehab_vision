"""features 几何特征的平移/缩放不变性测试。"""
import unittest

from app.features import (
    fingertip_to_palm_norm,
    palm_scale,
    spread_score_norm,
)
from app.landmarks import Landmark

from helpers import build_hand


def _translate(hand, dx, dy):
    pts = [Landmark(p.x + dx, p.y + dy, p.z, p.visibility) for p in hand.points]
    hand.points = pts
    return hand


def _scale(hand, s):
    pts = [Landmark(p.x * s, p.y * s, p.z, p.visibility) for p in hand.points]
    hand.points = pts
    return hand


class TestFeatures(unittest.TestCase):
    def test_translation_invariance(self):
        hand = build_hand(tip_extension=0.35, tip_spread=0.3)
        d1 = fingertip_to_palm_norm(hand)
        s1 = spread_score_norm(hand)
        _translate(hand, 0.1, 0.2)
        self.assertAlmostEqual(d1, fingertip_to_palm_norm(hand), places=6)
        self.assertAlmostEqual(s1, spread_score_norm(hand), places=6)

    def test_scale_invariance(self):
        hand = build_hand(tip_extension=0.35, tip_spread=0.3)
        d1 = fingertip_to_palm_norm(hand)
        s1 = spread_score_norm(hand)
        _scale(hand, 0.7)
        self.assertAlmostEqual(d1, fingertip_to_palm_norm(hand), places=6)
        self.assertAlmostEqual(s1, spread_score_norm(hand), places=6)

    def test_open_hand_larger_than_closed(self):
        open_hand = build_hand(tip_extension=0.4)
        closed_hand = build_hand(tip_extension=0.1)
        self.assertGreater(
            fingertip_to_palm_norm(open_hand),
            fingertip_to_palm_norm(closed_hand),
        )

    def test_spread_hand_larger_than_together(self):
        spread = build_hand(tip_extension=0.3, tip_spread=0.5)
        together = build_hand(tip_extension=0.3, tip_spread=0.05)
        self.assertGreater(
            spread_score_norm(spread),
            spread_score_norm(together),
        )

    def test_palm_scale_positive(self):
        self.assertGreater(palm_scale(build_hand()), 0.0)


if __name__ == "__main__":
    unittest.main()
