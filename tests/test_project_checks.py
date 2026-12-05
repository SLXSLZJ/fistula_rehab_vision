"""Project self-check tests: a deliberately broken copy must be reported."""
from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tools.run_game import check_project


class TestProjectCheck(unittest.TestCase):
    def test_bad_settings_are_reported(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            data = root / "data"
            data.mkdir()
            (data / "game_ui_settings.json").write_text(
                json.dumps({"difficulty": "not-a-difficulty"}),
                encoding="utf-8",
            )
            issues = check_project(root)
            self.assertTrue(any("难度非法" in issue for issue in issues))

    def test_valid_minimal_copy_passes_data_checks(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            data = root / "data"
            data.mkdir()
            (data / "game_ui_settings.json").write_text(
                json.dumps({"difficulty": "guardian", "show_camera_preview": False}),
                encoding="utf-8",
            )
            from game.records import FIELDS, game_records_path
            import csv
            with game_records_path(root).open("w", encoding="utf-8-sig", newline="") as f:
                csv.DictWriter(f, fieldnames=FIELDS).writeheader()
            self.assertEqual(check_project(root), [])

    def test_old_csv_header_is_reported(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            data = root / "data"
            data.mkdir()
            (data / "game_ui_settings.json").write_text(
                json.dumps({"difficulty": "guardian"}), encoding="utf-8"
            )
            path = data / "game_records.csv"
            path.write_text("record_id,patient_id,notes\nold1,P1,legacy\n",
                            encoding="utf-8-sig")
            issues = check_project(root)
            self.assertTrue(any("表头" in issue for issue in issues))


if __name__ == "__main__":
    unittest.main()
