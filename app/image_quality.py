"""图像质量评估（需求文档 11.2）。

评估三项指标：亮度、对比度、清晰度（拉普拉斯方差）。

采用**双阈值滞回**防止提示在阈值附近来回抖动：
- 指标低于「较差值」→ 进入「质量差」状态，给出提示并暂停识别；
- 只有恢复到「较好值」→ 才退出「质量差」状态，继续动作引导。
- 「较差值」与「较好值」相差不大（由 hysteresis_ratio 控制），两者之间保持原状态不变。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

import cv2


@dataclass
class ImageQualityResult:
    brightness: float
    contrast: float
    sharpness: float
    ok: bool
    score: float
    issues: List[str] = field(default_factory=list)


class _HysteresisGate:
    """双阈值滞回：低于较差值变差，恢复到较好值才变好。"""

    def __init__(self, initial_good: bool = True):
        self.good = initial_good

    def update(self, bad: bool, recover: bool) -> bool:
        if self.good:
            if bad:
                self.good = False
        else:
            if recover:
                self.good = True
        return self.good


class ImageQualityAssessor:
    def __init__(self, config: dict):
        cfg = config.get("image_quality", {})
        self.enabled = bool(cfg.get("enable", True))
        # 较差值阈值（低于/高于即判差）
        self.min_brightness = float(cfg.get("min_brightness", 60))
        self.max_brightness = float(cfg.get("max_brightness", 235))
        self.min_contrast = float(cfg.get("min_contrast", 20))
        self.min_sharpness = float(cfg.get("min_sharpness", 80))
        # 滞回比例：较好值 = 较差值 × (1 ± ratio)
        self.hysteresis_ratio = float(cfg.get("hysteresis_ratio", 0.2))

        # 各指标滞回状态（初始为「好」）
        self._dark_gate = _HysteresisGate()
        self._bright_gate = _HysteresisGate()
        self._contrast_gate = _HysteresisGate()
        self._sharp_gate = _HysteresisGate()

    def assess(self, frame) -> ImageQualityResult:
        if not self.enabled or frame is None:
            return ImageQualityResult(0.0, 0.0, 0.0, True, 100.0, [])

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        brightness = float(gray.mean())
        contrast = float(gray.std())
        sharpness = float(cv2.Laplacian(gray, cv2.CV_64F).var())

        r = self.hysteresis_ratio

        dark_ok = self._dark_gate.update(
            bad=brightness < self.min_brightness,
            recover=brightness >= self.min_brightness * (1 + r),
        )
        bright_ok = self._bright_gate.update(
            bad=brightness > self.max_brightness,
            recover=brightness <= self.max_brightness * (1 - r),
        )
        contrast_ok = self._contrast_gate.update(
            bad=contrast < self.min_contrast,
            recover=contrast >= self.min_contrast * (1 + r),
        )
        sharp_ok = self._sharp_gate.update(
            bad=sharpness < self.min_sharpness,
            recover=sharpness >= self.min_sharpness * (1 + r),
        )

        issues: List[str] = []
        if not dark_ok:
            issues.append("当前光线不足，请打开灯光或靠近窗户。")
        elif not bright_ok:
            issues.append("当前画面过亮，请避免强光直射或远离窗户。")
        if not contrast_ok:
            issues.append("当前画面对比度较低，请调整背景或增加光线。")
        if not sharp_ok:
            issues.append("当前画面较模糊，请保持摄像头稳定或调整距离。")

        score = self._score(brightness, contrast, sharpness)
        return ImageQualityResult(
            brightness=brightness,
            contrast=contrast,
            sharpness=sharpness,
            ok=not issues,
            score=score,
            issues=issues,
        )

    @staticmethod
    def _score(brightness: float, contrast: float, sharpness: float) -> float:
        # 粗略 0-100 评分（仅作参考；标准已略微放宽，分数整体略高）
        bright_score = max(0.0, 100.0 - abs(brightness - 160.0) / 1.5)
        contrast_score = min(100.0, contrast / 50.0 * 100.0)
        sharp_score = min(100.0, sharpness / 400.0 * 100.0)
        return round((bright_score + contrast_score + sharp_score) / 3.0, 1)
