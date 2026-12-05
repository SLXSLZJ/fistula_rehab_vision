"""图像质量评估测试（依赖 numpy/opencv）。"""
import unittest

import cv2
import numpy as np

from app.image_quality import ImageQualityAssessor, _HysteresisGate


class TestImageQuality(unittest.TestCase):
    def setUp(self):
        self.assessor = ImageQualityAssessor({
            "image_quality": {
                "enable": True, "min_brightness": 60, "max_brightness": 235,
                "min_contrast": 20, "min_sharpness": 80,
            }
        })

    def test_dark_frame_fails(self):
        dark = np.zeros((200, 200, 3), dtype=np.uint8)
        r = self.assessor.assess(dark)
        self.assertFalse(r.ok)
        self.assertTrue(any("光线不足" in s for s in r.issues))

    def test_textured_frame_passes(self):
        rng = np.random.default_rng(0)
        img = rng.integers(0, 255, (200, 200, 3), dtype=np.uint8)
        r = self.assessor.assess(img)
        self.assertTrue(r.ok)

    def test_blur_reduces_sharpness(self):
        rng = np.random.default_rng(0)
        img = rng.integers(0, 255, (200, 200, 3), dtype=np.uint8)
        sharp = self.assessor.assess(img).sharpness
        blur = cv2.GaussianBlur(img, (15, 15), 0)
        blurred = self.assessor.assess(blur).sharpness
        self.assertLess(blurred, sharp)

    def test_disabled_returns_ok(self):
        a = ImageQualityAssessor({"image_quality": {"enable": False}})
        r = a.assess(None)
        self.assertTrue(r.ok)
        self.assertEqual(r.score, 100.0)


class TestHysteresisGate(unittest.TestCase):
    def test_gate_logic(self):
        gate = _HysteresisGate()
        self.assertTrue(gate.good)
        # 未达较差值 → 保持好
        self.assertTrue(gate.update(bad=False, recover=False))
        # 达到较差值 → 变差
        self.assertFalse(gate.update(bad=True, recover=False))
        # 变差后，未恢复到较好值 → 保持差
        self.assertFalse(gate.update(bad=False, recover=False))
        # 恢复到较好值 → 变好
        self.assertTrue(gate.update(bad=False, recover=True))


class TestBrightnessHysteresis(unittest.TestCase):
    def test_hysteresis_prevents_flapping(self):
        # 只测亮度：关闭对比度/清晰度阈值，避免干扰
        a = ImageQualityAssessor({
            "image_quality": {
                "enable": True, "min_brightness": 60, "max_brightness": 235,
                "min_contrast": 0, "min_sharpness": 0, "hysteresis_ratio": 0.2,
            }
        })
        # 恢复阈值 = 60 * 1.2 = 72
        f = lambda v: np.full((100, 100, 3), v, dtype=np.uint8)

        self.assertTrue(a.assess(f(65)).ok)   # 65 ≥ 60，起始为好
        self.assertFalse(a.assess(f(50)).ok)  # 50 < 60 → 差
        self.assertFalse(a.assess(f(65)).ok)  # 65 < 72 → 仍差（不抖动）
        self.assertFalse(a.assess(f(71)).ok)  # 71 < 72 → 仍差
        self.assertTrue(a.assess(f(80)).ok)   # 80 ≥ 72 → 恢复好


if __name__ == "__main__":
    unittest.main()
