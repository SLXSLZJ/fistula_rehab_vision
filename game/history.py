"""游戏对局记录页：列表、筛选、单局详情。

只展示当前游戏真实产生的数据：对局信息、三种手势统计、构筑与运行上下文。
图表放到后续阶段，这里先把“记录能不能读懂”做出来。
"""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import balance as B
from .records import LEGACY_DIFFICULTY, load_game_records


DIFFICULTY_LABELS = {key: spec["name"] for key, spec in B.DIFFICULTIES.items()}
DIFFICULTY_LABELS[LEGACY_DIFFICULTY] = "未记录（旧数据）"
MODE_LABELS = {"camera": "摄像头", "keyboard": "键盘演示"}
RUN_MODE_LABELS = {"standard": "标准", "endless": "无尽"}
ARCHETYPE_LABELS = {"lightning": "引雷", "poison": "中毒", "tide": "惊涛", "": "—"}
OUTCOME_LABELS = {"win": "胜利", "lose": "失败"}


def _num(value, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _duration(value) -> str:
    seconds = max(0, int(round(_num(value))))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def _gesture_count(record: Dict[str, str], kind: str) -> str:
    if kind == "seal":
        return f"{int(_num(record.get('seal_groups')))} 组"
    return f"{int(_num(record.get(f'{kind}_reps')))} 次"


def _gesture_quality(record: Dict[str, str], kind: str) -> str:
    return f"质量 {_num(record.get(f'{kind}_quality')):.1f}"


_GESTURES = (
    ("fist", "握拳", QColor("#F4D08A")),
    ("domain", "剑域", QColor("#5FE3D4")),
    ("seal", "结印", QColor("#B49CFF")),
)


class _ChartBase(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(160)
        self.setObjectName("HistoryChart")
        self._rows: List[Dict[str, str]] = []

    def set_rows(self, rows: List[Dict[str, str]]) -> None:
        self._rows = list(rows)
        self.update()

    def _paint_card(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = self.rect().adjusted(0, 0, -1, -1)
        painter.setBrush(QColor("#0d1624"))
        painter.setPen(QPen(QColor("#25344b"), 1.0))
        painter.drawRoundedRect(rect, 8, 8)

    def _title(self, painter: QPainter, text: str) -> None:
        font = QFont("Microsoft YaHei", 9)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#dce6f6"))
        painter.drawText(QRectF(14, 7, self.width() - 28, 20),
                         Qt.AlignLeft | Qt.AlignVCenter, text)

    def _empty(self, painter: QPainter) -> None:
        painter.setFont(QFont("Microsoft YaHei", 9))
        painter.setPen(QColor("#6f7e96"))
        painter.drawText(self.rect(), Qt.AlignCenter, "当前筛选下暂无记录")


class VolumeChart(_ChartBase):
    """当前筛选范围内的三种手势累计次数。"""

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        try:
            self._paint_card(painter)
            self._title(painter, "动作次数 · 当前筛选")
            if not self._rows:
                self._empty(painter)
                return
            totals = {
                "fist": sum(int(_num(r.get("fist_reps"))) for r in self._rows),
                "domain": sum(int(_num(r.get("domain_reps"))) for r in self._rows),
                "seal": sum(int(_num(r.get("seal_groups"))) for r in self._rows),
            }
            left = 68
            right = self.width() - 46
            top = 38
            bottom = self.height() - 14
            gap = 8
            row_h = max(16.0, (bottom - top - gap * 2) / 3)
            max_value = max(totals.values()) or 1
            font = QFont("Microsoft YaHei", 9)
            painter.setFont(font)
            for i, (key, label, color) in enumerate(_GESTURES):
                y = top + i * (row_h + gap)
                value = totals[key]
                painter.setPen(QColor("#9fb0cc"))
                painter.drawText(QRectF(14, y, 48, row_h),
                                 Qt.AlignLeft | Qt.AlignVCenter, label)
                bar_x = left
                bar_w = max(3.0, (right - left) * value / max_value)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QColor(30, 44, 63))
                painter.drawRoundedRect(QRectF(bar_x, y + 3, right - left, row_h - 6), 3, 3)
                painter.setBrush(color)
                painter.drawRoundedRect(QRectF(bar_x, y + 3, bar_w, row_h - 6), 3, 3)
                painter.setPen(QColor("#dce6f6"))
                painter.drawText(QRectF(right + 10, y, 40, row_h),
                                 Qt.AlignLeft | Qt.AlignVCenter, str(value))
        finally:
            painter.end()


class QualityTrendChart(_ChartBase):
    """最近 8 局的三种手势平均质量。"""

    def _series(self):
        rows = list(reversed(self._rows[:8]))
        series = {}
        for key, label, color in _GESTURES:
            values = []
            for r in rows:
                reps_key = "seal_groups" if key == "seal" else f"{key}_reps"
                if int(_num(r.get(reps_key))) <= 0:
                    values.append(None)
                else:
                    values.append(_num(r.get(f"{key}_quality")))
            series[key] = (label, color, values)
        return rows, series

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        try:
            self._paint_card(painter)
            self._title(painter, "平均质量趋势 · 最近 8 局")
            if not self._rows:
                self._empty(painter)
                return
            rows, series = self._series()
            if not rows:
                self._empty(painter)
                return
            left = 34
            right = self.width() - 14
            top = 42
            bottom = self.height() - 20
            plot_w = max(20.0, right - left)
            plot_h = max(20.0, bottom - top)
            font = QFont("Microsoft YaHei", 8)
            painter.setFont(font)
            # y 轴网格
            for value in (0, 50, 100):
                y = bottom - plot_h * value / 100.0
                painter.setPen(QPen(QColor("#243149"), 1.0))
                painter.drawLine(int(left), int(y), int(right), int(y))
                painter.setPen(QColor("#6f7e96"))
                painter.drawText(QRectF(2, y - 8, 28, 16),
                                 Qt.AlignRight | Qt.AlignVCenter, str(value))
            # x 轴：每个对局一个等距点
            n = len(rows)
            xs = [left + (plot_w * (i + 0.5) / n if n > 1 else plot_w / 2)
                  for i in range(n)]
            for key, (label, color, values) in series.items():
                previous = None
                for i, value in enumerate(values):
                    if value is None:
                        previous = None
                        continue
                    x = xs[i]
                    y = bottom - plot_h * max(0.0, min(100.0, value)) / 100.0
                    if previous is not None:
                        painter.setPen(QPen(color, 1.6))
                        painter.drawLine(int(previous[0]), int(previous[1]),
                                         int(x), int(y))
                    painter.setPen(QPen(QColor("#0d1624"), 1.0))
                    painter.setBrush(color)
                    painter.drawEllipse(int(x) - 3, int(y) - 3, 6, 6)
                    previous = (x, y)
            # 图例
            legend_x = right - 160
            for i, (key, label, color) in enumerate(_GESTURES):
                y = 10 + i * 13
                painter.setPen(Qt.NoPen)
                painter.setBrush(color)
                painter.drawEllipse(int(legend_x), int(y + 4), 6, 6)
                painter.setPen(QColor("#8f9db5"))
                painter.drawText(QRectF(legend_x + 10, y - 2, 42, 14),
                                 Qt.AlignLeft | Qt.AlignVCenter, label)
            # 首尾日期，避免 x 轴标签拥挤
            painter.setPen(QColor("#6f7e96"))
            painter.drawText(QRectF(left, bottom + 2, 42, 14),
                             Qt.AlignLeft | Qt.AlignVCenter,
                             rows[0].get("date", "")[5:])
            if n > 1:
                painter.drawText(QRectF(right - 42, bottom + 2, 42, 14),
                                 Qt.AlignRight | Qt.AlignVCenter,
                                 rows[-1].get("date", "")[5:])
        finally:
            painter.end()


class GameHistoryPanel(QWidget):
    """覆盖在 GamePage 上的对局历史面板。"""

    back_requested = Signal()

    def __init__(self, project_root: Path, parent=None):
        super().__init__(parent)
        self.project_root = Path(project_root)
        self._records: List[Dict[str, str]] = []
        self.setObjectName("GameHistoryPanel")
        self.setFocusPolicy(Qt.StrongFocus)
        self._build()
        self._apply_style()

    # -------------------------------------------------------------- 构建
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(64, 40, 64, 32)
        root.setSpacing(12)

        header = QHBoxLayout()
        header.setSpacing(12)
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("对 局 记 录")
        title.setObjectName("HistoryTitle")
        subtitle = QLabel("每次训练一局；记录对局结果、三种手势动作和本局构筑。")
        subtitle.setObjectName("HistorySubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box, 1)

        self.refresh_btn = QPushButton("刷新")
        self.refresh_btn.setObjectName("HistoryButton")
        self.refresh_btn.clicked.connect(self.refresh)
        header.addWidget(self.refresh_btn)

        self.back_btn = QPushButton("返回标题")
        self.back_btn.setObjectName("HistoryButton")
        self.back_btn.clicked.connect(self.back_requested.emit)
        header.addWidget(self.back_btn)
        root.addLayout(header)

        metrics = QHBoxLayout()
        metrics.setSpacing(12)
        self._metric_labels: Dict[str, QLabel] = {}
        for key, label in (
            ("runs", "筛选局数"),
            ("camera", "摄像头局数"),
            ("fist_quality", "平均握拳质量"),
            ("latest", "最近结果"),
        ):
            card = QFrame()
            card.setObjectName("HistoryCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(16, 10, 16, 10)
            card_layout.setSpacing(2)
            value = QLabel("—")
            value.setObjectName("HistoryMetric")
            caption = QLabel(label)
            caption.setObjectName("HistoryMetricLabel")
            card_layout.addWidget(value)
            card_layout.addWidget(caption)
            metrics.addWidget(card, 1)
            self._metric_labels[key] = value
        root.addLayout(metrics)

        filters = QHBoxLayout()
        filters.setSpacing(8)
        filter_label = QLabel("筛选")
        filter_label.setObjectName("HistoryFilterLabel")
        filters.addWidget(filter_label)
        self.run_mode_combo = self._combo(
            ("全部对局", ""), ("标准", "standard"), ("无尽", "endless")
        )
        self.mode_combo = self._combo(
            ("全部模式", ""), ("摄像头", "camera"), ("键盘演示", "keyboard")
        )
        self.difficulty_combo = self._combo(
            ("全部难度", ""),
            ("康复者", "rehab"),
            ("入阵者", "array"),
            ("大守护者", "guardian"),
            ("旧数据未记录", LEGACY_DIFFICULTY),
        )
        self.outcome_combo = self._combo(
            ("全部结果", ""), ("胜利", "win"), ("失败", "lose")
        )
        for combo in (self.run_mode_combo, self.mode_combo,
                      self.difficulty_combo, self.outcome_combo):
            combo.currentIndexChanged.connect(self._apply_filters)
            filters.addWidget(combo)
        filters.addStretch(1)
        self.count_label = QLabel("")
        self.count_label.setObjectName("HistorySubtitle")
        filters.addWidget(self.count_label)
        root.addLayout(filters)

        self.table = QTableWidget(0, 11)
        self.table.setObjectName("HistoryTable")
        self.table.setHorizontalHeaderLabels([
            "日期", "开始", "对局", "难度", "模式", "结果", "时长",
            "握拳", "剑域", "结印", "升级",
        ])
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setShowGrid(False)
        header_view = self.table.horizontalHeader()
        header_view.setSectionResizeMode(QHeaderView.ResizeToContents)
        header_view.setSectionResizeMode(10, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._on_selection)
        root.addWidget(self.table, 1)

        self.empty_label = QLabel("暂无对局记录。完成一局游戏后，记录会自动出现在这里。")
        self.empty_label.setObjectName("HistoryEmpty")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.hide()
        root.addWidget(self.empty_label)

        lower = QHBoxLayout()
        lower.setSpacing(12)
        self.volume_chart = VolumeChart()
        self.quality_chart = QualityTrendChart()
        lower.addWidget(self.volume_chart, 1)
        lower.addWidget(self.quality_chart, 1)

        self.detail = QLabel("选择一局查看详情。")
        self.detail.setObjectName("HistoryDetail")
        self.detail.setWordWrap(True)
        self.detail.setMinimumHeight(160)
        self.detail.setFixedWidth(370)
        self.detail.setTextInteractionFlags(Qt.TextSelectableByMouse)
        lower.addWidget(self.detail, 0)
        root.addLayout(lower)

    def _combo(self, *items) -> QComboBox:
        combo = QComboBox()
        combo.setObjectName("HistoryCombo")
        for label, value in items:
            combo.addItem(label, value)
        return combo

    def _apply_style(self) -> None:
        self.setStyleSheet(
            """
            QWidget#GameHistoryPanel {
                background-color: #070b12;
                color: #dce6f6;
                font-family: "Microsoft YaHei", "Arial";
            }
            QLabel#HistoryTitle {
                color: #f4e6c3;
                font-size: 30px;
                font-weight: bold;
                letter-spacing: 4px;
            }
            QLabel#HistorySubtitle {
                color: #8f9db5;
                font-size: 12px;
            }
            QFrame#HistoryCard {
                background-color: #0d1624;
                border: 1px solid #25344b;
                border-radius: 8px;
            }
            QLabel#HistoryMetric {
                color: #f4d08a;
                font-size: 22px;
                font-weight: bold;
            }
            QLabel#HistoryMetricLabel {
                color: #7f8ca4;
                font-size: 11px;
            }
            QLabel#HistoryFilterLabel {
                color: #b9c6dc;
                font-size: 12px;
            }
            QComboBox#HistoryCombo {
                background-color: #0d1624;
                color: #dce6f6;
                border: 1px solid #2a3a52;
                border-radius: 6px;
                padding: 5px 10px;
                min-width: 112px;
            }
            QComboBox#HistoryCombo QAbstractItemView {
                background-color: #0d1624;
                color: #dce6f6;
                selection-background-color: #2b4262;
            }
            QPushButton#HistoryButton {
                background-color: #142136;
                color: #e8d5aa;
                border: 1px solid #5b4c32;
                border-radius: 7px;
                padding: 7px 16px;
                font-size: 12px;
            }
            QPushButton#HistoryButton:hover {
                background-color: #203553;
                border-color: #b38b4b;
            }
            QTableWidget#HistoryTable {
                background-color: #0a1220;
                alternate-background-color: #0d1727;
                color: #dce6f6;
                border: 1px solid #25344b;
                border-radius: 8px;
                font-size: 12px;
            }
            QTableWidget#HistoryTable::item {
                padding: 5px;
            }
            QTableWidget#HistoryTable::item:selected {
                background-color: #213957;
                color: #ffffff;
            }
            QHeaderView::section {
                background-color: #101b2c;
                color: #9fb0cc;
                border: none;
                border-bottom: 1px solid #2a3a52;
                padding: 6px;
                font-size: 11px;
                font-weight: bold;
            }
            QLabel#HistoryDetail {
                background-color: #0d1624;
                color: #b9c6dc;
                border: 1px solid #25344b;
                border-radius: 8px;
                padding: 10px 14px;
                font-size: 11px;
            }
            QLabel#HistoryEmpty {
                color: #7f8ca4;
                font-size: 13px;
                padding: 28px;
            }
            """
        )

    # -------------------------------------------------------------- 数据
    def refresh(self) -> None:
        try:
            self._records = load_game_records(self.project_root)
        except Exception:
            self._records = []
        self._apply_filters()

    def _apply_filters(self) -> None:
        run_mode = self.run_mode_combo.currentData()
        mode = self.mode_combo.currentData()
        difficulty = self.difficulty_combo.currentData()
        outcome = self.outcome_combo.currentData()
        rows = [
            r for r in self._records
            if (not run_mode or r.get("run_mode") == run_mode)
            and (not mode or r.get("mode") == mode)
            and (not difficulty or r.get("difficulty") == difficulty)
            and (not outcome or r.get("outcome") == outcome)
        ]
        self._fill_table(rows)
        self.volume_chart.set_rows(rows)
        self.quality_chart.set_rows(rows)
        if rows:
            self.empty_label.hide()
            self.table.show()
            self.table.selectRow(0)
        else:
            self.table.hide()
            self.empty_label.show()
            self.detail.setText("暂无符合条件的对局。")
        self._update_metrics(rows)

    def _fill_table(self, rows: List[Dict[str, str]]) -> None:
        self.table.setSortingEnabled(False)
        self.table.setRowCount(0)
        for record in rows:
            row = self.table.rowCount()
            self.table.insertRow(row)
            run_mode = record.get("run_mode", "standard")
            run_label = RUN_MODE_LABELS.get(run_mode, run_mode)
            if run_mode == "endless":
                run_label += f"·{record.get('threat_tier', '1')}"
            values = [
                record.get("date", ""),
                record.get("start_time", ""),
                run_label,
                DIFFICULTY_LABELS.get(record.get("difficulty", ""), "未记录"),
                MODE_LABELS.get(record.get("mode", ""), record.get("mode", "")),
                OUTCOME_LABELS.get(record.get("outcome", ""), record.get("outcome", "")),
                _duration(record.get("duration_seconds")),
                f"{_gesture_count(record, 'fist')} · {_gesture_quality(record, 'fist')}",
                f"{_gesture_count(record, 'domain')} · {_gesture_quality(record, 'domain')}",
                f"{_gesture_count(record, 'seal')} · {_gesture_quality(record, 'seal')}",
                " / ".join(filter(None, record.get("upgrades", "").split(";"))) or "—",
            ]
            for col, text in enumerate(values):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setData(Qt.UserRole, record)
                self.table.setItem(row, col, item)
        self.table.setSortingEnabled(True)

    def _update_metrics(self, rows: List[Dict[str, str]]) -> None:
        camera_count = sum(1 for r in rows if r.get("mode") == "camera")
        quality_values = [
            _num(r.get("fist_quality"))
            for r in rows if _num(r.get("fist_reps")) > 0
        ]
        avg_quality = sum(quality_values) / len(quality_values) if quality_values else 0.0
        latest = rows[0] if rows else None
        latest_text = "—"
        if latest:
            latest_text = OUTCOME_LABELS.get(latest.get("outcome", ""), latest.get("outcome", "—"))
        self._metric_labels["runs"].setText(str(len(rows)))
        self._metric_labels["camera"].setText(str(camera_count))
        self._metric_labels["fist_quality"].setText(f"{avg_quality:.1f}" if quality_values else "—")
        self._metric_labels["latest"].setText(latest_text)
        self.count_label.setText(f"共 {len(rows)} 局")

    def _on_selection(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            self.detail.setText("选择一局查看详情。")
            return
        item = self.table.item(rows[0].row(), 0)
        record = item.data(Qt.UserRole) if item else None
        if isinstance(record, dict):
            self.detail.setText(self._detail_text(record))
        else:
            self.detail.setText("选择一局查看详情。")

    def _detail_text(self, record: Dict[str, str]) -> str:
        difficulty = DIFFICULTY_LABELS.get(record.get("difficulty", ""), "未记录")
        mode = MODE_LABELS.get(record.get("mode", ""), record.get("mode", ""))
        outcome = OUTCOME_LABELS.get(record.get("outcome", ""), record.get("outcome", ""))
        run_mode = record.get("run_mode", "standard")
        run_text = RUN_MODE_LABELS.get(run_mode, run_mode)
        if run_mode == "endless":
            run_text += (f" · {ARCHETYPE_LABELS.get(record.get('archetype', ''), '未记录')}"
                         f" · 威胁 {record.get('threat_tier', '1')}")
        boss = "已击杀" if record.get("boss_killed") == "True" else "未击杀"
        calibration = "已载入" if record.get("calibration_used") == "True" else "未载入"
        upgrades = " / ".join(filter(None, record.get("upgrades", "").split(";"))) or "无"
        return (
            f"{record.get('date', '')} {record.get('start_time', '')}–{record.get('end_time', '')}"
            f" · {run_text} · {mode} · {difficulty} · {outcome} · {_duration(record.get('duration_seconds'))}\n"
            f"波次 {record.get('wave', '')} · Lv.{record.get('level', '')} · "
            f"击杀 {record.get('kills', '')} · Boss {boss} · "
            f"最高连势 ×{record.get('max_combo', '')} · 守护 {record.get('hearts', '')}/{record.get('max_hearts', '')}\n"
            f"握拳 {_gesture_count(record, 'fist')} / {_num(record.get('fist_quality')):.1f} / 完美"
            f" {record.get('fist_perfect', 0)} · 剑域 {_gesture_count(record, 'domain')} /"
            f" {_num(record.get('domain_quality')):.1f} / 完美 {record.get('domain_perfect', 0)} ·"
            f" 结印 {_gesture_count(record, 'seal')} / {_num(record.get('seal_quality')):.1f} / 完美"
            f" {record.get('seal_perfect', 0)}\n"
            f"剑气 {record.get('pips_generated', 0)} / {record.get('pips_spent', 0)} · 升级 {upgrades}\n"
            f"标定{calibration} · {record.get('camera_fps', 0)} FPS · {record.get('app_version', '')}"
        )
