"""单次训练报告导出（需求文档 11.14，MVP 为文本/Markdown 报告）。"""
from __future__ import annotations

from pathlib import Path
from typing import Dict

from .safety import DISCLAIMER


def build_report(record: Dict) -> str:
    lines = [
        "# 单次训练报告",
        "",
        "| 项目 | 内容 |",
        "|---|---|",
        f"| 患者编号 | {record.get('patient_id', '')} |",
        f"| 训练日期 | {record.get('date', '')} |",
        f"| 训练动作 | {record.get('exercise_type', '')} |",
        f"| 训练方案类型 | {record.get('training_plan_type', '')} |",
        f"| 是否使用个体化标定 | {'是' if record.get('calibration_used') else '否'} |",
        f"| 图像质量评分 | {record.get('image_quality_score', '')} |",
        f"| 目标次数 | {record.get('target_count', '')} |",
        f"| 完成次数 | {record.get('valid_count', '')} |",
        f"| 完成率 | {record.get('completion_rate', '')} |",
        f"| 有效动作数 | {record.get('valid_count', '')} |",
        f"| 无效动作数 | {record.get('invalid_count', '')} |",
        f"| 训练时长(秒) | {record.get('duration_seconds', '')} |",
        f"| 平均动作时间(秒) | {record.get('average_action_time', '')} |",
        f"| 动作质量评分 | {record.get('action_quality_score', '')} |",
        f"| 患者反馈 | {record.get('post_notes', '')} |",
        "",
        "---",
        "",
        f"> {DISCLAIMER}",
        "",
    ]
    return "\n".join(lines)


def export_report(record: Dict, path: str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(build_report(record), encoding="utf-8")
    return p
