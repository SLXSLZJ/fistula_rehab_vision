"""基于视觉手势追踪的内瘘术后游戏化训练系统 —— 程序入口。

运行：
    pip install -r requirements.txt
    python main.py
"""
from __future__ import annotations

import sys


def main() -> None:
    from PySide6.QtGui import QFont
    from PySide6.QtWidgets import QApplication

    from app.config import default_config_path, load_config
    from app.theme import apply_theme
    from app.ui import MainWindow

    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei", 12))  # 适老化：默认字体放大

    config = load_config(str(default_config_path()))
    apply_theme(app)
    win = MainWindow(config)
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
