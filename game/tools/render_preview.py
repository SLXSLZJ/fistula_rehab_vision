"""离屏渲染预览工具（开发/验收用，不影响游戏运行）。

用法：
    D:\\fistula_venv\\Scripts\\python.exe game\\tools\\render_preview.py
输出到 D:\\工作区\\game_preview\\*.png
"""
from __future__ import annotations

import math
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QPointF  # noqa: E402
from PySide6.QtGui import QColor, QFontDatabase, QImage, QPainter  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from game import balance as B  # noqa: E402
from game.page import GamePage  # noqa: E402

OUT = Path("D:/工作区/game_preview")
OUT.mkdir(parents=True, exist_ok=True)


def make_page() -> QApplication:
    app = QApplication.instance() or QApplication([])
    for path in (
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/STKAITI.TTF",
        "C:/Windows/Fonts/STZHONGS.TTF",
        "C:/Windows/Fonts/bahnschrift.ttf",
    ):
        QFontDatabase.addApplicationFont(path)
    return app


APP = make_page()
page = GamePage(project_root=ROOT)
page._timer.stop()
page.resize(B.WORLD_W, B.WORLD_H)


def shot(name: str) -> None:
    img = QImage(B.WORLD_W, B.WORLD_H, QImage.Format_ARGB32)
    img.fill(0)
    painter = QPainter(img)
    try:
        page.render(painter, QPointF(0, 0).toPoint())
    finally:
        painter.end()
    path = OUT / f"{name}.png"
    img.save(str(path))
    print("saved", path)


# ---------------------------------------------------------------- 01 标题
page.state = page.STATE_TITLE
page.anim_t = 2.4
page.mouse_pos = QPointF(640, 546)
shot("01_title")

# ---------------------------------------------------------------- 09 设置
page.state = page.STATE_SETTINGS
page.mouse_pos = QPointF(500, 350)
page.show_camera_preview = False
page.difficulty = B.DEFAULT_DIFFICULTY
page.anim_t = 2.8
shot("09_settings")

# 摄像头预览假图（仅用于截图布局）
preview = QImage(320, 180, QImage.Format_ARGB32)
preview.fill(QColor("#0B1220"))
pp = QPainter(preview)
for i in range(5):
    pp.setPen(QColor(40 + i * 8, 60 + i * 8, 90 + i * 8))
    pp.drawEllipse(160 - i * 10, 90 - i * 8, 40 + i * 20, 30 + i * 16)
pp.setPen(QColor("#57E2D8"))
pp.drawEllipse(130, 60, 60, 60)
pp.end()

# ---------------------------------------------------------------- 02 战斗（手势模式）
page.start_game("keyboard")
page._timer.stop()
page.mode = "camera"
page.camera_active = True
page.camera_preview = preview
page.camera_hand = True
page.camera_pose = "together"
page.camera_quality = 0.86
page.camera_issues = []
page.calibration_used = True
page.show_camera_preview = False
w = page.world
w.time = 92.0
w.level = 3
w.xp = 14.0
w.kills = 47
w.combo = 12
w.max_combo = 12
w.pips = 3
for kind, ang, r in (
    ("blob", -0.35, 250), ("blob", -0.05, 215), ("blob", 0.22, 270),
    ("shell", 0.62, 190), ("charger", -0.72, 205), ("blob", 0.95, 235),
    ("blob", 1.6, 265), ("blob", 2.4, 205), ("shell", 2.9, 180),
    ("blob", 3.6, 250), ("blob", 4.4, 215), ("blob", 5.2, 240),
    ("blob", 0.05, 160), ("blob", 2.1, 165),
):
    e = w.spawn_enemy(kind, B.CORE_X + math.cos(ang) * r, B.CORE_Y + math.sin(ang) * r)
    if e is not None:
        e.spawn_t = 0.0
        e.phase = ang
w.cast_fist(0.94)
w.pips = 5
w.cast_domain(0.86)
w.update(0.18)
w.tap_seal(0.93)
w.update(0.36)
w.tap_seal(0.88)
w.update(0.10)
page.state = page.STATE_PLAYING
page._hand_pause = False
page.anim_t = 3.2
shot("02_combat")

# ---------------------------------------------------------------- 10 完美收剑窗口
w.sword_recall_window = B.SWORD_PERFECT_WINDOW
page.anim_t = 3.35
shot("10_recall")
w.sword_recall_window = 0.0

# ---------------------------------------------------------------- 03 升级
page.state = page.STATE_UPGRADE
page.upgrade_choices = w.draw_upgrade_choices(3)
page.mouse_pos = QPointF(640, 380)
shot("03_upgrade")

# ---------------------------------------------------------------- 04 BOSS
w.boss_spawned = True
w.boss = w.spawn_enemy("boss", B.CORE_X + 130, B.CORE_Y - 170)
w.boss.spawn_t = 0.0
w.boss.hp = w.boss.max_hp * 0.55
w.time = 188.0
w.pips = 4
w.tap_seal(0.9)
w.tap_seal(0.9)
w.boss.state = "recover"
w.boss.state_t = 0.45
w._fire_boss_bolts(w.boss)
for i, bolt in enumerate(w.boss_bolts):
    bolt.x = 760 - i * 35
    bolt.y = 230 + i * 45
page.state = page.STATE_PLAYING
page.upgrade_choices = []
page.anim_t = 4.2
shot("04_boss")

# 摄像头截图使用干净的世界（无 Boss）
w.enemies = [e for e in w.enemies if e.kind != "boss"]
w.boss = None
w.boss_spawned = False
w.boss_killed = False
w.time = 95.0

# ---------------------------------------------------------------- 05 摄像头预览（设置开启后）
page.camera_active = True
page.camera_preview = preview
page.camera_hand = True
page.camera_pose = "fist"
page.camera_quality = 0.82
page.camera_issues = []
page.show_camera_preview = True
w.time = 95.0
page.state = page.STATE_PLAYING
page.anim_t = 5.0
shot("05_camera")
page.show_camera_preview = False

# ---------------------------------------------------------------- 06 暂停
page.state = page.STATE_PAUSED
page.mouse_pos = QPointF(640, 467)
shot("06_pause")

# ---------------------------------------------------------------- 07 手部丢失暂停
page.camera_active = True
page.camera_hand = False
page._hand_pause = True
page.state = page.STATE_PLAYING
shot("07_hand_pause")

# ---------------------------------------------------------------- 08 结算
page._stop_camera()
w.outcome = "win"
w.time = 233.0
w.kills = 186
w.level = 7
w.max_combo = 41
w.boss_killed = True
w.reps = {"fist": 71, "domain": 23, "seal": 9}
w.quality_sum = {"fist": 71 * 0.78, "domain": 23 * 0.74, "seal": 9 * 0.86}
w.perfect = {"fist": 18, "domain": 4, "seal": 3}
w.upgrade_names = ["剑心", "分光", "剑域·广", "印·锋", "剑气盈", "剑鸣"]
w.hearts = 2
w.max_hearts = 6
w.total_pips_generated = 142
w.total_pips_spent = 138
page.result = w.result_summary()
page.record_saved = True
page.state = page.STATE_RESULT
page.anim_t = 6.0
shot("08_result")

print("done")
