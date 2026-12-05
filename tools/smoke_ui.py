"""UI 交互冒烟：使用临时 project_root，不读写真实患者记录和设置。

覆盖：对局记录入口/返回、设置与难度、键盘模式招式、摄像头模式键盘锁定、暂停恢复。
"""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QFontDatabase, QKeyEvent
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from game import renderer as R
    from game.page import GamePage

    with tempfile.TemporaryDirectory(prefix="zhangzhong_ui_") as td:
        temp_root = Path(td)
        data_dir = temp_root / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        for name in ("game_records.csv", "game_ui_settings.json",
                     "calibration_profiles.json"):
            src = ROOT / "data" / name
            if src.exists():
                shutil.copy2(src, data_dir / name)

        app = QApplication.instance() or QApplication([])
        for font_path in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/msyhbd.ttc"):
            try:
                QFontDatabase.addApplicationFont(font_path)
            except Exception:
                pass

        page = GamePage(project_root=temp_root)
        page._timer.stop()
        page.resize(1280, 720)
        page.show()
        page.setFocus()

        def click(rect):
            QTest.mouseClick(page, Qt.LeftButton, Qt.NoModifier, rect.center().toPoint())
            app.processEvents()

        def press(key):
            page.keyPressEvent(QKeyEvent(QEvent.KeyPress, key, Qt.NoModifier))

        def release(key):
            page.keyReleaseEvent(QKeyEvent(QEvent.KeyRelease, key, Qt.NoModifier))

        try:
            # 标题 -> 对局记录 -> 返回标题
            assert page.state == page.STATE_TITLE
            click(R.TITLE_BUTTONS["history"])
            print("after history click:", page.state,
                  "rows:", page.history_panel.table.rowCount())
            assert page.state == page.STATE_HISTORY
            assert page.history_panel.isVisible()
            assert page.history_panel.table.rowCount() >= 1
            page.history_panel.refresh_btn.click()
            app.processEvents()
            page.history_panel.back_btn.click()
            app.processEvents()
            assert page.state == page.STATE_TITLE
            assert not page.history_panel.isVisible()

            # 标题 -> 无尽流派选择 -> 启动引雷 -> 返回标题
            click(R.TITLE_BUTTONS["endless"])
            assert page.state == page.STATE_ARCHETYPE
            click(R.ARCHETYPE_BUTTONS["back"])
            assert page.state == page.STATE_TITLE
            click(R.TITLE_BUTTONS["endless"])
            page._start_camera = lambda: False
            click(R.ARCHETYPE_BUTTONS["lightning"])
            assert page.state == page.STATE_PLAYING
            assert page.world.run_mode == "endless"
            assert page.world.archetype == "lightning"
            assert page.world.upgrade_levels.get("lightning_chain", 0) == 1
            page.world._finish("lose")
            page._enter_result()
            assert page.state == page.STATE_RESULT
            assert page.result["run_mode"] == "endless"
            assert page.record_saved
            page._back_to_title()

            # 标题 -> 设置 -> 键盘演示
            click(R.TITLE_BUTTONS["settings"])
            assert page.state == page.STATE_SETTINGS

            initial_difficulty = page.difficulty
            for key in ("array", "rehab", "guardian"):
                click(R.SETTINGS_BUTTONS[f"diff_{key}"])
                assert page.difficulty == key
            if page.difficulty != initial_difficulty:
                click(R.SETTINGS_BUTTONS[f"diff_{initial_difficulty}"])
                assert page.difficulty == initial_difficulty

            preview_before = page.show_camera_preview
            click(R.SETTINGS_BUTTONS["camera_preview"])
            assert page.show_camera_preview != preview_before
            click(R.SETTINGS_BUTTONS["camera_preview"])
            assert page.show_camera_preview == preview_before

            click(R.SETTINGS_BUTTONS["keyboard"])
            page._timer.stop()
            assert page.state == page.STATE_PLAYING and page.mode == "keyboard"
            assert page.world.difficulty_key == page.difficulty

            # 键盘模式 F/G/T
            pips_before = page.world.pips
            press(Qt.Key_F)
            page._fist_press_t -= 1.5
            release(Qt.Key_F)
            assert page.world.reps["fist"] == 1
            assert page.world.pips > pips_before

            press(Qt.Key_G)
            assert page.world.domain.active
            press(Qt.Key_G)
            assert not page.world.domain.active

            # 摄像头模式下键盘招式不生效（不真正启动摄像头线程）
            page._start_camera = lambda: False
            page.start_game("camera")
            page._timer.stop()
            page.mode = "camera"
            page.world.mode = "camera"
            page.camera_active = True
            page.camera_preview = None
            page._hand_pause = False
            page.world.pips = 0
            page.world.reps = {"fist": 0, "domain": 0, "seal": 0}
            press(Qt.Key_F)
            page._fist_press_t = None
            release(Qt.Key_F)
            press(Qt.Key_G)
            press(Qt.Key_T)
            assert page.world.reps == {"fist": 0, "domain": 0, "seal": 0}
            assert not page.world.domain.active
            assert page.world.seal_index == 0

            # 摄像头模式右上角暂停/恢复
            click(R.HUD_PAUSE_BUTTON)
            assert page.state == page.STATE_PAUSED
            click(R.PAUSE_BUTTONS["resume"])
            assert page.state == page.STATE_PLAYING

            # 键盘 QTE：四指格挡
            page.start_game("keyboard")
            page._timer.stop()
            page.world._spawners = []
            boss = page.world.spawn_enemy("boss", 740, 360)
            boss.spawn_t = 0.0
            boss.attack_cd = 0.0
            boss.ranged_t = 999.0
            boss.special_t = 999.0
            page.world._update_boss(boss, 1.0 / 60.0, boss.speed)
            assert page.world.boss_qte_active
            for _ in range(4):
                press(Qt.Key_T)
            assert page.world.boss_qte_success
            assert not page.world.boss_qte_active
        finally:
            page.close()
            app.processEvents()

    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
