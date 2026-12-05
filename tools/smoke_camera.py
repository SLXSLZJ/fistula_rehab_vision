"""摄像头链路无硬件冒烟：合成手部特征 + 页面手势事件。

测试使用临时 project_root，不读写真实训练记录/设置，也不会打开摄像头。
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
import types
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main() -> int:
    import numpy as np
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    import game.gesture_recognizer as gr
    from game import balance as B
    from game.page import GamePage
    from game.world import GameWorld

    with tempfile.TemporaryDirectory(prefix="zhangzhong_camera_") as td:
        app = QApplication.instance() or QApplication([])
        QFontDatabase.addApplicationFont("C:/Windows/Fonts/msyh.ttc")
        page = GamePage(project_root=Path(td))
        page._timer.stop()
        page.resize(B.WORLD_W, B.WORLD_H)
        page.world = GameWorld(seed=3, mode="camera")
        page.mode = "camera"
        page.state = page.STATE_PLAYING
        page.camera_active = True

        frames = []
        original_features = gr._features
        gr._features = lambda hand: frames.pop(0)
        original_perf = time.perf_counter
        clock = [time.perf_counter()]
        import game.page as page_mod
        page_mod.time.perf_counter = lambda: clock[0]

        class FakeHand:
            complete = True

        quality = types.SimpleNamespace(ok=True, score=92.0, issues=[])
        frame = np.zeros((720, 1280, 3), dtype=np.uint8)
        frame[:] = 40
        page.recognizer = gr.GestureRecognizer(
            gr.Thresholds(open_thr=1.0, closed_thr=0.5, spread_thr=1.3,
                          together_thr=0.9, pinch_thr=0.3,
                          stable_s=0.10, min_touch_s=0.15),
            on_fist=page._on_gesture_fist,
            on_together_enter=page._on_gesture_together_enter,
            on_seal=page._on_gesture_seal,
            on_spread_start=page._on_gesture_spread_start,
            spread_gate=lambda: bool(page.world is not None and page.world.domain.active),
        )

        def feed(d, s, thumb, n=1, step=0.05, target=None):
            for _ in range(n):
                dists = {"index": thumb, "middle": thumb, "ring": thumb, "pinky": thumb}
                if target is not None:
                    dists[target] = thumb
                    for key in dists:
                        if key != target:
                            dists[key] = 0.9
                frames.append((d, s, dists))
                clock[0] += step
                page._on_camera_frame(frame, FakeHand(), quality)
                page.world.update(step)

        try:
            # 开掌 -> 握拳 -> 开掌：一次出剑
            feed(1.1, 1.1, 0.9, 5)
            feed(0.4, 0.4, 0.9, 8)
            feed(1.1, 1.1, 0.9, 6)
            assert page.world.reps["fist"] == 1

            # 等过出剑抑制窗后，进入五指并拢：结阵一次
            page.world.pips = 3
            feed(1.1, 1.1, 0.9, 24)
            feed(1.1, 0.6, 0.9, 8)
            assert page.world.reps["domain"] == 1
            assert page.world.domain.active

            # 深度分指 -> 引爆；随后并拢立刻结下一发
            feed(1.1, 1.5, 0.9, 8)
            assert not page.world.domain.active
            feed(1.1, 0.6, 0.9, 8)
            assert page.world.reps["domain"] == 2
            assert page.world.domain.active

            # 结印：拇指依次触碰四指
            for target in ("index", "middle", "ring", "pinky"):
                feed(0.9, 0.5, 0.12, 6, target=target)
                feed(0.9, 0.5, 0.9, 3)
            assert page.world.reps["seal"] == 1

            # 摄像头错误回退
            page._on_camera_error("模拟摄像头不可用")
            assert page.mode == "keyboard" and not page.camera_active
        finally:
            gr._features = original_features
            page_mod.time.perf_counter = original_perf
            page.close()
            app.processEvents()

    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
