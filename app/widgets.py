"""可复用 UI 组件：卡片、徽标、环形进度、步骤指示器、统计条。"""
from __future__ import annotations

from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from .theme import COLORS


class Card(QFrame):
    """带边框圆角的卡片容器。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self._box = QVBoxLayout(self)
        self._box.setContentsMargins(16, 14, 16, 16)
        self._box.setSpacing(10)

    def addWidget(self, widget):
        self._box.addWidget(widget)
        return self

    def addLayout(self, layout):
        self._box.addLayout(layout)
        return self

    def addStretch(self, stretch: int = 0):
        self._box.addStretch(stretch)
        return self

    def setContentMargins(self, left: int, top: int, right: int, bottom: int):
        self._box.setContentsMargins(left, top, right, bottom)
        return self

    def setSpacing(self, spacing: int):
        self._box.setSpacing(spacing)
        return self


class Badge(QLabel):
    """胶囊状状态徽标。"""

    _STYLES = {
        "success": (COLORS["success"], COLORS["success_bg"]),
        "warning": (COLORS["warning"], COLORS["warning_bg"]),
        "danger": (COLORS["danger"], COLORS["danger_bg"]),
        "info": (COLORS["info"], COLORS["info_bg"]),
        "muted": (COLORS["muted"], COLORS["background"]),
    }

    def __init__(self, text: str = "", kind: str = "info", parent=None):
        super().__init__(text, parent)
        self._kind = kind
        self.setAlignment(Qt.AlignCenter)
        self._apply()

    def setKind(self, kind: str) -> None:
        self._kind = kind
        self._apply()

    def _apply(self) -> None:
        fg, bg = self._STYLES.get(self._kind, self._STYLES["info"])
        self.setStyleSheet(
            f"background-color:{bg}; color:{fg}; border-radius:10px; "
            "padding:2px 10px; font-weight:600;"
        )


class ProgressRing(QWidget):
    """自绘环形进度（0-100），用于保持倒计时与分数展示。"""

    def __init__(self, size: int = 88, thickness: int = 9, parent=None):
        super().__init__(parent)
        self._value = 0.0
        self._text = ""
        self._color = COLORS["primary"]
        self._thickness = thickness
        self.setMinimumSize(size, size)

    def setValue(self, value: float) -> None:
        self._value = max(0.0, min(100.0, float(value)))
        self.update()

    def setText(self, text: str) -> None:
        self._text = text
        self.update()

    def setColor(self, color: str) -> None:
        self._color = color
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        margin = 6
        side = min(self.width(), self.height()) - margin * 2
        if side <= 0:
            return
        rect = QRectF(
            (self.width() - side) / 2,
            (self.height() - side) / 2,
            side,
            side,
        )
        base = QPen(QColor(COLORS["border"]), self._thickness, Qt.SolidLine, Qt.RoundCap)
        p.setPen(base)
        p.drawArc(rect, 90 * 16, -360 * 16)
        arc = QPen(QColor(self._color), self._thickness, Qt.SolidLine, Qt.RoundCap)
        p.setPen(arc)
        p.drawArc(rect, 90 * 16, int(-self._value * 3.6 * 16))

        p.setPen(QColor(COLORS["text"]))
        font = QFont("Microsoft YaHei", max(9, int(side / 7)))
        p.setFont(font)
        text = self._text if self._text else f"{self._value:.0f}%"
        p.drawText(rect, Qt.AlignCenter, text)
        p.end()


class StepIndicator(QWidget):
    """横向步骤指示器：已完成/当前用主色填充，其余灰色。"""

    def __init__(self, steps=None, parent=None):
        super().__init__(parent)
        self._steps = list(steps or [])
        self._current = 0
        self.setMinimumHeight(68)

    def setSteps(self, steps) -> None:
        self._steps = list(steps)
        self._current = 0
        self.update()

    def setCurrent(self, index: int) -> None:
        self._current = index
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802
        if not self._steps:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        width = self.width()
        n = len(self._steps)
        step_w = width / n
        y_circle = 20
        radius = 11
        for i, label in enumerate(self._steps):
            cx = int(step_w * (i + 0.5))
            active = i <= self._current
            color = QColor(COLORS["primary"] if active else COLORS["border"])
            p.setBrush(color)
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPoint(cx, y_circle), radius, radius)

            p.setPen(QColor("#ffffff" if active else COLORS["muted"]))
            p.setFont(QFont("Microsoft YaHei", 9))
            p.drawText(
                QRectF(cx - radius, y_circle - radius, radius * 2, radius * 2),
                Qt.AlignCenter,
                str(i + 1),
            )

            p.setPen(QColor(COLORS["text"] if active else COLORS["muted"]))
            p.setFont(QFont("Microsoft YaHei", 9))
            p.drawText(
                QRectF(step_w * i, y_circle + radius + 6, step_w, 26),
                Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap,
                label,
            )
        p.end()


class StatBar(QWidget):
    """标题 + 0-100 进度条的评分构成条。"""

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self._title = QLabel(title)
        self._title.setObjectName("Muted")
        self._bar = QProgressBar()
        self._bar.setObjectName("StatBar")
        self._bar.setRange(0, 100)
        self._bar.setValue(0)
        self._bar.setTextVisible(False)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        box.addWidget(self._title)
        box.addWidget(self._bar)

    def setTitle(self, text: str) -> None:
        self._title.setText(text)

    def setValue(self, value: float) -> None:
        self._bar.setValue(max(0, min(100, int(round(value)))))

    def setRange(self, lo: int, hi: int) -> None:
        self._bar.setRange(lo, hi)
