"""管线集成测试：配置加载 → 动作 → Pipeline 逐帧处理。"""
import unittest

import numpy as np

from app.config import default_config_path, load_config
from app.fist_open_close import FistOpenClose
from app.image_quality import ImageQualityResult
from app.pipeline import Pipeline
from app.state_machine import StateMachineConfig

from helpers import build_hand


class TestPipelineIntegration(unittest.TestCase):
    def setUp(self):
        self.config = load_config(str(default_config_path()))
        sm = StateMachineConfig.from_dict(self.config.get("state_machine", {}))
        self.exercise = FistOpenClose(self.config["exercises"]["fist_open_close"], sm)
        self.pipeline = Pipeline(self.exercise, self.config)

    def test_on_frame_hand_present(self):
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        quality = ImageQualityResult(120.0, 40.0, 300.0, True, 90.0, [])
        hand = build_hand(tip_extension=0.4)
        annotated, status = self.pipeline.on_frame(frame, hand, quality)
        self.assertTrue(status["hand_present"])
        self.assertEqual(annotated.shape, frame.shape)
        self.assertEqual(status["image_quality"]["ok"], True)

    def test_on_frame_no_hand_pauses(self):
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        quality = ImageQualityResult(120.0, 40.0, 300.0, True, 90.0, [])
        _, status = self.pipeline.on_frame(frame, None, quality)
        self.assertFalse(status["hand_present"])
        self.assertTrue(status["paused"])

    def test_low_quality_pauses(self):
        frame = np.zeros((360, 640, 3), dtype=np.uint8)
        quality = ImageQualityResult(10.0, 5.0, 10.0, False, 10.0, ["当前光线不足，请打开灯光或靠近窗户。"])
        hand = build_hand(tip_extension=0.4)
        _, status = self.pipeline.on_frame(frame, hand, quality)
        self.assertTrue(status["paused"])
        self.assertTrue(status["hint"])


if __name__ == "__main__":
    unittest.main()
