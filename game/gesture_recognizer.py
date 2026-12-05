"""摄像头手势识别：把 MediaPipe 手部关键点换算成游戏动作事件。

复用评估系统的特征计算（app.features）与配置/标定阈值，但使用一套
"互斥姿态"的轻量状态机做游戏输入仲裁，解决三种动作并行识别时的串扰：

- 捏合（拇指对指）：拇指到某指尖距离 <= pinch_thr，且手掌处于半张开以上；
- 握拳：D_norm <= closed_thr；
- 分指：SpreadScore_norm >= skill_spread_thr（比评估系统更严格的"深度分指"），
  并且只在剑域展开期间启用；
- 五指并拢：D_norm >= open_thr 且 SpreadScore_norm <= skill_together_thr；
- 开掌：D_norm >= open_thr，但指尖没有并到"并拢"阈值；
- 中性：其余情况（通常是手指半屈、特征落在握拳和开掌之间）。

优先级：捏合 > 握拳 > 分指 > 五指并拢 > 开掌 > 中性。这样握拳时不会误触发
拇指对指（握拳时拇指-食指距离也可能很小），分指时也不会被当成普通开掌。
"""
from __future__ import annotations

import json
import math
import time
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Deque, Dict, Optional, Tuple

from app.features import fingertip_to_palm_norm, palm_scale, spread_score_norm
from app.landmarks import (
    HandLandmarks,
    INDEX_TIP,
    MIDDLE_TIP,
    PINKY_TIP,
    RING_TIP,
    THUMB_TIP,
)

from . import balance as B
from .mathutil import clamp

TARGET_TIPS = {
    "index": INDEX_TIP,
    "middle": MIDDLE_TIP,
    "ring": RING_TIP,
    "pinky": PINKY_TIP,
}


# ------------------------------------------------------------------ 阈值
@dataclass
class Thresholds:
    open_thr: float = 1.04
    closed_thr: float = 0.50
    spread_thr: float = 1.40
    together_thr: float = 0.90
    # 标定得到的"完全张开/完全并拢"端点值；用于计算游戏的"深度分指"阈值
    spread_full: float = 0.0
    together_base: float = 0.0
    pinch_thr: float = 0.35
    stable_s: float = 0.16
    min_touch_s: float = 0.22
    # 手势确认：普通第一次食指用 3 帧；进入结印后强触碰 1 帧、边缘 2 帧。
    first_seal_frames: int = 3
    strong_touch_ratio: float = 0.70
    border_touch_frames: int = 2
    touch_lost_grace_s: float = 0.25
    skill_spread_ratio: float = 0.70       # 深度分指：个体"并拢→完全张开"幅度的 70%
    skill_together_ratio: float = 0.45     # 游戏并拢阈值：并拢端 + 45% 跨度（比评估阈值宽）
    calibration_used: bool = False

    @property
    def mid_thr(self) -> float:
        return 0.5 * (self.open_thr + self.closed_thr)

    @property
    def fist_span(self) -> float:
        return max(0.08, self.open_thr - self.closed_thr)

    @property
    def together_ref(self) -> float:
        return self.together_base if self.together_base > 0.0 else max(0.0, self.together_thr - 0.12)

    @property
    def skill_together_thr(self) -> float:
        """游戏内"五指并拢"姿态的判定阈值。

        评估系统的 together_threshold 约为 25% 跨度，比较紧；实际做"并拢"
        时手指往往没有标定时那么紧，因此游戏放宽到 45% 跨度，并用并拢质量
        来区分"并得紧不紧"。
        """
        base = self.together_base if self.together_base > 0.0 else self.together_thr
        full = self.spread_full if self.spread_full > base else self.spread_thr
        return base + self.skill_together_ratio * (full - base)

    @property
    def skill_spread_thr(self) -> float:
        """游戏内"分指"技能用的深度分指阈值。

        评估系统里"张开"的识别阈值大约在完全并拢到完全张开之间 55% 的位置，
        这个位置对很多人的"松拳自然张开"来说太容易达到，容易和握拳/松拳混淆。
        游戏把技能触发收紧到约 70% 的位置，让"分指"必须张开得足够大。
        """
        base = self.together_base if self.together_base > 0.0 else self.together_thr
        if self.spread_full > base + 0.05:
            return base + self.skill_spread_ratio * (self.spread_full - base)
        return self.spread_thr + 0.40 * (self.spread_thr - self.together_thr)


def thresholds_from_config(config: Optional[dict],
                           calibration: Optional[dict] = None) -> Thresholds:
    th = Thresholds()
    ex = (config or {}).get("exercises", {})
    fist = ex.get("fist_open_close", {}) or {}
    spread = ex.get("finger_spread", {}) or {}
    thumb = ex.get("thumb_opposition", {}) or {}
    th.open_thr = float(fist.get("open_threshold", th.open_thr))
    th.closed_thr = float(fist.get("closed_threshold", th.closed_thr))
    th.spread_thr = float(spread.get("spread_threshold", th.spread_thr))
    th.together_thr = float(spread.get("together_threshold", th.together_thr))
    th.pinch_thr = float(thumb.get("touch_threshold", th.pinch_thr))
    th.min_touch_s = float(thumb.get("min_touch_time", th.min_touch_s))

    if calibration:
        op = calibration.get("open_threshold")
        cl = calibration.get("closed_threshold")
        if op is not None and cl is not None and float(op) - float(cl) > 0.08:
            th.open_thr = float(op)
            th.closed_thr = float(cl)
            th.calibration_used = True
        sp = calibration.get("spread_threshold")
        tg = calibration.get("together_threshold")
        if sp is not None and tg is not None and float(sp) - float(tg) > 0.05:
            th.spread_thr = float(sp)
            th.together_thr = float(tg)
            th.calibration_used = True
        sv = calibration.get("spread_value")
        tv = calibration.get("together_value")
        if sv is not None and tv is not None and float(sv) - float(tv) > 0.06:
            th.spread_full = float(sv)
            th.together_base = float(tv)
            th.calibration_used = True
        thumb_thresholds = [calibration.get(f"thumb_{key}_threshold")
                            for key in TARGET_TIPS]
        values = [float(v) for v in thumb_thresholds if v is not None]
        if values:
            th.pinch_thr = max(values)
            th.calibration_used = True
    # 防御性兜底：阈值关系异常时回退默认
    if th.open_thr <= th.closed_thr + 0.05:
        th.open_thr, th.closed_thr = 1.04, 0.50
    if th.spread_thr <= th.together_thr + 0.03:
        th.spread_thr, th.together_thr = 1.40, 0.90
    return th


def load_latest_calibration(project_root: Path) -> dict:
    """读取最近一次有效标定档案；没有则返回空 dict。"""
    path = Path(project_root) / "data" / "calibration_profiles.json"
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, list):
        return {}
    valid = [p for p in data
             if isinstance(p, dict)
             and p.get("open_threshold") is not None
             and p.get("closed_threshold") is not None
             and float(p.get("calibration_quality_score", 0) or 0) >= 50.0]
    if not valid:
        return {}
    return max(valid, key=lambda p: str(p.get("calibration_date", "")))


# ------------------------------------------------------------------ 分类
def classify_pose(d: float, s: float, min_thumb_dist: float,
                  th: Thresholds, spread_enabled: bool = True) -> str:
    """互斥姿态分类。

    d = 握拳特征 D_norm；s = 分指特征 SpreadScore_norm。
    注意："分指"使用比评估系统更严格的 skill_spread_thr（深度分指），
    且只在剑域展开期间启用（spread_enabled=True）；剑域未展开时，
    深度张开按"开掌"处理，避免与松拳/自然张开混淆。
    """
    if min_thumb_dist <= th.pinch_thr and d >= th.mid_thr:
        return "pinch"
    if d <= th.closed_thr:
        return "fist"
    if spread_enabled and s >= th.skill_spread_thr:
        return "spread"
    if d >= th.open_thr:
        # 手指伸展且指尖靠拢 = 五指并拢伸直（游戏阈值比评估阈值略宽）
        if s <= th.skill_together_thr:
            return "together"
        return "open"
    return "neutral"


def _features(hand: HandLandmarks) -> Tuple[float, float, Dict[str, float]]:
    d = fingertip_to_palm_norm(hand)
    s = spread_score_norm(hand)
    scale = max(1e-6, palm_scale(hand))
    thumb = hand.point(THUMB_TIP)
    dists = {}
    for key, tip in TARGET_TIPS.items():
        p = hand.point(tip)
        dists[key] = math.hypot(thumb.x - p.x, thumb.y - p.y) / scale
    return d, s, dists


# ------------------------------------------------------------------ 识别器
class GestureRecognizer:
    """把逐帧手部关键点变成游戏事件（回调）。"""

    def __init__(
        self,
        thresholds: Thresholds,
        on_fist: Callable[[float, float], None],
        on_together_enter: Callable[[float], None],
        on_seal: Callable[[str, float], None],
        on_hint: Optional[Callable[[str], None]] = None,
        on_spread_start: Optional[Callable[[], None]] = None,
        spread_gate: Optional[Callable[[], bool]] = None,
        seal_context: Optional[Callable[[], Tuple[bool, Optional[str]]]] = None,
    ):
        self.th = thresholds
        self.on_fist = on_fist
        self.on_together_enter = on_together_enter
        self.on_seal = on_seal
        self.on_hint = on_hint or (lambda msg: None)
        self.on_spread_start = on_spread_start or (lambda: None)
        # 只有剑域展开时，才把"深度分指"当作游戏内的分指状态
        self.spread_gate = spread_gate or (lambda: True)
        # 返回 (QTE 是否激活, 当前期望手指)；没有接入 QTE 时保持普通规则。
        self.seal_context = seal_context or (lambda: (False, None))

        self.pose = "neutral"
        self._cand = "neutral"
        self._cand_at = 0.0
        self.present = False
        self._detect: Deque[int] = deque(maxlen=90)
        self._unavailable_since = 0.0
        self.detection_rate = 0.0

        # 握拳
        self._fist_closed_at = 0.0
        self._fist_min_d = 1e9
        self._last_fist_release = 0.0
        self._has_released = False
        self.charge = 0.0
        self._domain_suppress_until = 0.0
        # 首次识别 / 手部丢失恢复后的第一次姿态迁移不触发剑域（避免摆位误触）
        self._skip_next_domain = True
        # 调试显示用
        self.last_d = 0.0
        self.last_s = 0.0
        self.last_thumb = 0.0

        # 结印：按帧确认，不要求完整离开；同一根手指在切换目标前不重复触发。
        self._touch_cand: Optional[str] = None
        self._touch_frames = 0
        self._last_fired_target: Optional[str] = None
        self.last_quality = 0.0
        self.last_event = ""

    # ---------------------------------------------------------- 对外
    def update(self, hand: Optional[HandLandmarks], quality, now: Optional[float] = None) -> None:
        now = time.perf_counter() if now is None else now
        ok = hand is not None and getattr(hand, "complete", False) and bool(getattr(quality, "ok", True))
        if not ok:
            self._on_unavailable(now)
            return
        self.present = True
        self._unavailable_since = 0.0
        self._detect.append(1)
        self.detection_rate = sum(self._detect) / max(1, len(self._detect))
        d, s, dists = _features(hand)
        self.last_d = d
        self.last_s = s
        self.last_thumb = min(dists.values())
        self._update_touch(dists, d, now)

        raw = classify_pose(d, s, min(dists.values()), self.th,
                            spread_enabled=bool(self.spread_gate()))
        if raw != self._cand:
            self._cand = raw
            self._cand_at = now
            return
        if raw == self.pose:
            if raw == "fist" and self._fist_closed_at:
                self.charge = clamp((now - self._fist_closed_at) / B.FIST_HOLD_FULL)
            return
        if now - self._cand_at < self.th.stable_s:
            return
        self._transition(raw, now, d, s)

    def _on_unavailable(self, now: float) -> None:
        if self.present:
            self.present = False
        self._detect.append(0)
        self.detection_rate = sum(self._detect) / max(1, len(self._detect))
        if self._unavailable_since <= 0.0:
            self._unavailable_since = now
        if self.pose in ("fist", "spread", "pinch", "open", "together"):
            self._neutralize()
        self._skip_next_domain = True
        # 短暂掉帧不打断结印候选；真正丢失超过宽限才清空。
        if now - self._unavailable_since >= self.th.touch_lost_grace_s:
            self._touch_cand = None
            self._touch_frames = 0
            self._last_fired_target = None

    def _neutralize(self) -> None:
        self.pose = "neutral"
        self._cand = "neutral"
        self._fist_closed_at = 0.0
        self.charge = 0.0

    # ---------------------------------------------------------- 状态迁移
    def _transition(self, new: str, now: float, d: float, s: float) -> None:
        old = self.pose
        first_domain_gate = self._skip_next_domain
        self._skip_next_domain = False
        if old == "fist" and self._fist_closed_at:
            self._finish_fist(now, d)
        if new == "fist":
            self._fist_closed_at = now
            self._fist_min_d = d
            self.charge = 0.0
        elif new == "together":
            # 结阵：从任意姿态进入"五指并拢伸直"。
            # 首次识别/手部恢复后的第一次迁移、出剑抑制窗内不触发。
            if first_domain_gate:
                self.on_hint("先张开手，再并拢一次即可结阵")
            elif now < self._domain_suppress_until:
                self.on_hint("出剑后稍等，再并拢一次")
            else:
                q = self._together_quality(d, s)
                self.last_quality = q
                self.last_event = f"五指并拢 · 质量 {q * 100:.0f}"
                self.on_together_enter(q)
        elif new == "spread":
            # 张开：若剑域已展开，由页面决定是否引爆
            if not first_domain_gate and now >= self._domain_suppress_until:
                self.on_spread_start()
        self.pose = new

    def _together_quality(self, d: float, s: float) -> float:
        """结阵质量：并得越紧、手伸得越直，质量越高。"""
        thr = self.th.skill_together_thr
        span = max(0.04, thr - self.th.together_ref)
        tight = clamp((thr - s) / span)
        extension = clamp((d - self.th.closed_thr) / self.th.fist_span)
        return clamp(0.55 * tight + 0.30 * extension + 0.15 * self.detection_rate)

    def _finish_fist(self, now: float, d: float) -> None:
        hold = max(0.0, now - self._fist_closed_at)
        self._fist_closed_at = 0.0
        self.charge = 0.0
        amp = clamp((d - self._fist_min_d) / self.th.fist_span)
        hold_ratio = clamp(hold / B.FIST_HOLD_FULL)
        if self._has_released:
            cycle = max(0.2, now - self._last_fist_release)
        else:
            cycle = 3.0
        rhythm = clamp(1.0 - abs(cycle - 3.0) / 3.5)
        q = 0.40 * amp + 0.25 * hold_ratio + 0.20 * rhythm + 0.15 * self.detection_rate
        q = clamp(q)
        self._last_fist_release = now
        self._has_released = True
        # 出剑后短暂抑制剑域：避免"握拳后的自然张开"被误判成结阵/引爆
        self._domain_suppress_until = now + 1.0
        self.last_quality = q
        self.last_event = f"出剑 · 质量 {q * 100:.0f}"
        self.on_fist(q, hold)

    # ---------------------------------------------------------- 结印
    def _update_touch(self, dists: Dict[str, float], d: float, now: float) -> None:
        if self.pose == "fist":
            return
        qte_active, expected = self.seal_context()
        # 有明确期望手指时，优先检查它，避免最近目标在多指间抖动。
        target = min(dists, key=dists.get)
        if expected in dists and dists[expected] <= self.th.pinch_thr:
            target = expected
        value = dists[target]
        if value > self.th.pinch_thr or d < self.th.mid_thr:
            self._touch_cand = None
            self._touch_frames = 0
            return
        if target != self._touch_cand:
            self._touch_cand = target
            self._touch_frames = 1
        else:
            self._touch_frames += 1
        if target == self._last_fired_target:
            return

        strong = value <= self.th.pinch_thr * self.th.strong_touch_ratio
        if qte_active:
            required = 1 if strong else max(1, self.th.border_touch_frames)
        elif expected == "index":
            # 普通游戏第一次食指：防止摆掌/换手时误启动结印。
            required = max(1, self.th.first_seal_frames)
        else:
            # 已经进入结印序列：强触碰立即生效，边缘触碰 2 帧。
            required = 1 if strong else max(1, self.th.border_touch_frames)

        if self._touch_frames >= required:
            q = clamp(0.55 + 0.45 * clamp(1.0 - value / max(1e-6, self.th.pinch_thr)))
            self.last_quality = q
            self.last_event = f"剑印 · {B.SEAL_LABELS.get(target, '')}"
            self._last_fired_target = target
            self._touch_cand = None
            self._touch_frames = 0
            self.on_seal(target, q)
