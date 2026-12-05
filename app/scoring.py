"""动作质量评分（需求文档 14）。

Score = 0.4*C + 0.3*A + 0.2*S + 0.1*T（各分量 0~100）
- C：完成率评分
- A：动作幅度评分
- S：节律稳定性评分
- T：追踪稳定性评分

评分仅代表动作完成情况，不代表康复效果或内瘘成熟情况。
"""
from __future__ import annotations

import statistics
from typing import Optional


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, v))


def completion_score(exercise) -> float:
    """C：完成率评分。"""
    return _clamp(exercise.completion_rate * 100.0)


def amplitude_score(exercise, reference_range: float) -> float:
    """A：幅度评分。以本次特征变化幅度相对参考范围的比例计分。"""
    if reference_range <= 0:
        return 100.0
    return _clamp(100.0 * exercise.amplitude_range / reference_range)


def rhythm_score(exercise) -> float:
    """S：节律稳定性评分。周期时长变异系数越小越稳定。"""
    if len(exercise.cycle_durations) < 2:
        return 100.0
    mean = statistics.mean(exercise.cycle_durations)
    if mean <= 1e-6:
        return 100.0
    cv = statistics.pstdev(exercise.cycle_durations) / mean
    return _clamp(100.0 * (1.0 - cv))


def tracking_score(detection_success_rate: float) -> float:
    """T：追踪稳定性评分，基于检测成功率。"""
    return _clamp(detection_success_rate * 100.0)


def overall_score(
    exercise,
    reference_range: float,
    detection_success_rate: float = 1.0,
) -> float:
    c = completion_score(exercise)
    a = amplitude_score(exercise, reference_range)
    s = rhythm_score(exercise)
    t = tracking_score(detection_success_rate)
    return round(0.4 * c + 0.3 * a + 0.2 * s + 0.1 * t, 1)


def reference_range_for(exercise) -> float:
    """依据动作类型给出归一化特征的参考变化幅度。

    优先使用标定得到的「全动作跨度」（D_open − D_closed），
    使幅度分能区分「刚好到位」与「完全做开」；无标定时回退到阈值差。
    """
    span = getattr(exercise, "reference_span", None)
    if span is not None and span > 1e-6:
        return float(span)
    name = exercise.name
    if name == "握拳/松拳":
        return abs(exercise.open_threshold - exercise.closed_threshold)
    if name == "手指张开/并拢":
        return abs(exercise.spread_threshold - exercise.together_threshold)
    if name == "拇指对指":
        return max(0.05, 1.0 - float(getattr(exercise, "touch_threshold", 0.35)))
    return 1.0


def score_exercise(exercise, detection_success_rate: float = 1.0) -> dict:
    ref = reference_range_for(exercise)
    return {
        "overall": overall_score(exercise, ref, detection_success_rate),
        "completion": round(completion_score(exercise), 1),
        "amplitude": round(amplitude_score(exercise, ref), 1),
        "rhythm": round(rhythm_score(exercise), 1),
        "tracking": round(tracking_score(detection_success_rate), 1),
    }
