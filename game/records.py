"""游戏对局记录（与评估系统的训练记录分开保存，互不污染）。

一局游戏一行。记录只覆盖当前游戏真实产生、且有明确含义的数据：
对局信息、三种手势的动作次数/质量、构筑资源、运行上下文。
没有数据来源的字段（训练方案、目标次数、完成率、停止原因等）不进入表。
"""
from __future__ import annotations

import csv
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

APP_VERSION = "0.2-demo"
LEGACY_DIFFICULTY = "unknown"

FIELDS = [
    "record_id", "date", "start_time", "end_time", "duration_seconds",
    "mode", "run_mode", "archetype", "threat_tier", "difficulty",
    "outcome", "wave", "level", "kills", "boss_killed",
    "max_combo", "hearts", "max_hearts",
    "fist_reps", "fist_quality", "fist_perfect",
    "domain_reps", "domain_quality", "domain_perfect",
    "seal_groups", "seal_quality", "seal_perfect",
    "pips_generated", "pips_spent", "upgrades",
    "calibration_used", "camera_fps", "app_version",
]


def game_records_path(project_root: Path) -> Path:
    data_dir = Path(project_root) / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / "game_records.csv"


def _write_header(path: Path) -> None:
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        csv.DictWriter(f, fieldnames=FIELDS).writeheader()


def _normalized(row: Dict[str, str]) -> Dict[str, str]:
    """把旧版/缺字段的行映射到当前字段。"""
    out = {field: row.get(field, "") for field in FIELDS}
    if not out["difficulty"]:
        out["difficulty"] = LEGACY_DIFFICULTY
    if not out["run_mode"]:
        out["run_mode"] = "standard"
    if not out["threat_tier"]:
        out["threat_tier"] = "1"
    if not out["app_version"]:
        out["app_version"] = "legacy"
    return out


def ensure_schema(path: Path) -> Optional[Path]:
    """确保 CSV 使用当前表头；旧表头先备份再迁移，返回备份路径。"""
    path = Path(path)
    if not path.exists() or path.stat().st_size == 0:
        _write_header(path)
        return None

    with path.open("r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames or []
        rows = list(reader)
    if header == FIELDS:
        return None

    backup = path.with_name(
        f"{path.stem}_backup_{datetime.now():%Y%m%d_%H%M%S}.csv"
    )
    shutil.copy2(path, backup)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(_normalized(row))
    return backup


def save_game_record(
    project_root: Path,
    summary: dict,
    *,
    mode: str,
    difficulty: str = "",
    run_mode: str = "standard",
    archetype: str = "",
    threat_tier: int = 1,
    started_at: Optional[datetime] = None,
    ended_at: Optional[datetime] = None,
    calibration_used: bool = False,
    camera_fps: float = 0.0,
) -> Path:
    """追加一条对局记录，返回记录文件路径。"""
    path = game_records_path(project_root)
    ensure_schema(path)
    started = started_at or datetime.now()
    ended = ended_at or datetime.now()
    reps = summary.get("reps", {})
    quality = summary.get("quality", {})
    perfect = summary.get("perfect", {})
    row = {
        "record_id": uuid.uuid4().hex[:13],
        "date": started.strftime("%Y-%m-%d"),
        "start_time": started.strftime("%H:%M:%S"),
        "end_time": ended.strftime("%H:%M:%S"),
        "duration_seconds": summary.get("duration", 0),
        "mode": mode,
        "run_mode": run_mode or "standard",
        "archetype": archetype,
        "threat_tier": int(threat_tier),
        "difficulty": difficulty or LEGACY_DIFFICULTY,
        "outcome": summary.get("outcome", ""),
        "wave": summary.get("wave", ""),
        "level": summary.get("level", 1),
        "kills": summary.get("kills", 0),
        "boss_killed": summary.get("boss_killed", False),
        "max_combo": summary.get("max_combo", 0),
        "hearts": summary.get("hearts", 0),
        "max_hearts": summary.get("max_hearts", 0),
        "fist_reps": reps.get("fist", 0),
        "fist_quality": quality.get("fist", 0),
        "fist_perfect": perfect.get("fist", 0),
        "domain_reps": reps.get("domain", 0),
        "domain_quality": quality.get("domain", 0),
        "domain_perfect": perfect.get("domain", 0),
        "seal_groups": reps.get("seal", 0),
        "seal_quality": quality.get("seal", 0),
        "seal_perfect": perfect.get("seal", 0),
        "pips_generated": summary.get("pips_generated", 0),
        "pips_spent": summary.get("pips_spent", 0),
        "upgrades": ";".join(summary.get("upgrades", [])),
        "calibration_used": calibration_used,
        "camera_fps": round(float(camera_fps), 2),
        "app_version": APP_VERSION,
    }
    with path.open("a", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writerow(row)
    return path


def load_game_records(project_root: Path) -> List[Dict[str, str]]:
    """读取全部对局记录，按日期和时间倒序。"""
    path = game_records_path(project_root)
    ensure_schema(path)
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = [_normalized(row) for row in csv.DictReader(f)]
    rows.sort(key=lambda r: (r.get("date", ""), r.get("start_time", "")), reverse=True)
    return rows
