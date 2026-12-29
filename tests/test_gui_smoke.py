from __future__ import annotations

import os
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from conftest import make_paths
from PySide6.QtWidgets import QApplication

from automatic_fishing.config import AppConfig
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


def test_main_window_connects_without_blocking_and_exposes_controls(tmp_path: Path) -> None:
    app = QApplication.instance() or QApplication([])
    paths = make_paths(tmp_path)
    backend = _ConnectOnlyBackend()
    window = MainWindow(paths, AppConfig.defaults(), backend_factory=lambda: backend)
    window.show()
    app.processEvents()

    assert window.windowTitle() == "Automatic Fishing 自动钓鱼助手"
    assert window.connect_button.isEnabled()
    assert not window.start_button.isEnabled()
    window.connect_button.click()

    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline and window.service.state is not ServiceState.READY:
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()

    assert window.service.state is ServiceState.READY
    assert window.start_button.isEnabled()
    assert "720×1280" in window.device_label.text()
    window.close()
    app.processEvents()
