"""动作抽象基类：实现「A→B→A」周期计数的通用逻辑。

两个 MVP 动作都遵循同一种周期结构：
- 握拳/松拳：OPEN → CLOSED → OPEN（回到 OPEN 时计 1 次）
- 手指张开/并拢：TOGETHER → SPREAD → TOGETHER（回到 TOGETHER 时计 1 次）

子类只需实现 `_raw_state(hand)` 并声明三个状态名，其余（去抖、
保持时间统计、过快/超时判定、周期计数）全部复用本基类。
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Callable, Dict, List, Optional

from .landmarks import HandLandmarks
from .state_machine import StateMachine, StateMachineConfig


class Exercise(ABC):
    INVALID = "INVALID"

    # 子类覆盖
    START_STATE = ""   # 周期起点（握拳=OPEN，张开=TOGETHER）
    END_STATE = ""     # 周期终点（握拳=CLOSED，张开=SPREAD）
    HOLD_STATE = ""    # 需要统计保持时间的状态（握拳=CLOSED，张开=SPREAD）
    HOLD_COMPLETE_HINT = ""  # 保持时间达标后的提示（如「请慢慢松开」）

    def __init__(
        self,
        name: str,
        config: dict,
        state_config: StateMachineConfig,
        clock: Callable[[], float] = time.monotonic,
    ):
        self.name = name
        self.config = config
        self.clock = clock
        self.sm = StateMachine(state_config, clock=clock)
        self.valid_count = 0
        self.invalid_count = 0
        self.hint = ""
        # HOLD_STATE 保持时长统计
        self.hold_durations: List[float] = []
        self._hold_entered_at: Optional[float] = None
        # 周期计时
        self._cycle_started_at: Optional[float] = None
        self._milestone: Optional[str] = None  # 已确认的端点状态
        # 幅度与节律统计（供评分使用）
        self._min_feat = float("inf")
        self._max_feat = float("-inf")
        self.cycle_durations: List[float] = []
        # 标定得到的「全动作跨度」，作为幅度评分的参考幅度；未标定则为 None
        self.reference_span: Optional[float] = None

    # ---- 子类接口 ----
    @abstractmethod
    def _raw_state(self, hand: HandLandmarks) -> str:
        """根据一帧关键点返回原始状态（START/END/过渡/INVALID 之一）。"""

    @abstractmethod
    def feature_value(self, hand: HandLandmarks) -> float:
        """返回用于状态判定的归一化特征值（用于幅度统计）。"""

    def state_hint(self, state: str) -> str:
        """按状态返回动作提示语（可覆盖）。"""
        return ""

    def current_hint(self) -> str:
        """当前动作提示：保持时间达标后，提示进入下一阶段（如松拳）。"""
        state = self.sm.current_state
        if state == self.HOLD_STATE and self._hold_entered_at is not None:
            req = float(self.config.get("required_hold_time", 0))
            if req > 0 and (self.clock() - self._hold_entered_at) >= req:
                return self.HOLD_COMPLETE_HINT
        return self.state_hint(state)

    def apply_calibration(self, cal: dict) -> None:
        """注入个体化标定阈值（子类覆盖）。"""

    # ---- 通用周期逻辑 ----
    def process(self, hand: Optional[HandLandmarks]) -> None:
        """处理一帧；hand=None 表示本帧未检测到手。"""
        if hand is None or not hand.complete:
            # 只有「持续」丢失（超过冻结时长）才复位周期；
            # 单帧/短暂丢帧（MediaPipe 偶发）不应打断正在进行的动作周期。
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

        self._update_hold(confirmed)

        if confirmed is not None and not self.sm.in_cooldown():
            self._on_confirmed_state(confirmed)

    def _on_confirmed_state(self, state: str) -> None:
        if state == self.INVALID:
            return
        if state == self.START_STATE:
            if self._milestone == self.END_STATE:
                self._record_valid_cycle()
            self._milestone = self.START_STATE
            if self._cycle_started_at is None:
                self._cycle_started_at = self.clock()
        elif state == self.END_STATE:
            self._milestone = self.END_STATE
        # 过渡状态不改动里程碑

    def _record_valid_cycle(self) -> None:
        now = self.clock()
        cycle_time = now - self._cycle_started_at if self._cycle_started_at else 0.0
        if cycle_time > self.sm.config.max_action_time:
            self.invalid_count += 1
            self.hint = "动作过慢，本次未计入"
        else:
            self.valid_count += 1
            self.sm.mark_counted()
            self.cycle_durations.append(cycle_time)
            req = float(self.config.get("required_hold_time", 0))
            if req > 0 and self.hold_durations and self.hold_durations[-1] < req:
                self.hint = "动作过快，请放慢并保持"
            else:
                self.hint = ""
        self._cycle_started_at = None

    def _update_hold(self, confirmed: Optional[str]) -> None:
        now = self.clock()
        if confirmed == self.HOLD_STATE:
            if self._hold_entered_at is None:
                self._hold_entered_at = now
        else:
            if self._hold_entered_at is not None:
                self.hold_durations.append(now - self._hold_entered_at)
                self._hold_entered_at = None

    def _on_hand_lost(self) -> None:
        if self._hold_entered_at is not None:
            self.hold_durations.append(self.clock() - self._hold_entered_at)
            self._hold_entered_at = None
        # 手丢失导致周期中断：作废当前周期，但不计无效（避免误判）
        self._cycle_started_at = None
        self._milestone = None

    # ---- 统计 ----
    @property
    def average_hold_time(self) -> float:
        return sum(self.hold_durations) / len(self.hold_durations) if self.hold_durations else 0.0

    @property
    def max_hold_time(self) -> float:
        return max(self.hold_durations) if self.hold_durations else 0.0

    @property
    def completion_rate(self) -> float:
        total = self.valid_count + self.invalid_count
        return (self.valid_count / total) if total else 1.0

    @property
    def amplitude_range(self) -> float:
        """本次训练特征值变化幅度（max - min）。"""
        if self._max_feat <= self._min_feat:
            return 0.0
        return self._max_feat - self._min_feat

    def snapshot(self) -> dict:
        state = self.sm.current_state
        return {
            "name": self.name,
            "state": state,
            "state_hint": self.current_hint(),
            "valid_count": self.valid_count,
            "invalid_count": self.invalid_count,
            "average_hold_time": round(self.average_hold_time, 2),
            "max_hold_time": round(self.max_hold_time, 2),
            "completion_rate": round(self.completion_rate, 4),
            "hint": self.hint,
            "frozen": self.sm.frozen,
        }

    def reset(self) -> None:
        self.valid_count = 0
        self.invalid_count = 0
        self.hint = ""
        self.hold_durations = []
        self._hold_entered_at = None
        self._cycle_started_at = None
        self._milestone = None
        self._min_feat = float("inf")
        self._max_feat = float("-inf")
        self.cycle_durations = []
        self.sm.reset()
