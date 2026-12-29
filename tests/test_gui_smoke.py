from __future__ import annotations

import os
import threading
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from conftest import make_paths
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QLabel

from automatic_fishing.config import AppConfig
from automatic_fishing.emulator import (
    EmulatorCancelled,
    EmulatorInfo,
    EmulatorStage,
    EmulatorUnavailableError,
)
from automatic_fishing.gui.main_window import MainWindow
from automatic_fishing.models import DeviceInfo
from automatic_fishing.service import ServiceState


class _ConnectOnlyBackend:
    name = "gui-smoke-backend"

    def connect(self, config: AppConfig) -> DeviceInfo:
        return DeviceInfo("假设备", config.device.address, "adb.exe", 720, 1280)

    def disconnect(self) -> None:
        pass

    def screenshot(self):
        raise AssertionError("GUI 初始化测试不应截图")

    def click(self, x: int, y: int) -> bool:
        return False

    def run_scheduled_tick(self, handler):
        return handler()

    def request_stop(self) -> None:
        pass

    def clear_stop(self) -> None:
        pass


class _RecordingBackend(_ConnectOnlyBackend):
    def __init__(self, launcher: _GatedEmulatorLauncher | None = None) -> None:
        self.launcher = launcher
        self.connect_started = threading.Event()
        self.connect_thread_name = ""
        self.launcher_ready_at_connect: bool | None = None

    def connect(self, config: AppConfig) -> DeviceInfo:
        self.connect_started.set()
        self.connect_thread_name = threading.current_thread().name
        if self.launcher is not None:
            self.launcher_ready_at_connect = self.launcher.ready
        return super().connect(config)


class _GatedEmulatorLauncher:
    def __init__(self) -> None:
        self.ready = False
        self.ensure_calls = 0
        self.thread_names: list[str] = []
        self.started = threading.Event()
        self.release = threading.Event()
        self.cancelled = threading.Event()

    def ensure_ready(self, *, cancel_event, on_progress) -> EmulatorInfo:
        self.ensure_calls += 1
        self.thread_names.append(threading.current_thread().name)
        for stage in (
            EmulatorStage.CHECKING,
            EmulatorStage.LAUNCHING,
            EmulatorStage.WAITING,
        ):
            if on_progress is not None:
                on_progress(stage)
        self.started.set()
        while not self.release.wait(0.01):
            if cancel_event is not None and cancel_event.is_set():
                self.cancelled.set()
                raise EmulatorCancelled("已取消等待 MuMu 启动。")
        if cancel_event is not None and cancel_event.is_set():
            self.cancelled.set()
            raise EmulatorCancelled("已取消等待 MuMu 启动。")
        self.ready = True
        return EmulatorInfo(
            is_process_started=True,
            is_android_started=True,
            adb_host="127.0.0.1",
            adb_port=16484,
        )


def _process_until(app: QApplication, predicate, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    app.processEvents()
    return bool(predicate())


def _assert_device_info_renders_completely(
    window: MainWindow,
    app: QApplication,
    long_adb_path: str,
) -> None:
    view = window.device_label
    document = view.document()
    document_layout = document.documentLayout()
    expected_path_block = f"ADB：{long_adb_path}"
    path_visual_lines: list[str] = []
    rendered_blocks: list[str] = []

    # QTextLayout 的行内容就是 QTextEdit 实际绘制的内容；逐行重组可发现漏字或跨行截断。
    for block_index in range(document.blockCount()):
        block = document.findBlockByNumber(block_index)
        block_layout = block.layout()
        block_width = document_layout.blockBoundingRect(block).width()
        assert block_layout.lineCount() > 0
        visual_lines: list[str] = []
        for line_index in range(block_layout.lineCount()):
            line = block_layout.lineAt(line_index)
            start = line.textStart()
            piece = block.text()[start : start + line.textLength()]
            assert piece
            assert line.naturalTextWidth() <= block_width + 0.5
            visual_lines.append(piece)
        assert "".join(visual_lines) == block.text()
        rendered_blocks.append(block.text())
        if block.text() == expected_path_block:
            path_visual_lines = visual_lines

    assert rendered_blocks[-1] == expected_path_block
    assert len(path_visual_lines) >= 2
    assert "".join(path_visual_lines) == expected_path_block
    assert "…" not in "\n".join(rendered_blocks)
    assert view.horizontalScrollBar().maximum() == 0

    bottom_margin = document.documentMargin()
    last_bottom = document_layout.blockBoundingRect(document.lastBlock()).bottom() + bottom_margin
    viewport_height = view.viewport().height()
    scroll_bar = view.verticalScrollBar()
    if document.size().height() > viewport_height + 0.5:
        assert scroll_bar.maximum() > 0
        scroll_bar.setValue(scroll_bar.maximum())
        app.processEvents()
        assert last_bottom - scroll_bar.value() <= viewport_height + 1.0
    else:
        assert last_bottom <= viewport_height + 0.5


def test_main_window_connects_without_blocking_and_exposes_controls(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    paths = make_paths(tmp_path)
    backend = _ConnectOnlyBackend()
    window = MainWindow(
        paths,
        AppConfig.defaults(),
        backend_factory=lambda: backend,
        emulator_launcher_factory=None,
    )
    window.resize(1080, 700)
    window.show()
    app.processEvents()

    assert window.windowTitle() == "Automatic Fishing 自动钓鱼助手"
    assert window.width() == 1080
    assert window.height() == 700
    assert window.status_label.property("tone") == "idle"
    assert window.tabs.count() == 2
    assert window.tabs.tabText(0) == "实时截图"
    assert window.tabs.tabText(1) == "识别预览"
    assert not window.calibrated_checkbox.isChecked()
    for widget in (
        window.address_edit,
        window.interval_spin,
        window.rounds_spin,
        window.confirm_spin,
        window.calibrated_checkbox,
    ):
        assert widget.isEnabled()
    assert window.connect_button.isEnabled()
    for button in (
        window.start_button,
        window.pause_button,
        window.resume_button,
        window.stop_button,
        window.reset_button,
    ):
        assert not button.isEnabled()
    for widget in (
        window.connect_button,
        window.start_button,
        window.stop_button,
        window.reset_button,
        window.raw_view,
        window.log_view,
        window.findChild(QLabel, "hint"),
    ):
        assert widget is not None
        bottom_right = widget.mapTo(window, widget.rect().bottomRight())
        assert window.rect().contains(bottom_right)
    window.connect_button.click()

    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline and window.service.state is not ServiceState.READY:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()

    assert window.service.state is ServiceState.READY
    assert window.status_label.property("tone") == "ready"
    assert window.connect_button.text() == "重新连接 MuMu"
    assert window.start_button.isEnabled()
    assert window.reset_button.isEnabled()
    assert not window.pause_button.isEnabled()
    assert not window.resume_button.isEnabled()
    assert not window.stop_button.isEnabled()
    assert "720×1280" in window.device_label.text()

    window._on_state(ServiceState.RUNNING, "自动钓鱼运行中。")
    assert window.status_label.property("tone") == "running"
    assert window.pause_button.isEnabled()
    assert window.stop_button.isEnabled()
    assert not window.start_button.isEnabled()
    assert not window.resume_button.isEnabled()

    window._on_state(ServiceState.PAUSED, "已暂停；不会截图或点击。")
    assert window.status_label.property("tone") == "paused"
    assert window.resume_button.isEnabled()
    assert window.stop_button.isEnabled()
    assert not window.pause_button.isEnabled()
    assert not window.start_button.isEnabled()

    window._on_state(ServiceState.ERROR, "连接中断")
    assert window.status_label.property("tone") == "error"
    assert window.connect_button.isEnabled()
    assert not window.stop_button.isEnabled()
    assert not window.reset_button.isEnabled()

    long_error = (
        "未找到 adb。请安装 Android platform-tools，"
        "或在 config/config.json 的 device.adb_path 中填写 adb.exe 完整路径。"
    )
    window._on_state(ServiceState.ERROR, long_error)
    app.processEvents()
    status_label = window.status_label
    assert status_label.text() == f"发生错误｜{long_error}"
    assert status_label.width() <= 410
    assert status_label.height() >= status_label.heightForWidth(status_label.width())
    assert status_label.geometry().bottom() <= status_label.parentWidget().rect().bottom()
    for widget in (
        window.connect_button,
        window.start_button,
        window.stop_button,
        window.reset_button,
        window.raw_view,
        window.log_view,
        window.findChild(QLabel, "hint"),
    ):
        assert widget is not None
        bottom_right = widget.mapTo(window, widget.rect().bottomRight())
        assert window.rect().contains(bottom_right)

    long_adb_path = r"C:\Users\Example\AppData\Local\Android\Sdk\platform-tools\adb.exe"
    window._on_state(ServiceState.READY, "设备已连接，可开始自动钓鱼。")
    window._on_device(
        DeviceInfo(
            "假设备",
            "127.0.0.1:7555",
            long_adb_path,
            720,
            1280,
        )
    )
    app.processEvents()
    copy_hint = window.findChild(QLabel, "metaHint")
    assert copy_hint is not None
    assert "可选中复制" in copy_hint.text()
    assert window.device_label.isReadOnly()

    for width, height in ((1080, 700), (1320, 860), (1920, 1080), (1080, 700)):
        window.resize(width, height)
        app.processEvents()
        app.processEvents()
        assert window.width() == width
        assert window.height() == height
        _assert_device_info_renders_completely(window, app, long_adb_path)
        device_view = window.device_label
        panel = device_view.parentWidget()
        hint = window.findChild(QLabel, "hint")
        assert hint is not None
        assert device_view.geometry().bottom() < hint.geometry().top()
        assert hint.geometry().bottom() <= panel.rect().bottom()
        bottom_right = device_view.mapTo(window, device_view.rect().bottomRight())
        assert window.rect().contains(bottom_right)
    window.close()
    app.processEvents()


def test_connect_click_runs_injected_emulator_before_backend(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    paths = make_paths(tmp_path)
    launcher = _GatedEmulatorLauncher()
    backend = _RecordingBackend(launcher)
    factory_thread_names: list[str] = []

    def launcher_factory() -> _GatedEmulatorLauncher:
        factory_thread_names.append(threading.current_thread().name)
        return launcher

    window = MainWindow(
        paths,
        AppConfig.defaults(),
        backend_factory=lambda: backend,
        emulator_launcher_factory=launcher_factory,
    )
    try:
        window.show()
        app.processEvents()
        assert factory_thread_names == []

        clicked_at = time.monotonic()
        window.connect_button.click()
        assert time.monotonic() - clicked_at < 0.5
        assert launcher.started.wait(timeout=1.0)
        assert window.service.state is ServiceState.CONNECTING
        assert not backend.connect_started.is_set()

        pulse: list[bool] = []
        QTimer.singleShot(0, lambda: pulse.append(True))
        assert _process_until(app, lambda: bool(pulse), timeout=1.0)
        assert pulse == [True]
        assert not backend.connect_started.is_set()

        launcher.release.set()
        assert _process_until(
            app,
            lambda: window.service.state is ServiceState.READY,
            timeout=3.0,
        )
        assert factory_thread_names
        assert factory_thread_names[0] != threading.current_thread().name
        assert launcher.ensure_calls == 1
        assert launcher.thread_names
        assert launcher.thread_names[0] != threading.current_thread().name
        assert backend.connect_started.is_set()
        assert backend.launcher_ready_at_connect is True
    finally:
        launcher.release.set()
        window.close()
        app.processEvents()


def test_main_window_uses_production_emulator_factory_by_default(tmp_path: Path, monkeypatch) -> None:
    import automatic_fishing.gui.main_window as main_window_module

    app = QApplication.instance() or QApplication([])
    launcher = _GatedEmulatorLauncher()
    launcher.release.set()
    backend = _RecordingBackend(launcher)
    factory_thread_names: list[str] = []

    def production_factory() -> _GatedEmulatorLauncher:
        factory_thread_names.append(threading.current_thread().name)
        return launcher

    monkeypatch.setattr(main_window_module, "default_emulator_launcher_factory", production_factory)
    window = MainWindow(
        make_paths(tmp_path),
        AppConfig.defaults(),
        backend_factory=lambda: backend,
    )
    try:
        window.show()
        app.processEvents()
        assert factory_thread_names == []

        window.connect_button.click()
        assert _process_until(
            app,
            lambda: window.service.state is ServiceState.READY,
            timeout=3.0,
        )
        assert factory_thread_names
        assert factory_thread_names[0] != threading.current_thread().name
        assert launcher.ensure_calls == 1
        assert backend.launcher_ready_at_connect is True
    finally:
        launcher.release.set()
        window.close()
        app.processEvents()


def test_main_window_explicit_none_disables_default_emulator_factory(tmp_path: Path, monkeypatch) -> None:
    import automatic_fishing.gui.main_window as main_window_module

    app = QApplication.instance() or QApplication([])
    backend = _RecordingBackend()

    def forbidden_factory() -> None:
        raise AssertionError("显式 None 不应调用生产默认启动器工厂")

    monkeypatch.setattr(main_window_module, "default_emulator_launcher_factory", forbidden_factory)
    window = MainWindow(
        make_paths(tmp_path),
        AppConfig.defaults(),
        backend_factory=lambda: backend,
        emulator_launcher_factory=None,
    )
    try:
        window.show()
        app.processEvents()
        window.connect_button.click()
        assert _process_until(
            app,
            lambda: window.service.state is ServiceState.READY,
            timeout=3.0,
        )
        app.processEvents()
        assert backend.connect_started.is_set()
        assert window.status_label.property("tone") == "ready"
    finally:
        window.close()
        app.processEvents()


def test_main_window_unavailable_emulator_falls_back_to_direct_connection(
    tmp_path: Path,
) -> None:
    app = QApplication.instance() or QApplication([])
    backend = _RecordingBackend()
    factory_thread_names: list[str] = []

    def unavailable_factory() -> None:
        factory_thread_names.append(threading.current_thread().name)
        raise EmulatorUnavailableError("未找到 MuMu 管理器")

    window = MainWindow(
        make_paths(tmp_path),
        AppConfig.defaults(),
        backend_factory=lambda: backend,
        emulator_launcher_factory=unavailable_factory,
    )
    try:
        window.show()
        app.processEvents()
        window.connect_button.click()
        assert _process_until(
            app,
            lambda: window.service.state is ServiceState.READY,
            timeout=3.0,
        )
        app.processEvents()
        assert factory_thread_names
        assert factory_thread_names[0] != threading.current_thread().name
        assert backend.connect_started.is_set()
        assert backend.launcher_ready_at_connect is None
        log_text = window.log_view.toPlainText()
        assert "未找到 MuMu 管理器" in log_text
        assert "继续原有直接连接" in log_text
    finally:
        window.close()
        app.processEvents()
