"""《掌中剑域》PySide6 主页面：游戏循环、输入、界面状态机。

键盘演示模式（课堂兜底）：
    F 按住蓄势 / 松开出剑；G 按住展开剑域 / 松开收束；T 结印；1/2/3 选卡；
    Esc 暂停；R 重开。
摄像头模式：握拳/松拳 → 出剑；张手/并拢 → 剑域；拇指依次碰四指 → 结印。
"""
from __future__ import annotations

import json
import math
import random
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontDatabase, QImage, QKeyEvent, QMouseEvent, QPainter
from PySide6.QtWidgets import QWidget

from . import balance as B
from . import renderer as R
from .history import GameHistoryPanel
from .gesture_recognizer import (
    GestureRecognizer,
    load_latest_calibration,
    thresholds_from_config,
)
from .mathutil import clamp
from .records import save_game_record
from .upgrades import Upgrade, UPGRADE_BY_ID
from .world import GameWorld


class GamePage(QWidget):
    STATE_TITLE = "title"
    STATE_SETTINGS = "settings"
    STATE_HISTORY = "history"
    STATE_ARCHETYPE = "archetype"
    STATE_PLAYING = "playing"
    STATE_UPGRADE = "upgrade"
    STATE_PAUSED = "paused"
    STATE_RESULT = "result"

    def __init__(self, project_root: Optional[Path] = None, parent=None):
        super().__init__(parent)
        self.project_root = Path(project_root or Path(__file__).resolve().parents[1])
        self.renderer = R.GameRenderer()
        ui_settings = self._load_ui_settings()
        self.show_camera_preview = bool(ui_settings.get("show_camera_preview", False))
        diff = str(ui_settings.get("difficulty", B.DEFAULT_DIFFICULTY))
        self.difficulty = diff if diff in B.DIFFICULTIES else B.DEFAULT_DIFFICULTY

        self.setFixedSize(B.WORLD_W, B.WORLD_H)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)

        self._load_fonts()
        self.state = self.STATE_TITLE
        self.anim_t = 0.0
        self.world: Optional[GameWorld] = None
        self.mode = "keyboard"
        self.run_mode = "standard"
        self.archetype = ""
        self.started_at: Optional[datetime] = None
        self.ended_at: Optional[datetime] = None

        # 键盘输入
        self._keys = set()
        self._fist_press_t: Optional[float] = None
        self._domain_pose_t = 0.0
        self._seal_pose_t = 0.0
        self._last_tick = time.perf_counter()

        # 摄像头
        self.camera_active = False
        self.camera_preview: Optional[QImage] = None
        self.camera_landmarks = None
        self.camera_pose = "neutral"
        self.camera_hand = False
        self.camera_quality = 1.0
        self.camera_issues: List[str] = []
        self.camera_error = ""
        self.calibration_used = False
        self.recognizer: Optional[GestureRecognizer] = None
        self._config: Optional[dict] = None
        self._worker = None
        self._camera = None
        self._hand_tracker = None
        self._quality = None
        self._hand_pause = False
        self._hand_lost_t = 0.0
        self._hand_present_t = 0.0

        # 界面
        self.upgrade_choices: List[Upgrade] = []
        self.result: Optional[dict] = None
        self.record_saved = False
        self.mouse_pos: Optional[QPointF] = None
        self.toast = ""
        self.toast_t = 0.0
        self.settings_message = ""
        self._qte_lost_t = 0.0

        self.history_panel = GameHistoryPanel(self.project_root, self)
        self.history_panel.setGeometry(0, 0, B.WORLD_W, B.WORLD_H)
        self.history_panel.hide()
        self.history_panel.back_requested.connect(self._close_history)

        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(16)
        self._timer.timeout.connect(self._tick)
        self._timer.start()

    # -------------------------------------------------------------- 基础
    def _ui_settings_path(self) -> Path:
        return self.project_root / "data" / "game_ui_settings.json"

    def _load_ui_settings(self) -> dict:
        try:
            return json.loads(self._ui_settings_path().read_text(encoding="utf-8"))
        except Exception:
            return {}

    def _save_ui_settings(self) -> None:
        try:
            path = self._ui_settings_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(
                {
                    "show_camera_preview": bool(self.show_camera_preview),
                    "difficulty": str(self.difficulty),
                },
                ensure_ascii=False, indent=2,
            ), encoding="utf-8")
        except Exception:
            pass

    def _load_fonts(self) -> None:
        for path in (
            "C:/Windows/Fonts/msyh.ttc",
            "C:/Windows/Fonts/msyhbd.ttc",
            "C:/Windows/Fonts/STKAITI.TTF",
            "C:/Windows/Fonts/STZHONGS.TTF",
            "C:/Windows/Fonts/bahnschrift.ttf",
            "C:/Windows/Fonts/simkai.ttf",
        ):
            try:
                QFontDatabase.addApplicationFont(path)
            except Exception:
                pass

    @property
    def hand_pause(self) -> bool:
        return self._hand_pause

    def _toast(self, text: str, seconds: float = 2.0) -> None:
        self.toast = text
        self.toast_t = max(0.5, seconds)

    # -------------------------------------------------------------- 循环
    def _tick(self) -> None:
        now = time.perf_counter()
        dt = min(max(now - self._last_tick, 0.0), B.DT_MAX)
        self._last_tick = now
        self.anim_t += dt
        self._seal_pose_t = max(0.0, self._seal_pose_t - dt)
        self._domain_pose_t = max(0.0, self._domain_pose_t - dt)
        if self.toast_t > 0.0:
            self.toast_t -= dt
        if self.state == self.STATE_PLAYING and self.world is not None:
            self._update_camera_presence(dt)
            if self.world.boss_qte_active and self.mode == "camera":
                if self.camera_hand:
                    self._qte_lost_t = 0.0
                    self.world.set_boss_qte_paused(False)
                else:
                    self._qte_lost_t += dt
                    if self._qte_lost_t >= B.BOSS_QTE_LOST_GRACE:
                        self.world.set_boss_qte_paused(True)
            else:
                self._qte_lost_t = 0.0
            if not self._hand_pause:
                self._update_poses(now)
                self.world.update(dt)
                if self.world.finished:
                    self._enter_result()
                elif self.world.pending_upgrades > 0:
                    self._enter_upgrade()
        self.update()

    def _update_poses(self, now: float) -> None:
        if self.world is None:
            return
        pose = "open"
        charge = 0.0
        charging = False
        if self.mode == "camera" and self.recognizer is not None:
            pose = self.recognizer.pose
            charge = self.recognizer.charge
            charging = self.recognizer.pose == "fist"
        if self._fist_press_t is not None:
            hold = now - self._fist_press_t
            pose = "fist"
            charging = True
            charge = clamp(hold / B.FIST_HOLD_FULL)
        elif self._domain_pose_t > 0.0:
            pose = "spread"
        elif self._seal_pose_t > 0.0:
            pose = "pinch"
        self.world.pose = pose
        self.world.fist_charging = charging
        self.world.fist_charge = charge

    def _update_camera_presence(self, dt: float) -> None:
        if not self.camera_active or self.recognizer is None:
            self._hand_pause = False
            return
        if self.recognizer.present:
            self._hand_present_t += dt
            self._hand_lost_t = 0.0
            if self._hand_pause and self._hand_present_t > 0.4:
                self._hand_pause = False
                self._toast("手部已识别，继续训练", 1.2)
        else:
            self._hand_present_t = 0.0
            self._hand_lost_t += dt
            if self._hand_lost_t > 0.9:
                self._hand_pause = True
        self.camera_pose = self.recognizer.pose
        self.camera_hand = self.recognizer.present

    # -------------------------------------------------------------- 开始 / 结束
    def start_game(self, mode: str = "keyboard", run_mode: str = "standard",
                   archetype: str = "") -> None:
        self._stop_camera()
        self.mode = mode
        self.run_mode = run_mode
        self.archetype = archetype
        self.world = GameWorld(
            seed=random.randrange(1, 1_000_000), mode=mode,
            run_mode=run_mode, archetype=archetype,
        )
        self.world.set_difficulty(self.difficulty)
        if run_mode == "endless" and archetype:
            starter = {
                "lightning": "lightning_chain",
                "poison": "poison_touch",
                "tide": "tide_hit",
            }.get(archetype)
            if starter in UPGRADE_BY_ID:
                self.world.pending_upgrades = 1
                self.world.apply_upgrade(UPGRADE_BY_ID[starter])
        self.state = self.STATE_PLAYING
        self.result = None
        self.record_saved = False
        self.upgrade_choices = []
        self.started_at = datetime.now()
        self._reset_inputs()
        self._hand_pause = False
        self._hand_lost_t = 0.0
        self._hand_present_t = 0.0
        self.calibration_used = False
        self._last_tick = time.perf_counter()
        if mode == "camera":
            ok = self._start_camera()
            if not ok:
                self.mode = "keyboard"
                self.world.mode = "keyboard"
                self._toast("摄像头不可用，已切换为键盘演示模式（键盘操作见设置）", 4.0)
        self.setFocus()

    def _reset_inputs(self) -> None:
        self._keys.clear()
        self._fist_press_t = None
        self._domain_pose_t = 0.0
        self._seal_pose_t = 0.0
        self._qte_lost_t = 0.0

    def _enter_upgrade(self) -> None:
        if self.world is None:
            return
        self.state = self.STATE_UPGRADE
        self._reset_inputs()
        self.upgrade_choices = self.world.draw_upgrade_choices(3)

    def _choose_upgrade(self, index: int) -> None:
        if self.state != self.STATE_UPGRADE or self.world is None:
            return
        if 0 <= index < len(self.upgrade_choices):
            self.world.apply_upgrade(self.upgrade_choices[index])
        if self.world.pending_upgrades > 0:
            self.upgrade_choices = self.world.draw_upgrade_choices(3)
        else:
            self.upgrade_choices = []
            self.state = self.STATE_PLAYING
            self._last_tick = time.perf_counter()

    def _enter_result(self) -> None:
        if self.world is None:
            return
        self.state = self.STATE_RESULT
        self.result = self.world.result_summary()
        self.ended_at = datetime.now()
        self._reset_inputs()
        fps = float(self._camera.fps) if self._camera is not None else 0.0
        try:
            save_game_record(
                self.project_root, self.result, mode=self.mode,
                difficulty=self.difficulty,
                run_mode=self.world.run_mode,
                archetype=self.world.archetype,
                threat_tier=self.world.threat_tier,
                started_at=self.started_at, ended_at=self.ended_at,
                calibration_used=self.calibration_used, camera_fps=fps,
            )
            self.record_saved = True
        except Exception:
            self.record_saved = False
        self._stop_camera()

    def _back_to_title(self) -> None:
        self._stop_camera()
        self.world = None
        self.result = None
        self.state = self.STATE_TITLE
        self.upgrade_choices = []
        self._hand_pause = False
        self.history_panel.hide()
        self._reset_inputs()
        self.setFocus()

    def _open_archetype(self) -> None:
        self._stop_camera()
        self.world = None
        self.state = self.STATE_ARCHETYPE
        self.upgrade_choices = []
        self._hand_pause = False
        self._reset_inputs()
        self.setFocus()

    def _close_archetype(self) -> None:
        self.state = self.STATE_TITLE
        self.setFocus()

    def _start_endless(self, archetype: str) -> None:
        if archetype not in ("lightning", "poison", "tide"):
            return
        self.archetype = archetype
        self.start_game("camera", run_mode="endless", archetype=archetype)

    def _open_history(self) -> None:
        """打开对局记录：只读 CSV，不启动摄像头。"""
        self._stop_camera()
        self.world = None
        self.state = self.STATE_HISTORY
        self.upgrade_choices = []
        self._hand_pause = False
        self._reset_inputs()
        self.history_panel.refresh()
        self.history_panel.show()
        self.history_panel.raise_()
        self.history_panel.setFocus()
        self.update()

    def _close_history(self) -> None:
        self.history_panel.hide()
        self.state = self.STATE_TITLE
        self.setFocus()
        self.update()

    def _open_settings(self) -> None:
        self._stop_camera()
        self.world = None
        self.state = self.STATE_SETTINGS
        self.upgrade_choices = []
        self._hand_pause = False
        self._reset_inputs()

    def _restart(self) -> None:
        mode = self.mode
        run_mode = self.world.run_mode if self.world is not None else self.run_mode
        archetype = self.world.archetype if self.world is not None else self.archetype
        self.start_game(mode, run_mode=run_mode, archetype=archetype)

    # -------------------------------------------------------------- 摄像头
    def _seal_context(self):
        """返回 (QTE 是否激活, 当前期望手指)，供识别器做自适应确认。"""
        if self.world is None:
            return False, None
        if self.world.boss_qte_active:
            # QTE 四指任意顺序，不指定期望手指。
            return True, None
        expected = (B.SEAL_TARGETS[self.world.seal_index]
                    if self.world.seal_index < len(B.SEAL_TARGETS) else None)
        return False, expected

    def _start_camera(self) -> bool:
        try:
            from app.camera import Camera
            from app.config import default_config_path, load_config
            from app.hand_tracker import HandTracker
            from app.image_quality import ImageQualityAssessor
            from app.pipeline import TrackingWorker
        except Exception as exc:  # 摄像头依赖缺失：退回键盘
            self.camera_error = str(exc)
            return False
        try:
            if self._config is None:
                self._config = load_config(str(default_config_path()))
            cfg = self._config
            cam_cfg = cfg.get("camera", {})
            camera = Camera(
                index=int(cam_cfg.get("index", 0)),
                width=int(cam_cfg.get("width", 1280)),
                height=int(cam_cfg.get("height", 720)),
                mirror=bool(cam_cfg.get("mirror", True)),
            )
            tracker = HandTracker(cfg)
            quality = ImageQualityAssessor(cfg)
            worker = TrackingWorker(camera, tracker, quality)
            worker.frame_ready.connect(self._on_camera_frame)
            worker.error.connect(self._on_camera_error)
            calibration = load_latest_calibration(self.project_root)
            self.recognizer = GestureRecognizer(
                thresholds_from_config(cfg, calibration),
                on_fist=self._on_gesture_fist,
                on_together_enter=self._on_gesture_together_enter,
                on_seal=self._on_gesture_seal,
                on_hint=lambda msg: self._toast(msg, 1.2),
                on_spread_start=self._on_gesture_spread_start,
                # 分指只在剑域展开期间作为游戏状态存在
                spread_gate=lambda: bool(self.world is not None and self.world.domain.active),
                seal_context=self._seal_context,
            )
            self.calibration_used = bool(calibration)
            self._camera = camera
            self._hand_tracker = tracker
            self._quality = quality
            self._worker = worker
            worker.start()
            self.camera_active = True
            self.camera_error = ""
            if calibration:
                self._toast("已载入个体化标定阈值", 2.0)
            return True
        except Exception as exc:
            self.camera_error = str(exc)
            return False

    def _stop_camera(self) -> None:
        worker = self._worker
        self._worker = None
        if worker is not None:
            try:
                worker.stop()
                worker.wait(1500)
            except Exception:
                pass
        for obj in (self._camera, self._hand_tracker, self._quality):
            try:
                if obj is not None and hasattr(obj, "release"):
                    obj.release()
                elif obj is not None and hasattr(obj, "close"):
                    obj.close()
            except Exception:
                pass
        self._camera = None
        self._hand_tracker = None
        self._quality = None
        self.camera_active = False
        self.recognizer = None
        self.camera_preview = None
        self.camera_landmarks = None

    def _on_camera_frame(self, frame, hand, quality) -> None:
        self.camera_hand = hand is not None and getattr(hand, "complete", False)
        self.camera_landmarks = hand if self.camera_hand else None
        self.camera_quality = clamp(float(quality.score) / 100.0)
        self.camera_issues = list(quality.issues)
        try:
            import cv2
            small = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
            img = QImage(small.data, small.shape[1], small.shape[0],
                         int(small.strides[0]), QImage.Format_BGR888).copy()
            self.camera_preview = img
        except Exception:
            pass
        if self.state == self.STATE_PLAYING and self.recognizer is not None:
            self.recognizer.update(hand, quality, time.perf_counter())
            self.camera_pose = self.recognizer.pose

    def _on_camera_error(self, message: str) -> None:
        self.camera_error = str(message)
        self._toast("摄像头不可用：" + str(message) + "（已切换键盘演示，键盘操作见设置）", 4.0)
        self._stop_camera()
        self.camera_active = False
        self.mode = "keyboard"
        if self.world is not None:
            self.world.mode = "keyboard"

    # 摄像头手势回调（带状态保护，暂停/结算时不生效）
    def _can_accept_gesture(self) -> bool:
        return (self.state == self.STATE_PLAYING and self.world is not None
                and not self._hand_pause)

    def _on_gesture_fist(self, quality: float, hold: float) -> None:
        if not self._can_accept_gesture():
            return
        self.world.cast_fist(quality, hold)

    def _on_gesture_spread_start(self) -> None:
        """进入深度分指：若剑域已展开，则张开 = 引爆。"""
        if not self._can_accept_gesture():
            return
        if self.world.domain.active:
            self.world.detonate_domain()

    def _on_gesture_together_enter(self, quality: float) -> None:
        """进入五指并拢伸直：结阵，展开剑域。"""
        if not self._can_accept_gesture():
            return
        # 开局 1.2 秒内不结阵，避免玩家还在摆放手掌就触发一次训练计数
        if self.world.time < 1.2:
            self._toast("准备中 · 稍后再并拢", 0.9)
            return
        if self.world.domain.active:
            self._toast("剑域已展开 · 张开引爆或等待收束", 1.4)
            return
        if self.world.domain_lock > 0.0:
            self._toast("剑域收束中 · 请重新并拢一次", 1.1)
            return
        if not self.world.cast_domain(quality):
            self._toast("请先张开手，再并拢一次", 1.2)

    def _on_gesture_seal(self, target: str, quality: float) -> None:
        if not self._can_accept_gesture():
            return
        if self.world.boss_qte_active:
            self.world.qte_touch(target, quality)
            return
        expected = (B.SEAL_TARGETS[self.world.seal_index]
                    if self.world.seal_index < len(B.SEAL_TARGETS) else None)
        if target == expected:
            self.world.tap_seal(quality)
        else:
            label = B.SEAL_LABELS.get(expected or "", "")
            self._toast(f"请先触碰{label}" if label else "剑印未成", 1.2)

    # -------------------------------------------------------------- 键盘
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.isAutoRepeat():
            return
        key = event.key()
        now = time.perf_counter()
        if self.state == self.STATE_TITLE:
            if key == Qt.Key_H:
                self._open_history()
            elif key == Qt.Key_E:
                self._open_archetype()
            elif key in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
                self.start_game("camera")
            return
        if self.state == self.STATE_HISTORY:
            if key in (Qt.Key_Escape, Qt.Key_H):
                self._close_history()
            return
        if self.state == self.STATE_ARCHETYPE:
            if key in (Qt.Key_Escape,):
                self._close_archetype()
            elif key in (Qt.Key_1, Qt.Key_2, Qt.Key_3):
                self._start_endless({Qt.Key_1: "lightning", Qt.Key_2: "poison",
                                     Qt.Key_3: "tide"}[key])
            return
        if self.state == self.STATE_SETTINGS:
            if key in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
                self._back_to_title()
            return
        if self.state == self.STATE_UPGRADE:
            if self.mode == "keyboard" and key in (Qt.Key_1, Qt.Key_2, Qt.Key_3):
                self._choose_upgrade({Qt.Key_1: 0, Qt.Key_2: 1, Qt.Key_3: 2}[key])
            return
        if self.state == self.STATE_PAUSED:
            if key == Qt.Key_Escape:
                self.state = self.STATE_PLAYING
                self._last_tick = time.perf_counter()
            elif key == Qt.Key_R:
                self._restart()
            return
        if self.state == self.STATE_RESULT:
            if key in (Qt.Key_R, Qt.Key_Space):
                self._restart()
            elif key == Qt.Key_Escape:
                self._back_to_title()
            return
        if self.state != self.STATE_PLAYING or self.world is None:
            return
        if key == Qt.Key_Escape:
            self.state = self.STATE_PAUSED
            self._reset_inputs()
            return
        # 键盘招式只在"键盘演示模式"里生效；手势模式默认隐藏键盘操作
        if self.mode != "keyboard":
            return
        if key == Qt.Key_F:
            self._fist_press_t = now
        elif key == Qt.Key_G:
            if self.world.domain.active:
                if self.world.detonate_domain():
                    self._domain_pose_t = 0.25
                else:
                    self._toast("剑域尚未展开", 0.9)
            elif self.world.cast_domain(B.DOMAIN_CAST_QUALITY_KEYBOARD):
                self._domain_pose_t = 0.25
            elif self.world.domain_lock > 0.0:
                self._toast("剑域调息中…", 0.9)
            else:
                self._toast("剑域已展开", 0.9)
        elif key == Qt.Key_T:
            if self.world.boss_qte_active:
                for target in B.SEAL_TARGETS:
                    if target not in self.world.boss_qte_fingers:
                        self.world.qte_touch(target, 0.85)
                        self._seal_pose_t = 0.22
                        break
            elif self.world.tap_seal(0.85) is not None:
                self._seal_pose_t = 0.22

    def keyReleaseEvent(self, event: QKeyEvent) -> None:
        if event.isAutoRepeat():
            return
        key = event.key()
        now = time.perf_counter()
        if key == Qt.Key_F and self._fist_press_t is not None:
            hold = max(0.0, now - self._fist_press_t)
            self._fist_press_t = None
            if (self.mode == "keyboard" and self.state == self.STATE_PLAYING
                    and self.world is not None):
                quality = clamp(0.30 + 0.55 * clamp(hold / B.FIST_HOLD_FULL))
                self.world.cast_fist(quality, hold)

    # -------------------------------------------------------------- 鼠标
    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        self.mouse_pos = event.position()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() != Qt.LeftButton:
            return
        pos = event.position()
        if self.state == self.STATE_TITLE:
            if R.TITLE_BUTTONS["history"].contains(pos):
                self._open_history()
            elif R.TITLE_BUTTONS["endless"].contains(pos):
                self._open_archetype()
            elif R.TITLE_BUTTONS["camera"].contains(pos):
                self.start_game("camera")
            elif R.TITLE_BUTTONS["settings"].contains(pos):
                self._open_settings()
        elif self.state == self.STATE_ARCHETYPE:
            for key in ("lightning", "poison", "tide"):
                if R.ARCHETYPE_BUTTONS[key].contains(pos):
                    self._start_endless(key)
                    break
            else:
                if R.ARCHETYPE_BUTTONS["back"].contains(pos):
                    self._close_archetype()
        elif self.state == self.STATE_SETTINGS:
            if R.SETTINGS_BUTTONS["keyboard"].contains(pos):
                self.start_game("keyboard")
            elif R.SETTINGS_BUTTONS["camera_preview"].contains(pos):
                self.show_camera_preview = not self.show_camera_preview
                self._save_ui_settings()
            elif R.SETTINGS_BUTTONS["back"].contains(pos):
                self._back_to_title()
            else:
                for key in B.DIFFICULTY_ORDER:
                    if R.SETTINGS_BUTTONS[f"diff_{key}"].contains(pos):
                        if self.difficulty != key:
                            self.difficulty = key
                            self._save_ui_settings()
                        break
        elif self.state == self.STATE_PLAYING:
            # 手势模式没有键盘也能暂停：点右上角「暂停」按钮
            if (self.camera_active and self.world is not None
                    and R.HUD_PAUSE_BUTTON.contains(pos)):
                self.state = self.STATE_PAUSED
                self._reset_inputs()
                self._last_tick = time.perf_counter()
        elif self.state == self.STATE_UPGRADE:
            for i, rect in enumerate(R.CARD_RECTS):
                if rect.contains(pos):
                    self._choose_upgrade(i)
                    break
        elif self.state == self.STATE_PAUSED:
            if R.PAUSE_BUTTONS["resume"].contains(pos):
                self.state = self.STATE_PLAYING
                self._last_tick = time.perf_counter()
            elif R.PAUSE_BUTTONS["restart"].contains(pos):
                self._restart()
            elif R.PAUSE_BUTTONS["title"].contains(pos):
                self._back_to_title()
        elif self.state == self.STATE_RESULT:
            if R.RESULT_BUTTONS["again"].contains(pos):
                self._restart()
            elif R.RESULT_BUTTONS["title"].contains(pos):
                self._back_to_title()

    # -------------------------------------------------------------- 绘制
    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        try:
            if self.state == self.STATE_HISTORY:
                painter.fillRect(0, 0, B.WORLD_W, B.WORLD_H, QColor("#070b12"))
            else:
                self.renderer.draw(painter, self)
        finally:
            painter.end()

    def closeEvent(self, event) -> None:
        # 关闭窗口时确保摄像头线程释放，避免 QThread 仍在运行时销毁
        self._stop_camera()
        super().closeEvent(event)
