"""PySide6 主窗口。"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from math import ceil

import numpy as np
from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QCloseEvent, QImage, QPixmap, QResizeEvent, QShowEvent, QTextOption
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from ..backend import BackendFactory
from ..config import AppConfig, ConfigError
from ..emulator import EmulatorLauncher, default_emulator_launcher_factory
from ..hotkeys import GlobalHotkeys, hotkey_id_from_native_message
from ..maa_backend import MaaFrameworkBackend
from ..models import DeviceInfo, FramePacket, RuntimeStats, TemplateSummary
from ..paths import AppPaths
from ..service import FishingService, ServiceCallbacks, ServiceState
from ..single_instance import SingleInstance

_STATUS_BADGE_MIN_WIDTH = 120
_STATUS_BADGE_MAX_WIDTH = 410
_STATUS_BADGE_HORIZONTAL_CHROME = 24


class _UnsetEmulatorLauncherFactory:
    pass


_EMULATOR_LAUNCHER_FACTORY_UNSET = _UnsetEmulatorLauncherFactory()

_STYLE = """
QMainWindow, QWidget#root {
    background: #F2F6F3; color: #223229;
}
QWidget {
    color: #223229;
    font-family: "Microsoft YaHei UI", "Segoe UI", "Noto Sans CJK SC";
    font-size: 13px;
}
QFrame#headerCard, QFrame#panel {
    background: #FFFFFF;
    border: 1px solid #DCE6DE;
    border-radius: 15px;
}
QFrame#safetyNotice {
    background: #FFF9EB;
    border: 1px solid #EEDDB7;
    border-radius: 10px;
}
QFrame#divider {
    background: #E3ECE6;
    border: none;
    min-height: 1px;
    max-height: 1px;
}
QFrame#statCard {
    background: #F7FAF8;
    border: 1px solid #E0E9E2;
    border-radius: 11px;
}
QLabel#title {
    color: #1C2B22;
    font-size: 24px;
    font-weight: 700;
}
QLabel#subtitle, QLabel#panelHint {
    color: #708077;
    font-size: 12px;
}
QLabel#sectionTitle {
    color: #263B30;
    font-size: 14px;
    font-weight: 700;
}
QLabel#fieldLabel {
    color: #596A60;
    font-size: 12px;
    font-weight: 600;
}
QLabel#metaText {
    color: #4F6257;
    font-size: 12px;
}
QLabel#metaHint {
    color: #7B8C82;
    font-size: 10px;
}
QLabel#safetyHint {
    color: #846323;
    font-size: 11px;
}
QLabel#hint {
    background: #F6F9F7;
    border: 1px solid #E2EBE5;
    border-radius: 10px;
    color: #627369;
    font-size: 11px;
    padding: 8px 9px;
}
QLabel#statusBadge {
    background: #EEF2EF;
    border: 1px solid #D9E3DC;
    border-radius: 12px;
    color: #516259;
    font-size: 12px;
    font-weight: 600;
    padding: 6px 11px;
}
QLabel#statusBadge[tone="busy"] {
    background: #EEF4FA;
    border-color: #D1DEEA;
    color: #41627F;
}
QLabel#statusBadge[tone="ready"] {
    background: #EAF6F0;
    border-color: #C6E2D5;
    color: #116E54;
}
QLabel#statusBadge[tone="running"] {
    background: #168C69;
    border-color: #168C69;
    color: #FFFFFF;
}
QLabel#statusBadge[tone="paused"] {
    background: #FFF6E5;
    border-color: #ECD7AA;
    color: #825E1D;
}
QLabel#statusBadge[tone="error"] {
    background: #FFF0EF;
    border-color: #EBC2C3;
    color: #AF3E43;
}
QLabel#imageView {
    background: #F5F8F6;
    border: 1px solid #E0E8E2;
    border-radius: 12px;
    color: #7A8980;
}
QLabel#statValue {
    color: #23342A;
    font-size: 23px;
    font-weight: 700;
}
QLabel#statValue[tone="success"] { color: #168C69; }
QLabel#statValue[tone="failure"] { color: #BC4448; }
QLabel#statValue[tone="warning"] { color: #9A691A; }
QLabel#statName {
    color: #728279;
    font-size: 11px;
    font-weight: 600;
}
QLineEdit, QSpinBox, QPlainTextEdit {
    background: #FAFCFA;
    border: 1px solid #D7E2DA;
    border-radius: 8px;
    color: #203027;
    padding: 5px 8px;
    selection-background-color: #C2E6D6;
    selection-color: #17362B;
}
QLineEdit, QSpinBox { min-height: 24px; }
QLineEdit:hover, QSpinBox:hover, QPlainTextEdit:hover { border-color: #B9D0C2; }
QLineEdit:focus, QSpinBox:focus, QPlainTextEdit:focus {
    background: #FFFFFF;
    border: 1px solid #4EAE8C;
}
QLineEdit:disabled, QSpinBox:disabled, QPlainTextEdit:disabled {
    background: #F1F4F2;
    border-color: #E1E7E3;
    color: #98A59D;
}
QPlainTextEdit {
    background: #F7FAF8;
    font-family: "Cascadia Mono", "Consolas", "Microsoft YaHei UI";
    font-size: 12px;
    padding: 8px;
}
QPlainTextEdit#deviceInfo {
    background: #F7FAF8;
    border: 1px solid #E1EAE4;
    border-radius: 9px;
    color: #4F6257;
    font-family: "Microsoft YaHei UI", "Segoe UI", "Noto Sans CJK SC";
    font-size: 12px;
    padding: 0px;
}
QPlainTextEdit#deviceInfo:hover { border-color: #BFD4C7; }
QPlainTextEdit#deviceInfo:focus {
    background: #FFFFFF;
    border: 1px solid #55B08F;
}
QPushButton {
    background: #FFFFFF;
    border: 1px solid #CBD8CF;
    border-radius: 9px;
    color: #2C3D34;
    font-weight: 600;
    min-height: 20px;
    padding: 6px 12px;
}
QPushButton:hover {
    background: #F3F8F5;
    border-color: #9FC9B5;
    color: #1D3B2E;
}
QPushButton:pressed {
    background: #E6F1EB;
    border-color: #7FB59F;
}
QPushButton:focus { border-color: #55B08F; }
QPushButton:disabled {
    background: #F1F4F2;
    border-color: #E0E7E2;
    color: #9AA7A0;
}
QPushButton#primary {
    background: #168C69;
    border-color: #168C69;
    color: #FFFFFF;
    font-weight: 700;
    min-height: 24px;
}
QPushButton#primary:hover {
    background: #117A5B;
    border-color: #117A5B;
    color: #FFFFFF;
}
QPushButton#primary:pressed {
    background: #0C674D;
    border-color: #0C674D;
}
QPushButton#primary:focus { border-color: #0A5D45; }
QPushButton#primary:disabled {
    background: #E3ECE7;
    border-color: #D8E4DD;
    color: #93A69C;
}
QPushButton#danger {
    background: #FFF5F4;
    border-color: #E3A6A8;
    color: #B54045;
}
QPushButton#danger:hover {
    background: #FFE9E8;
    border-color: #D78084;
    color: #A23439;
}
QPushButton#danger:pressed {
    background: #FAD9D9;
    border-color: #C96E72;
}
QPushButton#danger:focus { border-color: #C96E72; }
QPushButton#danger:disabled {
    background: #F3F5F3;
    border-color: #E3E8E4;
    color: #AAB4AE;
}
QPushButton#quiet {
    background: #F5F8F6;
    border-color: #DFE8E2;
    border-radius: 8px;
    color: #496157;
    font-size: 11px;
    font-weight: 600;
    min-height: 18px;
    padding: 3px 9px;
}
QPushButton#quiet:hover {
    background: #ECF5F0;
    border-color: #B9D5C5;
    color: #1E5D46;
}
QPushButton#quiet:pressed { background: #DDECE4; }
QPushButton#quiet:focus { border-color: #55B08F; }
QPushButton#quiet:disabled {
    background: #F4F6F4;
    border-color: #E7ECE8;
    color: #ADB7B1;
}
QCheckBox {
    color: #24362C;
    font-weight: 600;
    spacing: 8px;
}
QCheckBox:focus { color: #116E54; }
QCheckBox:hover { color: #116E54; }
QCheckBox:disabled { color: #9AA7A0; }
QCheckBox::indicator {
    background: #FFFFFF;
    border: 1px solid #9FB2A6;
    border-radius: 5px;
    height: 17px;
    width: 17px;
}
QCheckBox::indicator:hover {
    background: #F3FAF7;
    border-color: #168C69;
}
QCheckBox::indicator:pressed {
    background: #E6F1EB;
    border-color: #117A5B;
}
QCheckBox::indicator:checked {
    background: #168C69;
    border-color: #168C69;
}
QCheckBox::indicator:checked:hover {
    background: #117A5B;
    border-color: #117A5B;
}
QCheckBox::indicator:checked:pressed {
    background: #0C674D;
    border-color: #0C674D;
}
QCheckBox::indicator:disabled {
    background: #EEF1EF;
    border-color: #D7E0DA;
}
QCheckBox::indicator:checked:disabled {
    background: #A9BEB3;
    border-color: #A9BEB3;
}
QTabWidget#previewTabs::pane {
    background: transparent;
    border: none;
    top: -1px;
}
QTabWidget#previewTabs QTabBar::tab {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    color: #6D7D73;
    font-weight: 600;
    margin: 0 6px 9px 0;
    padding: 7px 16px;
}
QTabWidget#previewTabs QTabBar::tab:hover {
    background: #F2F7F4;
    color: #2C493B;
}
QTabWidget#previewTabs QTabBar::tab:pressed { background: #E6F1EB; }
QTabWidget#previewTabs QTabBar::tab:selected {
    background: #EAF6F0;
    border-color: #C8E3D6;
    color: #116E54;
}
QTabWidget#previewTabs QTabBar::tab:focus { border-color: #55B08F; }
QSplitter::handle:horizontal {
    background: transparent;
    width: 10px;
}
QSplitter::handle:horizontal:hover {
    background: #DDEAE3;
    border-radius: 4px;
}
QScrollBar:vertical {
    background: transparent;
    margin: 2px 0;
    width: 10px;
}
QScrollBar::handle:vertical {
    background: #C6D5CC;
    border-radius: 4px;
    margin: 0 2px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover { background: #A5C1B2; }
QScrollBar::handle:vertical:pressed { background: #7FAF99; }
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 0 2px;
}
QScrollBar::handle:horizontal {
    background: #C6D5CC;
    border-radius: 4px;
    margin: 2px 0;
    min-width: 28px;
}
QScrollBar::handle:horizontal:hover { background: #A5C1B2; }
QScrollBar::handle:horizontal:pressed { background: #7FAF99; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; width: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip {
    background: #24352C;
    border: 1px solid #24352C;
    color: #FFFFFF;
    padding: 5px 7px;
}
"""


class _ServiceBridge(QObject):
    state_changed = Signal(object, str)
    device_connected = Signal(object)
    packet_received = Signal(object)
    stats_changed = Signal(object)
    log_message = Signal(str, str)
    templates_changed = Signal(object)


class _DeviceInfoView(QTextEdit):
    """自适应高度的只读设备信息视图，支持选中复制长路径。"""

    _MAX_HEIGHT = 134

    def __init__(self) -> None:
        super().__init__()
        self.setReadOnly(True)
        self.setAcceptRichText(False)
        self.setUndoRedoEnabled(False)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        self.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName("设备信息")
        self.setToolTip("设备信息只读；可选中并复制完整内容。")
        self.document().setDocumentMargin(7)
        self.setFixedHeight(28)

    def text(self) -> str:
        return self.toPlainText()

    def setText(self, text: str) -> None:
        self.setPlainText(text)
        self.fit_height()

    def fit_height(self) -> None:
        self.ensurePolished()
        viewport_width = self.viewport().width()
        if viewport_width <= 0:
            return
        document = self.document()
        document.setTextWidth(viewport_width)
        chrome_height = max(0, self.height() - self.viewport().height())
        target_height = min(
            self._MAX_HEIGHT,
            max(24, ceil(document.size().height()) + chrome_height),
        )
        if self.height() != target_height:
            self.setFixedHeight(target_height)
            panel = self.parentWidget()
            if panel is not None and panel.layout() is not None:
                panel.layout().invalidate()
                panel.updateGeometry()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.fit_height()


class MainWindow(QMainWindow):
    def __init__(
        self,
        paths: AppPaths,
        config: AppConfig,
        *,
        backend_factory: BackendFactory | None = None,
        startup_warning: str | None = None,
        auto_run: bool = False,
        emulator_launcher_factory: (
            Callable[[], EmulatorLauncher | None] | _UnsetEmulatorLauncherFactory | None
        ) = _EMULATOR_LAUNCHER_FACTORY_UNSET,
    ) -> None:
        super().__init__()
        self.paths = paths
        self.config = config
        self._raw_pixmap: QPixmap | None = None
        self._preview_pixmap: QPixmap | None = None
        self._closing = False
        self._pending_direct_run = auto_run
        self._hotkeys = GlobalHotkeys()
        self._hotkeys_attempted = False
        self.bridge = _ServiceBridge(self)
        self.setWindowTitle("Automatic Fishing 自动钓鱼助手")
        self.resize(1320, 860)
        self.setMinimumSize(1080, 700)
        self._build_ui()
        self._connect_bridge()

        factory = backend_factory or (lambda: MaaFrameworkBackend(self.paths))
        resolved_emulator_factory = (
            default_emulator_launcher_factory
            if emulator_launcher_factory is _EMULATOR_LAUNCHER_FACTORY_UNSET
            else emulator_launcher_factory
        )
        callbacks = ServiceCallbacks(
            on_state=lambda state, message: self.bridge.state_changed.emit(state, message),
            on_device=lambda info: self.bridge.device_connected.emit(info),
            on_packet=lambda packet: self.bridge.packet_received.emit(packet),
            on_stats=lambda stats: self.bridge.stats_changed.emit(stats),
            on_log=lambda level, message: self.bridge.log_message.emit(level, message),
            on_templates=lambda summary: self.bridge.templates_changed.emit(summary),
        )
        self.service = FishingService(
            self.paths,
            factory,
            self.config,
            callbacks,
            emulator_launcher_factory=resolved_emulator_factory,
        )
        self._on_state(ServiceState.DISCONNECTED, "未连接。")
        self._append_log("info", f"配置文件：{self.paths.config_file}")
        if startup_warning:
            self._append_log("warning", f"配置读取失败，已使用默认值：{startup_warning}")

    def _build_ui(self) -> None:
        root_widget = QWidget()
        root_widget.setObjectName("root")
        root = QVBoxLayout(root_widget)
        root.setContentsMargins(14, 12, 14, 14)
        root.setSpacing(10)

        header = QFrame()
        header.setObjectName("headerCard")
        header_layout = QVBoxLayout(header)
        header_layout.setContentsMargins(18, 12, 18, 11)
        header_layout.setSpacing(2)
        header_top = QHBoxLayout()
        header_top.setSpacing(12)
        title = QLabel("Automatic Fishing 自动钓鱼助手")
        title.setObjectName("title")
        self.status_label = QLabel("未连接")
        self.status_label.setObjectName("statusBadge")
        self.status_label.setProperty("tone", "idle")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setWordWrap(True)
        self.status_label.setMaximumWidth(_STATUS_BADGE_MAX_WIDTH)
        self.status_label.setSizePolicy(
            QSizePolicy.Policy.Fixed,
            QSizePolicy.Policy.Minimum,
        )
        header_top.addWidget(title)
        header_top.addStretch(1)
        header_top.addWidget(self.status_label, 0, Qt.AlignmentFlag.AlignVCenter)
        header_layout.addLayout(header_top)
        subtitle = QLabel("MaaFramework 截图与调度 · OpenCV HSV 识别 · 进入黄区才点击 · 结果不明时绝不猜测")
        subtitle.setObjectName("subtitle")
        subtitle.setWordWrap(True)
        header_layout.addWidget(subtitle)
        root.addWidget(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(10)
        root.addWidget(splitter, 1)

        left = QFrame()
        left.setObjectName("panel")
        left.setMinimumWidth(328)
        left.setMaximumWidth(352)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(14, 10, 14, 10)
        left_layout.setSpacing(4)

        connection_title = QLabel("连接与运行参数")
        connection_title.setObjectName("sectionTitle")
        left_layout.addWidget(connection_title)

        form = QFormLayout()
        form.setContentsMargins(0, 0, 0, 2)
        form.setHorizontalSpacing(10)
        form.setVerticalSpacing(4)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.address_edit = QLineEdit(self.config.device.address)
        self.address_edit.setPlaceholderText("127.0.0.1:7555")
        self.interval_spin = QSpinBox()
        self.interval_spin.setRange(40, 2000)
        self.interval_spin.setSuffix(" ms")
        self.interval_spin.setValue(self.config.state.frame_interval_ms)
        self.rounds_spin = QSpinBox()
        self.rounds_spin.setRange(0, 9999)
        self.rounds_spin.setSpecialValueText("无限")
        self.rounds_spin.setValue(self.config.state.max_rounds)
        self.confirm_spin = QSpinBox()
        self.confirm_spin.setRange(1, 20)
        self.confirm_spin.setSuffix(" 帧")
        self.confirm_spin.setValue(self.config.state.marker_confirm_frames)
        for text, field in (
            ("ADB 地址", self.address_edit),
            ("截图间隔", self.interval_spin),
            ("最大轮数", self.rounds_spin),
            ("入区确认", self.confirm_spin),
        ):
            field_label = QLabel(text)
            field_label.setObjectName("fieldLabel")
            form.addRow(field_label, field)
        left_layout.addLayout(form)

        safety_notice = QFrame()
        safety_notice.setObjectName("safetyNotice")
        safety_layout = QVBoxLayout(safety_notice)
        safety_layout.setContentsMargins(10, 7, 10, 7)
        safety_layout.setSpacing(3)
        self.calibrated_checkbox = QCheckBox("已用真实截图校准（允许自动点击）")
        self.calibrated_checkbox.setChecked(self.config.vision.calibrated)
        self.calibrated_checkbox.setToolTip(
            "默认关闭，仅观察不点击。请先在识别预览确认真实画面中的目标框准确。"
        )
        safety_layout.addWidget(self.calibrated_checkbox)
        safety_hint = QLabel("默认仅观察；确认真实画面中的目标框准确后再开启。")
        safety_hint.setObjectName("safetyHint")
        safety_hint.setWordWrap(True)
        safety_layout.addWidget(safety_hint)
        left_layout.addWidget(safety_notice)

        self.connect_button = QPushButton("连接 MuMu")
        self.connect_button.setObjectName("primary")
        self.connect_button.setMinimumHeight(36)
        self.connect_button.clicked.connect(self._connect_device)
        left_layout.addWidget(self.connect_button)

        self.start_button = QPushButton("开始")
        self.start_button.setObjectName("primary")
        self.start_button.setMinimumHeight(36)
        self.start_button.clicked.connect(self._start)
        left_layout.addWidget(self.start_button)

        control_row = QHBoxLayout()
        control_row.setSpacing(7)
        self.pause_button = QPushButton("暂停")
        self.resume_button = QPushButton("继续")
        self.stop_button = QPushButton("停止")
        self.stop_button.setObjectName("danger")
        for button in (self.pause_button, self.resume_button, self.stop_button):
            button.setMinimumHeight(31)
        self.pause_button.clicked.connect(self.service_call_pause)
        self.resume_button.clicked.connect(self._resume)
        self.stop_button.clicked.connect(self._stop)
        control_row.addWidget(self.pause_button)
        control_row.addWidget(self.resume_button)
        control_row.addWidget(self.stop_button)
        left_layout.addLayout(control_row)

        divider = QFrame()
        divider.setObjectName("divider")
        divider.setFixedHeight(1)
        info_divider = QHBoxLayout()
        info_divider.setSpacing(8)
        copy_hint = QLabel("设备信息可选中复制")
        copy_hint.setObjectName("metaHint")
        copy_hint.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        info_divider.addWidget(divider, 1)
        info_divider.addWidget(copy_hint)
        left_layout.addLayout(info_divider)

        self.template_label = QLabel("判定模板：尚未加载")
        self.template_label.setObjectName("metaText")
        self.template_label.setWordWrap(True)
        left_layout.addWidget(self.template_label)
        self.device_label = _DeviceInfoView()
        self.device_label.setObjectName("deviceInfo")
        self.device_label.setText("设备：—")
        left_layout.addWidget(self.device_label)

        hint = QLabel(
            "使用提示：先用“识别预览”确认鱼漂、判定位移条、紫按钮和绿色下一轮按钮；"
            "未勾选校准确认或缺少可靠目标时只记录警告，不会点击。"
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        left_layout.addWidget(hint)
        left_layout.addStretch(1)
        splitter.addWidget(left)

        center = QFrame()
        center.setObjectName("panel")
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(14, 12, 14, 14)
        center_layout.setSpacing(7)
        preview_header = QHBoxLayout()
        preview_header.setSpacing(8)
        preview_title = QLabel("实时画面与识别")
        preview_title.setObjectName("sectionTitle")
        preview_note = QLabel("切换标签查看原始截图或识别标注")
        preview_note.setObjectName("panelHint")
        preview_note.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        preview_header.addWidget(preview_title)
        preview_header.addStretch(1)
        preview_header.addWidget(preview_note)
        center_layout.addLayout(preview_header)

        self.tabs = QTabWidget()
        self.tabs.setObjectName("previewTabs")
        self.tabs.setDocumentMode(True)
        self.raw_view = QLabel("暂无实时截图")
        self.raw_view.setObjectName("imageView")
        self.raw_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.raw_view.setMinimumSize(340, 340)
        self.raw_view.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self.preview_view = QLabel("暂无识别预览")
        self.preview_view.setObjectName("imageView")
        self.preview_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_view.setMinimumSize(340, 340)
        self.preview_view.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self.tabs.addTab(self.raw_view, "实时截图")
        self.tabs.addTab(self.preview_view, "识别预览")
        center_layout.addWidget(self.tabs, 1)
        splitter.addWidget(center)

        right = QWidget()
        right.setMinimumWidth(310)
        right.setMaximumWidth(380)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(10)

        stats_card = QFrame()
        stats_card.setObjectName("panel")
        stats_card.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Maximum,
        )
        stats_layout = QVBoxLayout(stats_card)
        stats_layout.setContentsMargins(13, 11, 13, 12)
        stats_layout.setSpacing(8)
        stats_header = QHBoxLayout()
        stats_header.setSpacing(8)
        stats_title = QLabel("成功 / 失败统计")
        stats_title.setObjectName("sectionTitle")
        self.reset_button = QPushButton("清零统计")
        self.reset_button.setObjectName("quiet")
        self.reset_button.clicked.connect(self._reset_stats)
        stats_header.addWidget(stats_title)
        stats_header.addStretch(1)
        stats_header.addWidget(self.reset_button)
        stats_layout.addLayout(stats_header)

        stats_grid = QGridLayout()
        stats_grid.setContentsMargins(0, 0, 0, 0)
        stats_grid.setHorizontalSpacing(7)
        stats_grid.setVerticalSpacing(7)
        self._stat_labels: dict[str, QLabel] = {}
        stat_defs = (
            ("success", "成功", "success"),
            ("failure", "失败", "failure"),
            ("unknown", "结果未知", "warning"),
            ("rounds", "完成轮数", "neutral"),
            ("clicks", "有效点击", "neutral"),
            ("next_clicks", "下一轮点击", "neutral"),
        )
        for index, (key, name, tone) in enumerate(stat_defs):
            card = QFrame()
            card.setObjectName("statCard")
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(8, 5, 8, 6)
            card_layout.setSpacing(0)
            value = QLabel("0")
            value.setObjectName("statValue")
            value.setProperty("tone", tone)
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label = QLabel(name)
            label.setObjectName("statName")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card_layout.addWidget(value)
            card_layout.addWidget(label)
            stats_grid.addWidget(card, index // 2, index % 2)
            self._stat_labels[key] = value
        stats_layout.addLayout(stats_grid)
        right_layout.addWidget(stats_card)

        log_card = QFrame()
        log_card.setObjectName("panel")
        log_layout = QVBoxLayout(log_card)
        log_layout.setContentsMargins(13, 11, 13, 12)
        log_layout.setSpacing(8)
        log_title = QLabel("运行日志")
        log_title.setObjectName("sectionTitle")
        log_layout.addWidget(log_title)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(1200)
        self.log_view.setMinimumHeight(160)
        self.log_view.setPlaceholderText("连接和运行日志会显示在这里…")
        log_layout.addWidget(self.log_view, 1)
        right_layout.addWidget(log_card, 1)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([328, 650, 330])

        self.setCentralWidget(root_widget)
        self.setStyleSheet(_STYLE)
        self.device_label.fit_height()

    def _connect_bridge(self) -> None:
        self.bridge.state_changed.connect(self._on_state)
        self.bridge.device_connected.connect(self._on_device)
        self.bridge.packet_received.connect(self._on_packet)
        self.bridge.stats_changed.connect(self._on_stats)
        self.bridge.log_message.connect(self._append_log)
        self.bridge.templates_changed.connect(self._on_templates)

    def _config_from_controls(self) -> AppConfig:
        config = self.config
        address = self.address_edit.text().strip()
        if not address:
            raise ConfigError("ADB 地址不能为空")
        config.device.address = address
        auto = [address, *[item for item in config.device.auto_connect_addresses if item != address]]
        config.device.auto_connect_addresses = auto
        config.state.frame_interval_ms = self.interval_spin.value()
        config.state.max_rounds = self.rounds_spin.value()
        config.state.marker_confirm_frames = self.confirm_spin.value()
        config.vision.calibrated = self.calibrated_checkbox.isChecked()
        config.validate()
        return config

    @Slot()
    def _connect_device(self) -> None:
        try:
            config = self._config_from_controls()
            config.save(self.paths.writable_config_file)
        except (ConfigError, OSError) as exc:
            QMessageBox.warning(self, "配置错误", str(exc))
            return
        self._append_log("info", f"保存配置：{self.paths.writable_config_file}")
        self.service.connect(config)

    @Slot()
    def _start(self) -> None:
        try:
            config = self._config_from_controls()
            config.save(self.paths.writable_config_file)
        except (ConfigError, OSError) as exc:
            QMessageBox.warning(self, "配置错误", str(exc))
            return
        self.service.configure(config)
        self.service.start()

    @Slot()
    def service_call_pause(self) -> None:
        self.service.pause()

    @Slot()
    def _resume(self) -> None:
        self.service.resume()

    @Slot()
    def _stop(self) -> None:
        self.service.stop()

    @Slot()
    def _reset_stats(self) -> None:
        self.service.reset_stats()

    @Slot(object, str)
    def _on_state(self, state_value: object, message: str) -> None:
        state = ServiceState(state_value)
        labels = {
            ServiceState.DISCONNECTED: "未连接",
            ServiceState.CONNECTING: "正在连接",
            ServiceState.READY: "已连接 / 就绪",
            ServiceState.RUNNING: "运行中",
            ServiceState.PAUSED: "已暂停",
            ServiceState.STOPPING: "正在停止",
            ServiceState.ERROR: "发生错误",
        }
        tones = {
            ServiceState.DISCONNECTED: "idle",
            ServiceState.CONNECTING: "busy",
            ServiceState.READY: "ready",
            ServiceState.RUNNING: "running",
            ServiceState.PAUSED: "paused",
            ServiceState.STOPPING: "busy",
            ServiceState.ERROR: "error",
        }
        status_text = f"{labels[state]}｜{message}"
        self.status_label.ensurePolished()
        self.status_label.setMinimumHeight(0)
        self.status_label.setText(status_text)
        badge_width = max(
            _STATUS_BADGE_MIN_WIDTH,
            min(
                _STATUS_BADGE_MAX_WIDTH,
                self.status_label.fontMetrics().horizontalAdvance(status_text)
                + _STATUS_BADGE_HORIZONTAL_CHROME,
            ),
        )
        self.status_label.setFixedWidth(badge_width)
        self.status_label.setMinimumHeight(self.status_label.heightForWidth(badge_width))
        self.status_label.updateGeometry()
        header = self.status_label.parentWidget()
        header.layout().invalidate()
        header.updateGeometry()
        root_layout = self.centralWidget().layout()
        root_layout.invalidate()
        root_layout.activate()
        self.status_label.setProperty("tone", tones[state])
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)
        self.status_label.update()
        editable = state in (
            ServiceState.DISCONNECTED,
            ServiceState.READY,
            ServiceState.ERROR,
        )
        for widget in (
            self.address_edit,
            self.interval_spin,
            self.rounds_spin,
            self.confirm_spin,
            self.calibrated_checkbox,
        ):
            widget.setEnabled(editable)
        self.connect_button.setEnabled(
            state in (ServiceState.DISCONNECTED, ServiceState.READY, ServiceState.ERROR)
        )
        self.connect_button.setText(
            "重新连接 MuMu" if state in (ServiceState.READY, ServiceState.ERROR) else "连接 MuMu"
        )
        self.start_button.setEnabled(state is ServiceState.READY)
        self.pause_button.setEnabled(state is ServiceState.RUNNING)
        self.resume_button.setEnabled(state is ServiceState.PAUSED)
        self.stop_button.setEnabled(state in (ServiceState.RUNNING, ServiceState.PAUSED))
        self.reset_button.setEnabled(state is ServiceState.READY)
        if state is ServiceState.READY and self._pending_direct_run:
            QTimer.singleShot(0, self._start_pending_direct_run)

    def trigger_direct_run(self) -> None:
        """供命令行 --direct-run 或已有实例消息调用。"""

        self._pending_direct_run = True
        state = self.service.state
        if state is ServiceState.DISCONNECTED:
            self._connect_device()
        elif state is ServiceState.READY:
            self._start_pending_direct_run()
        elif state in (ServiceState.RUNNING, ServiceState.PAUSED):
            self._append_log("info", "直接运行请求被忽略：任务已在运行。")

    def _start_pending_direct_run(self) -> None:
        if self._pending_direct_run and self.service.state is ServiceState.READY:
            self._pending_direct_run = False
            self._start()

    @Slot(str)
    def handle_instance_message(self, message: str) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._append_log("info", f"收到已有实例命令：{message}")
        if message == "direct-run":
            self.trigger_direct_run()

    @Slot(object)
    def _on_device(self, info: DeviceInfo) -> None:
        self.device_label.setText(
            f"设备：{info.name}\n地址：{info.address}\n首帧：{info.width}×{info.height}\nADB：{info.adb_path}"
        )

    @Slot(object)
    def _on_templates(self, summary: TemplateSummary) -> None:
        status = "已就绪" if summary.ready else "未就绪（结果会记为未知）"
        self.template_label.setText(
            f"判定模板：成功 {summary.success_count} 张 / 失败 {summary.failure_count} 张｜{status}"
        )

    @Slot(object)
    def _on_stats(self, stats: RuntimeStats) -> None:
        self._stat_labels["success"].setText(str(stats.success))
        self._stat_labels["failure"].setText(str(stats.failure))
        self._stat_labels["unknown"].setText(str(stats.unknown))
        self._stat_labels["rounds"].setText(str(stats.rounds_completed))
        self._stat_labels["clicks"].setText(str(stats.clicks))
        self._stat_labels["next_clicks"].setText(str(stats.next_round_clicks))

    @Slot(object)
    def _on_packet(self, packet: FramePacket) -> None:
        self._raw_pixmap = _bgr_to_pixmap(packet.raw_image)
        self._preview_pixmap = _bgr_to_pixmap(packet.preview_image)
        self._rescale_images()

    @Slot(str, str)
    def _append_log(self, level: str, message: str) -> None:
        prefixes = {
            "info": "信息",
            "warning": "警告",
            "error": "错误",
            "debug": "调试",
        }
        prefix = prefixes.get(level.lower(), level)
        stamp = time.strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{stamp}] [{prefix}] {message}")

    def _rescale_images(self) -> None:
        for view, pixmap in (
            (self.raw_view, self._raw_pixmap),
            (self.preview_view, self._preview_pixmap),
        ):
            if pixmap is None or pixmap.isNull():
                continue
            view.setPixmap(
                pixmap.scaled(
                    max(1, view.width() - 4),
                    max(1, view.height() - 4),
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        QTimer.singleShot(0, self._rescale_images)
        QTimer.singleShot(0, self.device_label.fit_height)

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if not self._hotkeys_attempted:
            self._hotkeys_attempted = True
            result = self._hotkeys.register(int(self.winId()))
            self._append_log("info" if result.ok else "warning", f"全局热键：{result.detail}")

    def nativeEvent(self, event_type, message):
        try:
            identifier = hotkey_id_from_native_message(int(message))
        except Exception:
            identifier = None
        if identifier == 1:
            if self.service.state is ServiceState.RUNNING:
                self.service.pause()
            elif self.service.state is ServiceState.PAUSED:
                self.service.resume()
            return True, 0
        if identifier == 2:
            self.service.stop()
            return True, 0
        return super().nativeEvent(event_type, message)

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._closing:
            self._closing = True
            self._hotkeys.unregister()
            self.service.shutdown(timeout=5.0)
        event.accept()


def _bgr_to_pixmap(image: np.ndarray) -> QPixmap:
    if image is None or image.size == 0:
        return QPixmap()
    if image.ndim == 2:
        rgb = np.ascontiguousarray(image)
        height, width = rgb.shape
        qimage = QImage(
            rgb.data,
            width,
            height,
            rgb.strides[0],
            QImage.Format.Format_Grayscale8,
        ).copy()
    else:
        rgb = np.ascontiguousarray(image[:, :, :3][:, :, ::-1])
        height, width = rgb.shape[:2]
        qimage = QImage(
            rgb.data,
            width,
            height,
            rgb.strides[0],
            QImage.Format.Format_RGB888,
        ).copy()
    return QPixmap.fromImage(qimage)


def run_gui(
    paths: AppPaths,
    config: AppConfig,
    *,
    backend_factory: BackendFactory | None = None,
    startup_warning: str | None = None,
    auto_run: bool = False,
    instance_id: str = "default",
    reuse_existing: bool = True,
) -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("AutomaticFishing")
    app.setOrganizationName("Local")
    app.setStyle("Fusion")
    guard: SingleInstance | None = None
    if reuse_existing:
        guard = SingleInstance(f"{instance_id}:{paths.config_file.resolve()}")
        if not guard.acquire("direct-run" if auto_run else "show"):
            raise SystemExit(0)
    window = MainWindow(
        paths,
        config,
        backend_factory=backend_factory,
        startup_warning=startup_warning,
        auto_run=auto_run,
    )
    if guard is not None:
        guard.message_received.connect(window.handle_instance_message)
        window._single_instance = guard
    window.show()
    if auto_run:
        QTimer.singleShot(0, window.trigger_direct_run)
    raise SystemExit(app.exec())
