"""《掌中剑域》程序入口。

运行：
    D:\\fistula_venv\\Scripts\\python.exe main_game.py
    python main_game.py --camera   # 直接进入摄像头模式
    python main_game.py --demo     # 直接进入键盘演示
"""
from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(PROJECT_ROOT))


def main() -> None:
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication

    from game.page import GamePage

    app = QApplication(sys.argv)
    app.setApplicationName("掌中剑域")
    for font_path in (
        "C:/Windows/Fonts/msyh.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/STKAITI.TTF",
        "C:/Windows/Fonts/STZHONGS.TTF",
        "C:/Windows/Fonts/bahnschrift.ttf",
    ):
        try:
            QFontDatabase.addApplicationFont(font_path)
        except Exception:
            pass

    page = GamePage(project_root=PROJECT_ROOT)
    page.setWindowTitle("掌中剑域 —— 内瘘术后手功能训练游戏化延伸")
    screen = app.primaryScreen()
    if screen is not None:
        geo = screen.availableGeometry()
        page.move(geo.center().x() - page.width() // 2,
                  geo.center().y() - page.height() // 2)
    page.show()
    page.activateWindow()
    page.setFocus()

    args = set(sys.argv[1:])
    if "--camera" in args:
        page.start_game("camera")
    elif "--demo" in args:
        page.start_game("keyboard")

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
