"""个体化阈值标定（需求文档 11.5，MVP+P1 做步骤 1-4）。

流程：①手掌自然张开 → ②完全握拳 → ③手指并拢 → ④手指张开。
每个姿态开始前先留出 prepare_seconds 秒准备时间，再保持 hold_seconds 秒
采集样本，用均值生成阈值：

- OpenThreshold    = D_closed + ratio_open   * (D_open   - D_closed)
- ClosedThreshold  = D_closed + ratio_closed * (D_open   - D_closed)
- SpreadThreshold  = S_together + ratio_open   * (S_spread - S_together)
- TogetherThreshold= S_together + ratio_closed * (S_spread - S_together)

拇指对指标定（步骤五）留到 P2，对应字段在档案中以 null 占位。
"""
from __future__ import annotations

import json
import statistics
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .features import fingertip_to_palm_norm, spread_score_norm
from .landmarks import HandLandmarks


@dataclass
class CalibrationStep:
    step_id: str
    label: str
    prompt: str
    feature_fn: Callable[[HandLandmarks], float]


def _default_steps() -> List[CalibrationStep]:
    return [
        CalibrationStep(
            "open_hand", "手掌自然张开",
            "请将手掌朝向摄像头，尽量自然张开五指，并保持 3 秒。",
            fingertip_to_palm_norm,
        ),
        CalibrationStep(
            "closed_fist", "完全握拳",
            "请缓慢握拳，并在能接受的范围内保持 3 秒。不要过度用力，如有疼痛请停止。",
            fingertip_to_palm_norm,
        ),
        CalibrationStep(
            "together", "手指并拢",
            "请将五指自然并拢，并保持 3 秒。",
            spread_score_norm,
        ),
        CalibrationStep(
            "spread", "手指张开",
            "请尽量张开五指，并保持 3 秒。",
            spread_score_norm,
        ),
    ]


class CalibrationSession:
    """一次标定会话：逐步骤采集特征样本并生成阈值。"""

    def __init__(
        self,
        hold_seconds: float = 3.0,
        ratio_open: float = 0.7,
        ratio_closed: float = 0.3,
        min_quality_score: float = 70.0,
        prepare_seconds: float = 2.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.hold_seconds = hold_seconds
        self.ratio_open = ratio_open
        self.ratio_closed = ratio_closed
        self.min_quality_score = min_quality_score
        self.prepare_seconds = prepare_seconds
        self._clock = clock
        self.steps = _default_steps()
        self.current_index = 0
        self.samples: List[float] = []
        self.step_results: Dict[str, dict] = {}
        self._preparing = True
        self._t_start = self._clock()

    # ---- 步骤控制 ----
    @property
    def current_step(self) -> CalibrationStep:
        return self.steps[self.current_index]

    @property
    def done(self) -> bool:
        return self.current_index >= len(self.steps)

    def _now(self) -> float:
        return self._clock()

    @property
    def preparing(self) -> bool:
        return self._preparing

    def start_step(self, index: int) -> None:
        self.current_index = index
        self.samples = []
        self._preparing = True
        self._t_start = self._now()

    def _begin_collecting(self) -> None:
        self._preparing = False
        self._t_start = self._now()

    def elapsed(self) -> float:
        return self._now() - self._t_start

    def feed(self, hand: Optional[HandLandmarks]) -> bool:
        """采集一帧；返回 True 表示该步骤已达到保持时长。

        准备阶段（每个姿态开始前 prepare_seconds 秒）不采集样本，
        仅在准备时间结束后才进入采集。
        """
        if self.done or hand is None or not hand.complete:
            return False
        if self._preparing:
            if self.elapsed() < self.prepare_seconds:
                return False
            self._begin_collecting()
        self.samples.append(self.current_step.feature_fn(hand))
        return self.elapsed() >= self.hold_seconds

    def finalize_step(self) -> dict:
        """结束当前步骤，返回该步骤结果。"""
        step = self.current_step
        result = self._summarize(self.samples)
        self.step_results[step.step_id] = result
        self.samples = []
        return result

    def next_step(self) -> bool:
        """进入下一步；若无下一步返回 False。"""
        self.finalize_step()
        next_index = self.current_index + 1
        if next_index >= len(self.steps):
            self.current_index = next_index
            return False
        self.start_step(next_index)
        return True

    # ---- 统计 ----
    @staticmethod
    def _summarize(samples: List[float]) -> dict:
        n = len(samples)
        if n == 0:
            return {"mean": 0.0, "std": 0.0, "cv": 0.0, "n": 0, "quality": 0.0}
        mean = statistics.mean(samples)
        std = statistics.pstdev(samples) if n > 1 else 0.0
        cv = (std / mean) if mean > 1e-6 else 0.0
        # 稳定性质量：cv 越小越稳定，映射到 0~100
        quality = max(0.0, min(100.0, 100.0 * (1.0 - cv)))
        return {"mean": mean, "std": std, "cv": cv, "n": n, "quality": quality}

    def overall_quality(self) -> float:
        if not self.step_results:
            return 0.0
        # 取最差一步作为整体质量（最保守，任一姿态不稳即建议重标）
        return min(r["quality"] for r in self.step_results.values())

    @property
    def needs_redo(self) -> bool:
        if self.overall_quality() < self.min_quality_score:
            return True
        try:
            thresholds = self.compute_thresholds()
        except (KeyError, TypeError):
            return False
        keys = ("open_threshold", "closed_threshold", "spread_threshold", "together_threshold")
        return any(thresholds.get(k) is None for k in keys)

    # ---- 阈值生成 ----
    def compute_thresholds(self) -> dict:
        if not self.step_results:
            return {}
        d_open = self.step_results["open_hand"]["mean"]
        d_closed = self.step_results["closed_fist"]["mean"]
        s_spread = self.step_results["spread"]["mean"]
        s_together = self.step_results["together"]["mean"]

        span_open = d_open - d_closed
        span_spread = s_spread - s_together

        return {
            "open_threshold": d_closed + self.ratio_open * span_open if span_open > 1e-6 else None,
            "closed_threshold": d_closed + self.ratio_closed * span_open if span_open > 1e-6 else None,
            "spread_threshold": s_together + self.ratio_open * span_spread if span_spread > 1e-6 else None,
            "together_threshold": s_together + self.ratio_closed * span_spread if span_spread > 1e-6 else None,
        }

    # ---- 档案 ----
    def to_profile(
        self,
        patient_id: str,
        hand_side: str,
        camera_distance_level: str = "",
    ) -> dict:
        thr = self.compute_thresholds()

        def fmt(value):
            return None if value is None else round(value, 4)

        return {
            "patient_id": patient_id,
            "calibration_date": datetime.now().isoformat(timespec="seconds"),
            "hand_side": hand_side,
            "camera_distance_level": camera_distance_level,
            "calibration_quality_score": round(self.overall_quality(), 1),
            "open_threshold": fmt(thr.get("open_threshold")),
            "closed_threshold": fmt(thr.get("closed_threshold")),
            "spread_threshold": fmt(thr.get("spread_threshold")),
            "together_threshold": fmt(thr.get("together_threshold")),
            # 标定端点值：用于计算幅度评分的参考幅度（全动作跨度）
            "open_value": fmt(self.step_results.get("open_hand", {}).get("mean")),
            "closed_value": fmt(self.step_results.get("closed_fist", {}).get("mean")),
            "spread_value": fmt(self.step_results.get("spread", {}).get("mean")),
            "together_value": fmt(self.step_results.get("together", {}).get("mean")),
            # 拇指对指标定留到 P2，占位
            "thumb_index_threshold": None,
            "thumb_middle_threshold": None,
            "thumb_ring_threshold": None,
            "thumb_pinky_threshold": None,
        }

    def save(self, path: Path) -> None:
        path = Path(path)
        profile = self.to_profile(patient_id="")  # 调用方自行覆盖 patient_id
        _append_profile(path, profile)


def _append_profile(path: Path, profile: dict) -> None:
    path = Path(path)
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
    else:
        data = []
    if not isinstance(data, list):
        data = [data]
    data.append(profile)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def save_profile(path, profile: dict) -> None:
    """保存（或覆盖写入）一条标定档案。"""
    _append_profile(Path(path), profile)


def load_profiles(path) -> list:
    p = Path(path)
    if not p.exists():
        return []
    data = json.loads(p.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    return [data]


def latest_profile(path, patient_id: Optional[str] = None) -> Optional[dict]:
    """取最新一条标定档案；指定 patient_id 时优先取该患者的最新档案。"""
    profiles = load_profiles(path)
    if not profiles:
        return None
    if patient_id:
        for p in reversed(profiles):
            if p.get("patient_id") == patient_id:
                return p
        return None  # 不把其他患者的标定档案套用到当前患者
    return profiles[-1]
