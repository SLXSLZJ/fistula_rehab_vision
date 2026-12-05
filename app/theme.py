"""浅色高对比主题与全局 QSS（面向老年患者与医护场景）。"""
from __future__ import annotations

from PySide6.QtGui import QColor, QPalette

COLORS = {
    "background": "#F4F6FA",
    "surface": "#FFFFFF",
    "border": "#D9DEE8",
    "text": "#17233D",
    "muted": "#5B6472",
    "primary": "#1D5FCC",
    "primary_hover": "#174FB0",
    "primary_pressed": "#123E8A",
    "success": "#0F8A5F",
    "success_bg": "#E4F4EC",
    "warning": "#B97509",
    "warning_bg": "#FCF1DB",
    "danger": "#C62828",
    "danger_bg": "#FBE7E7",
    "info": "#1D5FCC",
    "info_bg": "#E7EFFB",
    "video_bg": "#202020",
}

_QSS = """
QWidget {
    color: %(text)s;
    font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
    font-size: 13px;
}
QFrame#Card {
    background-color: %(surface)s;
    border: 1px solid %(border)s;
    border-radius: 10px;
}
QLabel {
    background: transparent;
}
QLabel#PageTitle { font-size: 21px; font-weight: 700; }
QLabel#SectionTitle { font-size: 15px; font-weight: 600; }
QLabel#Muted { color: %(muted)s; }
QLabel#Hint { color: %(warning)s; }
QLabel#Safety { color: %(danger)s; }
QLabel#ActionPrompt {
    color: %(primary)s;
    background-color: %(info_bg)s;
    border: 1px solid %(info)s;
    border-radius: 8px;
    padding: 10px 14px;
    font-size: 18px;
    font-weight: 700;
}
QLabel#ActionStatus {
    color: %(text)s;
    font-size: 16px;
    font-weight: 600;
}
QLabel#Encouragement {
    color: %(success)s;
    background-color: %(success_bg)s;
    border: 1px solid %(success)s;
    border-radius: 8px;
    padding: 10px 14px;
    font-size: 17px;
    font-weight: 700;
}
QLabel#VideoFrame {
    background-color: %(video_bg)s;
    color: #cccccc;
    border: 1px solid #444444;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QDateEdit {
    background-color: %(surface)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    padding: 6px 8px;
    selection-background-color: %(primary)s;
    selection-color: #ffffff;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QTextEdit:focus, QDateEdit:focus {
    border: 1px solid %(primary)s;
}
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background-color: %(surface)s;
    border: 1px solid %(border)s;
    selection-background-color: %(primary)s;
    selection-color: #ffffff;
}
QPushButton {
    background-color: %(surface)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    padding: 8px 16px;
    min-height: 18px;
}
QPushButton:hover { border-color: %(primary)s; }
QPushButton:pressed { background-color: %(background)s; }
QPushButton#PrimaryButton {
    background-color: %(primary)s;
    color: #ffffff;
    border: none;
    font-weight: 600;
}
QPushButton#PrimaryButton:hover { background-color: %(primary_hover)s; }
QPushButton#PrimaryButton:pressed { background-color: %(primary_pressed)s; }
QPushButton#DangerButton {
    background-color: %(danger)s;
    color: #ffffff;
    border: none;
}
QPushButton#DangerButton:hover { background-color: #a82222; }
QProgressBar {
    background-color: %(border)s;
    border: none;
    border-radius: 6px;
    text-align: center;
    color: %(text)s;
    height: 14px;
}
QProgressBar::chunk {
    background-color: %(primary)s;
    border-radius: 6px;
}
QProgressBar#StatBar { height: 12px; }
QCheckBox, QRadioButton { spacing: 8px; }
QSlider::groove:horizontal {
    height: 6px;
    background: %(border)s;
    border-radius: 3px;
}
QSlider::sub-page:horizontal {
    background: %(primary)s;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    width: 18px;
    margin: -6px 0;
    border-radius: 9px;
    background: %(surface)s;
    border: 2px solid %(primary)s;
}
QTableWidget {
    background-color: %(surface)s;
    alternate-background-color: %(background)s;
    border: 1px solid %(border)s;
    border-radius: 8px;
    gridline-color: %(border)s;
    selection-background-color: %(info_bg)s;
    selection-color: %(text)s;
}
QHeaderView::section {
    background-color: %(background)s;
    color: %(text)s;
    border: none;
    border-bottom: 1px solid %(border)s;
    padding: 8px;
    font-weight: 600;
}
QMessageBox QLabel { font-size: 13px; }
"""


def apply_theme(app) -> None:
    """应用全局 QSS 与浅色高对比调色板。"""
    app.setStyleSheet(_QSS % COLORS)
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(COLORS["background"]))
    palette.setColor(QPalette.Base, QColor(COLORS["surface"]))
    palette.setColor(QPalette.WindowText, QColor(COLORS["text"]))
    palette.setColor(QPalette.Button, QColor(COLORS["surface"]))
    palette.setColor(QPalette.ButtonText, QColor(COLORS["text"]))
    app.setPalette(palette)
