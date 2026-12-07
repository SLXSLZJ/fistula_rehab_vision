"""《掌中剑域》渲染层。

全部使用 QPainter 矢量绘制：背景、光核手印、飞剑、敌人、剑域、剑印、粒子、
HUD 与各界面。不依赖任何外部图片素材，保证课程设计演示版零素材风险。
"""
from __future__ import annotations

import math
import random
from typing import Dict, List, Optional, Tuple

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QBrush,
    QFont,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
    QRadialGradient,
)

from . import balance as B
from .mathutil import clamp, ease_out_cubic
from .upgrades import RARITY_LABEL

# ------------------------------------------------------------------ 配色
COL_BG = QColor("#070B14")
COL_BG2 = QColor("#121A2E")
COL_INK = QColor("#1B2439")
COL_GOLD = QColor("#F2C879")
COL_GOLD_LIGHT = QColor("#FFE9B8")
COL_GOLD_DIM = QColor("#8A6E3E")
COL_CYAN = QColor("#5FE3D4")
COL_VIOLET = QColor("#B99CFF")
COL_RED = QColor("#FF6B7A")
COL_RED_SEAL = QColor("#B84A4A")
COL_TEXT = QColor("#EEF2FA")
COL_DIM = QColor("#99A6C4")
COL_FAINT = QColor("#66718C")
COL_PANEL = QColor("#0B1322")
COL_PANEL_BORDER = QColor("#56688E")
COL_ENEMY = QColor("#151C2E")
COL_ENEMY_EDGE = QColor("#6B4BA8")
COL_SHELL_EDGE = QColor("#5C9FC4")
COL_CHARGER_EDGE = QColor("#D86B8A")

FAMILY_BODY = "Microsoft YaHei"
FAMILY_DISPLAY = "STKaiti"
FAMILY_HEADING = "STZhongsong"
FAMILY_NUMBER = "Bahnschrift"

RARITY_COLOR = {
    "common": QColor("#9FB0CC"),
    "rare": QColor("#57E2D8"),
    "epic": QColor("#FFC65C"),
}

# 界面按钮矩形（page 用于点击命中测试）
TITLE_BUTTONS = {
    "history": QRectF(88, 34, 132, 42),
    "camera": QRectF(430, 480, 420, 60),
    "endless": QRectF(430, 552, 420, 60),
    "settings": QRectF(1164, 34, 54, 54),
}
ARCHETYPE_BUTTONS = {
    "lightning": QRectF(120, 196, 320, 340),
    "poison": QRectF(480, 196, 320, 340),
    "tide": QRectF(840, 196, 320, 340),
    "back": QRectF(540, 610, 200, 42),
}
SETTINGS_BUTTONS = {
    "keyboard": QRectF(284, 328, 430, 54),
    "camera_preview": QRectF(760, 264, 236, 52),
    "diff_rehab": QRectF(700, 162, 94, 30),
    "diff_array": QRectF(800, 162, 94, 30),
    "diff_guardian": QRectF(900, 162, 96, 30),
    "back": QRectF(806, 600, 190, 42),
}
HUD_PAUSE_BUTTON = QRectF(1200, 24, 48, 38)
PAUSE_BUTTONS = {
    "resume": QRectF(370, 440, 540, 54),
    "restart": QRectF(370, 508, 260, 46),
    "title": QRectF(650, 508, 260, 46),
}
RESULT_BUTTONS = {
    "again": QRectF(358, 586, 260, 56),
    "title": QRectF(662, 586, 260, 56),
}
CARD_RECTS = [
    QRectF(130, 186, 320, 400),
    QRectF(480, 186, 320, 400),
    QRectF(830, 186, 320, 400),
]

# 手部关键点连线（与 MediaPipe Hands 一致，避免渲染层引入 mediapipe）
HAND_CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
)


def _lerp_point(a: Tuple[float, float], b: Tuple[float, float], t: float) -> Tuple[float, float]:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


# 手印模板（单位坐标，掌心中心为原点，手指朝上 y<0）
HAND_TEMPLATE = (
    (0.00, 0.78),                                      # 0 腕
    (-0.42, 0.52), (-0.56, 0.30), (-0.63, 0.12), (-0.70, -0.04),   # 1-4 拇指
    (-0.22, 0.10), (-0.27, -0.18), (-0.29, -0.38), (-0.30, -0.54),  # 5-8 食指
    (0.02, 0.06), (0.00, -0.24), (0.00, -0.45), (0.00, -0.64),      # 9-12 中指
    (0.24, 0.10), (0.30, -0.19), (0.33, -0.38), (0.34, -0.56),      # 13-16 无名指
    (0.44, 0.20), (0.51, -0.05), (0.55, -0.22), (0.57, -0.38),      # 17-20 小指
)


class GameRenderer:
    """无状态渲染器（只带缓存）。"""

    def __init__(self):
        self._bg: Optional[QPixmap] = None
        self._grain: Optional[QPixmap] = None
        self._glow_cache: Dict[Tuple[str, int], QPixmap] = {}
        self._fonts: Dict[Tuple[int, bool, str, float], QFont] = {}
        self._icons: Dict[Tuple[str, str, int], QPixmap] = {}
        rng = random.Random(11)
        self._dust = [
            (rng.uniform(0, B.WORLD_W), rng.uniform(0, B.WORLD_H),
             rng.uniform(3.0, 11.0), rng.uniform(0.7, 1.8),
             rng.uniform(0, math.tau),
             "#F2C879" if rng.random() < 0.6 else "#5FE3D4")
            for _ in range(30)
        ]

    # -------------------------------------------------------------- 通用
    def _font(self, size: int, bold: bool = False, family: str = "body",
              spacing: float = 0.0) -> QFont:
        key = (size, bold, family, round(spacing, 1))
        f = self._fonts.get(key)
        if f is None:
            fam = {
                "body": FAMILY_BODY, "display": FAMILY_DISPLAY,
                "heading": FAMILY_HEADING, "number": FAMILY_NUMBER,
            }.get(family, FAMILY_BODY)
            f = QFont(fam)
            f.setPixelSize(max(7, size))
            f.setBold(bold)
            f.setStyleStrategy(QFont.PreferAntialias)
            if abs(spacing) > 0.05:
                f.setLetterSpacing(QFont.AbsoluteSpacing, spacing)
            self._fonts[key] = f
        return f

    def _glow(self, color: QColor, radius: int) -> QPixmap:
        key = (color.name(), radius)
        pm = self._glow_cache.get(key)
        if pm is not None:
            return pm
        size = max(4, radius * 2)
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.Antialiasing, True)
        grad = QRadialGradient(size / 2.0, size / 2.0, size / 2.0)
        c = QColor(color)
        grad.setColorAt(0.0, QColor(c.red(), c.green(), c.blue(), 170))
        grad.setColorAt(0.45, QColor(c.red(), c.green(), c.blue(), 70))
        grad.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 0))
        painter.setBrush(QBrush(grad))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(0, 0, size, size)
        painter.end()
        self._glow_cache[key] = pm
        return pm

    def _text(self, painter: QPainter, text: str, x: float, y: float, size: int,
              color: QColor, bold: bool = False, align: str = "left",
              family: str = "body", spacing: float = 0.0) -> None:
        painter.setFont(self._font(size, bold, family, spacing))
        painter.setPen(QPen(color))
        if align == "center":
            painter.drawText(QRectF(x - 600, y - size * 1.4, 1200, size * 2.4),
                             int(Qt.AlignCenter), text)
        elif align == "right":
            painter.drawText(QRectF(x - 600, y - size * 1.4, 600, size * 2.4),
                             int(Qt.AlignRight | Qt.AlignVCenter), text)
        else:
            painter.drawText(QRectF(x, y - size * 1.4, 1200, size * 2.4),
                             int(Qt.AlignLeft | Qt.AlignVCenter), text)

    def _gradient_text(self, painter: QPainter, text: str, x: float, y: float,
                       size: int, family: str, colors: Tuple[str, ...],
                       align: str = "center", spacing: float = 0.0,
                       shadow: bool = True) -> None:
        path = QPainterPath()
        path.addText(0.0, 0.0, self._font(size, True, family, spacing), text)
        bounds = path.boundingRect()
        if align == "center":
            dx = -bounds.center().x()
        elif align == "right":
            dx = -bounds.right()
        else:
            dx = -bounds.left()
        if shadow:
            painter.save()
            painter.translate(x + dx + 2, y + 4)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor(0, 0, 0, 150)))
            painter.drawPath(path)
            painter.restore()
        grad = QLinearGradient(bounds.left(), bounds.top(), bounds.right(), bounds.bottom())
        count = max(1, len(colors) - 1)
        for i, col in enumerate(colors):
            grad.setColorAt(i / count, QColor(col))
        painter.save()
        painter.translate(x + dx, y)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawPath(path)
        painter.restore()

    def _panel(self, painter: QPainter, rect: QRectF, radius: float = 18,
               fill: Optional[QColor] = None, border: Optional[QColor] = None,
               shadow: bool = True, marks: bool = True) -> None:
        if shadow:
            painter.setPen(Qt.NoPen)
            for spread, alpha in ((14, 16), (9, 22), (4, 30)):
                painter.setBrush(QBrush(QColor(0, 0, 0, alpha)))
                painter.drawRoundedRect(rect.adjusted(-spread, -spread, spread, spread),
                                        radius + spread, radius + spread)
        painter.setBrush(QBrush(fill or QColor(10, 17, 30, 238)))
        painter.setPen(QPen(border or QColor(86, 104, 142, 110), 1.2))
        painter.drawRoundedRect(rect, radius, radius)
        # 顶部细高光
        top = QLinearGradient(rect.left(), 0, rect.right(), 0)
        top.setColorAt(0.0, QColor(255, 233, 184, 0))
        top.setColorAt(0.5, QColor(255, 233, 184, 70))
        top.setColorAt(1.0, QColor(255, 233, 184, 0))
        painter.setPen(QPen(QBrush(top), 1.0))
        painter.drawLine(QPointF(rect.left() + radius, rect.top() + 1),
                         QPointF(rect.right() - radius, rect.top() + 1))
        if marks:
            self._corner_marks(painter, rect)

    def _corner_marks(self, painter: QPainter, rect: QRectF, color: Optional[QColor] = None,
                      length: float = 14.0, inset: float = 9.0) -> None:
        c = QColor(color or COL_GOLD)
        c.setAlpha(110)
        painter.setPen(QPen(c, 1.2))
        left, right = rect.left() + inset, rect.right() - inset
        top, bottom = rect.top() + inset, rect.bottom() - inset
        for x, y, sx, sy in (
            (left, top, 1, 1), (right, top, -1, 1),
            (left, bottom, 1, -1), (right, bottom, -1, -1),
        ):
            painter.drawLine(QPointF(x, y), QPointF(x + sx * length, y))
            painter.drawLine(QPointF(x, y), QPointF(x, y + sy * length))

    def _section_label(self, painter: QPainter, text: str, x: float, y: float,
                       color: Optional[QColor] = None, align: str = "left") -> None:
        self._text(painter, text, x, y, 11, color or COL_GOLD, False, align,
                   family="body", spacing=2.2)

    def _button(self, painter: QPainter, rect: QRectF, label: str,
                sub: Optional[str] = None, primary: bool = False,
                hovered: bool = False) -> None:
        r = QRectF(rect)
        if primary:
            glow = QColor(242, 200, 121, 46 if hovered else 26)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(glow))
            painter.drawRoundedRect(r.adjusted(-5, -5, 5, 5), 16, 16)
            grad = QLinearGradient(r.left(), r.top(), r.right(), r.bottom())
            grad.setColorAt(0.0, QColor("#F8DCA2" if hovered else "#F3CE8C"))
            grad.setColorAt(0.55, QColor("#E2B564"))
            grad.setColorAt(1.0, QColor("#C99743"))
            painter.setBrush(QBrush(grad))
            painter.setPen(QPen(QColor(255, 240, 200, 180), 1.2))
            painter.drawRoundedRect(r, 12, 12)
            text_color = QColor("#1A1408")
            sub_color = QColor(26, 20, 8, 165)
        else:
            painter.setBrush(QBrush(QColor(12, 20, 34, 210 if not hovered else 235)))
            painter.setPen(QPen(QColor(242, 200, 121, 170 if hovered else 90),
                                1.4 if hovered else 1.0))
            painter.drawRoundedRect(r, 12, 12)
            text_color = COL_TEXT
            sub_color = COL_DIM
        label_y = r.center().y() - (7 if sub else 0)
        self._text(painter, label, r.center().x(), label_y, 22 if primary else 18,
                   text_color, True, "center", family="heading", spacing=1.5)
        if sub:
            self._text(painter, sub, r.center().x(), r.center().y() + 17, 11,
                       sub_color, False, "center")
        # 右侧箭头（主按钮）
        if primary:
            ax = r.right() - 34
            ay = r.center().y()
            painter.setPen(QPen(text_color, 2.0))
            painter.drawLine(QPointF(ax - 5, ay - 6), QPointF(ax + 2, ay))
            painter.drawLine(QPointF(ax - 5, ay + 6), QPointF(ax + 2, ay))

    def _keycap(self, painter: QPainter, rect: QRectF, key: str) -> None:
        painter.setBrush(QBrush(QColor(20, 30, 48, 245)))
        painter.setPen(QPen(QColor("#5B6C94"), 1.0))
        painter.drawRoundedRect(rect, 6, 6)
        self._text(painter, key, rect.center().x(), rect.center().y() + 1, 11,
                   COL_GOLD, True, "center", family="number", spacing=0.5)

    def _seal(self, painter: QPainter, x: float, y: float, size: float,
              text: str, color: Optional[QColor] = None, angle: float = -5.0) -> None:
        painter.save()
        painter.translate(x, y)
        painter.rotate(angle)
        c = QColor(color or COL_RED_SEAL)
        painter.setBrush(QBrush(QColor(c.red(), c.green(), c.blue(), 210)))
        painter.setPen(QPen(QColor(255, 220, 190, 110), 1.2))
        painter.drawRoundedRect(QRectF(-size / 2, -size / 2, size, size), 5, 5)
        painter.setPen(QPen(QColor(255, 232, 215, 200), 1.0))
        painter.drawRoundedRect(QRectF(-size / 2 + 3, -size / 2 + 3, size - 6, size - 6), 3, 3)
        self._text(painter, text, 0, 1, max(11, int(size * 0.40)),
                   QColor("#FFE9D8"), True, "center", family="display")
        painter.restore()

    def _grain_pixmap(self) -> QPixmap:
        if self._grain is not None:
            return self._grain
        pm = QPixmap(B.WORLD_W, B.WORLD_H)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        rng = random.Random(23)
        for _ in range(3600):
            x, y = rng.randrange(0, B.WORLD_W), rng.randrange(0, B.WORLD_H)
            a = rng.randrange(3, 11)
            p.setPen(QPen(QColor(230, 235, 250, a)))
            p.drawPoint(x, y)
        p.end()
        self._grain = pm
        return pm

    def _draw_atmosphere(self, painter: QPainter, page) -> None:
        t = page.anim_t
        for x, y, speed, size, phase, color in self._dust:
            yy = (y - t * speed) % (B.WORLD_H + 40) - 20
            xx = x + math.sin(t * 0.35 + phase) * 12.0
            c = QColor(color)
            c.setAlpha(int(24 + 20 * (0.5 + 0.5 * math.sin(t * 0.8 + phase))))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(c))
            painter.drawEllipse(QPointF(xx, yy), size, size)
        painter.drawPixmap(0, 0, self._grain_pixmap())

    # -------------------------------------------------------------- 背景
    def _background(self) -> QPixmap:
        if self._bg is not None:
            return self._bg
        pm = QPixmap(B.WORLD_W, B.WORLD_H)
        pm.fill(COL_BG)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        cx, cy = B.CORE_X, B.CORE_Y

        grad = QRadialGradient(cx, cy, 760)
        grad.setColorAt(0.0, QColor("#1B2743"))
        grad.setColorAt(0.45, QColor("#0F1728"))
        grad.setColorAt(1.0, QColor("#05080F"))
        p.fillRect(0, 0, B.WORLD_W, B.WORLD_H, QBrush(grad))

        # 水墨云团
        clouds = (
            (170, 130, 260, "#24345C", 26), (1080, 160, 300, "#2C2246", 24),
            (250, 620, 330, "#1D2B4B", 22), (1050, 600, 260, "#2A2340", 20),
            (640, 720, 400, "#16213A", 18), (640, 40, 360, "#1C2844", 20),
        )
        for x, y, r, color, alpha in clouds:
            g = QRadialGradient(x, y, r)
            c = QColor(color)
            g.setColorAt(0.0, QColor(c.red(), c.green(), c.blue(), alpha))
            g.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 0))
            p.setBrush(QBrush(g))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(x, y), r, r)

        # 道场圆环
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(70, 92, 140, 90), 1.4))
        p.drawEllipse(QPointF(cx, cy), B.ARENA_R, B.ARENA_R)
        pen = QPen(QColor(64, 84, 128, 70), 1.0)
        pen.setDashPattern([3.0, 7.0])
        p.setPen(pen)
        p.drawEllipse(QPointF(cx, cy), B.ARENA_R - 14, B.ARENA_R - 14)
        p.setPen(QPen(QColor(52, 70, 108, 50), 1.0))
        p.drawEllipse(QPointF(cx, cy), B.ARENA_R * 0.62, B.ARENA_R * 0.62)
        p.setPen(QPen(QColor(52, 70, 108, 40), 1.0))
        p.drawEllipse(QPointF(cx, cy), B.ARENA_R * 0.3, B.ARENA_R * 0.3)

        # 方位刻度
        for i in range(24):
            ang = math.tau * i / 24.0
            r1 = B.ARENA_R - 6
            r2 = B.ARENA_R + (6 if i % 3 == 0 else 3)
            p.setPen(QPen(QColor(80, 102, 150, 90 if i % 3 == 0 else 50), 1.6 if i % 3 == 0 else 1.0))
            p.drawLine(QPointF(cx + math.cos(ang) * r1, cy + math.sin(ang) * r1),
                       QPointF(cx + math.cos(ang) * r2, cy + math.sin(ang) * r2))

        # 暗角
        vig = QRadialGradient(cx, cy, 780)
        vig.setColorAt(0.0, QColor(0, 0, 0, 0))
        vig.setColorAt(0.62, QColor(0, 0, 0, 0))
        vig.setColorAt(1.0, QColor(0, 0, 0, 190))
        p.fillRect(0, 0, B.WORLD_W, B.WORLD_H, QBrush(vig))
        p.end()
        self._bg = pm
        return pm

    # -------------------------------------------------------------- 主入口
    def draw(self, painter: QPainter, page) -> None:
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.drawPixmap(0, 0, self._background())
        self._draw_atmosphere(painter, page)
        if page.state == "title":
            self._draw_title(painter, page)
            return
        if page.state == "settings":
            self._draw_settings(painter, page)
            return
        if page.state == "archetype":
            self._draw_archetype(painter, page)
            return

        world = page.world
        if world is None:
            return
        self._draw_domain(painter, world)
        self._draw_orbs(painter, world, page.anim_t)
        self._draw_enemies(painter, world, page.anim_t)
        self._draw_swords(painter, world, page.anim_t)
        self._draw_lightning(painter, world)
        self._draw_bolts(painter, world)
        self._draw_boss_bolts(painter, world, page.anim_t)
        self._draw_seals(painter, world, page.anim_t)
        self._draw_core(painter, world, page.anim_t)
        self._draw_particles(painter, world)
        self._draw_texts(painter, world)
        if page.state == "playing":
            self._draw_hud(painter, world, page)
            if world.boss_qte_active:
                self._draw_boss_qte(painter, world, page)

        if page.state == "upgrade":
            self._draw_upgrade(painter, page)
        elif page.state == "paused":
            self._draw_pause(painter, page)
        elif page.state == "result":
            self._draw_result(painter, page)
        elif getattr(page, "hand_pause", False):
            self._draw_hand_pause(painter, page)

    # -------------------------------------------------------------- 剑域
    def _draw_domain(self, painter: QPainter, world) -> None:
        d = world.domain
        if not d.active:
            return
        cx, cy = B.CORE_X, B.CORE_Y
        ratio = 1.0 - clamp(d.timer / max(0.001, d.duration))
        radius = d.radius * (0.75 + 0.25 * ease_out_cubic(min(1.0, d.age / 0.35)))
        color = COL_CYAN if d.full else QColor("#7FB8C8")
        grad = QRadialGradient(cx, cy, max(1.0, radius))
        grad.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), 26))
        grad.setColorAt(0.7, QColor(color.red(), color.green(), color.blue(), 54))
        grad.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 90))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(grad))
        painter.drawEllipse(QPointF(cx, cy), radius, radius)

        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 200), 2.0))
        painter.drawEllipse(QPointF(cx, cy), radius, radius)
        painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 120), 1.0))
        painter.drawEllipse(QPointF(cx, cy), radius * 0.72, radius * 0.72)

        # 旋转符文刻度
        ticks = 24
        for i in range(ticks):
            ang = math.tau * i / ticks + d.age * 0.55
            r1 = radius - (10 if i % 2 == 0 else 6)
            r2 = radius - 2
            painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(),
                                       150 if i % 2 == 0 else 80), 1.8 if i % 2 == 0 else 1.0))
            painter.drawLine(QPointF(cx + math.cos(ang) * r1, cy + math.sin(ang) * r1),
                             QPointF(cx + math.cos(ang) * r2, cy + math.sin(ang) * r2))

        # 域能进度
        painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 150), 3.0))
        painter.drawArc(QRectF(cx - radius - 10, cy - radius - 10,
                               (radius + 10) * 2, (radius + 10) * 2),
                        int(90 * 16), int(-360 * 16 * (1.0 - ratio)))

    # -------------------------------------------------------------- 星火
    def _draw_orbs(self, painter: QPainter, world, t: float) -> None:
        for orb in world.orbs:
            bob = math.sin(t * 4.0 + orb.phase * 6.0) * 2.0
            color = COL_VIOLET if orb.value < 3 else COL_GOLD
            painter.drawPixmap(QPointF(orb.x - 14, orb.y - 14 + bob), self._glow(color, 14))
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(color))
            painter.save()
            painter.translate(orb.x, orb.y + bob)
            painter.rotate(45)
            painter.drawRect(QRectF(-4, -4, 8, 8))
            painter.restore()

    # -------------------------------------------------------------- 敌人
    def _draw_enemies(self, painter: QPainter, world, t: float) -> None:
        for e in world.enemies:
            if e.kind == "boss":
                self._draw_boss(painter, e, t)
                continue
            if e.spawn_t > 0.0:
                alpha = clamp(1.0 - e.spawn_t / 0.55)
                painter.setPen(QPen(QColor(176, 140, 255, int(180 * (1 - alpha))), 1.2))
                painter.setBrush(Qt.NoBrush)
                painter.drawEllipse(QPointF(e.x, e.y), e.radius + 10 * alpha, e.radius + 10 * alpha)
            alpha = int(255 * clamp(1.0 - e.spawn_t / 0.55))
            body = QColor(COL_ENEMY)
            edge = QColor(COL_ENEMY_EDGE)
            if e.kind == "shell":
                edge = QColor(COL_SHELL_EDGE)
            elif e.kind == "charger":
                edge = QColor(COL_CHARGER_EDGE)
            if e.flash > 0.0:
                body = QColor("#F4F0FF")
                edge = QColor("#FFFFFF")
            body.setAlpha(alpha)
            edge.setAlpha(alpha)
            if alpha > 30:
                painter.drawPixmap(QPointF(e.x - e.radius * 2.0, e.y - e.radius * 2.0),
                                   self._glow(edge, int(e.radius * 2.0)))

            if e.kind == "shell":
                path = QPainterPath()
                for i in range(6):
                    ang = math.tau * i / 6.0 + math.pi / 6.0 + math.sin(t * 1.4 + e.phase) * 0.02
                    pt = QPointF(e.x + math.cos(ang) * e.radius, e.y + math.sin(ang) * e.radius)
                    if i == 0:
                        path.moveTo(pt)
                    else:
                        path.lineTo(pt)
                path.closeSubpath()
                painter.setBrush(QBrush(body))
                painter.setPen(QPen(edge, 2.0))
                painter.drawPath(path)
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor(edge.red(), edge.green(), edge.blue(), 110), 1.0))
                painter.drawEllipse(QPointF(e.x, e.y), e.radius * 0.55, e.radius * 0.55)
            elif e.kind == "charger":
                ang = math.atan2(e.vy, e.vx) if (e.vx or e.vy) else e.phase
                painter.save()
                painter.translate(e.x, e.y)
                painter.rotate(math.degrees(ang))
                tri = QPolygonF([QPointF(e.radius, 0), QPointF(-e.radius * 0.8, e.radius * 0.72),
                                 QPointF(-e.radius * 0.8, -e.radius * 0.72)])
                painter.setBrush(QBrush(body))
                painter.setPen(QPen(edge, 2.0))
                painter.drawPolygon(tri)
                if e.state in ("telegraph", "dash"):
                    painter.setPen(QPen(QColor(edge.red(), edge.green(), edge.blue(), 120), 1.2))
                    painter.drawLine(0, 0, e.radius * 2.2, 0)
                painter.restore()
                if e.state == "telegraph":
                    pulse = 0.5 + 0.5 * math.sin(t * 16.0)
                    painter.setPen(QPen(QColor(255, 120, 140, int(120 + 100 * pulse)), 2.0))
                    painter.setBrush(Qt.NoBrush)
                    painter.drawEllipse(QPointF(e.x, e.y), e.radius + 8 + 4 * pulse,
                                        e.radius + 8 + 4 * pulse)
            else:
                # 墨团：抖动圆形
                path = QPainterPath()
                n = 10
                for i in range(n):
                    ang = math.tau * i / n
                    r = e.radius * (1.0 + 0.10 * math.sin(t * 2.6 + e.phase * 3.0 + i * 1.7))
                    pt = QPointF(e.x + math.cos(ang) * r, e.y + math.sin(ang) * r)
                    if i == 0:
                        path.moveTo(pt)
                    else:
                        path.lineTo(pt)
                path.closeSubpath()
                painter.setBrush(QBrush(body))
                painter.setPen(QPen(edge, 1.8))
                painter.drawPath(path)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(QColor(200, 190, 255, 90)))
                painter.drawEllipse(QPointF(e.x - e.radius * 0.18, e.y - e.radius * 0.12),
                                    e.radius * 0.22, e.radius * 0.22)
                painter.setBrush(QBrush(QColor(210, 200, 255, 50)))
                painter.drawEllipse(QPointF(e.x + e.radius * 0.22, e.y + e.radius * 0.18),
                                    e.radius * 0.14, e.radius * 0.14)
            if getattr(e, "stun_t", 0.0) > 0.0:
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor(168, 231, 255, 210), 2.0))
                painter.drawEllipse(QPointF(e.x, e.y - e.radius - 8),
                                    e.radius * 0.55, 5.0)
            if getattr(e, "poison_dps", 0.0) > 0.0:
                pulse = 0.5 + 0.5 * math.sin(t * 7.0 + e.uid)
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor(127, 224, 138, int(90 + 90 * pulse)), 1.4))
                painter.drawEllipse(QPointF(e.x, e.y), e.radius + 5 + 2 * pulse,
                                    e.radius + 5 + 2 * pulse)
            if getattr(e, "wet_t", 0.0) > 0.0:
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor(102, 200, 255, 170), 1.2))
                painter.drawEllipse(QPointF(e.x, e.y + e.radius * 0.45),
                                    e.radius * 0.7, 3.0)

    def _draw_boss(self, painter: QPainter, e, t: float) -> None:
        alpha = int(255 * clamp(1.0 - e.spawn_t / 1.0))
        body = QColor("#1A1430")
        edge = QColor(COL_VIOLET)
        if e.flash > 0.0:
            body, edge = QColor("#F4F0FF"), QColor("#FFFFFF")
        body.setAlpha(alpha)
        edge.setAlpha(alpha)
        ratio = clamp(e.hp / e.max_hp)

        painter.drawPixmap(QPointF(e.x - 90, e.y - 90), self._glow(COL_VIOLET, 90))
        path = QPainterPath()
        n = 9
        for i in range(n):
            ang = math.tau * i / n + t * 0.18
            r = e.radius * (1.0 + 0.09 * math.sin(t * 1.6 + i * 1.3))
            pt = QPointF(e.x + math.cos(ang) * r, e.y + math.sin(ang) * r)
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        path.closeSubpath()
        painter.setBrush(QBrush(body))
        painter.setPen(QPen(edge, 3.0))
        painter.drawPath(path)

        # 符文环
        for i in range(12):
            ang = math.tau * i / 12.0 - t * 0.5
            r1 = e.radius + 14
            r2 = e.radius + 26 if i % 3 == 0 else e.radius + 20
            painter.setPen(QPen(QColor(edge.red(), edge.green(), edge.blue(), 140), 2.0 if i % 3 == 0 else 1.2))
            painter.drawLine(QPointF(e.x + math.cos(ang) * r1, e.y + math.sin(ang) * r1),
                             QPointF(e.x + math.cos(ang) * r2, e.y + math.sin(ang) * r2))
        # 核心眼
        painter.setBrush(QBrush(QColor(edge.red(), edge.green(), edge.blue(), 70)))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(QPointF(e.x, e.y), e.radius * 0.42, e.radius * 0.42)
        painter.setBrush(QBrush(QColor(255, 240, 255, 200)))
        painter.drawEllipse(QPointF(e.x, e.y), 5, 5)
        if e.state == "telegraph":
            painter.setPen(QPen(QColor(255, 120, 140, 160), 2.0))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(e.x, e.y), e.radius + 40, e.radius + 40)
        elif e.state == "ranged_telegraph":
            pulse = 0.5 + 0.5 * math.sin(t * 14.0)
            painter.setPen(QPen(QColor(185, 156, 255, int(120 + 80 * pulse)), 2.0))
            painter.setBrush(Qt.NoBrush)
            painter.drawEllipse(QPointF(e.x, e.y), e.radius + 28 + 6 * pulse,
                                e.radius + 28 + 6 * pulse)
            for i in range(3):
                ang = t * 2.0 + i * math.tau / 3.0
                px = e.x + math.cos(ang) * (e.radius + 22)
                py = e.y + math.sin(ang) * (e.radius + 22)
                painter.setBrush(QBrush(QColor(255, 120, 160, 180)))
                painter.setPen(Qt.NoPen)
                painter.drawEllipse(QPointF(px, py), 3.0, 3.0)
        if getattr(e, "stun_t", 0.0) > 0.0:
            pulse = 0.5 + 0.5 * math.sin(t * 18.0)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(168, 231, 255, int(150 + 80 * pulse)), 2.4))
            painter.drawEllipse(QPointF(e.x, e.y), e.radius + 16 + 4 * pulse,
                                e.radius + 16 + 4 * pulse)
        if getattr(e, "poison_dps", 0.0) > 0.0:
            pulse = 0.5 + 0.5 * math.sin(t * 6.0)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(127, 224, 138, int(100 + 80 * pulse)), 2.0))
            painter.drawEllipse(QPointF(e.x, e.y), e.radius + 18 + 3 * pulse,
                                e.radius + 18 + 3 * pulse)
        if getattr(e, "wet_t", 0.0) > 0.0:
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(102, 200, 255, 180), 1.6))
            painter.drawEllipse(QPointF(e.x, e.y + e.radius * 0.45),
                                e.radius * 0.8, 4.0)

    # -------------------------------------------------------------- 引雷
    def _draw_lightning(self, painter: QPainter, world) -> None:
        for arc in getattr(world, "lightning_arcs", ()):
            alpha = int(255 * clamp(arc.life / max(0.001, arc.max_life)))
            if alpha <= 0:
                continue
            poly = QPolygonF([QPointF(x, y) for x, y in arc.points])
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(95, 227, 212, alpha // 3), 5.0))
            painter.drawPolyline(poly)
            painter.setPen(QPen(QColor(220, 250, 255, alpha), 1.6))
            painter.drawPolyline(poly)
        for bomb in getattr(world, "lightning_bombs", ()):
            pulse = 0.5 + 0.5 * math.sin((1.0 - bomb.timer) * 18.0)
            painter.setBrush(QBrush(QColor(255, 214, 120, int(35 + 35 * pulse))))
            painter.setPen(QPen(QColor(255, 226, 150, 190), 1.4))
            painter.drawEllipse(QPointF(bomb.x, bomb.y), 14.0 + 4.0 * pulse,
                                14.0 + 4.0 * pulse)

    # -------------------------------------------------------------- 飞剑
    def _draw_swords(self, painter: QPainter, world, t: float) -> None:
        active = {id(s) for s in world.swords}
        sword_size = float(world.stats.get("sword_size_mult", 1.0))
        # 环身手印剑（待机/回收后的剑）
        count = max(1, int(world.stats["sword_count"]))
        for i in range(count):
            ang = t * 1.3 + i * math.tau / count
            r = B.SWORD_ORBIT_R + 10 * math.sin(t * 1.7 + i)
            x = B.CORE_X + math.cos(ang) * r
            y = B.CORE_Y + math.sin(ang) * r * 0.72
            painter.drawPixmap(QPointF(x - 18, y - 18), self._glow(COL_GOLD, 18))
            self._draw_sword_shape(painter, x, y, ang + math.pi / 2.0, 0.72, COL_GOLD, 180)

        for s in world.swords:
            if id(s) in active and s.trail:
                for i in range(1, len(s.trail)):
                    alpha = int(150 * i / len(s.trail))
                    painter.setPen(QPen(QColor(255, 210, 122, alpha), 2.0 * i / len(s.trail)))
                    painter.drawLine(QPointF(*s.trail[i - 1]), QPointF(*s.trail[i]))
            glow_r = int(22 * sword_size)
            painter.drawPixmap(QPointF(s.x - glow_r, s.y - glow_r), self._glow(COL_GOLD, glow_r))
            self._draw_sword_shape(painter, s.x, s.y, s.angle, sword_size, COL_GOLD, 235)

    def _draw_sword_shape(self, painter: QPainter, x: float, y: float, angle: float,
                          scale: float, color: QColor, alpha: int) -> None:
        painter.save()
        painter.translate(x, y)
        painter.rotate(math.degrees(angle))
        body = QColor(255, 246, 220, alpha)
        edge = QColor(color.red(), color.green(), color.blue(), alpha)
        poly = QPolygonF([
            QPointF(20 * scale, 0), QPointF(3 * scale, 4.2 * scale),
            QPointF(-9 * scale, 3.0 * scale), QPointF(-13 * scale, 0),
            QPointF(-9 * scale, -3.0 * scale), QPointF(3 * scale, -4.2 * scale),
        ])
        painter.setBrush(QBrush(body))
        painter.setPen(QPen(edge, 1.2))
        painter.drawPolygon(poly)
        painter.setPen(QPen(QColor(140, 100, 40, alpha), 1.6))
        painter.drawLine(QPointF(-13 * scale, 0), QPointF(-20 * scale, 0))
        painter.restore()

    # -------------------------------------------------------------- 剑印
    def _draw_bolts(self, painter: QPainter, world) -> None:
        for b in world.bolts:
            painter.drawPixmap(QPointF(b.x - 12, b.y - 12), self._glow(COL_VIOLET, 12))
            painter.setPen(QPen(QColor(240, 225, 255), 2.0))
            painter.drawLine(QPointF(b.x - b.vx * 0.012, b.y - b.vy * 0.012),
                             QPointF(b.x, b.y))

    def _draw_boss_bolts(self, painter: QPainter, world, t: float) -> None:
        for b in world.boss_bolts:
            if b.dead:
                continue
            color = QColor("#FF6B8A")
            painter.drawPixmap(QPointF(b.x - 24, b.y - 24), self._glow(color, 24))
            painter.setPen(QPen(QColor(255, 120, 160, 120), 2.0))
            painter.drawLine(QPointF(b.x - b.vx * 0.03, b.y - b.vy * 0.03),
                             QPointF(b.x, b.y))
            painter.setBrush(QBrush(QColor("#2A1424")))
            painter.setPen(QPen(color, 1.8))
            painter.drawEllipse(QPointF(b.x, b.y), b.radius, b.radius)
            painter.setBrush(QBrush(QColor(255, 220, 235, 180)))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(b.x, b.y), b.radius * 0.34, b.radius * 0.34)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(255, 150, 180, 90), 1.0))
            painter.drawEllipse(QPointF(b.x, b.y), b.radius + 4 + math.sin(t * 5 + b.x) * 2,
                                b.radius + 4 + math.sin(t * 5 + b.y) * 2)

    def _draw_seals(self, painter: QPainter, world, t: float) -> None:
        positions = []
        for i in range(4):
            ang = math.radians(-142 + i * 32)
            r = 96.0
            positions.append((B.CORE_X + math.cos(ang) * r,
                              B.CORE_Y + math.sin(ang) * r))
        for i, (x, y) in enumerate(positions):
            lit = i < world.seal_index
            base = COL_VIOLET if lit else QColor("#4A4468")
            if lit:
                painter.drawPixmap(QPointF(x - 20, y - 20), self._glow(base, 20))
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(base, 1.8 if lit else 1.0))
            painter.drawEllipse(QPointF(x, y), 11, 11)
            if lit:
                painter.drawLine(QPointF(x - 6, y), QPointF(x + 6, y))
                painter.drawLine(QPointF(x, y - 6), QPointF(x, y + 6))
            else:
                painter.drawLine(QPointF(x - 4, y), QPointF(x + 4, y))
        if world.seal_index >= 4:
            painter.drawPixmap(QPointF(B.CORE_X - 120, B.CORE_Y - 120), self._glow(COL_VIOLET, 120))

    # -------------------------------------------------------------- 光核 / 手印
    def _draw_core(self, painter: QPainter, world, t: float) -> None:
        cx, cy = B.CORE_X, B.CORE_Y
        pulse = 1.0 + 0.05 * math.sin(t * 2.4)
        painter.drawPixmap(QPointF(cx - 110, cy - 110), self._glow(COL_GOLD, 110))
        # 同心环
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 210, 122, 60), 1.0))
        painter.drawEllipse(QPointF(cx, cy), 56, 56)
        painter.setPen(QPen(QColor(255, 210, 122, 40), 1.0))
        painter.drawEllipse(QPointF(cx, cy), 72, 72)
        painter.setBrush(QBrush(QColor(255, 220, 150, 26)))
        painter.setPen(QPen(QColor(255, 225, 160, 150), 1.4))
        painter.drawEllipse(QPointF(cx, cy), 32 * pulse, 32 * pulse)

        # 手印
        self._draw_hand_sigil(painter, cx, cy, world.pose, 46.0, t,
                              charge=world.fist_charge if world.fist_charging else 0.0)

        # 蓄势环
        if world.fist_charging and world.fist_charge > 0.0:
            ratio = clamp(world.fist_charge)
            color = COL_GOLD if ratio < 0.99 else QColor("#FFF3C4")
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 90), 5.0))
            painter.drawEllipse(QPointF(cx, cy), 52, 52)
            painter.setPen(QPen(color, 4.0))
            painter.drawArc(QRectF(cx - 52, cy - 52, 104, 104),
                            int(-90 * 16), int(-360 * 16 * ratio))

        # 完美收剑窗口：中心圆环倒计时
        if getattr(world, "sword_recall_window", 0.0) > 0.0:
            ratio = clamp(world.sword_recall_window / B.SWORD_PERFECT_WINDOW)
            r = 66.0
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor(255, 233, 184, 70), 6.0))
            painter.drawEllipse(QPointF(cx, cy), r, r)
            painter.setPen(QPen(QColor("#FFE9B8"), 3.5))
            painter.drawArc(QRectF(cx - r, cy - r, r * 2, r * 2),
                            int(-90 * 16), int(-360 * 16 * ratio))

        # 护盾
        if world.shields > 0:
            painter.setPen(QPen(QColor(176, 140, 255, 150), 2.0))
            painter.setBrush(QBrush(QColor(176, 140, 255, 26)))
            painter.drawEllipse(QPointF(cx, cy), 76, 76)

        # 结印时缓：时空涟漪
        if world.seal_time_scale < 0.99:
            for i in range(3):
                r = 52 + i * 20 + 3 * math.sin(t * 4.0 + i * 1.4)
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(QColor(176, 140, 255, 80 - i * 20), 1.2))
                painter.drawEllipse(QPointF(cx, cy), r, r)

    def _hand_pose_params(self, pose: str) -> Tuple[float, float, float]:
        """返回 (伸展度, 分指度, 捏合度)。"""
        if pose == "fist":
            return 0.18, 0.0, 0.0
        if pose == "spread":
            return 1.0, 1.0, 0.0
        if pose == "pinch":
            return 0.92, 0.0, 1.0
        if pose == "together":
            return 1.0, 0.0, 0.0
        if pose == "charging":
            return 0.55, 0.0, 0.0
        return 1.0, 0.0, 0.0

    def _draw_hand_sigil(self, painter: QPainter, cx: float, cy: float, pose: str,
                         scale: float, t: float, charge: float = 0.0) -> None:
        ext, spread, pinch = self._hand_pose_params(pose)
        pts: List[Tuple[float, float]] = []
        for i, (x, y) in enumerate(HAND_TEMPLATE):
            px, py = x, y
            if i == 0:
                pts.append((cx + px * scale, cy + py * scale))
                continue
            # 伸展：指尖/指节向掌心收缩
            shrink = 0.35 + 0.65 * ext
            px *= shrink
            py = py * (0.55 + 0.45 * ext) if py > 0 else py * shrink
            # 分指：按左右方向外扩
            if spread > 0.0 and py < 0.3:
                side = 1.0 if x > 0.0 else -1.0
                px += side * 0.16 * spread * (0.4 + abs(y))
            pts.append((cx + px * scale, cy + py * scale))
        # 捏合：食指尖靠向拇指尖
        if pinch > 0.0:
            thumb = pts[4]
            index = pts[8]
            target = _lerp_point(index, thumb, 0.78 * pinch)
            pts[8] = target
            pts[7] = _lerp_point(pts[7], target, 0.5 * pinch)

        glow = QColor(255, 220, 150, 235 if charge > 0.9 else 210)
        painter.setBrush(QBrush(QColor(255, 210, 122, 18)))
        painter.setPen(QPen(QColor(255, 210, 122, 90), 1.2))
        palm = QPainterPath()
        palm.addPolygon(QPolygonF([QPointF(*pts[i]) for i in (0, 5, 9, 13, 17)]))
        palm.closeSubpath()
        painter.drawPath(palm)

        line_color = QColor(255, 226, 168, 230)
        if pose == "spread":
            line_color = QColor(120, 240, 225, 235)
        painter.setPen(QPen(line_color, 2.0))
        for a, b in HAND_CONNECTIONS:
            painter.drawLine(QPointF(*pts[a]), QPointF(*pts[b]))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(glow))
        for i, p in enumerate(pts):
            r = 2.8 if i in (0, 4, 8, 12, 16, 20) else 2.0
            painter.drawEllipse(QPointF(*p), r, r)

        if pinch > 0.0:
            painter.setPen(QPen(QColor(200, 170, 255, int(180 * pinch)), 2.0))
            painter.drawLine(QPointF(*pts[4]), QPointF(*pts[8]))

    # -------------------------------------------------------------- 粒子 / 文字
    def _draw_particles(self, painter: QPainter, world) -> None:
        for p in world.particles:
            ratio = clamp(p.life / max(0.001, p.max_life))
            color = QColor(p.color)
            if p.color == "gold":
                color = QColor(COL_GOLD)
            elif p.color == "cyan":
                color = QColor(COL_CYAN)
            elif p.color == "violet":
                color = QColor(COL_VIOLET)
            elif p.color == "red":
                color = QColor(COL_RED)
            elif p.color == "ink":
                color = QColor("#7A6AA8")
            color.setAlpha(int(230 * ratio))
            if p.kind == "ring":
                age = p.max_life - p.life
                r = 6.0 + age * 230.0
                painter.setBrush(Qt.NoBrush)
                painter.setPen(QPen(color, 2.0))
                painter.drawEllipse(QPointF(p.x, p.y), r, r)
            elif p.kind == "rain":
                painter.setPen(QPen(color, 2.2))
                painter.drawLine(QPointF(p.x, p.y),
                                 QPointF(p.x - math.cos(p.angle) * 30,
                                         p.y - math.sin(p.angle) * 30))
            else:
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(color))
                painter.drawEllipse(QPointF(p.x, p.y), p.size, p.size)

    def _draw_texts(self, painter: QPainter, world) -> None:
        for text in world.texts:
            color = {"gold": COL_GOLD, "cyan": COL_CYAN, "violet": COL_VIOLET,
                     "red": COL_RED}.get(text.color, COL_TEXT)
            color = QColor(color)
            color.setAlpha(int(255 * clamp(text.life / 0.75)))
            painter.setFont(self._font(text.size, True))
            painter.setPen(QPen(color))
            painter.drawText(QRectF(text.x - 60, text.y - 20, 120, 40),
                             int(Qt.AlignCenter), text.text)

    # -------------------------------------------------------------- Boss QTE
    def _draw_boss_qte(self, painter: QPainter, world, page) -> None:
        boss = world.boss
        if boss is None:
            return
        t = page.anim_t
        ratio = clamp(world.boss_qte_timer / max(0.001, world.boss_qte_total))
        pulse = 0.5 + 0.5 * math.sin(t * 8.0)
        # Boss 到核心的压迫线
        painter.setPen(QPen(QColor(255, 105, 130, 100), 1.2))
        painter.drawLine(QPointF(boss.x, boss.y), QPointF(B.CORE_X, B.CORE_Y))
        # 收缩圈
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(255, 105, 130, int(150 + 60 * pulse)), 2.4))
        painter.drawEllipse(QPointF(B.CORE_X, B.CORE_Y),
                            120.0 + 35.0 * ratio, 120.0 + 35.0 * ratio)
        painter.setPen(QPen(QColor(255, 214, 160, 180), 1.0))
        painter.drawEllipse(QPointF(B.CORE_X, B.CORE_Y),
                            92.0 + 20.0 * ratio, 92.0 + 20.0 * ratio)

        panel = QRectF(B.CORE_X - 220, B.CORE_Y + 168, 440, 118)
        painter.setBrush(QBrush(QColor(19, 12, 24, 230)))
        painter.setPen(QPen(QColor(235, 126, 132, 150), 1.2))
        painter.drawRoundedRect(panel, 12, 12)
        self._text(painter, "巨 影 · 镇 压 之 爪", panel.center().x(), panel.top() + 24, 15,
                   QColor("#FFD4B0"), True, "center", family="heading", spacing=2.2)
        self._text(painter, "完 成 结 印 · 格 挡", panel.center().x(), panel.top() + 48, 11,
                   QColor("#F2C879"), False, "center", spacing=1.2)

        # 四枚剑印进度；已触碰的手指点亮。
        for i, target in enumerate(B.SEAL_TARGETS):
            x = panel.center().x() - 72 + i * 48
            y = panel.top() + 72
            hit = target in world.boss_qte_fingers
            painter.setBrush(QBrush(QColor(242, 200, 121, 210 if hit else 30)))
            painter.setPen(QPen(QColor(242, 200, 121, 230 if hit else 80), 1.2))
            painter.drawEllipse(QPointF(x, y), 8.0, 8.0)
            self._text(painter, B.SEAL_LABELS.get(target, ""), x, y + 18, 8,
                       QColor("#F2C879") if hit else QColor(145, 132, 145), False, "center")

        # 倒计时条
        bar = QRectF(panel.left() + 28, panel.bottom() - 14, panel.width() - 56, 4)
        painter.setBrush(QBrush(QColor(45, 27, 35, 220)))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(bar, 2, 2)
        fill = QRectF(bar.left(), bar.top(), bar.width() * ratio, bar.height())
        painter.setBrush(QBrush(QColor(255, 137, 118, 220)))
        painter.drawRoundedRect(fill, 2, 2)
        if world.boss_qte_paused:
            self._text(painter, "识别中断 · 计时暂停", panel.center().x(), panel.top() + 96,
                       9, QColor("#FFB0A0"), True, "center")

    # -------------------------------------------------------------- HUD
    def _draw_hud(self, painter: QPainter, world, page) -> None:
        camera_mode = getattr(page, "camera_active", False)
        # 只压暗顶部和底部，保证关键信息可读
        top = QLinearGradient(0, 0, 0, 96)
        top.setColorAt(0.0, QColor(3, 6, 12, 190))
        top.setColorAt(1.0, QColor(3, 6, 12, 0))
        painter.fillRect(0, 0, B.WORLD_W, 96, QBrush(top))
        bottom = QLinearGradient(0, B.WORLD_H - 32, 0, B.WORLD_H)
        bottom.setColorAt(0.0, QColor(3, 6, 12, 0))
        bottom.setColorAt(1.0, QColor(3, 6, 12, 170))
        painter.fillRect(0, B.WORLD_H - 32, B.WORLD_W, 32, QBrush(bottom))

        # 守护：心形 + 护盾
        for i in range(world.max_hearts):
            self._draw_heart(painter, 34 + i * 26, 32, 9.5, i < world.hearts)
        if world.shields > 0:
            sx = 34 + world.max_hearts * 26 + 8
            self._draw_icon(painter, "shield", sx, 32, 7.5, COL_VIOLET)
            self._text(painter, f"×{world.shields}", sx + 11, 32, 10, COL_VIOLET,
                       True, "left", family="number")

        # 剑气：只用金色槽，不写数字
        cap = max(1, int(world.pip_cap))
        pips = max(0, min(int(world.pips), cap))
        slow = world.seal_time_scale < 0.99
        for i in range(cap):
            x = 34 + i * 19
            if i < pips:
                grad = QLinearGradient(x, 0, x + 14, 0)
                grad.setColorAt(0.0, QColor("#F6D48E"))
                grad.setColorAt(1.0, QColor("#D9A64E"))
                painter.setBrush(QBrush(grad))
                painter.setPen(QPen(QColor(255, 236, 190, 180), 1.0))
            else:
                painter.setBrush(QBrush(QColor(18, 25, 40, 235)))
                painter.setPen(QPen(QColor(176, 140, 255, 170) if slow
                                    else QColor(70, 86, 118, 180), 1.0))
            painter.drawRoundedRect(QRectF(x, 56, 14, 6), 2.5, 2.5)

        # 时间
        minutes = int(world.time) // 60
        seconds = int(world.time) % 60
        self._text(painter, f"{minutes:02d}:{seconds:02d}", B.WORLD_W / 2, 38, 24,
                   QColor(230, 237, 250), True, "center", family="number", spacing=1.0)

        if getattr(world, "endless", False):
            labels = {"lightning": "引雷", "poison": "中毒", "tide": "惊涛"}
            self._text(painter, f"威胁 {world.threat_tier} · {labels.get(world.archetype, '无尽')}",
                       B.WORLD_W / 2, 62, 9, COL_VIOLET, True, "center", spacing=1.2)

        # 首领 / 巨影预警
        if world.boss is not None and not world.boss.dead:
            self._boss_bar(painter, world.boss, world)
        elif not world.boss_spawned and B.BOSS_TIME - world.time <= 5.0 and world.time < B.BOSS_TIME:
            self._text(painter, "巨 影 将 至", B.WORLD_W / 2, 58, 9, COL_RED, True,
                       "center", spacing=2.0)

        # 右上：手势结果 + 暂停
        if camera_mode:
            self._draw_pose_chip(painter, page)
            if getattr(page, "show_camera_preview", False):
                self._draw_camera_preview(painter, page)
        self._draw_hud_pause_button(painter, page)

        # 最近一次动作质量（短暂反馈）
        if world.last_action_t > 0.0 and world.last_action:
            act = world.last_action
            alpha = int(255 * clamp(world.last_action_t / 1.2))
            color = COL_GOLD if act.get("perfect") else COL_CYAN
            border = QColor(color)
            border.setAlpha(min(150, alpha // 2))
            pill = QRectF(B.CORE_X - 156, B.CORE_Y + 70, 312, 26)
            painter.setBrush(QBrush(QColor(8, 13, 24, min(180, alpha // 2))))
            painter.setPen(QPen(border, 1.0))
            painter.drawRoundedRect(pill, 13, 13)
            text_color = QColor(color)
            text_color.setAlpha(alpha)
            self._text(painter, f"{act.get('label', '')}  ·  质量 {act.get('quality', 0):.0f}",
                       pill.center().x(), pill.center().y() + 1, 11,
                       text_color, True, "center")

        # 事件播报：只保留短暂的一行
        if world.announce_t > 0.0 and world.announce_text:
            alpha = int(255 * clamp(world.announce_t / 1.2))
            painter.setBrush(QBrush(QColor(8, 13, 24, min(145, alpha // 2))))
            painter.setPen(QPen(QColor(242, 200, 121, min(110, alpha // 2)), 1.0))
            painter.drawRoundedRect(QRectF(B.CORE_X - 260, 94, 520, 32), 16, 16)
            color = QColor(COL_GOLD_LIGHT)
            color.setAlpha(alpha)
            self._text(painter, world.announce_text, B.CORE_X, 111, 16,
                       color, True, "center", family="display", spacing=2.0)

        # 底部：等级 + 极简星火进度
        self._text(painter, f"Lv.{world.level}", 30, 710, 9, COL_GOLD, True, "left",
                   family="number")
        bar = QRectF(74, 706, 240, 4)
        painter.setBrush(QBrush(QColor(16, 23, 37, 220)))
        painter.setPen(QPen(QColor(70, 86, 118, 120), 1.0))
        painter.drawRoundedRect(bar, 2, 2)
        need = max(1, world.xp_need())
        ratio = clamp(world.xp / need)
        if ratio > 0:
            grad = QLinearGradient(bar.left(), 0, bar.right(), 0)
            grad.setColorAt(0.0, QColor("#5FE3D4"))
            grad.setColorAt(0.7, QColor("#F2C879"))
            grad.setColorAt(1.0, QColor("#FFE9B8"))
            painter.setBrush(QBrush(grad))
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * ratio, bar.height()), 2, 2)

        # 情境提示只在前 24 秒或剑域展开时出现
        hint = self._hint_text(world, page)
        if hint:
            self._text(painter, hint, B.WORLD_W / 2, 682, 10,
                       QColor(150, 162, 188), False, "center", spacing=0.4)

        # 屏幕闪光
        if world.screen_flash > 0.0:
            fc = {"gold": COL_GOLD, "cyan": COL_CYAN, "violet": COL_VIOLET,
                  "red": COL_RED}.get(world.flash_color, COL_GOLD)
            flash = QColor(fc)
            flash.setAlpha(int(70 * world.screen_flash))
            painter.fillRect(0, 0, B.WORLD_W, B.WORLD_H, flash)

        # 轻提示（摄像头错误/标定载入等）
        toast_t = float(getattr(page, "toast_t", 0.0))
        toast = str(getattr(page, "toast", ""))
        if toast_t > 0.0 and toast:
            alpha = int(230 * clamp(toast_t / 1.2))
            anchor = QRectF(B.CORE_X - 380, 556, 760, 42)
            painter.setBrush(QBrush(QColor(10, 17, 30, min(225, alpha))))
            painter.setPen(QPen(QColor(242, 200, 121, min(110, alpha // 2)), 1.0))
            painter.drawRoundedRect(anchor, 12, 12)
            color = QColor(COL_TEXT)
            color.setAlpha(alpha)
            self._text(painter, toast, B.CORE_X, 577, 12, color, False, "center")

    def _hint_text(self, world, page) -> str:
        camera = getattr(page, "camera_active", False)
        if world.domain.active:
            return "张开引爆 · 或等待自动收束" if camera else "再按 G 引爆 · 或等待自动收束"
        if world.time < 8:
            return "握拳蓄势，松拳出剑" if camera else "按住 F 蓄势，松开 F 出剑"
        if world.time < 16:
            return "五指并拢结阵，张开发引" if camera else "按 G 结阵，再按 G 引爆"
        if world.time < 24:
            return "拇指依次结印，第一印后时缓" if camera else "按 T 依次结印"
        return ""

    def _boss_bar(self, painter: QPainter, boss, world=None) -> None:
        ratio = clamp(boss.hp / boss.max_hp)
        bar = QRectF(B.WORLD_W / 2 - 215, 54, 430, 5)
        painter.setBrush(QBrush(QColor(22, 14, 32, 235)))
        painter.setPen(QPen(QColor(120, 92, 172, 140), 1.0))
        painter.drawRoundedRect(bar, 2.5, 2.5)
        grad = QLinearGradient(bar.left(), 0, bar.right(), 0)
        grad.setColorAt(0.0, QColor("#B99CFF"))
        grad.setColorAt(0.65, QColor("#E38CB0"))
        grad.setColorAt(1.0, QColor("#FF8095"))
        painter.setBrush(QBrush(grad))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * ratio, bar.height()), 2.5, 2.5)
        self._text(painter, f"巨影 · 第 {boss.boss_phase} 阶段", B.WORLD_W / 2, 68, 8,
                   QColor("#C7B2E8"), False, "center", spacing=1.6)
        if world is not None:
            for i in range(int(getattr(world, "boss_poise_max", 4))):
                x = bar.right() + 10 + i * 9
                full = i < int(getattr(world, "boss_poise", 0))
                painter.setBrush(QBrush(QColor(242, 200, 121, 220 if full else 35)))
                painter.setPen(QPen(QColor(242, 200, 121, 180 if full else 70), 1.0))
                painter.drawEllipse(QPointF(x, bar.center().y()), 2.1, 2.1)

    def _draw_heart(self, painter: QPainter, x: float, y: float, s: float, full: bool) -> None:
        path = QPainterPath()
        path.moveTo(x, y + s * 0.9)
        path.cubicTo(x - s * 1.5, y - s * 0.2, x - s * 1.0, y - s * 1.5, x, y - s * 0.8)
        path.cubicTo(x + s * 1.0, y - s * 1.5, x + s * 1.5, y - s * 0.2, x, y + s * 0.9)
        if full:
            painter.setBrush(QBrush(COL_GOLD))
            painter.setPen(QPen(QColor("#8A6A32"), 1.0))
        else:
            painter.setBrush(QBrush(QColor(30, 38, 56)))
            painter.setPen(QPen(QColor("#3A4360"), 1.0))
        painter.drawPath(path)

    def _draw_sword_icon(self, painter: QPainter, x: float, y: float, s: float,
                         color: QColor) -> None:
        painter.save()
        painter.translate(x, y)
        painter.rotate(-38)
        painter.setPen(QPen(color, max(1.0, s * 0.32)))
        painter.drawLine(QPointF(0, -s), QPointF(0, s * 0.72))
        painter.setPen(QPen(color, max(1.0, s * 0.18)))
        painter.drawLine(QPointF(-s * 0.45, s * 0.35), QPointF(s * 0.45, s * 0.35))
        painter.restore()

    def _draw_hud_pause_button(self, painter: QPainter, page) -> None:
        rect = HUD_PAUSE_BUTTON
        hover = getattr(page, "mouse_pos", None)
        hovered = hover is not None and rect.contains(hover)
        painter.setBrush(QBrush(QColor(10, 17, 30, 205 if hovered else 170)))
        painter.setPen(QPen(QColor(242, 200, 121, 170 if hovered else 70), 1.0))
        painter.drawRoundedRect(rect, 10, 10)
        cx, cy = rect.center().x(), rect.center().y()
        painter.setPen(QPen(QColor(230, 237, 250, 220), 1.8))
        painter.drawLine(QPointF(cx - 4, cy - 6), QPointF(cx - 4, cy + 6))
        painter.drawLine(QPointF(cx + 4, cy - 6), QPointF(cx + 4, cy + 6))

    def _draw_pose_chip(self, painter: QPainter, page) -> None:
        rect = QRectF(984, 24, 204, 38)
        hand = getattr(page, "camera_hand", False)
        pose = getattr(page, "camera_pose", "neutral")
        labels = {"open": "开掌", "fist": "握拳", "spread": "分指",
                  "together": "并拢", "pinch": "捏合", "neutral": "中性"}
        text = f"手势 · {labels.get(pose, '中性')}" if hand else "手势 · 未识别"
        painter.setBrush(QBrush(QColor(10, 17, 30, 185)))
        painter.setPen(QPen(QColor(242, 200, 121, 55 if hand else 80), 1.0))
        painter.drawRoundedRect(rect, 19, 19)
        dot = QColor("#5FE3D4") if hand else QColor("#FF8095")
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(dot))
        painter.drawEllipse(QPointF(rect.left() + 18, rect.center().y()), 3.4, 3.4)
        self._text(painter, text, rect.left() + 32, rect.center().y() + 1, 11,
                   QColor(220, 228, 242) if hand else QColor("#E8A0A8"),
                   False, "left", spacing=0.8)

    def _draw_camera_preview(self, painter: QPainter, page) -> None:
        """设置开启后，在右上角显示小窗摄像头画面（默认关闭）。"""
        rect = QRectF(1072, 72, 176, 99)
        painter.setBrush(QBrush(QColor(8, 13, 22, 220)))
        painter.setPen(QPen(QColor(242, 200, 121, 70), 1.0))
        painter.drawRoundedRect(rect, 10, 10)
        img: Optional[QImage] = getattr(page, "camera_preview", None)
        inner = rect.adjusted(3, 3, -3, -3)
        if img is not None and not img.isNull():
            painter.save()
            clip = QPainterPath()
            clip.addRoundedRect(inner, 7, 7)
            painter.setClipPath(clip)
            painter.drawImage(inner, img)
            landmarks = getattr(page, "camera_landmarks", None)
            if landmarks is not None and len(landmarks) >= 21:
                for a, b in HAND_CONNECTIONS:
                    pa, pb = landmarks.points[a], landmarks.points[b]
                    painter.setPen(QPen(QColor(95, 227, 212, 190), 1.3))
                    painter.drawLine(
                        QPointF(inner.left() + pa.x * inner.width(),
                                inner.top() + pa.y * inner.height()),
                        QPointF(inner.left() + pb.x * inner.width(),
                                inner.top() + pb.y * inner.height()),
                    )
            painter.restore()
        else:
            self._text(painter, "摄像头预览", rect.center().x(), rect.center().y(), 9,
                       QColor(130, 144, 170), False, "center")
        # 小窗边框压住图片边缘
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(242, 200, 121, 55), 1.0))
        painter.drawRoundedRect(rect, 10, 10)

    # -------------------------------------------------------------- 标题
    def _draw_title(self, painter: QPainter, page) -> None:
        t = page.anim_t
        cx = B.WORLD_W / 2

        # 装饰环：只保留和手印相关的视觉，不再堆信息
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(QColor(242, 200, 121, 42), 1.0))
        painter.drawEllipse(QPointF(cx, 430), 168, 168)
        painter.setPen(QPen(QColor(242, 200, 121, 24), 1.0))
        painter.drawEllipse(QPointF(cx, 430), 205, 205)
        for i in range(24):
            ang = math.tau * i / 24.0 + t * 0.06
            r1 = 168
            r2 = 176 if i % 3 == 0 else 171
            painter.setPen(QPen(QColor(242, 200, 121, 48 if i % 3 == 0 else 26), 1.0))
            painter.drawLine(QPointF(cx + math.cos(ang) * r1, 430 + math.sin(ang) * r1),
                             QPointF(cx + math.cos(ang) * r2, 430 + math.sin(ang) * r2))
        painter.drawPixmap(QPointF(cx - 150, 280), self._glow(COL_GOLD, 150))
        self._draw_hand_sigil(painter, cx, 430, "open", 92.0, t)
        for i in range(4):
            ang = t * 0.55 + i * math.tau / 4
            x = cx + math.cos(ang) * 205
            y = 430 + math.sin(ang) * 118
            painter.drawPixmap(QPointF(x - 16, y - 16), self._glow(COL_GOLD, 16))
            self._draw_sword_shape(painter, x, y, ang + math.pi / 2, 0.6, COL_GOLD, 160)

        # 标题只保留最小信息层级
        self._gradient_text(
            painter, "掌中剑域", cx, 200, 78, "display",
            ("#FFF6DC", "#F4D08A", "#D9A64E", "#FFE9B8"),
            spacing=8.0,
        )
        # 主入口：普通模式 / 无尽模式并列
        hover = getattr(page, "mouse_pos", None)
        normal = TITLE_BUTTONS["camera"]
        self._button(painter, normal, "普通模式",
                     sub="4 分钟 · 三波 + 巨影", primary=True,
                     hovered=hover is not None and normal.contains(hover))

        endless = TITLE_BUTTONS["endless"]
        ehover = hover is not None and endless.contains(hover)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(QColor(185, 156, 255, 36 if ehover else 20)))
        painter.drawRoundedRect(endless.adjusted(-5, -5, 5, 5), 16, 16)
        painter.setBrush(QBrush(QColor(20, 16, 34, 245 if ehover else 225)))
        painter.setPen(QPen(QColor(185, 156, 255, 190 if ehover else 105), 1.3))
        painter.drawRoundedRect(endless, 12, 12)
        self._text(painter, "无尽模式", endless.center().x(),
                   endless.center().y() - 7, 22,
                   QColor("#E7DEFF") if ehover else QColor("#D3C7F0"), True,
                   "center", family="heading", spacing=1.5)
        self._text(painter, "选择流派 · 威胁递增", endless.center().x(),
                   endless.center().y() + 17, 11, QColor("#9F91C0"),
                   False, "center")
        painter.setPen(QPen(QColor("#B9A6FF"), 2.0))
        ax = endless.right() - 30
        ay = endless.center().y()
        painter.drawLine(QPointF(ax - 5, ay - 6), QPointF(ax + 2, ay))
        painter.drawLine(QPointF(ax - 5, ay + 6), QPointF(ax + 2, ay))

        # 唯一一行手势提示
        self._text(painter, "握拳出剑 · 并拢结阵 · 拇指结印", cx, 640, 10.5,
                   QColor(158, 170, 196), False, "center", spacing=1.2)

        # 对局记录（左上角）
        hist = TITLE_BUTTONS["history"]
        hhover = hover is not None and hist.contains(hover)
        painter.setBrush(QBrush(QColor(12, 20, 34, 220 if not hhover else 245)))
        painter.setPen(QPen(QColor(242, 200, 121, 150 if hhover else 55), 1.0))
        painter.drawRoundedRect(hist, 8, 8)
        painter.setPen(QPen(QColor(242, 200, 121, 200), 1.2))
        for yy in (-6, 0, 6):
            painter.drawLine(QPointF(hist.left() + 14, hist.center().y() + yy),
                             QPointF(hist.left() + 28, hist.center().y() + yy))
        self._text(painter, "对局记录", hist.left() + 40, hist.center().y() + 1, 11,
                   QColor(220, 228, 242) if hhover else QColor("#A7B4CE"), False,
                   "left", spacing=0.8)

        # 设置（右上角图标）
        gear = TITLE_BUTTONS["settings"]
        ghover = hover is not None and gear.contains(hover)
        painter.setBrush(QBrush(QColor(12, 20, 34, 220 if not ghover else 245)))
        painter.setPen(QPen(QColor(242, 200, 121, 180 if ghover else 90), 1.2))
        painter.drawEllipse(gear)
        gc = gear.center()
        painter.setPen(QPen(QColor(242, 200, 121, 210), 1.4))
        painter.setBrush(Qt.NoBrush)
        for i, yy in enumerate((-7, 0, 7)):
            painter.drawLine(QPointF(gc.x() - 10, gc.y() + yy),
                             QPointF(gc.x() + 10, gc.y() + yy))
            knob_x = gc.x() + (-4, 3, 6)[i]
            painter.setBrush(QBrush(QColor(242, 200, 121, 220)))
            painter.setPen(QPen(QColor(12, 20, 34), 1.0))
            painter.drawEllipse(QPointF(knob_x, gc.y() + yy), 2.4, 2.4)
            painter.setPen(QPen(QColor(242, 200, 121, 210), 1.4))
            painter.setBrush(Qt.NoBrush)
        self._text(painter, "设置", gc.x(), gear.bottom() + 16, 9,
                   QColor(150, 162, 190, 180), False, "center", spacing=1.5)

        # 底部只留一行研究边界与训练语境
        self._text(painter, "内瘘术后手功能训练 · 研究原型 · 非医疗器械 · 出现不适请立即停止",
                   cx, 700, 10, QColor(176, 146, 152, 200), False, "center")
        self._seal(painter, 1190, 650, 38, "剑域")

    # -------------------------------------------------------------- 无尽 / 流派选择
    def _draw_archetype(self, painter: QPainter, page) -> None:
        painter.fillRect(0, 0, B.WORLD_W, B.WORLD_H, QColor(4, 7, 14, 238))
        self._text(painter, "无 尽 试 炼", B.WORLD_W / 2, 92, 38, COL_GOLD_LIGHT,
                   True, "center", family="heading", spacing=7.0)
        self._text(painter, "选择主修流派 · 1 / 2 / 3 或点击卡牌", B.WORLD_W / 2, 132, 11,
                   QColor(164, 176, 202), False, "center", spacing=1.4)
        self._text(painter, "每 4 分钟威胁 +1 · 等级上限 30 · 只有守护值归零才结束",
                   B.WORLD_W / 2, 158, 9.5, QColor(119, 130, 154), False, "center")

        cards = (
            ("lightning", "引 雷", "连锁 · 眩晕 · 雷爆", "storm", COL_CYAN,
             ("飞剑命中引雷", "跳跃最多 4 次", "死亡传播最多 1 层")),
            ("poison", "中 毒", "持续伤害 · 传播 · 毒爆", "seal", QColor("#7FE08A"),
             ("中毒持续到死亡", "减速 40%", "毒爆与毒传")),
            ("tide", "惊 涛", "击退 · 碰撞 · 潮湿", "split", QColor("#66C8FF"),
             ("击退与范围击退", "碰撞追加伤害", "潮湿强化引雷")),
        )
        hover = getattr(page, "mouse_pos", None)
        for i, (key, name, subtitle, icon, color, lines) in enumerate(cards):
            rect = ARCHETYPE_BUTTONS[key]
            hovered = hover is not None and rect.contains(hover)
            painter.setBrush(QBrush(QColor(16, 24, 39, 245 if hovered else 220)))
            painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(),
                                      220 if hovered else 95), 1.4))
            painter.drawRoundedRect(rect, 14, 14)
            painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 60), 1.0))
            painter.drawLine(QPointF(rect.left() + 18, rect.top() + 78),
                             QPointF(rect.right() - 18, rect.top() + 78))
            self._draw_icon(painter, icon, rect.center().x(), rect.top() + 48, 28, color)
            self._text(painter, name, rect.center().x(), rect.top() + 112, 27, color,
                       True, "center", family="heading", spacing=5.0)
            self._text(painter, subtitle, rect.center().x(), rect.top() + 142, 10,
                       QColor(191, 202, 224), False, "center")
            for j, line in enumerate(lines):
                self._text(painter, line, rect.center().x(), rect.top() + 196 + j * 25,
                           10.5, QColor(144, 157, 184), False, "center")
            self._text(painter, f"按 {i + 1}", rect.center().x(), rect.bottom() - 30,
                       10, QColor(150, 162, 188), False, "center", spacing=1.0)

        back = ARCHETYPE_BUTTONS["back"]
        self._button(painter, back, "返回标题", hovered=hover is not None and back.contains(hover))

    # -------------------------------------------------------------- 设置
    def _draw_settings(self, painter: QPainter, page) -> None:
        painter.fillRect(0, 0, B.WORLD_W, B.WORLD_H, QColor(4, 7, 14, 228))
        panel = QRectF(240, 70, 800, 580)
        self._panel(painter, panel, radius=20, fill=QColor(11, 19, 32, 248),
                    border=QColor(242, 200, 121, 58))
        hover = getattr(page, "mouse_pos", None)
        left = panel.left() + 44

        self._text(painter, "S E T T I N G S", left, panel.top() + 44, 9,
                   QColor(180, 154, 104, 180), False, "left", family="number", spacing=4.0)
        self._text(painter, "设 置", left, panel.top() + 86, 38, COL_TEXT, True, "left",
                   family="heading", spacing=4.0)
        self._text(painter, "手势模式为默认输入；键盘演示仅用于调试或无摄像头兜底",
                   left, panel.top() + 120, 11, QColor(150, 162, 190), False, "left")
        self._seal(painter, panel.right() - 52, panel.top() + 58, 34, "守")

        # 难度：大守护者 = 当前基线；入阵者/康复者逐步降低难度
        selected_difficulty = getattr(page, "difficulty", B.DEFAULT_DIFFICULTY)
        self._section_label(painter, "难 度", 700, panel.top() + 78)
        for key in B.DIFFICULTY_ORDER:
            rect = SETTINGS_BUTTONS[f"diff_{key}"]
            spec = B.DIFFICULTIES[key]
            selected = key == selected_difficulty
            dhover = hover is not None and rect.contains(hover)
            if selected:
                dg = QLinearGradient(rect.left(), rect.top(), rect.right(), rect.bottom())
                dg.setColorAt(0.0, QColor("#F6D48E"))
                dg.setColorAt(1.0, QColor("#D9A64E"))
                painter.setBrush(QBrush(dg))
                painter.setPen(QPen(QColor(255, 236, 190, 190), 1.0))
            else:
                painter.setBrush(QBrush(QColor(20, 32, 48, 235 if dhover else 190)))
                painter.setPen(QPen(QColor(242, 200, 121, 160 if dhover else 55), 1.0))
            painter.drawRoundedRect(rect, 7, 7)
            self._text(painter, spec["name"], rect.center().x(), rect.center().y() + 1,
                       10, QColor("#1A1408") if selected else QColor(190, 202, 222),
                       selected, "center", spacing=0.5)
        desc = B.DIFFICULTIES.get(selected_difficulty, B.DIFFICULTIES[B.DEFAULT_DIFFICULTY])["desc"]
        self._text(painter, desc, 700, panel.top() + 134, 8.5,
                   QColor(140, 154, 180), False, "left")

        # 分隔线
        sep = QLinearGradient(left, 0, panel.right() - 44, 0)
        sep.setColorAt(0.0, QColor(242, 200, 121, 0))
        sep.setColorAt(0.25, QColor(242, 200, 121, 65))
        sep.setColorAt(1.0, QColor(242, 200, 121, 0))
        painter.setPen(QPen(QBrush(sep), 1.0))
        painter.drawLine(QPointF(left, panel.top() + 144),
                         QPointF(panel.right() - 44, panel.top() + 144))

        # 输入方式
        self._section_label(painter, "输 入 与 显 示", left, panel.top() + 176)
        camera_chip = QRectF(left, panel.top() + 194, 430, 52)
        painter.setBrush(QBrush(QColor(18, 30, 46, 230)))
        painter.setPen(QPen(QColor(95, 227, 212, 110), 1.0))
        painter.drawRoundedRect(camera_chip, 10, 10)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(COL_CYAN))
        painter.drawEllipse(QPointF(camera_chip.left() + 22, camera_chip.center().y()), 4, 4)
        self._text(painter, "摄像头手势（默认）", camera_chip.left() + 36,
                   camera_chip.center().y() - 7, 14, COL_TEXT, True, "left",
                   family="heading", spacing=0.8)
        self._text(painter, "握拳出剑 · 并拢结阵 · 拇指结印 · 启动时自动载入标定",
                   camera_chip.left() + 36, camera_chip.center().y() + 12, 9,
                   QColor(150, 168, 196), False, "left")

        # 战斗中显示摄像头画面（选项，默认关闭）
        preview_rect = SETTINGS_BUTTONS["camera_preview"]
        preview_on = bool(getattr(page, "show_camera_preview", False))
        phover = hover is not None and preview_rect.contains(hover)
        painter.setBrush(QBrush(QColor(18, 30, 46, 235 if phover else 210)))
        painter.setPen(QPen(QColor(242, 200, 121, 160 if phover else 60), 1.0))
        painter.drawRoundedRect(preview_rect, 10, 10)
        self._text(painter, "战斗中显示摄像头画面", preview_rect.left() + 14,
                   preview_rect.center().y() - 7, 11, COL_TEXT, True, "left")
        self._text(painter, "右上角小窗 · 便于确认手部位置",
                   preview_rect.left() + 14, preview_rect.center().y() + 11, 8.5,
                   QColor(150, 168, 196), False, "left")
        switch = QRectF(preview_rect.right() - 56, preview_rect.center().y() - 11, 42, 22)
        if preview_on:
            sg = QLinearGradient(switch.left(), switch.top(), switch.right(), switch.bottom())
            sg.setColorAt(0.0, QColor("#F6D48E"))
            sg.setColorAt(1.0, QColor("#D9A64E"))
            painter.setBrush(QBrush(sg))
            painter.setPen(QPen(QColor(255, 236, 190, 180), 1.0))
        else:
            painter.setBrush(QBrush(QColor(24, 34, 52, 240)))
            painter.setPen(QPen(QColor(90, 106, 138, 160), 1.0))
        painter.drawRoundedRect(switch, 11, 11)
        knob = QPointF(switch.right() - 11 if preview_on else switch.left() + 11,
                       switch.center().y())
        painter.setBrush(QBrush(QColor("#1A1408") if preview_on else QColor("#A7B4CE")))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(knob, 8, 8)

        kb_rect = SETTINGS_BUTTONS["keyboard"]
        kb_hover = hover is not None and kb_rect.contains(hover)
        painter.setBrush(QBrush(QColor(242, 200, 121, 26 if kb_hover else 12)))
        painter.setPen(QPen(QColor(242, 200, 121, 180 if kb_hover else 80),
                            1.3 if kb_hover else 1.0))
        painter.drawRoundedRect(kb_rect, 10, 10)
        self._text(painter, "进入键盘演示模式", kb_rect.left() + 22, kb_rect.center().y() - 7,
                   17, COL_TEXT, True, "left", family="heading", spacing=1.0)
        self._text(painter, "无摄像头 / 课堂兜底时使用 · 不影响训练记录",
                   kb_rect.left() + 22, kb_rect.center().y() + 12, 9, COL_DIM, False, "left")
        painter.setPen(QPen(QColor(242, 200, 121, 170), 1.6))
        painter.drawLine(QPointF(kb_rect.right() - 30, kb_rect.center().y()),
                         QPointF(kb_rect.right() - 22, kb_rect.center().y() + 5))
        painter.drawLine(QPointF(kb_rect.right() - 30, kb_rect.center().y() + 10),
                         QPointF(kb_rect.right() - 22, kb_rect.center().y() + 5))

        # 键盘按键说明
        self._section_label(painter, "键 盘 演 示 按 键", left, panel.top() + 330)
        keys = (
            ("F", "按住蓄势，松开出剑"),
            ("G", "结阵 / 引爆"),
            ("T", "结印，四印成阵"),
            ("1 / 2 / 3", "升级选卡"),
            ("Esc", "暂停 / 继续"),
            ("R", "重新开始"),
        )
        for i, (key, desc) in enumerate(keys):
            col = i % 2
            row = i // 2
            x = left + col * 368
            y = panel.top() + 366 + row * 42
            cap = QRectF(x, y - 14, 78, 26)
            self._keycap(painter, cap, key)
            self._text(painter, desc, x + 92, y, 11, QColor(196, 206, 224), False, "left")

        # 标定说明
        note = QRectF(left, panel.top() + 486, 712, 34)
        painter.setBrush(QBrush(QColor(16, 26, 42, 200)))
        painter.setPen(QPen(QColor(90, 108, 142, 90), 1.0))
        painter.drawRoundedRect(note, 8, 8)
        self._text(painter, "标定：摄像头模式启动时自动载入最近一次个体化标定；键盘模式不做标定校验",
                   note.left() + 14, note.center().y() + 1, 9.5, QColor(150, 166, 194),
                   False, "left")

        # 返回
        back = SETTINGS_BUTTONS["back"]
        bh = hover is not None and back.contains(hover)
        painter.setBrush(QBrush(QColor(242, 200, 121, 22 if bh else 10)))
        painter.setPen(QPen(QColor(242, 200, 121, 180 if bh else 70), 1.1))
        painter.drawRoundedRect(back, 9, 9)
        self._text(painter, "返回标题", back.center().x(), back.center().y() + 1, 13,
                   COL_TEXT if bh else QColor("#C6D0E6"), False, "center", spacing=1.2)
        self._text(painter, "研究原型 · 非医疗器械", left,
                   panel.bottom() - 22, 8.5, QColor(110, 122, 148, 150), False, "left")

    # -------------------------------------------------------------- 升级
    def _draw_upgrade(self, painter: QPainter, page) -> None:
        painter.fillRect(0, 0, B.WORLD_W, B.WORLD_H, QColor(4, 7, 14, 216))
        glow = QRadialGradient(B.WORLD_W / 2, 120, 560)
        glow.setColorAt(0.0, QColor(242, 200, 121, 24))
        glow.setColorAt(1.0, QColor(242, 200, 121, 0))
        painter.fillRect(0, 0, B.WORLD_W, 360, QBrush(glow))

        self._text(painter, "R E S T   &   R E F I N E", B.WORLD_W / 2, 56, 9,
                   QColor(180, 154, 104, 180), False, "center", family="number", spacing=4.0)
        self._text(painter, "剑 意 凝 练", B.WORLD_W / 2, 100, 38, COL_TEXT, True, "center",
                   family="heading", spacing=5.0)
        camera = getattr(page, "mode", "keyboard") == "camera"
        hint = ("组间休息 · 呼吸放松，点击卡片选择一项增强" if camera
                else "组间休息 · 呼吸放松，选择一项增强（1 / 2 / 3 或点击卡片）")
        self._text(painter, hint, B.WORLD_W / 2, 136, 11, COL_DIM, False, "center",
                   spacing=0.6)
        world = getattr(page, "world", None)
        if world is not None and world.pending_upgrades > 1:
            self._text(painter, f"双重祝福 · 连续 {world.pending_upgrades} 次三选一",
                       B.WORLD_W / 2, 156, 10, QColor("#E7C7FF"), True, "center",
                       spacing=0.8)
        if world is not None:
            chip = QRectF(946, 70, 306, 30)
            painter.setBrush(QBrush(QColor(10, 17, 30, 210)))
            painter.setPen(QPen(QColor(242, 200, 121, 55), 1.0))
            painter.drawRoundedRect(chip, 15, 15)
            self._text(painter,
                       f"守护 {world.hearts}/{world.max_hearts}    剑气 {world.pips}/{world.pip_cap}",
                       chip.center().x(), chip.center().y() + 1, 9,
                       QColor(186, 196, 216), False, "center", spacing=0.6)

        choices = getattr(page, "upgrade_choices", []) or []
        hover = getattr(page, "mouse_pos", None)
        for i in range(3):
            rect = CARD_RECTS[i]
            if i >= len(choices):
                continue
            up = choices[i]
            hovered = hover is not None and rect.contains(hover)
            self._draw_upgrade_card(painter, rect, up, i + 1, hovered, page)
        self._text(painter, "升级暂停同时也是组间休息 · 放松手腕，调整呼吸",
                   B.WORLD_W / 2, 624, 11, QColor(140, 154, 180), False, "center",
                   spacing=0.6)
        self._text(painter, "出现疼痛、麻木、发凉、发紫、出血请立即停止训练并联系医护",
                   B.WORLD_W / 2, 650, 10, QColor(196, 130, 136, 200), False, "center")

    def _draw_upgrade_card(self, painter: QPainter, rect: QRectF, up, index: int,
                           hovered: bool, page) -> None:
        rarity = up.rarity
        color = RARITY_COLOR.get(rarity, COL_DIM)
        lift = -7.0 if hovered else 0.0
        r = QRectF(rect.left(), rect.top() + lift, rect.width(), rect.height())
        # 外发光
        if hovered:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), 20)))
            painter.drawRoundedRect(r.adjusted(-6, -6, 6, 6), 24, 24)
        # 卡身：上下渐变
        body = QLinearGradient(r.left(), r.top(), r.left(), r.bottom())
        body.setColorAt(0.0, QColor(18, 29, 46, 246))
        body.setColorAt(0.55, QColor(11, 19, 32, 246))
        body.setColorAt(1.0, QColor(7, 12, 22, 246))
        painter.setBrush(QBrush(body))
        painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(),
                                   160 if hovered else 105), 1.8 if hovered else 1.1))
        painter.drawRoundedRect(r, 18, 18)
        # 顶部稀有度光带
        band = QLinearGradient(r.left(), 0, r.right(), 0)
        band.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), 0))
        band.setColorAt(0.5, QColor(color.red(), color.green(), color.blue(), 200))
        band.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(band))
        painter.drawRect(QRectF(r.left() + 20, r.top() + 1, r.width() - 40, 2))

        # 序号 / 稀有度
        roman = ("I", "II", "III", "IV")[min(index - 1, 3)]
        self._text(painter, roman, r.left() + 22, r.top() + 30, 12,
                   QColor(color.red(), color.green(), color.blue(), 200), True, "left",
                   family="number", spacing=1.5)
        self._text(painter, RARITY_LABEL.get(rarity, ""), r.right() - 22, r.top() + 30, 9,
                   QColor(color.red(), color.green(), color.blue(), 210), False, "right",
                   spacing=2.0)

        # 图标：光晕 + 圆形徽章
        icon_r = 42.0
        center = QPointF(r.center().x(), r.top() + 104)
        painter.drawPixmap(QPointF(center.x() - 66, center.y() - 66), self._glow(color, 66))
        medallion = QRectF(center.x() - icon_r, center.y() - icon_r, icon_r * 2, icon_r * 2)
        mg = QRadialGradient(center, icon_r)
        mg.setColorAt(0.0, QColor(color.red(), color.green(), color.blue(), 55))
        mg.setColorAt(0.7, QColor(color.red(), color.green(), color.blue(), 18))
        mg.setColorAt(1.0, QColor(color.red(), color.green(), color.blue(), 0))
        painter.setBrush(QBrush(mg))
        painter.setPen(QPen(QColor(color.red(), color.green(), color.blue(), 150), 1.2))
        painter.drawEllipse(medallion)
        self._draw_icon(painter, up.icon, center.x(), center.y(), icon_r * 0.66, color)

        # 名称 / 分类 / 描述
        self._text(painter, up.name, r.center().x(), r.top() + 182, 26, COL_TEXT, True,
                   "center", family="heading", spacing=1.8)
        self._text(painter, up.tag, r.center().x(), r.top() + 212, 9,
                   QColor(color.red(), color.green(), color.blue(), 210), False, "center",
                   spacing=2.0)
        painter.setFont(self._font(14, False, "body"))
        painter.setPen(QPen(QColor("#C6D0E6")))
        painter.drawText(QRectF(r.left() + 26, r.top() + 238, r.width() - 52, 86),
                         int(Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap), up.desc)

        # 分隔线 + 底纹图标，填充下半区
        sep = QLinearGradient(r.center().x() - 60, 0, r.center().x() + 60, 0)
        sep.setColorAt(0.0, QColor(242, 200, 121, 0))
        sep.setColorAt(0.5, QColor(242, 200, 121, 40))
        sep.setColorAt(1.0, QColor(242, 200, 121, 0))
        painter.setPen(QPen(QBrush(sep), 1.0))
        painter.drawLine(QPointF(r.center().x() - 60, r.top() + 286),
                         QPointF(r.center().x() + 60, r.top() + 286))
        ghost = QColor(color)
        ghost.setAlpha(18)
        self._draw_icon(painter, up.icon, r.center().x(), r.top() + 318, 24.0, ghost)

        level = 0
        world = getattr(page, "world", None)
        if world is not None:
            level = int(world.upgrade_levels.get(up.id, 0))
        # 等级点 + Lv；可重复卡只显示合成进度，避免 999 个点。
        dots_y = r.bottom() - 58
        repeatable = up.max_level > 5
        dot_max = 2 if up.id == "sword_directions_sword" else min(up.max_level, 5)
        dot_level = min(level, dot_max)
        total_w = dot_max * 14
        start_x = r.center().x() - total_w / 2 + 7
        for i in range(dot_max):
            lit = i < dot_level
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(color if lit else QColor("#2A3450")))
            painter.drawEllipse(QPointF(start_x + i * 14, dots_y), 3.4, 3.4)
        if up.id == "sword_directions_sword":
            label = f"合成 {level}/2 · 可重复获得"
        elif repeatable:
            label = f"已持有 {level} · 可重复获得"
        else:
            label = f"Lv.{level}/{up.max_level}"
        self._text(painter, label, r.center().x(), dots_y + 20, 9,
                   QColor(140, 154, 180), False, "center", family="number", spacing=0.8)
        camera = getattr(page, "mode", "keyboard") == "camera"
        footer = "点击卡片选择" if camera else f"按键 {index} 选择"
        self._text(painter, footer, r.center().x(), r.bottom() - 12, 9, COL_FAINT, False,
                   "center", spacing=1.0)
        # hover 扫光
        if hovered:
            t = page.anim_t
            shimmer = QLinearGradient(r.left(), 0, r.right(), 0)
            shimmer.setColorAt(0.0, QColor(255, 255, 255, 0))
            shimmer.setColorAt(0.5, QColor(255, 255, 255, 16))
            shimmer.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setBrush(QBrush(shimmer))
            painter.setPen(Qt.NoPen)
            painter.drawRect(QRectF(r.left() + 1, r.top() + 1, r.width() - 2, 4))

    # -------------------------------------------------------------- 图标
    def _draw_icon(self, painter: QPainter, icon: str, cx: float, cy: float,
                   r: float, color: QColor) -> None:
        painter.save()
        painter.translate(cx, cy)
        pen = QPen(color, max(1.6, r * 0.09))
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        if icon in ("sword", "sword_many"):
            if icon == "sword_many":
                for k in (-1, 0, 1):
                    painter.save()
                    painter.rotate(-30 + k * 26)
                    painter.drawLine(QPointF(0, -r * 0.9), QPointF(0, r * 0.7))
                    painter.drawLine(QPointF(-r * 0.34, r * 0.28), QPointF(r * 0.34, r * 0.28))
                    painter.restore()
            else:
                painter.rotate(-36)
                painter.drawLine(QPointF(0, -r * 0.95), QPointF(0, r * 0.75))
                painter.drawLine(QPointF(-r * 0.4, r * 0.3), QPointF(r * 0.4, r * 0.3))
        elif icon == "pierce":
            painter.drawLine(QPointF(-r * 0.8, 0), QPointF(r * 0.8, 0))
            painter.drawLine(QPointF(r * 0.4, -r * 0.35), QPointF(r * 0.8, 0))
            painter.drawLine(QPointF(r * 0.4, r * 0.35), QPointF(r * 0.8, 0))
        elif icon == "split":
            for dx in (-1, 1):
                painter.drawLine(QPointF(0, r * 0.55), QPointF(dx * r * 0.75, -r * 0.55))
                painter.drawLine(QPointF(dx * r * 0.75, -r * 0.55),
                                 QPointF(dx * r * 0.45, -r * 0.38))
                painter.drawLine(QPointF(dx * r * 0.75, -r * 0.55),
                                 QPointF(dx * r * 0.62, -r * 0.22))
        elif icon == "return":
            painter.drawArc(QRectF(-r * 0.7, -r * 0.7, r * 1.4, r * 1.4), 40 * 16, 250 * 16)
            painter.drawLine(QPointF(-r * 0.66, -r * 0.2), QPointF(-r * 0.2, -r * 0.4))
        elif icon == "gem":
            pts = [QPointF(0, -r * 0.85), QPointF(r * 0.7, 0), QPointF(0, r * 0.8), QPointF(-r * 0.7, 0)]
            painter.drawPolygon(QPolygonF(pts))
        elif icon == "spark":
            for ang in range(0, 360, 45):
                painter.drawLine(QPointF(0, 0),
                                 QPointF(math.cos(math.radians(ang)) * r * 0.8,
                                         math.sin(math.radians(ang)) * r * 0.8))
        elif icon == "storm":
            for k in range(6):
                ang = math.tau * k / 6
                painter.drawLine(QPointF(math.cos(ang) * r * 0.2, math.sin(ang) * r * 0.2),
                                 QPointF(math.cos(ang) * r * 0.9, math.sin(ang) * r * 0.9))
        elif icon == "ring":
            painter.drawEllipse(QPointF(0, 0), r * 0.8, r * 0.8)
            painter.drawEllipse(QPointF(0, 0), r * 0.45, r * 0.45)
        elif icon == "clock":
            painter.drawEllipse(QPointF(0, 0), r * 0.8, r * 0.8)
            painter.drawLine(QPointF(0, 0), QPointF(0, -r * 0.55))
            painter.drawLine(QPointF(0, 0), QPointF(r * 0.4, r * 0.2))
        elif icon == "snow":
            for ang in (0, 60, 120):
                painter.drawLine(QPointF(math.cos(math.radians(ang)) * r * 0.8,
                                         math.sin(math.radians(ang)) * r * 0.8),
                                 QPointF(-math.cos(math.radians(ang)) * r * 0.8,
                                         -math.sin(math.radians(ang)) * r * 0.8))
        elif icon == "burst":
            for k in range(10):
                ang = math.tau * k / 10
                ln = r * (0.9 if k % 2 == 0 else 0.5)
                painter.drawLine(QPointF(math.cos(ang) * r * 0.2, math.sin(ang) * r * 0.2),
                                 QPointF(math.cos(ang) * ln, math.sin(ang) * ln))
        elif icon == "link":
            painter.drawEllipse(QPointF(-r * 0.35, 0), r * 0.38, r * 0.38)
            painter.drawEllipse(QPointF(r * 0.35, 0), r * 0.38, r * 0.38)
        elif icon == "dome":
            painter.drawArc(QRectF(-r * 0.85, -r * 0.55, r * 1.7, r * 1.3), 0, 180 * 16)
            painter.drawLine(QPointF(-r * 0.85, r * 0.1), QPointF(r * 0.85, r * 0.1))
        elif icon == "seal":
            painter.drawRect(QRectF(-r * 0.55, -r * 0.7, r * 1.1, r * 1.4))
            painter.drawLine(QPointF(-r * 0.35, -r * 0.3), QPointF(r * 0.3, -r * 0.3))
            painter.drawLine(QPointF(-r * 0.35, 0), QPointF(r * 0.35, 0))
            painter.drawLine(QPointF(-r * 0.35, r * 0.3), QPointF(r * 0.15, r * 0.3))
        elif icon == "thunder":
            pts = [QPointF(-r * 0.1, -r * 0.9), QPointF(-r * 0.6, r * 0.1),
                   QPointF(-r * 0.15, r * 0.1), QPointF(-r * 0.35, r * 0.9),
                   QPointF(r * 0.6, -r * 0.15), QPointF(r * 0.12, -r * 0.15)]
            painter.drawPolygon(QPolygonF(pts))
        elif icon == "heaven":
            painter.drawEllipse(QPointF(0, 0), r * 0.8, r * 0.35)
            for k in range(5):
                x = -r * 0.5 + k * r * 0.25
                painter.drawLine(QPointF(x, -r * 0.1), QPointF(x - r * 0.1, r * 0.7))
        elif icon == "shield":
            path = QPainterPath()
            path.moveTo(0, -r * 0.85)
            path.lineTo(r * 0.65, -r * 0.55)
            path.lineTo(r * 0.5, r * 0.45)
            path.lineTo(0, r * 0.85)
            path.lineTo(-r * 0.5, r * 0.45)
            path.lineTo(-r * 0.65, -r * 0.55)
            path.closeSubpath()
            painter.drawPath(path)
        elif icon == "pip":
            for i in (-1, 1):
                painter.save()
                painter.rotate(-36 + i * 0)
                painter.translate(i * r * 0.22, 0)
                painter.drawLine(QPointF(0, -r * 0.8), QPointF(0, r * 0.8))
                painter.restore()
        elif icon == "star":
            for ang in range(0, 360, 90):
                painter.drawLine(QPointF(0, 0),
                                 QPointF(math.cos(math.radians(ang)) * r * 0.9,
                                         math.sin(math.radians(ang)) * r * 0.9))
            painter.drawLine(QPointF(-r * 0.45, -r * 0.45), QPointF(r * 0.45, r * 0.45))
        elif icon == "heart":
            path = QPainterPath()
            path.moveTo(0, r * 0.8)
            path.cubicTo(-r * 1.3, -r * 0.1, -r * 0.8, -r * 1.2, 0, -r * 0.6)
            path.cubicTo(r * 0.8, -r * 1.2, r * 1.3, -r * 0.1, 0, r * 0.8)
            painter.drawPath(path)
        elif icon == "heal":
            painter.drawLine(QPointF(-r * 0.6, 0), QPointF(r * 0.6, 0))
            painter.drawLine(QPointF(0, -r * 0.6), QPointF(0, r * 0.6))
        else:
            painter.drawEllipse(QPointF(0, 0), r * 0.7, r * 0.7)
        painter.restore()

    # -------------------------------------------------------------- 暂停 / 结算
    def _draw_pause(self, painter: QPainter, page) -> None:
        painter.fillRect(0, 0, B.WORLD_W, B.WORLD_H, QColor(4, 7, 14, 222))
        panel = QRectF(330, 140, 620, 500)
        self._panel(painter, panel, radius=20, fill=QColor(11, 19, 32, 248),
                    border=QColor(242, 200, 121, 58))
        left = panel.left() + 40
        self._text(painter, "P A U S E D", left, panel.top() + 38, 9,
                   QColor(180, 154, 104, 180), False, "left", family="number", spacing=3.5)
        self._text(painter, "暂 停", left, panel.top() + 82, 38, COL_TEXT, True, "left",
                   family="heading", spacing=4.0)
        self._text(painter, "组间休息中：放松手腕，调整呼吸", left, panel.top() + 116, 11,
                   COL_DIM, False, "left", spacing=0.6)
        self._seal(painter, panel.right() - 54, panel.top() + 50, 34, "止")

        # 安全提醒卡
        safety = QRectF(left, panel.top() + 146, 540, 104)
        painter.setBrush(QBrush(QColor(52, 24, 32, 150)))
        painter.setPen(QPen(QColor(200, 110, 120, 90), 1.0))
        painter.drawRoundedRect(safety, 10, 10)
        self._text(painter, "安 全 提 醒", safety.left() + 16, safety.top() + 22, 9,
                   QColor(238, 168, 168), True, "left", spacing=2.2)
        self._text(painter,
                   "如出现疼痛、麻木、发凉、发紫、出血，请立即停止训练并联系医生 / 护士 / 透析中心。",
                   safety.left() + 16, safety.top() + 48, 10.5, QColor(232, 190, 190),
                   False, "left")
        self._text(painter,
                   "本游戏为研究原型，不能替代医生对动静脉内瘘的医学评估。",
                   safety.left() + 16, safety.top() + 74, 10.5, QColor(170, 184, 208),
                   False, "left")

        world = getattr(page, "world", None)
        if world is not None:
            self._text(painter,
                       f"守护 {world.hearts}/{world.max_hearts}     剑气 {world.pips}/{world.pip_cap}"
                       f"     Lv.{world.level}",
                       left, panel.top() + 288, 10, QColor(158, 172, 198), False, "left",
                       family="number", spacing=0.6)

        hover = getattr(page, "mouse_pos", None)
        camera_mode = getattr(page, "mode", "keyboard") == "camera"
        resume = PAUSE_BUTTONS["resume"]
        self._button(painter, resume, "继续训练" if camera_mode else "继续训练（Esc）",
                     primary=True, hovered=hover is not None and resume.contains(hover))
        for key, label in (("restart", "重新开始" if camera_mode else "重新开始（R）"),
                           ("title", "返回标题")):
            rect = PAUSE_BUTTONS[key]
            hv = hover is not None and rect.contains(hover)
            painter.setBrush(QBrush(QColor(242, 200, 121, 20 if hv else 9)))
            painter.setPen(QPen(QColor(242, 200, 121, 160 if hv else 65), 1.0))
            painter.drawRoundedRect(rect, 9, 9)
            self._text(painter, label, rect.center().x(), rect.center().y() + 1, 12,
                       COL_TEXT if hv else QColor("#B4C2DC"), False, "center", spacing=1.0)
        self._text(painter, "暂停期间游戏时间停止 · 摄像头输入已暂停",
                   panel.center().x(), panel.bottom() - 22, 9,
                   QColor(110, 122, 148, 190), False, "center")

    def _draw_result(self, painter: QPainter, page) -> None:
        painter.fillRect(0, 0, B.WORLD_W, B.WORLD_H, QColor(3, 6, 12, 225))
        result = getattr(page, "result", None) or {}
        endless = result.get("run_mode") == "endless"
        win = result.get("outcome") == "win" and not endless
        panel = QRectF(210, 56, 860, 608)
        self._panel(painter, panel, radius=20, fill=QColor(11, 19, 32, 248),
                    border=QColor(242, 200, 121, 90) if win else QColor(110, 126, 156, 90))
        left = panel.left() + 90
        right = panel.right() - 90

        self._text(painter, "R U N   C O M P L E T E", left, panel.top() + 44, 9,
                   QColor(180, 154, 104, 180), False, "left", family="number", spacing=3.5)
        title = "无 尽 终 局" if endless else ("守 核 成 功" if win else "光 核 熄 灭")
        color = QColor("#B9A6FF") if endless else (COL_GOLD if win else QColor("#AEBBD6"))
        self._text(painter, title, left, panel.top() + 88, 42, color, True, "left",
                   family="heading", spacing=4.0)
        if endless:
            labels = {"lightning": "引雷流", "poison": "中毒流", "tide": "惊涛流"}
            subtitle = (f"{labels.get(result.get('archetype'), '无尽')} · "
                        f"威胁 {result.get('threat_tier', 1)} · 剑域仍在")
        else:
            subtitle = ("巨影已斩 · 你的手，守住了这方剑域" if result.get("boss_killed")
                        else "守到天明 · 剑域仍在") if win else "先休息一下，再试一次——动作越标准，力量越强"
        self._text(painter, subtitle, left, panel.top() + 126, 11, COL_DIM, False,
                   "left", spacing=0.6)
        self._seal(painter, right - 8, panel.top() + 72, 48,
                   "尽" if endless else ("守" if win else "止"),
                   QColor("#7D6AB0") if endless else (COL_RED_SEAL if win else QColor("#4A5A80")))

        reps = result.get("reps", {})
        quality = result.get("quality", {})
        stats = (
            ("存活", f"{int(result.get('duration', 0)) // 60:02d}:{int(result.get('duration', 0)) % 60:02d}"),
            ("击杀", str(result.get("kills", 0))),
            ("威胁" if endless else "最高连势",
             str(result.get("threat_tier", 1)) if endless else f"×{result.get('max_combo', 0)}"),
            ("等级", f"Lv.{result.get('level', 1)}"),
        )
        for i, (label, value) in enumerate(stats):
            x = left + i * 190
            self._text(painter, value, x, panel.top() + 196, 30, COL_TEXT, True, "center",
                       family="number", spacing=0.8)
            self._text(painter, label, x, panel.top() + 222, 9, QColor(140, 154, 180),
                       False, "center", spacing=2.2)
            if i:
                painter.setPen(QPen(QColor(70, 86, 118, 80), 1.0))
                painter.drawLine(QPointF(x - 95, panel.top() + 178),
                                 QPointF(x - 95, panel.top() + 226))
        line = QLinearGradient(left, 0, right, 0)
        line.setColorAt(0.0, QColor(242, 200, 121, 0))
        line.setColorAt(0.3, QColor(242, 200, 121, 70))
        line.setColorAt(1.0, QColor(242, 200, 121, 0))
        painter.setPen(QPen(QBrush(line), 1.0))
        painter.drawLine(QPointF(left, panel.top() + 244), QPointF(right, panel.top() + 244))

        rows = (
            ("出剑 · 握拳 / 松拳", f"{reps.get('fist', 0)} 次", f"质量 {quality.get('fist', 0):.0f}", COL_GOLD),
            ("剑域 · 并拢结阵", f"{reps.get('domain', 0)} 次", f"质量 {quality.get('domain', 0):.0f}", COL_CYAN),
            ("结印 · 拇指对指", f"{reps.get('seal', 0)} 组", f"质量 {quality.get('seal', 0):.0f}", COL_VIOLET),
        )
        for i, (name, count, qtext, dot) in enumerate(rows):
            y = panel.top() + 264 + i * 40
            painter.setBrush(QBrush(QColor(16, 27, 45, 210)))
            painter.setPen(QPen(QColor(80, 96, 126, 60), 1.0))
            painter.drawRoundedRect(QRectF(left, y, right - left, 34), 8, 8)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QBrush(dot))
            painter.drawEllipse(QPointF(left + 18, y + 17), 3.0, 3.0)
            self._text(painter, name, left + 32, y + 18, 10, QColor(196, 206, 224), False,
                       "left", spacing=0.4)
            self._text(painter, count, right - 150, y + 18, 11, COL_TEXT, True, "right",
                       family="number")
            self._text(painter, qtext, right - 18, y + 18, 10, QColor(140, 210, 200),
                       False, "right", family="number")

        upgrades = result.get("upgrades", [])
        self._text(painter, "本 局 剑 意", left, panel.top() + 412, 9,
                   QColor(160, 172, 198), False, "left", spacing=2.2)
        if upgrades:
            for i, name in enumerate(upgrades[:5]):
                chip = QRectF(left + 96 + i * 104, panel.top() + 402, 98, 22)
                painter.setBrush(QBrush(QColor(242, 200, 121, 14)))
                painter.setPen(QPen(QColor(242, 200, 121, 70), 1.0))
                painter.drawRoundedRect(chip, 6, 6)
                self._text(painter, name, chip.center().x(), chip.center().y() + 1, 8.5,
                           QColor(206, 214, 230), False, "center")
            if len(upgrades) > 5:
                self._text(painter, f"+{len(upgrades) - 5}", left + 96 + 5 * 104,
                           panel.top() + 417, 8.5, COL_DIM, False, "left")
        else:
            self._text(painter, "无", left + 96, panel.top() + 417, 9, COL_FAINT, False, "left")

        self._text(painter,
                   f"守护值 {result.get('hearts', 0)}/{result.get('max_hearts', 0)}    "
                   f"剑气 {result.get('pips_generated', 0)} 生成 / {result.get('pips_spent', 0)} 消耗",
                   left, panel.top() + 454, 9.5, QColor(150, 164, 190), False, "left",
                   family="number", spacing=0.4)
        saved = getattr(page, "record_saved", False)
        painter.setPen(QPen(QColor(95, 227, 212, 180) if saved else QColor(196, 130, 136, 180), 1.4))
        painter.drawLine(QPointF(left, panel.top() + 477), QPointF(left + 11, panel.top() + 483))
        painter.drawLine(QPointF(left + 11, panel.top() + 483), QPointF(left + 24, panel.top() + 470))
        self._text(painter, "训练记录已保存到 data/game_records.csv" if saved
                   else "训练记录保存失败（不影响本次体验）",
                   left + 34, panel.top() + 477, 9, QColor(140, 154, 180), False, "left")

        hover = getattr(page, "mouse_pos", None)
        camera_mode = getattr(page, "mode", "keyboard") == "camera"
        result_labels = (
            ("again", "再来一局" if camera_mode else "再来一局（R）", True),
            ("title", "返回标题" if camera_mode else "返回标题（Esc）", False),
        )
        for key, label, primary in result_labels:
            rect = RESULT_BUTTONS[key]
            hovered = hover is not None and rect.contains(hover)
            if primary:
                self._button(painter, rect, label, primary=True, hovered=hovered)
            else:
                painter.setBrush(QBrush(QColor(242, 200, 121, 18 if hovered else 8)))
                painter.setPen(QPen(QColor(242, 200, 121, 160 if hovered else 65), 1.0))
                painter.drawRoundedRect(rect, 10, 10)
                self._text(painter, label, rect.center().x(), rect.center().y() + 1, 14,
                           COL_TEXT if hovered else QColor("#B4C2DC"), False, "center",
                           spacing=1.0)
        self._text(painter, "研究原型 · 非医疗器械 · 训练记录仅用于课程设计演示",
                   panel.center().x(), panel.bottom() - 16, 8.5,
                   QColor(104, 116, 142, 180), False, "center")

    def _draw_hand_pause(self, painter: QPainter, page) -> None:
        painter.fillRect(0, 0, B.WORLD_W, B.WORLD_H, QColor(4, 7, 14, 190))
        panel = QRectF(370, 236, 540, 238)
        self._panel(painter, panel, radius=18, fill=QColor(11, 19, 32, 248),
                    border=QColor(242, 200, 121, 80))
        left = panel.left() + 40
        self._text(painter, "G E S T U R E   P A U S E D", left, panel.top() + 36, 9,
                   QColor(180, 154, 104, 180), False, "left", family="number", spacing=3.0)
        self._text(painter, "未识别到手部", left, panel.top() + 78, 28, COL_GOLD, True,
                   "left", family="heading", spacing=3.0)
        self._text(painter, "请将手掌朝向摄像头，距离约 30–60 cm，保持整只手在画面中央。",
                   left, panel.top() + 118, 10.5, QColor(196, 206, 224), False, "left")
        self._text(painter, "识别到手部后自动继续；点击右上角暂停图标可暂停或退出。",
                   left, panel.top() + 142, 10, QColor(150, 166, 194), False, "left")
        hint = QRectF(left, panel.top() + 170, 460, 32)
        painter.setBrush(QBrush(QColor(242, 200, 121, 14)))
        painter.setPen(QPen(QColor(242, 200, 121, 70), 1.0))
        painter.drawRoundedRect(hint, 8, 8)
        self._text(painter, "小提示：光线均匀、手不要离镜头太近或太远", hint.center().x(),
                   hint.center().y() + 1, 9, QColor(198, 208, 226), False, "center")
        self._seal(painter, panel.right() - 54, panel.top() + 50, 34, "待")
