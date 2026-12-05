"""测试辅助：合成手部关键点与手动时钟。"""
from __future__ import annotations

from app.landmarks import HandLandmarks, Landmark


def make_hand(points: dict) -> HandLandmarks:
    """由「索引→(x,y)」字典构建完整 21 点手（缺失点用掌心附近点补齐）。"""
    ordered = []
    for i in range(21):
        if i in points:
            x, y = points[i]
        else:
            x, y = 0.5, 0.5
        ordered.append(Landmark(x, y, 0.0, 1.0))
    return HandLandmarks(points=ordered)


def build_hand(tip_extension: float = 0.25, tip_spread: float = 0.30) -> HandLandmarks:
    """参数化合成手：tip_extension 控制指尖-掌心径向距离，tip_spread 控制指尖横向分散。

    掌心锚点固定，指尖相对实际掌心中心放置；中间关节线性插值填充
    （仅指尖与掌心锚点参与特征计算）。
    """
    palm = {
        0: (0.50, 0.88),   # 手腕
        5: (0.40, 0.62),   # 食指 MCP
        9: (0.50, 0.60),   # 中指 MCP
        13: (0.60, 0.62),  # 无名指 MCP
        17: (0.70, 0.66),  # 小指 MCP
    }
    cx = sum(p[0] for p in palm.values()) / 5
    cy = sum(p[1] for p in palm.values()) / 5
    tips = {
        4: (cx - tip_spread, cy - tip_extension * 0.6),        # 拇指尖
        8: (cx - tip_spread * 0.4, cy - tip_extension),        # 食指尖
        12: (cx, cy - tip_extension * 1.15),                   # 中指尖
        16: (cx + tip_spread * 0.4, cy - tip_extension),       # 无名指尖
        20: (cx + tip_spread, cy - tip_extension * 0.8),       # 小指尖
    }

    def mid(a, b, t):
        return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

    pts = dict(palm)
    pts.update(tips)
    pts[1] = mid(palm[0], tips[4], 0.3)
    pts[2] = mid(palm[0], tips[4], 0.6)
    pts[3] = mid(palm[0], tips[4], 0.8)
    pts[6] = mid(palm[5], tips[8], 0.5)
    pts[7] = mid(palm[5], tips[8], 0.8)
    pts[10] = mid(palm[9], tips[12], 0.5)
    pts[11] = mid(palm[9], tips[12], 0.8)
    pts[14] = mid(palm[13], tips[16], 0.5)
    pts[15] = mid(palm[13], tips[16], 0.8)
    pts[18] = mid(palm[17], tips[20], 0.5)
    pts[19] = mid(palm[17], tips[20], 0.8)
    return make_hand(pts)


def hand_with_scale(scale: float, center=(0.5, 0.5)) -> HandLandmarks:
    """构建掌心尺度（手腕-中指MCP距离）可控的合成手，用于摆放引导测试。"""
    cx, cy = center
    pts = {
        0: (cx, cy + scale / 2),   # 手腕
        9: (cx, cy - scale / 2),   # 中指 MCP
        1: (cx - 0.05, cy - 0.03), 2: (cx - 0.06, cy - 0.05),
        3: (cx - 0.07, cy - 0.06), 4: (cx - 0.08, cy - 0.07),
        5: (cx - 0.04, cy + 0.02), 6: (cx - 0.05, cy - 0.02),
        7: (cx - 0.06, cy - 0.04), 8: (cx - 0.07, cy - 0.05),
        10: (cx, cy - 0.04), 11: (cx, cy - 0.06), 12: (cx, cy - 0.07),
        13: (cx + 0.04, cy + 0.02), 14: (cx + 0.05, cy - 0.02),
        15: (cx + 0.06, cy - 0.04), 16: (cx + 0.07, cy - 0.05),
        17: (cx + 0.06, cy + 0.03), 18: (cx + 0.07, cy + 0.01),
        19: (cx + 0.08, cy - 0.02), 20: (cx + 0.09, cy - 0.03),
    }
    return make_hand(pts)


class ManualClock:
    """可手动推进的时钟，用于确定性测试。"""

    def __init__(self, t: float = 0.0):
        self.t = t

    def __call__(self) -> float:
        return self.t

    def advance(self, dt: float) -> None:
        self.t += dt
