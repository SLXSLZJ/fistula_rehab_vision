"""动作一：握拳/松拳（核心动作）。

状态：OPEN / HALF / CLOSED。
- OPEN：进入张开需 d >= open_threshold；已处于 OPEN 时，d < open_exit_threshold 才退出。
- CLOSED：进入握拳需 d <= closed_threshold；已处于 CLOSED 时，d > closed_exit_threshold 才退出。
- HALF：半握拳（中间过渡态，不推进周期里程碑）。

有效周期：OPEN → CLOSED → OPEN（完成计 1 次）。
特征：D_norm = mean(||Pi - PalmCenter||) / Scale（需求文档 11.6.1）。
"""
from __future__ import annotations

from .exercise_base import Exercise
from .features import fingertip_to_palm_norm
from .landmarks import HandLandmarks


class FistOpenClose(Exercise):
    START_STATE = "OPEN"
    END_STATE = "CLOSED"
    HOLD_STATE = "CLOSED"
    HALF_STATE = "HALF"
    HOLD_COMPLETE_HINT = "请慢慢松开"
    MIN_THRESHOLD_GAP = 0.05

    STATE_HINTS = {
        "OPEN": "请慢慢握拳",
        "CLOSED": "请保持握拳",
        "INVALID": "请将手掌正对摄像头",
    }

    def __init__(self, config: dict, state_config):
        super().__init__("握拳/松拳", config, state_config)
        self.open_threshold = float(config.get("open_threshold", 1.04))
        self.closed_threshold = float(config.get("closed_threshold", 0.50))
        self.open_exit_threshold = float(
            config.get("open_exit_threshold", self.open_threshold - self.MIN_THRESHOLD_GAP)
        )
        self.closed_exit_threshold = float(
            config.get("closed_exit_threshold", self.closed_threshold + self.MIN_THRESHOLD_GAP)
        )
        self._hyst_state = self.HALF_STATE

    def apply_calibration(self, cal: dict) -> None:
        open_thr = cal.get("open_threshold")
        closed_thr = cal.get("closed_threshold")
        if open_thr is None or closed_thr is None:
            return
        open_thr = float(open_thr)
        closed_thr = float(closed_thr)
        if open_thr - closed_thr < self.MIN_THRESHOLD_GAP:
            return
        open_margin = max(0.0, self.open_threshold - self.open_exit_threshold)
        closed_margin = max(0.0, self.closed_exit_threshold - self.closed_threshold)
        self.open_threshold = open_thr
        self.closed_threshold = closed_thr
        self.open_exit_threshold = open_thr - open_margin
        self.closed_exit_threshold = closed_thr + closed_margin

        # 全动作跨度（标定端点值之差），作为幅度评分的参考幅度
        open_val = cal.get("open_value")
        closed_val = cal.get("closed_value")
        if open_val is not None and closed_val is not None:
            span = abs(float(open_val) - float(closed_val))
            if span > 1e-6:
                self.reference_span = span
        if self.reference_span is None:
            # 兼容旧档案：由阈值差反推全跨度（标定插值比例差为 0.4）
            diff = self.open_threshold - self.closed_threshold
            if diff > 1e-6:
                self.reference_span = diff / 0.4

    def reset(self) -> None:
        super().reset()
        self._hyst_state = self.HALF_STATE

    def state_hint(self, state: str) -> str:
        if state == self.HALF_STATE:
            if self._milestone == self.END_STATE:
                return "请继续张开手掌"
            if self._milestone == self.START_STATE:
                return "请继续握拳"
            return "请完全张开手掌后开始"
        return self.STATE_HINTS.get(state, "")

    def feature_value(self, hand: HandLandmarks) -> float:
        return fingertip_to_palm_norm(hand)

    def _raw_state(self, hand: HandLandmarks) -> str:
        d = fingertip_to_palm_norm(hand)
        prev = self._hyst_state
        if prev == self.START_STATE:
            if d < self.open_exit_threshold:
                new_state = self.END_STATE if d <= self.closed_threshold else self.HALF_STATE
            else:
                new_state = self.START_STATE
        elif prev == self.END_STATE:
            if d > self.closed_exit_threshold:
                new_state = self.START_STATE if d >= self.open_threshold else self.HALF_STATE
            else:
                new_state = self.END_STATE
        else:
            if d >= self.open_threshold:
                new_state = self.START_STATE
            elif d <= self.closed_threshold:
                new_state = self.END_STATE
            else:
                new_state = self.HALF_STATE
        self._hyst_state = new_state
        return new_state
