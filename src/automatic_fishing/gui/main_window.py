"""PySide6 主窗口。"""

from __future__ import annotations

import sys
import time

import numpy as np
from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot
from PySide6.QtGui import QCloseEvent, QImage, QPixmap, QResizeEvent, QShowEvent
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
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
    QVBoxLayout,
    QWidget,
)

from ..backend import BackendFactory
from ..config import AppConfig, ConfigError
from ..hotkeys import GlobalHotkeys, hotkey_id_from_native_message
from ..maa_backend import MaaFrameworkBackend
from ..models import DeviceInfo, FramePacket, RuntimeStats, TemplateSummary
from ..paths import AppPaths
from ..service import FishingService, ServiceCallbacks, ServiceState
from ..single_instance import SingleInstance

_STYLE = """
QMainWindow, QWidget#root { background: #0d1421; color: #e7edf5; }
QWidget { color: #e7edf5; font-family: "Microsoft YaHei UI", "Segoe UI"; font-size: 13px; }
QFrame#panel, QGroupBox {
    background: #151f30; border: 1px solid #2a3a52; border-radius: 10px;
}
QGroupBox { margin-top: 12px; padding: 14px 10px 10px 10px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 6px; color: #8fb4e8; }
QLineEdit, QSpinBox, QPlainTextEdit {
    background: #0d1625; color: #f2f6fb; border: 1px solid #344865;
    border-radius: 6px; padding: 6px; selection-background-color: #3367a8;
}
QPushButton {
    background: #24344d; color: #edf4fc; border: 1px solid #3a4f70;
    border-radius: 7px; padding: 7px 12px; min-height: 20px;
}
QPushButton:hover { background: #2d4363; border-color: #5b82b7; }
QPushButton:pressed { background: #1d2c42; }
QPushButton:disabled { color: #6d7b8f; background: #182230; border-color: #263347; }
QPushButton#primary { background: #2563a8; border-color: #4b8dd5; font-weight: 600; }
QPushButton#primary:hover { background: #3177c2; }
QPushButton#danger { background: #8f3038; border-color: #c2545f; }
QPushButton#danger:hover { background: #a93a43; }
QLabel#imageView { background: #080d15; border: 1px solid #2a3a52; border-radius: 8px; color: #74859c; }
QLabel#statusBadge { padding: 5px 10px; border-radius: 10px; background: #20314a; color: #b9d6ff; }
QLabel#title { font-size: 24px; font-weight: 700; color: #ffffff; }
QLabel#subtitle, QLabel#hint { color: #91a4bd; }
QLabel#statValue { font-size: 24px; font-weight: 700; color: #ffffff; }
QLabel#statName { color: #91a4bd; font-size: 12px; }
QTabWidget::pane { border: 1px solid #2a3a52; border-radius: 8px; background: #101826; }
QTabBar::tab { background: #172233; color: #9eb1c9; padding: 8px 18px; margin-right: 2px; }
QTabBar::tab:selected { background: #263a56; color: #ffffff; }
QSplitter::handle { background: #0d1421; width: 8px; }
QScrollBar:vertical { background: #111b2b; width: 12px; }
QScrollBar::handle:vertical { background: #3b506e; border-radius: 5px; min-height: 24px; }
"""


class _ServiceBridge(QObject):
    state_changed = Signal(object, str)
    device_connected = Signal(object)
    packet_received = Signal(object)
    stats_changed = Signal(object)
    log_message = Signal(str, str)
    templates_changed = Signal(object)


class MainWindow(QMainWindow):
    def __init__(
        self,
        paths: AppPaths,
        config: AppConfig,
        *,
        backend_factory: BackendFactory | None = None,
        startup_warning: str | None = None,
        auto_run: bool = False,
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
        )
        self._on_state(ServiceState.DISCONNECTED, "未连接。")
        self._append_log("info", f"配置文件：{self.paths.config_file}")
        if startup_warning:
            self._append_log("warning", f"配置读取失败，已使用默认值：{startup_warning}")

    def _build_ui(self) -> None:
        root_widget = QWidget()
        root_widget.setObjectName("root")
        root = QVBoxLayout(root_widget)
        root.setContentsMargins(18, 14, 18, 16)
        root.setSpacing(10)

        title = QLabel("Automatic Fishing 自动钓鱼助手")
        title.setObjectName("title")
        subtitle = QLabel("MaaFramework 截图与调度 · OpenCV HSV 识别 · 进入黄区才点击 · 结果不明时绝不猜测")
        subtitle.setObjectName("subtitle")
        root.addWidget(title)
        root.addWidget(subtitle)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(splitter, 1)

        left = QFrame()
        left.setObjectName("panel")
        left.setMinimumWidth(286)
        left.setMaximumWidth(350)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(12, 12, 12, 12)

        connection_group = QGroupBox("连接与运行参数")
        form = QFormLayout(connection_group)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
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
        form.addRow("ADB 地址", self.address_edit)
        form.addRow("截图间隔", self.interval_spin)
        form.addRow("最大轮数", self.rounds_spin)
        form.addRow("入区确认", self.confirm_spin)
        left_layout.addWidget(connection_group)

        self.calibrated_checkbox = QCheckBox("已用真实截图校准（允许自动点击）")
        self.calibrated_checkbox.setChecked(self.config.vision.calibrated)
        self.calibrated_checkbox.setToolTip(
            "默认关闭，仅观察不点击。请先在识别预览确认真实画面中的目标框准确。"
        )
        left_layout.addWidget(self.calibrated_checkbox)

        self.connect_button = QPushButton("连接 MuMu")
        self.connect_button.setObjectName("primary")
        self.connect_button.clicked.connect(self._connect_device)
        left_layout.addWidget(self.connect_button)

        control_row = QHBoxLayout()
        self.start_button = QPushButton("开始")
        self.pause_button = QPushButton("暂停")
        self.resume_button = QPushButton("继续")
        self.stop_button = QPushButton("停止")
        self.stop_button.setObjectName("danger")
        self.start_button.clicked.connect(self._start)
        self.pause_button.clicked.connect(self.service_call_pause)
        self.resume_button.clicked.connect(self._resume)
        self.stop_button.clicked.connect(self._stop)
        control_row.addWidget(self.start_button)
        control_row.addWidget(self.pause_button)
        control_row.addWidget(self.resume_button)
        control_row.addWidget(self.stop_button)
        left_layout.addLayout(control_row)

        self.reset_button = QPushButton("清零统计")
        self.reset_button.clicked.connect(self._reset_stats)
        left_layout.addWidget(self.reset_button)

        self.status_label = QLabel("未连接")
        self.status_label.setObjectName("statusBadge")
        self.status_label.setWordWrap(True)
        left_layout.addWidget(self.status_label)

        self.template_label = QLabel("判定模板：尚未加载")
        self.template_label.setWordWrap(True)
        left_layout.addWidget(self.template_label)

        self.device_label = QLabel("设备：—")
        self.device_label.setWordWrap(True)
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

        self.tabs = QTabWidget()
        self.raw_view = QLabel("暂无实时截图")
        self.raw_view.setObjectName("imageView")
        self.raw_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.raw_view.setMinimumSize(340, 560)
        self.raw_view.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self.preview_view = QLabel("暂无识别预览")
        self.preview_view.setObjectName("imageView")
        self.preview_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_view.setMinimumSize(340, 560)
        self.preview_view.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self.tabs.addTab(self.raw_view, "实时截图")
        self.tabs.addTab(self.preview_view, "识别预览")
        splitter.addWidget(self.tabs)

        right = QFrame()
        right.setObjectName("panel")
        right.setMinimumWidth(300)
        right.setMaximumWidth(390)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(12, 12, 12, 12)
        stats_group = QGroupBox("成功 / 失败统计")
        stats_grid = QGridLayout(stats_group)
        self._stat_labels: dict[str, QLabel] = {}
        stat_defs = (
            ("success", "成功"),
            ("failure", "失败"),
            ("unknown", "结果未知"),
            ("rounds", "完成轮数"),
            ("clicks", "有效点击"),
            ("next_clicks", "下一轮点击"),
        )
        for index, (key, name) in enumerate(stat_defs):
            card = QFrame()
            card.setStyleSheet(
                "QFrame { background: #0f1929; border: 1px solid #283a54; border-radius: 8px; }"
            )
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 8, 10, 8)
            value = QLabel("0")
            value.setObjectName("statValue")
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            label = QLabel(name)
            label.setObjectName("statName")
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            card_layout.addWidget(value)
            card_layout.addWidget(label)
            stats_grid.addWidget(card, index // 2, index % 2)
            self._stat_labels[key] = value
        right_layout.addWidget(stats_group)

        log_group = QGroupBox("运行日志")
        log_layout = QVBoxLayout(log_group)
        self.log_view = QPlainTextEdit()
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(1200)
        self.log_view.setPlaceholderText("连接和运行日志会显示在这里…")
        log_layout.addWidget(self.log_view)
        right_layout.addWidget(log_group, 1)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([310, 650, 340])

        self.setCentralWidget(root_widget)
        self.setStyleSheet(_STYLE)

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
        self.status_label.setText(f"{labels[state]}｜{message}")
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
