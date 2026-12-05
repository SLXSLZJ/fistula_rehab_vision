"""实时处理管线与后台采集线程。

职责划分（性能需求 12.1）：
- `TrackingWorker`（后台线程）：摄像头读取 + MediaPipe 关键点 + 图像质量评估，
  通过信号把 `(帧, 手部关键点, 质量结果)` 交给 GUI 主线程。
- `Pipeline`（纯逻辑，主线程调用）：动作状态机推进、状态汇总、骨架绘制。
  训练与标定两种模式共用同一个 TrackingWorker，仅主线程消费方式不同。
"""
from __future__ import annotations

import time
from typing import Optional

import cv2
import mediapipe as mp

from .features import hand_bbox
from .hand_pose_guide import HandPoseGuide
from .image_quality import ImageQualityResult
from .landmarks import HandLandmarks

HAND_CONNECTIONS = mp.solutions.hands.HAND_CONNECTIONS


def draw_hand_overlay(frame, hand: Optional[HandLandmarks], state: str = ""):
    """在 BGR 帧上绘制手部骨架（不含中文文本，中文由 GUI 组件显示）。"""
    if hand is None:
        return frame
    h, w = frame.shape[:2]
    for a, b in HAND_CONNECTIONS:
        pa, pb = hand.point(a), hand.point(b)
        cv2.line(frame, (int(pa.x * w), int(pa.y * h)),
                 (int(pb.x * w), int(pb.y * h)), (0, 200, 0), 2)
    for p in hand.points:
        cv2.circle(frame, (int(p.x * w), int(p.y * h)), 4, (0, 0, 255), -1)
    if state:
        cv2.putText(frame, state, (20, 40), cv2.FONT_HERSHEY_SIMPLEX,
                    1.0, (255, 255, 0), 2, cv2.LINE_AA)
    return frame


def draw_pose_guide(frame, hand: Optional[HandLandmarks], guide=None):
    """在 BGR 帧上绘制居中参考框与手部包围盒（不含中文）。"""
    h, w = frame.shape[:2]
    margin = 0.08
    cv2.rectangle(
        frame,
        (int(margin * w), int(margin * h)),
        (int((1 - margin) * w), int((1 - margin) * h)),
        (110, 110, 130),
        1,
    )
    if guide is None:
        return frame
    ok = bool(getattr(guide, "ok", False))
    color = (0, 200, 0) if ok else (0, 165, 255)  # 绿=位置良好，橙=需调整
    if hand is not None:
        min_x, min_y, max_x, max_y = hand_bbox(hand)
        cv2.rectangle(
            frame,
            (int(min_x * w), int(min_y * h)),
            (int(max_x * w), int(max_y * h)),
            color,
            2,
        )
    return frame


class Pipeline:
    """训练模式下的逐帧处理逻辑（不含摄像头/MediaPipe，可离线回放测试）。"""

    def __init__(self, exercise, config: dict):
        self.exercise = exercise
        self.guide = HandPoseGuide(config)
        # 识别统计
        self.total_frames = 0
        self.detection_frames = 0
        self.lost_tracking_count = 0
        self._hand_was_present = False
        self._conf_sum = 0.0
        self._conf_count = 0

    @property
    def detection_success_rate(self) -> float:
        return (self.detection_frames / self.total_frames) if self.total_frames else 0.0

    @property
    def average_confidence(self) -> float:
        return (self._conf_sum / self._conf_count) if self._conf_count else 0.0

    def on_frame(self, frame, hand: Optional[HandLandmarks], quality: ImageQualityResult):
        """处理一帧，返回 (带骨架帧, 状态字典)。"""
        self.total_frames += 1
        guide = self.guide.assess(hand)
        hand_present = hand is not None and hand.complete

        if hand_present:
            self.detection_frames += 1
            vis = [p.visibility for p in hand.points]
            self._conf_sum += sum(vis)
            self._conf_count += len(vis)
        if self._hand_was_present and not hand_present:
            self.lost_tracking_count += 1
        self._hand_was_present = hand_present

        feature = self.exercise.feature_value(hand) if hand_present else None

        # 计数策略：质量差 / 无完整手 → 冻结复位；否则正常推进
        if hand_present and quality.ok:
            self.exercise.process(hand)
        else:
            self.exercise.process(None)

        snap = self.exercise.snapshot()
        paused = (not hand_present) or (not quality.ok) or snap["frozen"]

        # 提示优先级：图像质量 > 手部丢失 > 动作引导 > 动作质量 > 摆放
        hint = ""
        if quality.issues:
            hint = quality.issues[0]
        elif not hand_present:
            hint = "未检测到完整手部，请将整只手放入画面中央。"
        elif snap["state_hint"]:
            hint = snap["state_hint"]
        elif snap["hint"]:
            hint = snap["hint"]
        elif guide.hints:
            hint = guide.hints[0]

        status = {
            "state": snap["state"],
            "valid_count": snap["valid_count"],
            "invalid_count": snap["invalid_count"],
            "completion_rate": snap["completion_rate"],
            "average_hold_time": snap["average_hold_time"],
            "hint": hint,
            "paused": paused,
            "frozen": snap["frozen"],
            "hand_present": hand_present,
            "feature": round(feature, 3) if feature is not None else None,
            "image_quality": {"ok": quality.ok, "score": quality.score, "issues": quality.issues},
            "guide": {
                "ok": guide.ok,
                "distance_level": guide.distance_level,
                "in_frame": guide.in_frame,
                "centered": guide.centered,
                "hints": guide.hints,
            },
            "detection_success_rate": round(self.detection_success_rate, 4),
            "average_confidence": round(self.average_confidence, 4),
        }
        annotated = self.draw(frame, hand, snap["state"], guide)
        return annotated, status

    def draw(self, frame, hand: Optional[HandLandmarks], state: str, guide=None):
        annotated = draw_hand_overlay(frame, hand, state)
        return draw_pose_guide(annotated, hand, guide)


# PySide6 后台采集线程
try:
    from PySide6.QtCore import QThread, Signal

    from .camera import Camera, CameraError
    from .hand_tracker import HandTracker
    from .image_quality import ImageQualityAssessor

    class TrackingWorker(QThread):
        frame_ready = Signal(object, object, object)  # (frame_bgr, hand, quality)
        ready = Signal()                              # 摄像头成功打开
        error = Signal(str)

        def __init__(self, camera: Camera, hand_tracker: HandTracker,
                     image_quality: ImageQualityAssessor, parent=None):
            super().__init__(parent)
            self.camera = camera
            self.hand_tracker = hand_tracker
            self.image_quality = image_quality
            self._running = False

        def run(self) -> None:  # noqa: D102
            self._running = True
            try:
                self.camera.open()
            except CameraError as e:
                self.error.emit(str(e))
                return
            self.ready.emit()
            last_frame = time.monotonic()
            while self._running:
                frame = self.camera.read()
                if frame is not None:
                    last_frame = time.monotonic()
                    quality = self.image_quality.assess(frame)
                    hand = self.hand_tracker.detect(frame)
                    self.frame_ready.emit(frame, hand, quality)
                else:
                    self.msleep(5)
                    # 打开成功但 3 秒仍无画面 → 提示占用/异常
                    if time.monotonic() - last_frame > 3.0:
                        self.error.emit(
                            "摄像头已打开，但无法获取画面，可能被其他程序占用。"
                            "请关闭其他使用摄像头的程序后重试。"
                        )
                        break
            self.camera.release()
            self.hand_tracker.close()

        def stop(self) -> None:
            self._running = False

except ImportError:  # pragma: no cover
    pass
