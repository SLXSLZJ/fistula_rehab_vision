"""几何特征计算。

所有用于状态判定的特征均用手掌尺度归一化，保证「手离摄像头远近」
不影响判定结果（需求文档 11.6）。

关键公式（需求文档 11.6）：
- PalmCenter = mean(P0, P5, P9, P13, P17)
- Scale      = ||P0 - P9||
- D_norm     = mean(||Pi - PalmCenter||) / Scale   （i ∈ 指尖 4,8,12,16,20）
- SpreadScore_norm = mean(||Pi - Pj||) / Scale     （指尖两两距离，共 10 对）
"""
from __future__ import annotations

import math
from typing import List

from .landmarks import (
    FINGERTIPS,
    PALM_ANCHORS,
    WRIST,
    MIDDLE_MCP,
    HandLandmarks,
    Landmark,
)


def _dist(a: Landmark, b: Landmark) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


def palm_center(hand: HandLandmarks) -> Landmark:
    """掌心中心（需求文档 PalmCenter）。"""
    pts = [hand.point(i) for i in PALM_ANCHORS]
    n = len(pts)
    return Landmark(
        x=sum(p.x for p in pts) / n,
        y=sum(p.y for p in pts) / n,
    )


def palm_scale(hand: HandLandmarks) -> float:
    """手掌尺度 = 手腕到中指掌指关节距离，用于归一化。"""
    return _dist(hand.point(WRIST), hand.point(MIDDLE_MCP))


def fingertip_to_palm_mean(hand: HandLandmarks) -> float:
    """握拳特征 D：五指尖到掌心距离均值（未归一化）。"""
    center = palm_center(hand)
    vals = [_dist(hand.point(i), center) for i in FINGERTIPS]
    return sum(vals) / len(vals)


def fingertip_to_palm_norm(hand: HandLandmarks) -> float:
    """握拳特征 D_norm = D / Scale。"""
    scale = palm_scale(hand)
    if scale <= 1e-6:
        return 0.0
    return fingertip_to_palm_mean(hand) / scale


def spread_score(hand: HandLandmarks) -> float:
    """张开特征：五指尖两两距离均值（未归一化）。"""
    tips = [hand.point(i) for i in FINGERTIPS]
    total = 0.0
    n = 0
    for i in range(len(tips)):
        for j in range(i + 1, len(tips)):
            total += _dist(tips[i], tips[j])
            n += 1
    return total / n if n else 0.0


def spread_score_norm(hand: HandLandmarks) -> float:
    """张开特征 SpreadScore_norm = SpreadScore / Scale。"""
    scale = palm_scale(hand)
    if scale <= 1e-6:
        return 0.0
    return spread_score(hand) / scale


def hand_bbox(hand: HandLandmarks):
    """归一化手部包围盒 (min_x, min_y, max_x, max_y)。"""
    xs = [p.x for p in hand.points]
    ys = [p.y for p in hand.points]
    return min(xs), min(ys), max(xs), max(ys)


class FeatureSmoother:
    """对连续帧的标量特征做滑动平均（需求文档 11.7 smoothing_window）。"""

    def __init__(self, window: int = 5):
        self.window = max(1, int(window))
        self._buf: List[float] = []

    def update(self, value: float) -> float:
        self._buf.append(value)
        if len(self._buf) > self.window:
            self._buf.pop(0)
        return sum(self._buf) / len(self._buf)

    def reset(self) -> None:
        self._buf.clear()

    @property
    def is_full(self) -> bool:
        return len(self._buf) >= self.window
