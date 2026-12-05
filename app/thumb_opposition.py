"""动作三：拇指对指（精细运动协调训练）。

状态：RELEASE / TOUCH_INDEX / TOUCH_MIDDLE / TOUCH_RING / TOUCH_PINKY / INVALID。
有效序列：食指 -> 中指 -> 无名指 -> 小指，完成完整序列计 1 组。

特征：拇指尖与其他四指尖的归一化距离 d_norm = ||P4 - Pt|| / Scale
（需求文档 11.6.3）。d_norm 低于触碰阈值并持续 min_touch_time 后判定为触碰。
"""
from __future__ import annotations

import math
import time
from typing import Dict, List, Optional

from .exercise_base import Exercise
from .features import palm_scale
from .landmarks import (
    INDEX_TIP,
    MIDDLE_TIP,
    PINKY_TIP,
    RING_TIP,
    THUMB_TIP,
    HandLandmarks,
)


TARGET_TIPS = {
    "index": INDEX_TIP,
    "middle": MIDDLE_TIP,
    "ring": RING_TIP,
    "pinky": PINKY_TIP,
}

TARGET_LABELS = {
    "index": "食指",
    "middle": "中指",
    "ring": "无名指",
    "pinky": "小指",
}

SEQUENCE = ["index", "middle", "ring", "pinky"]


class ThumbOpposition(Exercise):
    START_STATE = "RELEASE"
    END_STATE = "TOUCH_PINKY"
    HOLD_STATE = ""  # 拇指对指没有需要长按保持的单一状态

    def __init__(self, config: dict, state_config, clock=None):
        super().__init__("拇指对指", config, state_config, clock=clock or time.monotonic)
        self.sequence = list(config.get("sequence", SEQUENCE))
        self.sequence = [t for t in self.sequence if t in TARGET_TIPS] or list(SEQUENCE)
        self.touch_threshold = float(config.get("touch_threshold", 0.35))
        self.min_touch_time = float(config.get("min_touch_time", 0.3))
        self.target_groups = int(config.get("target_groups", 5))
        # 个体化阈值：每个目标指尖可单独配置，缺省回落到 touch_threshold
        self.target_thresholds: Dict[str, float] = {
            key: self.touch_threshold for key in TARGET_TIPS
        }
        # 触碰去抖使用 min_touch_time（而非全局状态机 min_hold_time）
        self.sm.config.min_hold_time = self.min_touch_time

        self._seq_index = 0
        self._release_ready = True
        self._confirmed_state = self.START_STATE
        self._touch_entered_at: Optional[float] = None
        self._sequence_started_at: Optional[float] = None
        self.touch_count = 0
        self.wrong_touch_count = 0
        self.sequence_error_count = 0

    # ---- 标定与配置 ----
    def apply_calibration(self, cal: dict) -> None:
        for key in TARGET_TIPS:
            value = cal.get(f"thumb_{key}_threshold")
            if value is not None:
                self.target_thresholds[key] = float(value)
        touch = cal.get("touch_threshold")
        if touch is not None:
            self.touch_threshold = float(touch)
            for key in TARGET_TIPS:
                if cal.get(f"thumb_{key}_threshold") is None:
                    self.target_thresholds[key] = self.touch_threshold

    def reset(self) -> None:
        super().reset()
        self._seq_index = 0
        self._release_ready = True
        self._confirmed_state = self.START_STATE
        self._touch_entered_at = None
        self._sequence_started_at = None
        self.touch_count = 0
        self.wrong_touch_count = 0
        self.sequence_error_count = 0

    # ---- 特征 ----
    def _distances(self, hand: HandLandmarks) -> Dict[str, float]:
        scale = palm_scale(hand)
        if scale <= 1e-6:
            return {key: 1e9 for key in TARGET_TIPS}
        thumb = hand.point(THUMB_TIP)
        return {
            key: math.hypot(thumb.x - hand.point(tip).x, thumb.y - hand.point(tip).y) / scale
            for key, tip in TARGET_TIPS.items()
        }

    def _min_distance(self, hand: HandLandmarks) -> float:
        return min(self._distances(hand).values())

    def feature_value(self, hand: HandLandmarks) -> float:
        """用于幅度统计：1 - 最小触碰距离（越接近 1 表示触碰越到位）。"""
        if hand is None or not hand.complete:
            return 0.0
        return max(0.0, 1.0 - self._min_distance(hand))

    def _raw_state(self, hand: HandLandmarks) -> str:
        distances = self._distances(hand)
        key = min(distances, key=distances.get)
        if distances[key] <= self.target_thresholds.get(key, self.touch_threshold):
            return f"TOUCH_{key.upper()}"
        return self.START_STATE

    # ---- 状态推进 ----
    def process(self, hand: Optional[HandLandmarks]) -> None:
        if hand is None or not hand.complete:
            frozen = self.sm.note_hand_lost()
            if frozen:
                self._on_hand_lost()
            return

        self.sm.note_hand_seen()
        raw = self._raw_state(hand)
        feat = self.feature_value(hand)
        if feat < self._min_feat:
            self._min_feat = feat
        if feat > self._max_feat:
            self._max_feat = feat

        confirmed = self.sm.confirm_state(raw)
        if confirmed is None or confirmed == self._confirmed_state:
            return
        self._confirmed_state = confirmed
        self._on_confirmed(confirmed)

    def _on_confirmed(self, state: str) -> None:
        now = self.clock()
        if state == self.START_STATE:
            self._release_ready = True
            self._finish_touch(now)
            return

        self._finish_touch(now)
        self._touch_entered_at = now
        self.touch_count += 1

        target = state.removeprefix("TOUCH_").lower()
        expected = self.sequence[self._seq_index] if self._seq_index < len(self.sequence) else None

        if not self._release_ready:
            self.wrong_touch_count += 1
            self.sequence_error_count += 1
            self.hint = "请先松开拇指，再进行下一次触碰"
            return

        self._release_ready = False
        if target != expected:
            self.wrong_touch_count += 1
            self.sequence_error_count += 1
            label = TARGET_LABELS.get(expected, "")
            self.hint = f"顺序错误：请先触碰{label}"
            return

        if self._sequence_started_at is None:
            self._sequence_started_at = now
        self._seq_index += 1
        self.hint = ""

        if self._seq_index >= len(self.sequence):
            self._record_group(now)

    def _finish_touch(self, now: float) -> None:
        if self._touch_entered_at is not None:
            self.hold_durations.append(now - self._touch_entered_at)
            self._touch_entered_at = None

    def _record_group(self, now: float) -> None:
        duration = now - self._sequence_started_at if self._sequence_started_at is not None else 0.0
        self._sequence_started_at = None
        self._seq_index = 0
        self._release_ready = False  # 完成一组后仍需先松开，再开始下一组
        limit = self.sm.config.max_action_time * max(1, len(self.sequence))
        if duration > limit:
            self.invalid_count += 1
            self.hint = "动作过慢，本组未计入"
        else:
            self.valid_count += 1
            self.sm.mark_counted()
            self.cycle_durations.append(duration)
            self.hint = ""

    def _on_hand_lost(self) -> None:
        now = self.clock()
        self._finish_touch(now)
        if self._seq_index > 0:
            self.invalid_count += 1
        self._sequence_started_at = None
        self._seq_index = 0
        self._release_ready = True
        self._confirmed_state = self.START_STATE

    # ---- 提示与汇总 ----
    def current_hint(self) -> str:
        state = self._confirmed_state
        if state == self.START_STATE:
            target = self.sequence[self._seq_index] if self._seq_index < len(self.sequence) else self.sequence[0]
            return f"请用拇指触碰{TARGET_LABELS[target]}"
        if state.startswith("TOUCH_"):
            if self._seq_index < len(self.sequence):
                next_target = self.sequence[self._seq_index]
                return f"请松开拇指，再触碰{TARGET_LABELS[next_target]}"
            return "已完成一组，请松开拇指"
        return "请将手掌正对摄像头"

    @property
    def average_touch_time(self) -> float:
        return sum(self.hold_durations) / len(self.hold_durations) if self.hold_durations else 0.0

    @property
    def max_touch_time(self) -> float:
        return max(self.hold_durations) if self.hold_durations else 0.0

    def snapshot(self) -> dict:
        return {
            "name": self.name,
            "state": self._confirmed_state,
            "state_hint": self.current_hint(),
            "valid_count": self.valid_count,
            "invalid_count": self.invalid_count,
            "average_hold_time": round(self.average_touch_time, 2),
            "max_hold_time": round(self.max_touch_time, 2),
            "completion_rate": round(self.completion_rate, 4),
            "hint": self.hint,
            "frozen": self.sm.frozen,
            "sequence_progress": self._seq_index,
            "sequence_total": len(self.sequence),
            "touch_count": self.touch_count,
            "wrong_touch_count": self.wrong_touch_count,
            "sequence_error_count": self.sequence_error_count,
        }
