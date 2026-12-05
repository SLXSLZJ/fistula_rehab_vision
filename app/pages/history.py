"""历史训练记录页：表格展示 + 筛选 + CSV 导出。"""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..recorder import COLUMNS, Recorder
from ..widgets import Card

COL_SPECS = [
    ("date", "日期"),
    ("start_time", "时间"),
    ("patient_id", "患者编号"),
    ("exercise_type", "动作"),
    ("training_plan_type", "方案"),
    ("valid_target", "完成/目标"),
    ("completion_rate", "完成率"),
    ("action_quality_score", "动作质量"),
    ("image_quality_score", "图像质量"),
    ("duration_seconds", "时长(秒)"),
]

EXERCISES = ["全部", "握拳/松拳", "手指张开/并拢", "拇指对指"]


class _NumericItem(QTableWidgetItem):
    """按数值排序、按格式化文本显示。"""

    def __init__(self, value: float, text: str):
        super().__init__(text)
        self._value = value

    def __lt__(self, other):
        if isinstance(other, _NumericItem):
            return self._value < other._value
        return super().__lt__(other)


class HistoryPage(QWidget):
    back = Signal()

    def __init__(self, config: dict, parent=None):
        super().__init__(parent)
        self.config = config
        self.recorder = Recorder(self._csv_path())
        self._build()
        self.reload()

    def _csv_path(self) -> str:
        return str(Path(self.config["data"].get("output_dir", "./data")) / "training_records.csv")

    # ---- UI ----
    def _build(self) -> None:
        title = QLabel("训练历史记录")
        title.setObjectName("PageTitle")

        filter_card = Card()
        filter_card.addWidget(self._filter_bar())

        self.table = QTableWidget()
        self.table.setColumnCount(len(COL_SPECS))
        self.table.setHorizontalHeaderLabels([s[1] for s in COL_SPECS])
        self.table.setEditTriggers(QTableWidget.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.table.verticalHeader().setVisible(False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.Stretch)

        self.empty_label = QLabel("暂无符合条件的训练记录。")
        self.empty_label.setObjectName("Muted")
        self.empty_label.setAlignment(Qt.AlignCenter)
        self.empty_label.hide()

        self.back_btn = QPushButton("返回首页")
        self.back_btn.clicked.connect(self.back.emit)

        layout = QVBoxLayout(self)
        layout.addWidget(title)
        layout.addWidget(filter_card)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.empty_label)
        layout.addWidget(self.back_btn)

    def _filter_bar(self) -> QWidget:
        bar = QWidget()
        box = QHBoxLayout(bar)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(8)

        box.addWidget(QLabel("患者编号："))
        self.patient_edit = QLineEdit()
        self.patient_edit.setPlaceholderText("留空显示全部")
        self.patient_edit.setMaximumWidth(150)
        box.addWidget(self.patient_edit)

        box.addWidget(QLabel("动作："))
        self.exercise_combo = QComboBox()
        self.exercise_combo.addItems(EXERCISES)
        box.addWidget(self.exercise_combo)

        self.date_check = QCheckBox("按日期筛选")
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDisplayFormat("yyyy-MM-dd")
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDisplayFormat("yyyy-MM-dd")
        self.date_to.setDate(self.date_from.date().addDays(30))
        box.addWidget(self.date_check)
        box.addWidget(self.date_from)
        box.addWidget(QLabel("至"))
        box.addWidget(self.date_to)

        self.refresh_btn = QPushButton("刷新")
        self.export_btn = QPushButton("导出CSV")
        self.refresh_btn.clicked.connect(self.reload)
        self.export_btn.clicked.connect(self._export)
        box.addStretch(1)
        box.addWidget(self.refresh_btn)
        box.addWidget(self.export_btn)
        return bar

    # ---- 数据 ----
    @staticmethod
    def _parse_date(value) -> datetime.date | None:
        if not value:
            return None
        try:
            return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
        except ValueError:
            return None

    def _filtered_rows(self) -> list:
        rows = self.recorder.read_all()
        patient = self.patient_edit.text().strip().lower()
        exercise = self.exercise_combo.currentText()
        use_date = self.date_check.isChecked()
        date_from = self.date_from.date().toPython()
        date_to = self.date_to.date().toPython()

        result = []
        for row in rows:
            if patient and patient not in str(row.get("patient_id", "")).lower():
                continue
            if exercise != EXERCISES[0] and row.get("exercise_type", "") != exercise:
                continue
            if use_date:
                d = self._parse_date(row.get("date", ""))
                if d is not None and not (date_from <= d <= date_to):
                    continue
            result.append(row)
        return result

    @staticmethod
    def _row_values(row: dict) -> list:
        valid = row.get("valid_count", 0)
        target = row.get("target_count", 0)
        rate = float(row.get("completion_rate") or 0)
        return [
            row.get("date", ""),
            row.get("start_time", ""),
            row.get("patient_id", ""),
            row.get("exercise_type", ""),
            row.get("training_plan_type", ""),
            f"{valid}/{target}",
            rate,
            float(row.get("action_quality_score") or 0),
            float(row.get("image_quality_score") or 0),
            int(row.get("duration_seconds") or 0),
        ]

    def reload(self) -> None:
        rows = self._filtered_rows()
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(rows))
        for row_idx, row in enumerate(rows):
            values = self._row_values(row)
            for col_idx, value in enumerate(values):
                if col_idx == 6:
                    item = _NumericItem(value, f"{value:.0%}")
                elif col_idx in (7, 8, 9):
                    item = _NumericItem(value, str(int(round(value))))
                else:
                    item = QTableWidgetItem(str(value))
                self.table.setItem(row_idx, col_idx, item)
        self.table.setSortingEnabled(True)
        self.empty_label.setVisible(len(rows) == 0)

    # ---- 导出 ----
    def _export(self) -> None:
        rows = self._filtered_rows()
        if not rows:
            QMessageBox.information(self, "导出CSV", "没有可导出的记录。")
            return
        default_name = f"训练记录_{datetime.now():%Y%m%d_%H%M%S}.csv"
        path, _ = QFileDialog.getSaveFileName(self, "导出CSV", default_name, "CSV 文件 (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=COLUMNS)
                writer.writeheader()
                for row in rows:
                    writer.writerow({col: row.get(col, "") for col in COLUMNS})
        except OSError as exc:
            QMessageBox.warning(self, "导出失败", str(exc))
            return
        QMessageBox.information(self, "已导出", f"已导出 {len(rows)} 条记录到：\n{path}")
