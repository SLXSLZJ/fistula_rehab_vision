"""MediaPipe Hands 关键点索引常量与数据结构。

MediaPipe Hands 单手输出 21 个关键点，索引约定如下（需求文档 11.3）：

| 索引 | 部位 |
|---|---|
| 0 | 手腕 |
| 1-4 | 拇指（CMC/MCP/IP/指尖） |
| 5-8 | 食指（MCP/PIP/DIP/指尖） |
| 9-12 | 中指 |
| 13-16 | 无名指 |
| 17-20 | 小指 |
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import List

NUM_LANDMARKS = 21

# 关键点索引
WRIST = 0

THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP = 1, 2, 3, 4
INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP = 5, 6, 7, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP = 9, 10, 11, 12
RING_MCP, RING_PIP, RING_DIP, RING_TIP = 13, 14, 15, 16
PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP = 17, 18, 19, 20

FINGERTIPS = (THUMB_TIP, INDEX_TIP, MIDDLE_TIP, RING_TIP, PINKY_TIP)
MCP_JOINTS = (INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP)
# 掌心锚点：手腕 + 四指掌指关节（需求文档 11.6.1 的 PalmCenter 公式）
PALM_ANCHORS = (WRIST, INDEX_MCP, MIDDLE_MCP, RING_MCP, PINKY_MCP)


@dataclass
class Landmark:
    """归一化关键点坐标（x/y 为 0~1 的归一化值，z 相对深度）。"""
    x: float
    y: float
    z: float = 0.0
    visibility: float = 1.0


@dataclass
class HandLandmarks:
    """一帧内单只手的全部关键点。"""
    points: List[Landmark] = field(default_factory=list)
    handedness: str = ""  # MediaPipe 视角下的 "Left"/"Right"
    handedness_score: float = 0.0

    def __len__(self) -> int:
        return len(self.points)

    @property
    def complete(self) -> bool:
        """是否完整输出 21 个关键点。"""
        return len(self.points) == NUM_LANDMARKS

    def point(self, idx: int) -> Landmark:
        return self.points[idx]
