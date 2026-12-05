"""MediaPipe Hands 手部关键点识别（需求文档 11.3）。

封装 mp.solutions.hands（锁定 0.10.x 旧 API），输出单手 21 点，
并做轻量关键点平滑。
"""
from __future__ import annotations

from typing import Optional

import cv2
import mediapipe as mp

from .landmarks import NUM_LANDMARKS, HandLandmarks, Landmark


class HandTracker:
    def __init__(self, config: dict):
        cfg = config.get("mediapipe", {})
        self.max_num_hands = int(cfg.get("max_num_hands", 1))
        self.min_detection_confidence = float(cfg.get("min_detection_confidence", 0.6))
        self.min_tracking_confidence = float(cfg.get("min_tracking_confidence", 0.6))

        self.mp_hands = mp.solutions.hands
        self._hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=self.max_num_hands,
            min_detection_confidence=self.min_detection_confidence,
            min_tracking_confidence=self.min_tracking_confidence,
        )
        self._prev: Optional[HandLandmarks] = None

    def detect(self, frame_bgr) -> Optional[HandLandmarks]:
        """检测单只手，返回关键点；未检测到返回 None。"""
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        result = self._hands.process(rgb)

        if not result.multi_hand_landmarks:
            self._prev = None
            return None

        lm = result.multi_hand_landmarks[0]
        handedness = ""
        score = 0.0
        if result.multi_handedness:
            cls = result.multi_handedness[0].classification[0]
            handedness = cls.label
            score = float(cls.score)

        points = [Landmark(p.x, p.y, p.z, p.visibility) for p in lm.landmark]
        hand = HandLandmarks(points=points, handedness=handedness, handedness_score=score)
        hand = self._smooth(hand)
        self._prev = hand
        return hand

    def _smooth(self, hand: HandLandmarks) -> HandLandmarks:
        """EMA 平滑，降低逐帧抖动。"""
        if self._prev is None or len(self._prev) != NUM_LANDMARKS:
            return hand
        alpha = 0.5
        smoothed = []
        for i, p in enumerate(hand.points):
            q = self._prev.points[i]
            smoothed.append(Landmark(
                x=alpha * p.x + (1 - alpha) * q.x,
                y=alpha * p.y + (1 - alpha) * q.y,
                z=alpha * p.z + (1 - alpha) * q.z,
                visibility=p.visibility,
            ))
        return HandLandmarks(points=smoothed, handedness=hand.handedness,
                             handedness_score=hand.handedness_score)

    def close(self) -> None:
        self._hands.close()
