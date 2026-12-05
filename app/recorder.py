"""训练记录持久化（CSV，需求文档 11.12 / 11.13）。"""
from __future__ import annotations

import csv
from pathlib import Path
from typing import Dict, List

COLUMNS = [
    # 基础信息
    "record_id", "patient_id", "session_id", "date", "start_time", "end_time",
    "duration_seconds", "exercise_type", "training_plan_type",
    # 动作数据
    "target_count", "valid_count", "invalid_count", "completion_rate",
    "average_hold_time", "max_hold_time", "average_action_time", "action_quality_score",
    # 识别数据
    "detection_success_rate", "lost_tracking_count", "average_confidence",
    "camera_fps", "image_quality_score", "calibration_used",
    # 安全问卷
    "pre_pain", "pre_numbness", "pre_cold_or_purple", "pre_bleeding_or_exudate",
    "pre_thrill_abnormal", "doctor_allowed_training",
    # 训练后反馈
    "post_pain_score", "post_fatigue_score", "post_discomfort", "post_notes",
]


class Recorder:
    """按列追加写入训练记录 CSV，首次写入时自动建表头。"""

    def __init__(self, output_path: str):
        self.path = Path(output_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _ensure_header(self) -> None:
        if not self.path.exists() or self.path.stat().st_size == 0:
            with self.path.open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=COLUMNS)
                writer.writeheader()

    def append(self, record: Dict) -> None:
        self._ensure_header()
        row = {col: record.get(col, "") for col in COLUMNS}
        with self.path.open("a", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writerow(row)

    def read_all(self) -> List[Dict]:
        if not self.path.exists():
            return []
        with self.path.open("r", encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
