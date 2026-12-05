"""动作二：手指张开/并拢（辅助动作）。

状态：SPREAD / TOGETHER / MOVING / INVALID。
有效周期：TOGETHER → SPREAD → TOGETHER（完成计 1 次）。
特征：SpreadScore_norm = mean(||Pi - Pj||) / Scale（需求文档 11.6.2）。
"""
from __future__ import annotations

from .exercise_base import Exercise
from .features import spread_score_norm
from .landmarks import HandLandmarks


class FingerSpread(Exercise):
    START_STATE = "TOGETHER"
    END_STATE = "SPREAD"
    HOLD_STATE = "SPREAD"
    HOLD_COMPLETE_HINT = "请慢慢并拢"

    STATE_HINTS = {
        "TOGETHER": "请慢慢张开五指",
        "SPREAD": "请保持张开",
        "MOVING": "请缓慢完成动作",
        "INVALID": "请将手掌正对摄像头",
    }

    def __init__(self, config: dict, state_config):
        super().__init__("手指张开/并拢", config, state_config)
        self.spread_threshold = float(config.get("spread_threshold", 1.4))
        self.together_threshold = float(config.get("together_threshold", 0.9))

    def apply_calibration(self, cal: dict) -> None:
        if cal.get("spread_threshold"):
            self.spread_threshold = float(cal["spread_threshold"])
        if cal.get("together_threshold"):
            self.together_threshold = float(cal["together_threshold"])
        # 全动作跨度（标定端点值之差），作为幅度评分的参考幅度
        spread_val = cal.get("spread_value")
        together_val = cal.get("together_value")
        if spread_val is not None and together_val is not None:
            span = abs(float(spread_val) - float(together_val))
            if span > 1e-6:
                self.reference_span = span
        if self.reference_span is None:
            # 兼容旧档案：由阈值差反推全跨度（标定插值比例差为 0.4）
            diff = self.spread_threshold - self.together_threshold
            if diff > 1e-6:
                self.reference_span = diff / 0.4

    def state_hint(self, state: str) -> str:
        return self.STATE_HINTS.get(state, "")

    def feature_value(self, hand: HandLandmarks) -> float:
        return spread_score_norm(hand)

    def _raw_state(self, hand: HandLandmarks) -> str:
        s = spread_score_norm(hand)
        if s >= self.spread_threshold:
            return self.END_STATE        # SPREAD
        if s <= self.together_threshold:
            return self.START_STATE      # TOGETHER
        return "MOVING"
