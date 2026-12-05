"""摄像头摆放与手部位置引导（需求文档 11.4，MVP+P1 做摆放引导）。

基于关键点几何判断：
- 手是否完整入镜（包围盒不超出画面边距）
- 手是否居中
- 手与摄像头距离（用归一化手掌尺度作启发式代理，非精确测距）

复杂手掌朝向几何检测留到 P2。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from .features import hand_bbox, palm_scale
from .landmarks import HandLandmarks


@dataclass
class GuideResult:
    in_frame: bool
    centered: bool
    distance_level: str  # "near" / "ok" / "far" / "unknown"
    ok: bool
    hints: List[str] = field(default_factory=list)


class HandPoseGuide:
    # 归一化手掌尺度的启发式阈值（越近越大）
    SCALE_TOO_FAR = 0.22
    SCALE_TOO_NEAR = 0.55
    MARGIN = 0.08          # 画面边距
    CENTER_LO, CENTER_HI = 0.35, 0.65

    def __init__(self, config: dict):
        cfg = config.get("camera", {})
        self.recommended_distance_cm: Tuple[int, int] = tuple(
            cfg.get("recommended_distance_cm", [30, 60])
        )

    def assess(self, hand: Optional[HandLandmarks]) -> GuideResult:
        if hand is None or not hand.complete:
            return GuideResult(False, False, "unknown", False, ["未检测到完整手部，请将整只手放入画面中央。"])

        min_x, min_y, max_x, max_y = hand_bbox(hand)
        m = self.MARGIN
        in_frame = (min_x >= m and max_x <= 1 - m and min_y >= m and max_y <= 1 - m)

        cx = (min_x + max_x) / 2
        cy = (min_y + max_y) / 2
        centered = (self.CENTER_LO <= cx <= self.CENTER_HI and self.CENTER_LO <= cy <= self.CENTER_HI)

        scale = palm_scale(hand)
        if scale <= 1e-6:
            distance_level = "unknown"
        elif scale < self.SCALE_TOO_FAR:
            distance_level = "far"
        elif scale > self.SCALE_TOO_NEAR:
            distance_level = "near"
        else:
            distance_level = "ok"

        hints: List[str] = []
        if not in_frame:
            hints.append("请将整只手放入画面中央。")
        elif not centered:
            hints.append("请将手放到画面中央。")
        if distance_level == "far":
            hints.append("手部过远，请稍微靠近摄像头。")
        elif distance_level == "near":
            hints.append("手部过近，请稍微远离摄像头。")

        ok = in_frame and centered and distance_level == "ok"
        return GuideResult(in_frame, centered, distance_level, ok, hints)
