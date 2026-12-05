"""Game CSV schema, legacy migration, and history loader tests."""
from __future__ import annotations

import csv
import tempfile
import unittest
from pathlib import Path

from game.records import (
    APP_VERSION,
    FIELDS,
    LEGACY_DIFFICULTY,
    game_records_path,
    load_game_records,
    save_game_record,
)


class TestGameRecords(unittest.TestCase):
    def test_schema_has_no_legacy_plan_fields(self) -> None:
        self.assertIn("difficulty", FIELDS)
        self.assertIn("app_version", FIELDS)
        self.assertNotIn("patient_id", FIELDS)
        self.assertNotIn("notes", FIELDS)
        self.assertNotIn("training_plan_type", FIELDS)

    def test_legacy_header_is_migrated_with_backup(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            path = game_records_path(root)
            old_fields = ["record_id", "date", "start_time", "patient_id",
                          "notes", "fist_reps"]
            with path.open("w", newline="", encoding="utf-8-sig") as f:
                writer = csv.DictWriter(f, fieldnames=old_fields)
                writer.writeheader()
                writer.writerow({
                    "record_id": "old1", "date": "2026-01-01",
                    "start_time": "10:00:00", "patient_id": "P1",
                    "notes": "legacy", "fist_reps": "10",
                })
            rows = load_game_records(root)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["difficulty"], LEGACY_DIFFICULTY)
            self.assertEqual(rows[0]["app_version"], "legacy")
            self.assertEqual(rows[0]["fist_reps"], "10")
            self.assertNotIn("patient_id", rows[0])
            self.assertTrue(list(path.parent.glob("game_records_backup_*.csv")))
            with path.open(encoding="utf-8-sig", newline="") as f:
                self.assertEqual(csv.DictReader(f).fieldnames, FIELDS)

    def test_save_and_load_current_record(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            summary = {
                "outcome": "win", "duration": 120.0, "wave": "终阵 · 巨影",
                "level": 5, "kills": 50, "boss_killed": True, "max_combo": 20,
                "hearts": 3, "max_hearts": 5,
                "reps": {"fist": 40, "domain": 10, "seal": 2},
                "quality": {"fist": 88.5, "domain": 72.0, "seal": 80.0},
                "perfect": {"fist": 20, "domain": 2, "seal": 1},
                "pips_generated": 60, "pips_spent": 50,
                "upgrades": ["剑鸣", "巨阙"],
            }
            save_game_record(root, summary, mode="camera", difficulty="guardian",
                             calibration_used=True, camera_fps=30.0)
            rows = load_game_records(root)
            self.assertEqual(len(rows), 1)
            row = rows[0]
            self.assertEqual(row["difficulty"], "guardian")
            self.assertEqual(row["run_mode"], "standard")
            self.assertEqual(row["threat_tier"], "1")
            self.assertEqual(row["app_version"], APP_VERSION)
            self.assertEqual(row["fist_reps"], "40")
            self.assertEqual(row["fist_quality"], "88.5")
            self.assertEqual(row["upgrades"], "剑鸣;巨阙")
            self.assertEqual(row["calibration_used"], "True")
            self.assertNotIn("notes", row)
            self.assertNotIn("patient_id", row)

    def test_endless_fields_are_saved(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            save_game_record(
                root,
                {"outcome": "lose", "duration": 300.0, "reps": {}, "quality": {},
                 "perfect": {}, "upgrades": []},
                mode="keyboard", difficulty="array",
                run_mode="endless", archetype="poison", threat_tier=3,
            )
            row = load_game_records(root)[0]
            self.assertEqual(row["run_mode"], "endless")
            self.assertEqual(row["archetype"], "poison")
            self.assertEqual(row["threat_tier"], "3")


if __name__ == "__main__":
    unittest.main()
