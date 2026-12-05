"""摄像头采集（需求文档 11.1）。

`Camera` 为纯 OpenCV 采集封装（后端自动回退），
`CameraWorker` 为 PySide6 后台采集线程。
"""
from __future__ import annotations

import time
from typing import List, Optional, Tuple

import cv2


class CameraError(Exception):
    """摄像头打开失败，message 为面向用户的提示。"""


class Camera:
    """OpenCV 摄像头封装。"""

    def __init__(
        self,
        index: int = 0,
        width: int = 1280,
        height: int = 720,
        mirror: bool = True,
    ):
        self.index = index
        self.width = width
        self.height = height
        self.mirror = mirror
        self.cap: Optional[cv2.VideoCapture] = None
        self._fps_since = time.monotonic()
        self._frames = 0
        self._fps = 0.0

    def open(self) -> None:
        """打开摄像头，Windows 下后端自动回退（DSHOW → MSMF）。"""
        backends: List[Tuple[str, int]] = [
            ("DSHOW", cv2.CAP_DSHOW),
            ("MSMF", cv2.CAP_MSMF),
        ]
        for name, backend in backends:
            cap = cv2.VideoCapture(self.index, backend)
            if cap.isOpened():
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                self.cap = cap
                self._reset_fps()
                self._warmup()
                return
            cap.release()
        self._raise_open_error()

    def _warmup(self, n: int = 5) -> None:
        """丢弃前几帧，帮助部分摄像头完成启动（避免首帧黑屏/空帧）。"""
        for _ in range(n):
            ok, _ = self.cap.read()
            if not ok:
                break

    def _raise_open_error(self) -> None:
        # 尝试区分常见失败原因
        probe = cv2.VideoCapture(self.index)
        if probe.isOpened():
            probe.release()
            raise CameraError("摄像头打开失败，请检查设备连接。")
        probe.release()
        if self.index > 0:
            raise CameraError(
                f"未检测到编号为 {self.index} 的摄像头，请检查设备连接或选择其他编号。"
            )
        raise CameraError("未检测到摄像头，或摄像头被其他程序占用/权限不足。请检查设备连接。")

    def read(self):
        """读取一帧（已镜像），失败返回 None。"""
        if self.cap is None:
            return None
        ok, frame = self.cap.read()
        if not ok or frame is None:
            return None
        if self.mirror:
            frame = cv2.flip(frame, 1)
        self._tick_fps()
        return frame

    def _reset_fps(self) -> None:
        self._fps_since = time.monotonic()
        self._frames = 0
        self._fps = 0.0

    def _tick_fps(self) -> None:
        self._frames += 1
        now = time.monotonic()
        dt = now - self._fps_since
        if dt >= 1.0:
            self._fps = self._frames / dt
            self._frames = 0
            self._fps_since = now

    @property
    def fps(self) -> float:
        return self._fps

    def release(self) -> None:
        if self.cap is not None:
            self.cap.release()
            self.cap = None


def list_cameras(max_index: int = 5) -> List[int]:
    """探测当前可用的摄像头编号（用于失败时提示）。"""
    available: List[int] = []
    for i in range(max_index + 1):
        cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
        if cap.isOpened():
            available.append(i)
        cap.release()
    return available
