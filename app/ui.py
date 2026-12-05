"""PySide6 界面：首页 / 标定 / 训练 / 结果 / 历史 五页。

线程模型：TrackingWorker 后台采集+识别，GUI 主线程只做渲染与状态汇总。
"""
from __future__ import annotations

import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

import cv2
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QFont, QImage, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QScrollArea,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .calibration import CalibrationSession, latest_profile, save_profile
from .camera import Camera, list_cameras
from .finger_spread import FingerSpread
from .fist_open_close import FistOpenClose
from .thumb_opposition import ThumbOpposition
from .hand_pose_guide import HandPoseGuide
from .hand_tracker import HandTracker
from .image_quality import ImageQualityAssessor
from .pages.history import HistoryPage
from .pipeline import Pipeline, TrackingWorker, draw_hand_overlay, draw_pose_guide
from .recorder import Recorder
from .report import export_report
from .safety import DISCLAIMER, PROHIBITED_CLAIMS, SAFETY_REMINDER, SafetyQuestionnaire
from .scoring import score_exercise
from .state_machine import StateMachineConfig
from .theme import COLORS
from .widgets import Badge, Card, ProgressRing, StatBar, StepIndicator

EXERCISE_KEYS = {
    "握拳/松拳": "fist_open_close",
    "手指张开/并拢": "finger_spread",
    "拇指对指": "thumb_opposition",
}
PLANS = ["基础内瘘锻炼方案", "手部功能维护方案", "精细运动协调方案"]

PLAN_ACTIONS = {
    "基础内瘘锻炼方案": ["握拳/松拳"],
    "手部功能维护方案": ["握拳/松拳", "手指张开/并拢"],
    "精细运动协调方案": ["握拳/松拳", "手指张开/并拢", "拇指对指"],
}

# 选中动作时加载的推荐目标与保持时间
EXERCISE_DEFAULTS = {
    "握拳/松拳": {"target": 20, "hold": 3.0},
    "手指张开/并拢": {"target": 20, "hold": 3.0},
    "拇指对指": {"target": 5, "hold": 1.0},
}

EXERCISE_META = {
    "握拳/松拳": {
        "description": "促进局部血流、辅助内瘘成熟，是本系统核心锻炼动作。",
        "badge_text": "核心动作",
        "badge_kind": "success",
    },
    "手指张开/并拢": {
        "description": "维持手部关节活动度，防止僵硬与废用性功能下降。",
        "badge_text": "辅助动作",
        "badge_kind": "info",
    },
    "拇指对指": {
        "description": "用拇指依次触碰食指、中指、无名指、小指，维持手指精细协调。",
        "badge_text": "精细动作",
        "badge_kind": "info",
    },
}

STATE_LABELS = {
    "握拳/松拳": {
        "OPEN": "张开", "HALF": "半握拳", "CLOSED": "握拳保持",
        "CLOSING": "握拳中", "OPENING": "松开中", "INVALID": "无效",
    },
    "手指张开/并拢": {
        "TOGETHER": "并拢", "SPREAD": "张开保持", "MOVING": "移动中",
        "INVALID": "无效",
    },
    "拇指对指": {
        "RELEASE": "松开", "TOUCH_INDEX": "触碰食指", "TOUCH_MIDDLE": "触碰中指",
        "TOUCH_RING": "触碰无名指", "TOUCH_PINKY": "触碰小指", "INVALID": "无效",
    },
}


def _section_title(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("SectionTitle")
    return label


def bgr_to_qimage(frame) -> QImage:
    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    h, w, ch = rgb.shape
    return QImage(rgb.data, w, h, ch * w, QImage.Format_RGB888).copy()


def draw_pause_overlay(frame):
    """暂停时在视频帧上叠加半透明遮罩（不含中文）。"""
    out = cv2.addWeighted(frame, 0.4, frame * 0, 0.6, 0)
    h, w = out.shape[:2]
    cv2.putText(out, "PAUSED", (w // 2 - 110, h // 2),
                cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255), 3, cv2.LINE_AA)
    return out


def create_exercise(name: str, config: dict, cal: Optional[dict] = None):
    key = EXERCISE_KEYS[name]
    ex_cfg = dict(config.get("exercises", {}).get(key, {}))
    sm_cfg = StateMachineConfig.from_dict(config.get("state_machine", {}))
    if name == "握拳/松拳":
        ex = FistOpenClose(ex_cfg, sm_cfg)
    elif name == "手指张开/并拢":
        ex = FingerSpread(ex_cfg, sm_cfg)
    elif name == "拇指对指":
        ex = ThumbOpposition(ex_cfg, sm_cfg)
    else:
        raise ValueError(f"未知动作：{name}")
    if cal:
        ex.apply_calibration(cal)
    return ex


class CameraPage(QWidget):
    """含视频显示与后台采集线程的页面基类。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.video_label = QLabel("摄像头画面将在此显示")
        self.video_label.setObjectName("VideoFrame")
        self.video_label.setMinimumSize(640, 360)
        self.video_label.setAlignment(Qt.AlignCenter)
        self.worker: Optional[TrackingWorker] = None
        self.camera_status_label = QLabel("")
        self.camera_status_label.setObjectName("Muted")
        self.camera_status_label.setWordWrap(True)

    def set_camera_status(self, text: str, is_error: bool = False) -> None:
        self.camera_status_label.setText(text)
        self.camera_status_label.setStyleSheet(
            "color:#C62828;" if is_error else "color:#5B6472;"
        )

    def _show_frame(self, frame) -> None:
        if frame is None:
            return
        qimg = bgr_to_qimage(frame)
        pix = QPixmap.fromImage(qimg).scaled(
            self.video_label.width(), self.video_label.height(),
            Qt.KeepAspectRatio, Qt.SmoothTransformation,
        )
        self.video_label.setPixmap(pix)

    def _start_worker(self, camera: Camera, hand_tracker: HandTracker,
                      image_quality: ImageQualityAssessor) -> None:
        self.worker = TrackingWorker(camera, hand_tracker, image_quality)
        self.worker.frame_ready.connect(self.on_frame)
        self.worker.ready.connect(self.on_camera_ready)
        self.worker.error.connect(self.on_error)
        self.worker.start()

    def on_camera_ready(self) -> None:
        self.set_camera_status("摄像头已就绪")

    def _stop_worker(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.worker.wait(3000)
            self.worker = None

    def on_frame(self, frame, hand, quality):  # 子类覆盖
        raise NotImplementedError

    def on_error(self, msg: str) -> None:
        self.set_camera_status(msg, is_error=True)
        QMessageBox.warning(self, "摄像头错误", msg)

    def stop(self) -> None:
        self._stop_worker()


class HomePage(QWidget):
    start_requested = Signal(str, str, list)  # patient, plan, [{"exercise","target","hold"}, ...]
    calibration_requested = Signal(str, str)             # patient_id, hand_side
    history_requested = Signal()

    def __init__(self, config: dict, parent=None):
        super().__init__(parent)
        self.config = config
        self._build()

    def _build(self) -> None:
        title = QLabel("基于视觉手势追踪的内瘘术后游戏化训练系统")
        title.setObjectName("PageTitle")
        title.setAlignment(Qt.AlignCenter)

        patient_card = Card()
        patient_card.addWidget(_section_title("患者信息"))
        patient_form = QFormLayout()
        self.patient_edit = QLineEdit()
        self.patient_edit.setPlaceholderText("留空则使用匿名编号")
        patient_form.addRow("患者编号：", self.patient_edit)

        self.hand_side = QComboBox()
        self.hand_side.addItems(["右", "左"])
        patient_form.addRow("训练侧：", self.hand_side)

        cam_widget = QWidget()
        cam_row = QHBoxLayout(cam_widget)
        cam_row.setContentsMargins(0, 0, 0, 0)
        self.camera_index = QSpinBox()
        self.camera_index.setRange(0, 5)
        self.camera_index.setValue(int(self.config["camera"].get("index", 0)))
        self.detect_btn = QPushButton("检测摄像头")
        self.detect_btn.clicked.connect(self._on_detect_cameras)
        cam_row.addWidget(self.camera_index)
        cam_row.addWidget(self.detect_btn)
        cam_row.addStretch(1)
        patient_form.addRow("摄像头编号：", cam_widget)
        self.camera_status = QLabel("")
        self.camera_status.setObjectName("Muted")
        self.camera_status.setWordWrap(True)
        patient_form.addRow("", self.camera_status)
        patient_card.addLayout(patient_form)

        train_card = Card()
        train_card.addWidget(_section_title("训练设置"))
        train_form = QFormLayout()
        self.plan_combo = QComboBox()
        self.plan_combo.addItems(PLANS)
        self.plan_combo.currentTextChanged.connect(self._on_plan_changed)
        train_form.addRow("训练方案：", self.plan_combo)

        self.actions_container = QWidget()
        self.actions_layout = QVBoxLayout(self.actions_container)
        self.actions_layout.setContentsMargins(0, 0, 0, 0)
        self.actions_layout.setSpacing(8)
        train_form.addRow("本次动作：", self.actions_container)

        self.hold_spin = QDoubleSpinBox()
        self.hold_spin.setRange(0.0, 30.0)
        self.hold_spin.setValue(3.0)
        self.hold_spin.setSingleStep(0.5)
        self.hold_label = QLabel("保持时间(秒)：")
        train_form.addRow(self.hold_label, self.hold_spin)
        train_card.addLayout(train_form)

        action_card = Card()
        self.start_btn = QPushButton("开始训练")
        self.start_btn.setObjectName("PrimaryButton")
        self.start_btn.setMinimumHeight(52)
        self.start_btn.setFont(QFont("Microsoft YaHei", 15, QFont.Bold))
        self.calibrate_btn = QPushButton("个体化标定")
        self.history_btn = QPushButton("历史记录")
        self.safety_btn = QPushButton("安全说明")
        action_card.addWidget(self.start_btn)
        secondary = QHBoxLayout()
        secondary.addWidget(self.calibrate_btn)
        secondary.addWidget(self.history_btn)
        secondary.addWidget(self.safety_btn)
        action_card.addLayout(secondary)

        note = QLabel("默认值仅为软件配置示例，不代表医学处方，请按医生建议调整。")
        note.setObjectName("Muted")
        note.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(patient_card)
        layout.addWidget(train_card)
        layout.addWidget(action_card)
        layout.addWidget(note)
        layout.addStretch(1)

        self.start_btn.clicked.connect(self._on_start)
        self.calibrate_btn.clicked.connect(self._on_calibrate)
        self.safety_btn.clicked.connect(self._show_safety)
        self.history_btn.clicked.connect(self.history_requested.emit)

        self._on_plan_changed(self.plan_combo.currentText())

    def _on_plan_changed(self, plan: str) -> None:
        actions = PLAN_ACTIONS.get(plan, PLAN_ACTIONS[PLANS[0]])
        while self.actions_layout.count():
            item = self.actions_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            elif item.layout() is not None:
                self._clear_layout(item.layout())
        self.action_spins = {}
        has_hold_action = False
        hold_value = 3.0
        for name in actions:
            self.actions_layout.addWidget(self._build_action_row(name))
            if name != "拇指对指":
                has_hold_action = True
                hold_value = EXERCISE_DEFAULTS.get(name, {}).get("hold", 3.0)
        self.actions_layout.addStretch(1)
        self.hold_spin.setEnabled(has_hold_action)
        self.hold_spin.setValue(float(hold_value))
        self.hold_label.setText("保持时间(秒，拇指对指除外)：" if has_hold_action else "保持时间(秒)：")

    @staticmethod
    def _clear_layout(layout) -> None:
        while layout.count():
            item = layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
            elif item.layout() is not None:
                HomePage._clear_layout(item.layout())

    def _build_action_row(self, name: str) -> QWidget:
        meta = EXERCISE_META.get(name, {})
        row = QWidget()
        box = QHBoxLayout(row)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(10)

        left = QVBoxLayout()
        left.setSpacing(2)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        label = QLabel(name)
        label.setObjectName("SectionTitle")
        badge = Badge(meta.get("badge_text", ""), meta.get("badge_kind", "info"))
        title_row.addWidget(label)
        title_row.addWidget(badge)
        title_row.addStretch(1)
        left.addLayout(title_row)
        desc = QLabel(meta.get("description", ""))
        desc.setObjectName("Muted")
        desc.setWordWrap(True)
        left.addWidget(desc)
        box.addLayout(left, 1)

        unit = "组数" if name == "拇指对指" else "次数"
        spin = QSpinBox()
        spin.setRange(1, 200)
        spin.setValue(int(EXERCISE_DEFAULTS.get(name, {}).get("target", 20)))
        spin.setSuffix(f" {unit}")
        spin.setMinimumWidth(110)
        box.addWidget(spin)
        self.action_spins[name] = spin
        return row

    def _on_calibrate(self) -> None:
        side = "Right" if self.hand_side.currentText() == "右" else "Left"
        self.calibration_requested.emit(self.patient_edit.text().strip(), side)

    def _on_detect_cameras(self) -> None:
        self.camera_status.setText("正在检测摄像头…")
        try:
            cams = list_cameras(5)
        except Exception as exc:  # noqa: BLE001
            self.camera_status.setText(f"检测失败：{exc}")
            return
        if cams:
            self.camera_status.setText("可用摄像头编号：" + "、".join(str(c) for c in cams))
        else:
            self.camera_status.setText("未检测到可用摄像头，请检查设备连接。")

    def _on_start(self) -> None:
        patient = self.patient_edit.text().strip()
        if not patient:
            patient = f"匿名{uuid.uuid4().hex[:6]}"
        plan = self.plan_combo.currentText()
        items = []
        for name in PLAN_ACTIONS.get(plan, PLAN_ACTIONS[PLANS[0]]):
            spin = self.action_spins.get(name)
            if spin is None:
                continue
            items.append({
                "exercise": name,
                "target": spin.value(),
                "hold": self.hold_spin.value(),
            })
        self.start_requested.emit(patient, plan, items)

    def _show_safety(self) -> None:
        QMessageBox.information(self, "安全说明", DISCLAIMER + "\n\n" + SAFETY_REMINDER)

class SafetyDialog(QDialog):
    """训练前安全问卷（每题「是/否」，默认否）。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("训练前安全问卷")
        self.setMinimumWidth(560)
        self.q = SafetyQuestionnaire()
        self.answer_buttons = {}

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("请如实回答以下问题（默认“否”）："))
        for q in self.q.questions:
            row = QHBoxLayout()
            label = QLabel(q.text)
            label.setWordWrap(True)
            yes = QRadioButton("是")
            no = QRadioButton("否")
            no.setChecked(True)
            group = QButtonGroup(self)
            group.addButton(yes)
            group.addButton(no)
            row.addWidget(label, 1)
            row.addWidget(no)
            row.addWidget(yes)
            layout.addLayout(row)
            self.answer_buttons[q.question_id] = (yes, no)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText("确认")
        buttons.button(QDialogButtonBox.Cancel).setText("取消")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _accept(self) -> None:
        for q in self.q.questions:
            yes, _ = self.answer_buttons[q.question_id]
            self.q.answer(q.question_id, yes.isChecked())
        self.accept()


class DisclaimerDialog(QDialog):
    """启动时的医学安全边界声明。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("医学安全边界声明")
        self.setMinimumWidth(580)

        layout = QVBoxLayout(self)
        title = QLabel("医学安全边界声明")
        title.setObjectName("PageTitle")
        body = QLabel(
            DISCLAIMER + "\n\n本系统不得用于：\n- " + "\n- ".join(PROHIBITED_CLAIMS)
        )
        body.setWordWrap(True)
        self.ack = QCheckBox("我已阅读并理解上述说明")
        self.continue_btn = QPushButton("同意并继续")
        self.continue_btn.setObjectName("PrimaryButton")
        self.continue_btn.setMinimumHeight(44)
        self.continue_btn.setEnabled(False)
        self.continue_btn.clicked.connect(self.accept)
        self.ack.toggled.connect(self.continue_btn.setEnabled)

        layout.addWidget(title)
        layout.addWidget(body)
        layout.addWidget(self.ack)
        layout.addWidget(self.continue_btn)


class CalibrationPage(CameraPage):
    done = Signal(dict)   # profile
    back = Signal()       # 返回首页

    def __init__(self, config: dict, patient_id: str, parent=None):
        super().__init__(parent)
        self.config = config
        self.patient_id = patient_id
        self.hand_side = "Right"
        self.camera_index = int(config["camera"].get("index", 0))
        self.session = self._new_session()
        self.guide = HandPoseGuide(config)
        self._build()

    def _new_session(self) -> CalibrationSession:
        cfg = self.config.get("calibration", {})
        return CalibrationSession(
            hold_seconds=float(cfg.get("hold_seconds", 3.0)),
            prepare_seconds=float(cfg.get("prepare_seconds", 2.0)),
            ratio_open=float(cfg.get("ratio_open", 0.7)),
            ratio_closed=float(cfg.get("ratio_closed", 0.3)),
            min_quality_score=float(cfg.get("min_quality_score", 70)),
        )

    def _build(self) -> None:
        self.step_label = QLabel("个体化标定")
        self.step_label.setObjectName("PageTitle")
        self.step_label.setAlignment(Qt.AlignCenter)

        self.step_indicator = StepIndicator([s.label for s in self.session.steps])
        self.video_label.setMinimumHeight(300)
        self.video_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.camera_status_label.setFixedHeight(24)

        self.prompt_label = QLabel("")
        self.prompt_label.setObjectName("ActionPrompt")
        self.prompt_label.setAlignment(Qt.AlignCenter)
        self.prompt_label.setWordWrap(True)
        self.prompt_label.setMinimumHeight(52)
        self.prompt_label.setMaximumHeight(52)

        self.hold_ring = ProgressRing(size=96)
        self.hold_ring.setValue(0)
        self.hold_ring.setText("")

        self.quality_badge = Badge("图像质量—", "muted")
        self.quality_label = QLabel("")
        self.quality_label.setObjectName("Muted")
        self.quality_label.setWordWrap(True)
        self.quality_label.setFixedHeight(24)

        self.status_label = QLabel("")
        self.status_label.setObjectName("ActionStatus")
        self.status_label.setAlignment(Qt.AlignCenter)
        self.status_label.setWordWrap(True)
        self.status_label.setMinimumHeight(40)
        self.status_label.setMaximumHeight(40)

        self.restart_btn = QPushButton("重新标定")
        self.restart_btn.clicked.connect(self._restart)
        self.back_btn = QPushButton("返回首页")
        self.back_btn.clicked.connect(self._go_back)
        btns = QHBoxLayout()
        btns.addStretch(1)
        btns.addWidget(self.restart_btn)
        btns.addWidget(self.back_btn)

        header = QHBoxLayout()
        header.addWidget(self.step_label, 1)
        header.addWidget(self.quality_badge)

        video_card = Card().setContentMargins(8, 8, 8, 8).setSpacing(4)
        video_card.addWidget(self.video_label)
        camera_line = QHBoxLayout()
        camera_line.setSpacing(8)
        camera_line.addWidget(self.camera_status_label, 1)
        camera_line.addWidget(self.quality_label)
        video_card.addLayout(camera_line)

        guide_card = Card().setContentMargins(8, 8, 8, 8).setSpacing(4)
        ring_row = QHBoxLayout()
        ring_row.addWidget(self.hold_ring)
        text_col = QVBoxLayout()
        text_col.setSpacing(4)
        text_col.addWidget(self.prompt_label)
        text_col.addWidget(self.status_label)
        text_col.addStretch(1)
        ring_row.addLayout(text_col, 1)
        ring_row.setSpacing(12)
        guide_card.addLayout(ring_row)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        layout.addLayout(header)
        layout.addWidget(self.step_indicator)
        layout.addWidget(video_card, 1)
        layout.addWidget(guide_card)
        layout.addLayout(btns)

    def start(self) -> None:
        self.session = self._new_session()
        self.step_indicator.setSteps([s.label for s in self.session.steps])
        self.step_indicator.setCurrent(0)
        self.hold_ring.setValue(0)
        self.hold_ring.setText("")
        self._update_step_ui()
        self.set_camera_status("正在打开摄像头…")
        self._start_components()

    def _start_components(self) -> None:
        camera = Camera(
            index=self.camera_index,
            width=int(self.config["camera"].get("width", 1280)),
            height=int(self.config["camera"].get("height", 720)),
            mirror=bool(self.config["camera"].get("mirror", True)),
        )
        hand_tracker = HandTracker(self.config)
        image_quality = ImageQualityAssessor(self.config)
        self._start_worker(camera, hand_tracker, image_quality)

    def _go_back(self) -> None:
        self._stop_worker()
        self.back.emit()

    def _update_step_ui(self) -> None:
        step = self.session.current_step
        self.step_indicator.setCurrent(self.session.current_index)
        self.step_label.setText(
            f"标定步骤 {self.session.current_index + 1}/{len(self.session.steps)}：{step.label}"
        )
        self.prompt_label.setText(step.prompt)
        self.status_label.setText("")
        self.hold_ring.setValue(0)
        self.hold_ring.setText("")

    def _update_prepare_ui(self, hand_ok: bool) -> None:
        remaining = max(0.0, self.session.prepare_seconds - self.session.elapsed())
        if self.session.prepare_seconds > 0:
            pct = min(100.0, self.session.elapsed() / self.session.prepare_seconds * 100.0)
        else:
            pct = 100.0
        self.hold_ring.setValue(pct)
        self.hold_ring.setText(f"{remaining:.1f}s")
        if hand_ok:
            self.status_label.setText(
                f"准备中… {remaining:.1f} 秒后开始采集。请保持手掌朝向摄像头并保持稳定。"
            )
        else:
            self.status_label.setText(
                f"准备中… 请将完整手部放入画面中央，保持手掌朝向摄像头"
                f"（剩余 {remaining:.1f} 秒）。"
            )

    def _update_quality_ui(self, quality) -> None:
        if quality.ok:
            self.quality_badge.setText("图像质量良好")
            self.quality_badge.setKind("success")
            self.quality_label.setText(f"评分 {quality.score:.0f}")
        else:
            self.quality_badge.setText("图像质量较差")
            self.quality_badge.setKind("danger")
            self.quality_label.setText(
                f"评分 {quality.score:.0f}"
                + (f"；{'；'.join(quality.issues)}" if quality.issues else "")
            )

    def on_frame(self, frame, hand, quality) -> None:
        guide = self.guide.assess(hand)
        annotated = draw_pose_guide(draw_hand_overlay(frame, hand), hand, guide)
        self._show_frame(annotated)
        self._update_quality_ui(quality)
        if self.session.done:
            return

        hand_ok = hand is not None and hand.complete and quality.ok

        if self.session.preparing:
            self._update_prepare_ui(hand_ok)
            self.session.feed(hand if hand_ok else None)
            return

        if not hand_ok:
            self.hold_ring.setValue(0)
            self.hold_ring.setText("")
            if quality.issues:
                self.status_label.setText(quality.issues[0])
            else:
                self.status_label.setText("请将完整手部放入画面，保持手掌朝向摄像头并保持稳定。")
            return

        done = self.session.feed(hand)
        elapsed = self.session.elapsed()
        self.hold_ring.setValue(min(100.0, elapsed / self.session.hold_seconds * 100.0))
        self.hold_ring.setText(f"{elapsed:.1f}s")
        self.status_label.setText(
            f"采集中… 已保持 {elapsed:.1f}/{self.session.hold_seconds:.1f} 秒"
        )
        if done:
            if not self.session.next_step():
                self._finish()
            else:
                self._update_step_ui()

    def _finish(self) -> None:
        self._stop_worker()
        profile = self.session.to_profile(self.patient_id, self.hand_side)
        self.hold_ring.setValue(100)
        self.hold_ring.setText("")
        self.quality_label.setText(
            f"标定完成，质量评分：{profile['calibration_quality_score']}/100"
        )
        if self.session.needs_redo:
            QMessageBox.warning(
                self, "标定质量较低",
                "当前标定质量较低，请调整光线和手部位置后重新标定。",
            )
        self.done.emit(profile)

    def _restart(self) -> None:
        self._stop_worker()
        self.start()

class TrainingPage(CameraPage):
    done = Signal(dict)  # 训练总结

    def __init__(self, config: dict, exercise, camera: Camera, parent=None):
        super().__init__(parent)
        self.config = config
        self.exercise = exercise
        self.camera = camera
        self.pipeline = Pipeline(exercise, config)
        self.is_thumb = exercise.name == "拇指对指"
        self.target_count = int(exercise.config.get("target_count", exercise.config.get("target_groups", 20)))
        self.required_hold_time = float(exercise.config.get("required_hold_time", 3.0))
        self.count_unit = "组" if self.is_thumb else "次"
        self.start_time = None
        self.user_paused = False
        self._hold_started_at = None
        self._quality_sum = 0.0
        self._quality_n = 0
        self._build()

    def _build(self) -> None:
        self.action_label = QLabel(self.exercise.name)
        self.action_label.setObjectName("PageTitle")
        self.exercise_badge = Badge(
            EXERCISE_META[self.exercise.name]["badge_text"],
            EXERCISE_META[self.exercise.name]["badge_kind"],
        )

        self.count_label = QLabel(f"完成 0 / {self.target_count} {self.count_unit}")
        self.count_label.setObjectName("PageTitle")
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, self.target_count)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(False)

        self.state_badge = Badge("—", "muted")
        self.duration_label = QLabel("时长：0 秒")
        self.duration_label.setObjectName("Muted")

        self.hold_ring = ProgressRing(size=88)
        self.hold_ring.setValue(0)
        self.hold_ring.setText("")
        self.hint_label = QLabel("请将手掌正对摄像头，准备开始")
        self.hint_label.setObjectName("ActionPrompt")
        self.hint_label.setAlignment(Qt.AlignCenter)
        self.hint_label.setWordWrap(True)
        self.hint_label.setMinimumHeight(52)
        self.hint_label.setMaximumHeight(52)

        self.quality_badge = Badge("图像质量—", "muted")
        self.quality_label = QLabel("")
        self.quality_label.setObjectName("Muted")
        self.quality_label.setWordWrap(True)
        self.quality_label.setFixedHeight(24)

        self.feature_label = QLabel("")
        self.feature_label.setObjectName("Muted")
        self.feature_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.feature_label.setWordWrap(True)
        self.feature_label.setFixedHeight(24)

        self.paused_label = QLabel("")
        self.paused_label.setObjectName("Safety")
        self.paused_label.setWordWrap(True)
        self.paused_label.setFixedHeight(24)
        self.video_label.setMinimumHeight(220)
        self.video_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.camera_status_label.setFixedHeight(24)

        self.safety_label = QLabel(SAFETY_REMINDER)
        self.safety_label.setObjectName("Safety")
        self.safety_label.setWordWrap(True)

        self.pause_btn = QPushButton("暂停")
        self.end_btn = QPushButton("结束训练")
        self.end_btn.setObjectName("DangerButton")
        self.end_btn.setMinimumHeight(40)
        btns = QHBoxLayout()
        btns.addStretch(1)
        btns.addWidget(self.pause_btn)
        btns.addWidget(self.end_btn)

        summary_card = Card().setContentMargins(8, 8, 8, 8).setSpacing(4)
        header = QHBoxLayout()
        header.setSpacing(10)
        header.addWidget(self.action_label)
        header.addWidget(self.exercise_badge)
        header.addStretch(1)
        header.addWidget(self.state_badge)
        header.addWidget(self.duration_label)
        summary_card.addLayout(header)
        progress_row = QHBoxLayout()
        progress_row.setSpacing(10)
        progress_row.addWidget(self.count_label)
        progress_row.addWidget(self.progress_bar, 1)
        summary_card.addLayout(progress_row)

        video_card = Card().setContentMargins(8, 8, 8, 8).setSpacing(4)
        video_card.addWidget(self.video_label)
        camera_line = QHBoxLayout()
        camera_line.setSpacing(8)
        camera_line.addWidget(self.camera_status_label)
        camera_line.addWidget(self.feature_label, 1)
        camera_line.addWidget(self.quality_badge)
        camera_line.addWidget(self.quality_label)
        video_card.addLayout(camera_line)

        guide_card = Card().setContentMargins(8, 8, 8, 8).setSpacing(4)
        ring_hint = QHBoxLayout()
        ring_hint.setSpacing(12)
        ring_hint.addWidget(self.hold_ring)
        text_col = QVBoxLayout()
        text_col.setSpacing(4)
        text_col.addWidget(self.hint_label)
        text_col.addWidget(self.paused_label)
        text_col.addStretch(1)
        ring_hint.addLayout(text_col, 1)
        guide_card.addLayout(ring_hint)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        layout.addWidget(summary_card)
        layout.addWidget(video_card, 1)
        layout.addWidget(guide_card)
        layout.addWidget(self.safety_label)
        layout.addLayout(btns)

        self.pause_btn.clicked.connect(self._toggle_pause)
        self.end_btn.clicked.connect(self._end)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(1000)

    def start(self) -> None:
        self.exercise.reset()
        self.start_time = time.monotonic()
        self.user_paused = False
        self.pause_btn.setText("暂停")
        self._hold_started_at = None
        self.hold_ring.setValue(0)
        self.hold_ring.setText("")
        self.count_label.setText(f"完成 0 / {self.target_count} {self.count_unit}")
        self.progress_bar.setValue(0)
        self.hint_label.setText("请将手掌正对摄像头，准备开始")
        self.state_badge.setText("—")
        self.state_badge.setKind("muted")
        hand_tracker = HandTracker(self.config)
        image_quality = ImageQualityAssessor(self.config)
        self._start_worker(self.camera, hand_tracker, image_quality)

    def _update_state_badge(self, state: str) -> None:
        labels = STATE_LABELS.get(self.exercise.name, {})
        if state == self.exercise.HOLD_STATE:
            kind = "success"
        elif state == self.exercise.INVALID:
            kind = "danger"
        else:
            kind = "info"
        self.state_badge.setText(labels.get(state, state or "—"))
        self.state_badge.setKind(kind)

    def _update_hold_ring(self, state: str) -> None:
        if state == self.exercise.HOLD_STATE:
            if self._hold_started_at is None:
                self._hold_started_at = time.monotonic()
            if self.required_hold_time > 0:
                pct = min(100.0, (time.monotonic() - self._hold_started_at) / self.required_hold_time * 100.0)
            else:
                pct = 100.0
            self.hold_ring.setValue(pct)
            self.hold_ring.setText(f"{time.monotonic() - self._hold_started_at:.1f}s")
        else:
            self._hold_started_at = None
            self.hold_ring.setValue(0)
            self.hold_ring.setText("")

    def _update_quality_ui(self, quality, status: dict) -> None:
        if quality.ok:
            self.quality_badge.setText("图像质量良好")
            self.quality_badge.setKind("success")
        else:
            self.quality_badge.setText("图像质量较差")
            self.quality_badge.setKind("danger")
        extra = "" if status["hand_present"] else " | 手部未完整入镜"
        self.quality_label.setText(f"评分 {quality.score:.0f}{extra}")

    def _update_feature_label(self, status: dict) -> None:
        if status.get("feature") is None:
            self.feature_label.setText("")
            return
        if self.is_thumb:
            thr = float(getattr(self.exercise, "touch_threshold", 0.35))
            self.feature_label.setText(
                f"触碰度 {status['feature']:.2f} ｜ 达标≥{1.0 - thr:.2f}"
            )
            return
        open_enter = float(getattr(self.exercise, "open_threshold", 0))
        open_exit = float(getattr(self.exercise, "open_exit_threshold", open_enter - 0.05))
        closed_enter = float(getattr(self.exercise, "closed_threshold", 0))
        closed_exit = float(getattr(self.exercise, "closed_exit_threshold", closed_enter + 0.05))
        self.feature_label.setText(
            f"D={status['feature']:.2f} ｜ 张开≥{open_enter:.2f}/<{open_exit:.2f}"
            f" ｜ 握拳≤{closed_enter:.2f}/>{closed_exit:.2f}"
        )

    def _update_paused_label(self, status: dict, quality) -> None:
        if not status["paused"]:
            text = ""
        elif not status["hand_present"]:
            text = "识别已暂停：未检测到完整手部"
        elif not quality.ok:
            text = "识别已暂停：图像质量较差"
        elif status["frozen"]:
            text = "计数已冻结：手部短暂丢失，请重新放入画面"
        else:
            text = ""
        self.paused_label.setText(text)

    def on_frame(self, frame, hand, quality) -> None:
        if self.user_paused:
            self._show_frame(draw_pause_overlay(draw_hand_overlay(frame, hand)))
            self._hold_started_at = None
            self.hold_ring.setValue(0)
            self.hold_ring.setText("")
            return
        annotated, status = self.pipeline.on_frame(frame, hand, quality)
        self._show_frame(annotated)
        state = status["state"]
        self.count_label.setText(
            f"完成 {status['valid_count']} / {self.target_count} {self.count_unit}"
        )
        self.progress_bar.setValue(min(status["valid_count"], self.target_count))
        self._update_state_badge(state)
        self._update_hold_ring(state)
        self.hint_label.setText(status["hint"])
        self._update_quality_ui(quality, status)
        self._update_feature_label(status)
        self._update_paused_label(status, quality)
        if quality.ok:
            self._quality_sum += quality.score
            self._quality_n += 1

    def _tick(self) -> None:
        if self.start_time is not None and not self.user_paused:
            self.duration_label.setText(f"时长：{int(time.monotonic() - self.start_time)} 秒")

    def _toggle_pause(self) -> None:
        self.user_paused = not self.user_paused
        self.pause_btn.setText("继续" if self.user_paused else "暂停")

    def _end(self) -> None:
        ret = QMessageBox.question(
            self, "结束训练", "确定要结束本次训练并查看结果吗？",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
        )
        if ret != QMessageBox.Yes:
            return
        self._stop_worker()
        self.timer.stop()
        duration = int(time.monotonic() - self.start_time) if self.start_time else 0
        det_rate = self.pipeline.detection_success_rate
        scoring = score_exercise(self.exercise, det_rate)
        summary = {
            "exercise_type": self.exercise.name,
            "target_count": self.target_count,
            "valid_count": self.exercise.valid_count,
            "invalid_count": self.exercise.invalid_count,
            "completion_rate": round(self.exercise.completion_rate, 4),
            "average_hold_time": round(self.exercise.average_hold_time, 2),
            "max_hold_time": round(self.exercise.max_hold_time, 2),
            "average_action_time": round(
                sum(self.exercise.cycle_durations) / len(self.exercise.cycle_durations), 2
            ) if self.exercise.cycle_durations else 0.0,
            "action_quality_score": scoring["overall"],
            "scoring": scoring,
            "detection_success_rate": round(det_rate, 4),
            "lost_tracking_count": self.pipeline.lost_tracking_count,
            "average_confidence": round(self.pipeline.average_confidence, 4),
            "camera_fps": round(self.camera.fps, 1),
            "image_quality_score": round(self._quality_sum / self._quality_n, 1) if self._quality_n else 0.0,
            "duration_seconds": duration,
        }
        self.done.emit(summary)

    def stop(self) -> None:
        self.timer.stop()
        self._stop_worker()

class ResultPage(QWidget):
    saved = Signal()
    next_requested = Signal()
    home_requested = Signal()

    def __init__(self, config: dict, summary: dict, context: dict,
                 next_label: str = "", parent=None):
        super().__init__(parent)
        self.config = config
        self.summary = summary
        self.context = context
        self.next_label = next_label
        self._build()

    @staticmethod
    def _ring_color(score: float) -> str:
        if score >= 80:
            return COLORS["success"]
        if score >= 60:
            return COLORS["warning"]
        return COLORS["danger"]

    def _encouragement_text(self) -> str:
        rate = float(self.summary.get("completion_rate", 0))
        if rate >= 0.8:
            return "训练结束，太棒了！你完成了大部分动作，坚持锻炼有助于内瘘成熟。"
        if rate >= 0.5:
            return "训练结束，做得不错！每一次练习都有意义，适当休息后再继续。"
        return "训练结束，辛苦了！今天的练习已经很有价值，循序渐进，明天会更好。"

    @staticmethod
    def _score_card(name: str, ring: ProgressRing) -> Card:
        card = Card()
        label = QLabel(name)
        label.setObjectName("SectionTitle")
        label.setAlignment(Qt.AlignCenter)
        card.addWidget(label)
        card.addWidget(ring)
        return card

    def _make_slider(self):
        slider = QSlider(Qt.Horizontal)
        slider.setRange(0, 10)
        slider.setValue(0)
        value = QLabel("0")
        value.setMinimumWidth(24)
        value.setAlignment(Qt.AlignCenter)
        slider.valueChanged.connect(lambda v: value.setText(str(v)))
        return slider, value

    @staticmethod
    def _slider_row(slider: QSlider, value: QLabel) -> QWidget:
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(slider, 1)
        row.addWidget(value)
        return widget

    def _build(self) -> None:
        title = QLabel("本次训练总结")
        title.setObjectName("PageTitle")
        title.setAlignment(Qt.AlignCenter)

        encourage = QLabel(self._encouragement_text())
        encourage.setObjectName("Encouragement")
        encourage.setAlignment(Qt.AlignCenter)
        encourage.setWordWrap(True)
        encourage.setMinimumHeight(48)

        scoring = self.summary.get("scoring", {})
        overall = float(scoring.get("overall", self.summary.get("action_quality_score", 0)))
        image_score = float(self.summary.get("image_quality_score", 0))
        rate = float(self.summary.get("completion_rate", 0))

        self.action_ring = ProgressRing(size=110)
        self.action_ring.setValue(overall)
        self.action_ring.setText(f"{overall:.0f}")
        self.action_ring.setColor(self._ring_color(overall))
        self.image_ring = ProgressRing(size=110)
        self.image_ring.setValue(image_score)
        self.image_ring.setText(f"{image_score:.0f}")
        self.image_ring.setColor(self._ring_color(image_score))
        self.completion_ring = ProgressRing(size=110)
        self.completion_ring.setValue(rate * 100)
        self.completion_ring.setText(f"{rate:.0%}")
        self.completion_ring.setColor(self._ring_color(rate * 100))

        score_row = QHBoxLayout()
        score_row.addWidget(self._score_card("动作质量", self.action_ring))
        score_row.addWidget(self._score_card("图像质量", self.image_ring))
        score_row.addWidget(self._score_card("完成率", self.completion_ring))

        breakdown_card = Card()
        breakdown_card.addWidget(_section_title("评分构成"))
        self.bar_completion = StatBar("完成度")
        self.bar_amplitude = StatBar("动作幅度")
        self.bar_rhythm = StatBar("节律稳定性")
        self.bar_tracking = StatBar("追踪稳定性")
        self.bar_completion.setValue(float(scoring.get("completion", 0)))
        self.bar_amplitude.setValue(float(scoring.get("amplitude", 0)))
        self.bar_rhythm.setValue(float(scoring.get("rhythm", 0)))
        self.bar_tracking.setValue(float(scoring.get("tracking", 0)))
        for bar in (self.bar_completion, self.bar_amplitude, self.bar_rhythm, self.bar_tracking):
            breakdown_card.addWidget(bar)

        info_card = Card()
        info_card.addWidget(_section_title("训练信息"))
        info_form = QFormLayout()
        if self.context.get("action_total"):
            info_form.addRow(
                "动作进度：",
                QLabel(f"第 {self.context.get('action_index', 1)} / {self.context.get('action_total')} 个"),
            )
        info_form.addRow("训练动作：", QLabel(str(self.summary.get("exercise_type", ""))))
        info_form.addRow(
            "有效 / 无效：",
            QLabel(f"{self.summary.get('valid_count', 0)} / {self.summary.get('invalid_count', 0)}"),
        )
        info_form.addRow("平均保持时间(秒)：", QLabel(str(self.summary.get("average_hold_time", 0))))
        info_form.addRow("训练时长(秒)：", QLabel(str(self.summary.get("duration_seconds", 0))))
        info_card.addLayout(info_form)

        feedback_card = Card()
        feedback_card.addWidget(_section_title("训练后反馈"))
        self.pain_slider, self.pain_value = self._make_slider()
        self.fatigue_slider, self.fatigue_value = self._make_slider()
        feedback_form = QFormLayout()
        feedback_form.addRow("疼痛评分(0-10)：", self._slider_row(self.pain_slider, self.pain_value))
        feedback_form.addRow("疲劳程度(0-10)：", self._slider_row(self.fatigue_slider, self.fatigue_value))
        self.discomfort = QLineEdit()
        self.discomfort.setPlaceholderText("如：麻木、发凉、出血（无则留空）")
        feedback_form.addRow("不适症状：", self.discomfort)
        self.notes = QTextEdit()
        self.notes.setMaximumHeight(80)
        feedback_form.addRow("备注：", self.notes)
        feedback_card.addLayout(feedback_form)

        self.save_btn = QPushButton("保存结果")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.setMinimumHeight(44)
        self.export_btn = QPushButton("导出报告")
        self.back_btn = QPushButton("返回首页")
        self.next_btn = None
        btns = QHBoxLayout()
        btns.addWidget(self.save_btn)
        btns.addWidget(self.export_btn)
        if self.next_label:
            self.next_btn = QPushButton(self.next_label)
            self.next_btn.setObjectName("PrimaryButton")
            self.next_btn.setMinimumHeight(44)
            btns.addWidget(self.next_btn)
            self.save_btn.hide()  # 会话中间动作由“保存并开始”统一保存
        btns.addWidget(self.back_btn)

        note = QLabel("动作评分仅供训练参考，不代表医学诊断。")
        note.setObjectName("Muted")
        note.setWordWrap(True)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(18, 18, 18, 18)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(encourage)
        layout.addLayout(score_row)
        layout.addWidget(breakdown_card)
        layout.addWidget(info_card)
        layout.addWidget(feedback_card)
        layout.addLayout(btns)
        layout.addWidget(note)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        self.save_btn.clicked.connect(self._save)
        self.export_btn.clicked.connect(self._export)
        self.back_btn.clicked.connect(self.home_requested.emit)
        if self.next_btn is not None:
            self.next_btn.clicked.connect(self._save_and_next)

    def _feedback(self) -> dict:
        return {
            "post_pain_score": self.pain_slider.value(),
            "post_fatigue_score": self.fatigue_slider.value(),
            "post_discomfort": self.discomfort.text().strip(),
            "post_notes": self.notes.toPlainText().strip(),
        }

    def _build_record(self) -> dict:
        now = datetime.now()
        feedback = self._feedback()
        rec = {
            "record_id": uuid.uuid4().hex[:12],
            "patient_id": self.context.get("patient_id", ""),
            "session_id": uuid.uuid4().hex[:12],
            "date": now.strftime("%Y-%m-%d"),
            "start_time": self.context.get("start_time", ""),
            "end_time": now.strftime("%H:%M:%S"),
            "duration_seconds": self.summary.get("duration_seconds", 0),
            "exercise_type": self.summary.get("exercise_type", ""),
            "training_plan_type": self.context.get("plan_type", ""),
            "target_count": self.summary.get("target_count", 0),
            "valid_count": self.summary.get("valid_count", 0),
            "invalid_count": self.summary.get("invalid_count", 0),
            "completion_rate": self.summary.get("completion_rate", 0),
            "average_hold_time": self.summary.get("average_hold_time", 0),
            "max_hold_time": self.summary.get("max_hold_time", 0),
            "average_action_time": self.summary.get("average_action_time", 0),
            "action_quality_score": self.summary.get("action_quality_score", 0),
            "detection_success_rate": self.summary.get("detection_success_rate", 0),
            "lost_tracking_count": self.summary.get("lost_tracking_count", 0),
            "average_confidence": self.summary.get("average_confidence", 0),
            "camera_fps": self.summary.get("camera_fps", 0),
            "image_quality_score": self.summary.get("image_quality_score", 0),
            "calibration_used": self.context.get("calibration_used", False),
        }
        rec.update(feedback)
        for k in ["pre_pain", "pre_numbness", "pre_cold_or_purple",
                  "pre_bleeding_or_exudate", "pre_thrill_abnormal",
                  "doctor_allowed_training"]:
            rec[k] = self.context.get(k, False)
        return rec

    def _save(self) -> None:
        record = self._build_record()
        output_dir = Path(self.config["data"].get("output_dir", "./data"))
        recorder = Recorder(str(output_dir / "training_records.csv"))
        recorder.append(record)
        QMessageBox.information(self, "已保存", f"训练记录已保存到 {recorder.path}")
        self.saved.emit()

    def _save_and_next(self) -> None:
        record = self._build_record()
        output_dir = Path(self.config["data"].get("output_dir", "./data"))
        recorder = Recorder(str(output_dir / "training_records.csv"))
        recorder.append(record)
        QMessageBox.information(self, "已保存", f"训练记录已保存到 {recorder.path}")
        self.next_requested.emit()

    def _export(self) -> None:
        record = self._build_record()
        output_dir = Path(self.config["data"].get("output_dir", "./data"))
        path = export_report(record, str(output_dir / f"report_{record['record_id']}.md"))
        QMessageBox.information(self, "已导出", f"报告已导出到 {path}")


class MainWindow(QWidget):
    def __init__(self, config: dict):
        super().__init__()
        self.config = config
        self.patient_id = ""
        self.plan_type = ""
        self.calibration_used = False
        self.questionnaire: Optional[SafetyQuestionnaire] = None
        self._build()
        if config.get("safety", {}).get("show_disclaimer_on_start", True):
            QTimer.singleShot(0, self._show_disclaimer)

    def _build(self) -> None:
        self.setWindowTitle("基于视觉手势追踪的内瘘术后游戏化训练系统")
        self.resize(1040, 840)
        self.setMinimumSize(920, 700)
        self.stack = QStackedWidget(self)
        self.home = HomePage(self.config)
        self.calibration = CalibrationPage(self.config, "", parent=self)
        self.stack.addWidget(self.home)
        self.stack.addWidget(self.calibration)
        self.training = None
        self.result = None
        self.history = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack)

        self.home.start_requested.connect(self._start_training)
        self.home.calibration_requested.connect(self._open_calibration)
        self.home.history_requested.connect(self._show_history)
        self.calibration.done.connect(self._on_calibration_done)
        self.calibration.back.connect(self._back_home)

    def _show_disclaimer(self) -> None:
        DisclaimerDialog(self).exec()

    # ---- 首页 → 标定 ----
    def _open_calibration(self, patient_id: str, hand_side: str = "Right") -> None:
        self.patient_id = patient_id
        self.calibration.patient_id = patient_id
        self.calibration.hand_side = hand_side
        self.calibration.camera_index = self.home.camera_index.value()
        self.stack.setCurrentWidget(self.calibration)
        self.calibration.start()

    def _on_calibration_done(self, profile: dict) -> None:
        save_profile(
            Path(self.config["data"].get("output_dir", "./data")) / "calibration_profiles.json",
            profile,
        )
        self.calibration_used = True
        self.stack.setCurrentWidget(self.home)

    # ---- 首页 → 训练（一次会话可包含多个动作） ----
    def _start_training(self, patient_id, plan_type, items) -> None:
        if not items:
            return
        self.patient_id = patient_id
        self.plan_type = plan_type
        self._session_items = items
        self._session_index = 0
        self._session_summaries = []

        dialog = SafetyDialog(self)
        if dialog.exec() != QDialog.Accepted:
            return
        self.questionnaire = dialog.q
        if self.questionnaire.has_abnormal():
            ret = QMessageBox.question(
                self, "异常提示", self.questionnaire.stop_recommendation() + "\n是否仍要继续训练？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No,
            )
            if ret != QMessageBox.Yes:
                return

        cal = latest_profile(
            Path(self.config["data"].get("output_dir", "./data")) / "calibration_profiles.json",
            patient_id,
        )
        if cal is None and self.config.get("calibration", {}).get("required_on_first_use", True):
            ret = QMessageBox.question(
                self, "首次使用", "尚未进行个体化标定，建议先标定以提高识别准确性。\n是否先进行标定？",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes,
            )
            if ret == QMessageBox.Yes:
                self._open_calibration(patient_id)
                return
        self.calibration_used = cal is not None
        self._cal_profile = cal
        self._start_next_action()

    def _start_next_action(self) -> None:
        if self._session_index >= len(self._session_items):
            return
        item = self._session_items[self._session_index]
        exercise = create_exercise(item["exercise"], self.config, self._cal_profile)
        exercise.config["target_count"] = int(item.get("target", 20))
        exercise.config["required_hold_time"] = float(item.get("hold", 3.0))

        camera = Camera(
            index=self.home.camera_index.value(),
            width=int(self.config["camera"].get("width", 1280)),
            height=int(self.config["camera"].get("height", 720)),
            mirror=bool(self.config["camera"].get("mirror", True)),
        )
        if self.training is not None:
            self.stack.removeWidget(self.training)
            self.training.deleteLater()
        self.training = TrainingPage(self.config, exercise, camera)
        self.training.done.connect(self._on_action_done)
        self.stack.addWidget(self.training)
        self.stack.setCurrentWidget(self.training)
        self.training.start()

    def _on_action_done(self, summary: dict) -> None:
        if self.training is not None:
            self.stack.removeWidget(self.training)
            self.training.deleteLater()
            self.training = None
        self._session_summaries.append(summary)
        self._session_index += 1

        more = self._session_index < len(self._session_items)
        next_name = self._session_items[self._session_index]["exercise"] if more else ""
        context = {
            "patient_id": self.patient_id,
            "plan_type": self.plan_type,
            "calibration_used": self.calibration_used,
            "start_time": datetime.now().strftime("%H:%M:%S"),
            "action_index": self._session_index,
            "action_total": len(self._session_items),
        }
        if self.questionnaire is not None:
            context.update(self.questionnaire.to_record())
        if self.result is not None:
            self.stack.removeWidget(self.result)
            self.result.deleteLater()
        self.result = ResultPage(
            self.config,
            summary,
            context,
            next_label=f"保存并开始：{next_name}" if more else "",
        )
        self.result.saved.connect(self._on_action_result_saved)
        self.result.next_requested.connect(self._start_next_action)
        self.result.home_requested.connect(self._back_home)
        self.stack.addWidget(self.result)
        self.stack.setCurrentWidget(self.result)

    def _on_action_result_saved(self) -> None:
        if self._session_index >= len(self._session_items):
            self._back_home()

    def _back_home(self) -> None:
        self.stack.setCurrentWidget(self.home)

    def _show_history(self) -> None:
        if self.history is None:
            self.history = HistoryPage(self.config)
            self.history.back.connect(self._back_home)
            self.stack.addWidget(self.history)
        self.history.reload()
        self.stack.setCurrentWidget(self.history)

    def closeEvent(self, event) -> None:  # noqa: N802
        for page in (self.calibration, self.training):
            if page is not None:
                page.stop()
        event.accept()
