"""通用动作状态机：帧去抖、最小保持时间、冷却时间、丢失冻结。

需求文档 11.7：不允许单帧直接计数；状态切换需满足最小持续帧数/时间；
支持冷却时间、无效动作判定、动作过快/不到位提示。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Callable, Optional


@dataclass
class StateMachineConfig:
    min_hold_time: float = 0.3
    max_action_time: float = 10.0
    cooldown_time: float = 0.2
    lost_hand_pause_seconds: float = 2.0

    @classmethod
    def from_dict(cls, d: dict) -> "StateMachineConfig":
        return cls(
            min_hold_time=float(d.get("min_hold_time", 0.3)),
            max_action_time=float(d.get("max_action_time", 10.0)),
            cooldown_time=float(d.get("cooldown_time", 0.2)),
            lost_hand_pause_seconds=float(d.get("lost_hand_pause_seconds", 2.0)),
        )


@dataclass
class StateMachine:
    """跟踪「当前状态 + 状态进入时间」，负责去抖与冷却判定。

    由具体动作（Exercise 子类）提供每帧的原始状态判定结果，
    本类负责把抖动过滤成稳定状态并输出可计数的事件。
    """
    config: StateMachineConfig = field(default_factory=StateMachineConfig)
    clock: Callable[[], float] = time.monotonic

    _current_state: str = ""
    _state_since: float = 0.0
    _last_count_time: float = 0.0
    _last_seen_hand: float = 0.0
    _frozen: bool = False

    def reset(self) -> None:
        self._current_state = ""
        self._state_since = 0.0
        self._last_count_time = 0.0
        self._last_seen_hand = 0.0
        self._frozen = False

    @property
    def current_state(self) -> str:
        return self._current_state

    def _now(self) -> float:
        return self.clock()

    def note_hand_seen(self) -> None:
        self._last_seen_hand = self._now()
        self._frozen = False

    def note_hand_lost(self) -> bool:
        """手丢失。返回 True 表示已触发冻结（连续丢失超时）。"""
        now = self._now()
        if now - self._last_seen_hand > self.config.lost_hand_pause_seconds:
            self._frozen = True
            return True
        return False

    @property
    def frozen(self) -> bool:
        return self._frozen

    def in_cooldown(self) -> bool:
        return (self._now() - self._last_count_time) < self.config.cooldown_time

    def state_held_time(self) -> float:
        return self._now() - self._state_since

    def confirm_state(self, raw_state: str) -> Optional[str]:
        """根据本帧原始状态，返回「稳定后的状态」。

        状态需要保持 min_hold_time 才被确认；未确认时返回 None。
        """
        now = self._now()
        if raw_state != self._current_state:
            self._current_state = raw_state
            self._state_since = now
            return None
        if now - self._state_since >= self.config.min_hold_time:
            return raw_state
        return None

    def mark_counted(self) -> None:
        self._last_count_time = self._now()

    def action_timed_out(self, since: float) -> bool:
        return (self._now() - since) > self.config.max_action_time
