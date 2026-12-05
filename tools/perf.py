"""Offscreen render/tick performance measurement.

Runs a synthetic combat scene in a temporary project_root; no camera and no
real record writes. Output is a development check, not a player benchmark.
"""
from __future__ import annotations

import math
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    from game import balance as B
    from game.page import GamePage

    with tempfile.TemporaryDirectory(prefix="zhangzhong_perf_") as td:
        app = QApplication.instance() or QApplication([])
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        page = GamePage(project_root=Path(td))
        page.resize(B.WORLD_W, B.WORLD_H)
        page.show()
        page.start_game("keyboard")
        world = page.world
        world.time = 90.0
        for i in range(24):
            enemy = world.spawn_enemy(
                "blob",
                B.CORE_X + math.cos(i) * 220,
                B.CORE_Y + math.sin(i) * 220,
            )
            enemy.spawn_t = 0.0
        world.pips = 5
        world.cast_fist(0.95)
        world.cast_domain(0.85)
        world.tap_seal(0.9)
        world.update(0.3)

        counts = {"tick": 0}
        original_tick = page._tick

        def counted():
            counts["tick"] += 1
            original_tick()

        page._tick = counted
        page._timer.timeout.disconnect()
        page._timer.timeout.connect(counted)

        start = time.perf_counter()
        for _ in range(20):
            page.grab()
        elapsed = time.perf_counter() - start
        print("grab avg ms", round(elapsed / 20 * 1000, 2))

        QTimer.singleShot(3000, app.quit)
        app.exec()
        print("ticks in ~3s", counts["tick"], "=> fps",
              round(counts["tick"] / 3.0, 1))
        page._timer.stop()
        page.close()
        app.processEvents()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
