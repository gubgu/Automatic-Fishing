from __future__ import annotations

import threading
import time
from pathlib import Path

import numpy as np
from conftest import fast_config, make_paths

from automatic_fishing.backend import BackendCancelled
from automatic_fishing.config import AppConfig
from automatic_fishing.emulator import (
    EmulatorCancelled,
    EmulatorInfo,
    EmulatorStage,
    EmulatorStartError,
    EmulatorTimeoutError,
    EmulatorUnavailableError,
)
from automatic_fishing.models import DeviceInfo, OCRReading, Rect
from automatic_fishing.service import (
    FishingService,
    ServiceCallbacks,
    ServiceState,
)


class ScriptedBackend:
    name = "scripted-test-backend"

    def __init__(self, frames: list[np.ndarray], *, click_success: bool = True) -> None:
        self.frames = frames
        self.frame_index = 0
        self.clicks: list[tuple[int, int]] = []
        self.click_success = click_success
        self.connected = False
        self.stop_requested = False

    def connect(self, config: AppConfig) -> DeviceInfo:
        self.connected = True
        first = self.frames[0]
        height, width = first.shape[:2]
        return DeviceInfo(
            "脚本假设备",
            config.device.address,
            "C:/fake/adb.exe",
            width,
            height,
        )

    def disconnect(self) -> None:
        self.connected = False
        self.stop_requested = False

    def screenshot(self) -> np.ndarray:
        frame = self.frames[min(self.frame_index, len(self.frames) - 1)]
        self.frame_index += 1
        return frame

    def click(self, x: int, y: int) -> bool:
        self.clicks.append((x, y))
        return self.click_success

    def run_scheduled_tick(self, handler):
        return handler()

    def request_stop(self) -> None:
        self.stop_requested = True

    def clear_stop(self) -> None:
        self.stop_requested = False


class FakeEmulatorLauncher:
    def __init__(
        self,
        *,
        error: Exception | None = None,
        wait_for_cancel: bool = False,
    ) -> None:
        self.error = error
        self.wait_for_cancel = wait_for_cancel
        self.ready = False
        self.thread_name = ""
        self.waiting = threading.Event()
        self.cancelled = threading.Event()

    def ensure_ready(self, *, cancel_event, on_progress) -> EmulatorInfo:
        self.thread_name = threading.current_thread().name
        for stage in (
            EmulatorStage.CHECKING,
            EmulatorStage.LAUNCHING,
            EmulatorStage.WAITING,
        ):
            on_progress(stage)
        if self.wait_for_cancel:
            self.waiting.set()
            while not cancel_event.wait(0.01):
                pass
            self.cancelled.set()
            raise EmulatorCancelled("已取消等待 MuMu 启动。")
        if self.error is not None:
            raise self.error
        self.ready = True
        return EmulatorInfo(
            is_process_started=True,
            is_android_started=True,
            adb_host="127.0.0.1",
            adb_port=16484,
        )


def _wait_until(predicate, timeout: float = 4.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


def test_service_runs_two_rounds_and_auto_clicks_next_round(
    tmp_path: Path, template_paths: Path, game, default_config
) -> None:
    config = fast_config(default_config)
    config.state.max_rounds = 2
    frames = [
        game.frame(marker="prompt"),
        game.frame(marker="inside"),
        game.result_frame("success", button=False),
        game.result_frame("success", button=True),
        game.frame(marker="prompt"),
        game.frame(marker="inside"),
        game.result_frame("failure", button=False),
    ]
    backend = ScriptedBackend(frames)
    paths = make_paths(tmp_path, template_paths)
    states: list[ServiceState] = []
    logs: list[str] = []
    stats_seen = []

    def on_state(state: ServiceState, message: str) -> None:
        states.append(state)

    def on_stats(stats) -> None:
        stats_seen.append(stats)

    service = FishingService(
        paths,
        lambda: backend,
        config,
        ServiceCallbacks(
            on_state=on_state,
            on_log=lambda level, message: logs.append(message),
            on_stats=on_stats,
        ),
    )
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.READY)
        service.start()
        assert _wait_until(
            lambda: (
                service.state is ServiceState.READY and stats_seen and stats_seen[-1].rounds_completed == 2
            )
        )
    finally:
        service.shutdown()

    final = stats_seen[-1]
    assert final.success == 1
    assert final.failure == 1
    assert final.unknown == 0
    assert final.rounds_completed == 2
    assert final.clicks == 5
    assert final.next_round_clicks == 1
    assert backend.clicks == [
        (360, 1055),
        (360, 1055),
        (361, 1042),
        (360, 1055),
        (360, 1055),
    ]
    assert any("下一轮" in message for message in logs)
    assert not backend.connected


def test_failed_controller_click_does_not_increment_stats(
    tmp_path: Path, template_paths: Path, game, default_config
) -> None:
    config = fast_config(default_config)
    backend = ScriptedBackend([game.frame(marker="inside")], click_success=False)
    paths = make_paths(tmp_path, template_paths)
    stats_seen = []
    service = FishingService(
        paths,
        lambda: backend,
        config,
        ServiceCallbacks(on_stats=stats_seen.append),
    )
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.READY)
        service.start()
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline and len(stats_seen) < 8:
            time.sleep(0.01)
        service.stop()
        assert _wait_until(lambda: service.state is ServiceState.READY)
    finally:
        service.shutdown()
    assert backend.clicks
    assert stats_seen[-1].clicks == 0
    assert stats_seen[-1].success == 0
    assert stats_seen[-1].failure == 0


class CancelledTickBackend(ScriptedBackend):
    def __init__(self, frame: np.ndarray) -> None:
        super().__init__([frame])
        self.tick_started = threading.Event()
        self.stop_signal = threading.Event()

    def run_scheduled_tick(self, handler):
        self.tick_started.set()
        self.stop_signal.wait(timeout=2.0)
        raise BackendCancelled("已由停止请求取消")

    def request_stop(self) -> None:
        super().request_stop()
        self.stop_signal.set()


def test_stop_cancelled_inside_maa_tick_returns_to_ready(
    tmp_path: Path, template_paths: Path, game, default_config
) -> None:
    config = fast_config(default_config)
    backend = CancelledTickBackend(game.frame(marker="inside"))
    service = FishingService(
        make_paths(tmp_path, template_paths),
        lambda: backend,
        config,
    )
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.READY)
        service.start()
        assert backend.tick_started.wait(timeout=2.0)
        service.stop()
        assert _wait_until(lambda: service.state is ServiceState.READY, timeout=2.0)
        assert backend.connected
        assert backend.clicks == []
    finally:
        service.shutdown()


class OCRScriptedBackend(ScriptedBackend):
    def __init__(self, frames: list[np.ndarray], readings) -> None:
        super().__init__(frames)
        self._ocr_queue = list(readings)
        self.ocr_calls = 0

    def recognize_text(self, image, *, model: str, threshold: float):
        self.ocr_calls += 1
        assert model == "ppocr_v4_zh_cn"
        return self._ocr_queue.pop(0) if self._ocr_queue else ()


def test_service_uses_maa_ocr_for_prompt_and_failure_without_templates(
    tmp_path: Path, game, default_config
) -> None:
    config = fast_config(default_config)
    config.state.max_rounds = 1
    config.ocr.sample_every_n_frames = 1
    prompt = OCRReading("就是现在!拉钩!!", 0.98, Rect(160, 780, 420, 100))
    failure = OCRReading("时间到了!", 0.99, Rect(130, 540, 460, 130))
    backend = OCRScriptedBackend(
        [
            game.frame(marker="prompt"),
            game.frame(marker="inside"),
            game.result_frame("failure", button=False),
        ],
        [(prompt,), (), (failure,)],
    )
    stats_seen = []
    service = FishingService(
        make_paths(tmp_path),
        lambda: backend,
        config,
        ServiceCallbacks(on_stats=stats_seen.append),
    )
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.READY)
        service.start()
        assert _wait_until(
            lambda: (
                service.state is ServiceState.READY and stats_seen and stats_seen[-1].rounds_completed == 1
            )
        )
    finally:
        service.shutdown()
    assert backend.ocr_calls == 3
    assert stats_seen[-1].failure == 1
    assert stats_seen[-1].success == 0
    assert stats_seen[-1].clicks == 2


def test_service_safety_budget_writes_telemetry_and_diagnostic_snapshot(
    tmp_path: Path, default_config
) -> None:
    config = fast_config(default_config)
    config.safety.max_session_seconds = 0.06
    config.safety.max_no_progress_seconds = 0.0
    config.diagnostics.ring_frames = 4
    blank = np.full((1280, 720, 3), 20, dtype=np.uint8)
    backend = ScriptedBackend([blank])
    paths = make_paths(tmp_path)
    logs: list[str] = []
    service = FishingService(
        paths,
        lambda: backend,
        config,
        ServiceCallbacks(on_log=lambda level, message: logs.append(message)),
    )
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.READY)
        service.start()
        assert _wait_until(
            lambda: service.state is ServiceState.READY and any("安全停机" in message for message in logs)
        )
    finally:
        service.shutdown()

    telemetry_files = list((paths.logs_dir / "telemetry").glob("*.jsonl"))
    assert len(telemetry_files) == 1
    telemetry = telemetry_files[0].read_text(encoding="utf-8")
    assert '"kind": "session_start"' in telemetry
    assert '"kind": "safety_stop"' in telemetry
    assert '"kind": "session_end"' in telemetry
    diagnostics = list((paths.logs_dir / "diagnostics").glob("*_safety_stop*"))
    assert len(diagnostics) == 1
    assert (diagnostics[0] / "metadata.json").is_file()


def test_service_reports_emulator_progress_before_connecting_backend(
    tmp_path: Path, game, default_config
) -> None:
    config = fast_config(default_config)
    backend = ScriptedBackend([game.frame(marker="inside")])
    launcher = FakeEmulatorLauncher()
    backend_attempts = 0
    states: list[tuple[ServiceState, str]] = []

    def backend_factory() -> ScriptedBackend:
        nonlocal backend_attempts
        backend_attempts += 1
        assert launcher.ready
        return backend

    service = FishingService(
        make_paths(tmp_path),
        backend_factory,
        config,
        ServiceCallbacks(on_state=lambda state, message: states.append((state, message))),
        emulator_launcher_factory=lambda: launcher,
    )
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.READY)
    finally:
        service.shutdown()

    assert backend_attempts == 1
    assert backend.connected is False
    assert launcher.thread_name != threading.current_thread().name
    assert states == [
        (ServiceState.CONNECTING, "正在检查 MuMu 运行状态…"),
        (ServiceState.CONNECTING, "正在启动 MuMu 实例…"),
        (ServiceState.CONNECTING, "正在等待 MuMu 安卓与 ADB 就绪…"),
        (ServiceState.CONNECTING, "正在连接 MuMu / ADB…"),
        (ServiceState.READY, "设备已连接，可开始自动钓鱼。"),
        (ServiceState.DISCONNECTED, "未连接。"),
    ]


def test_service_warns_and_continues_when_emulator_is_unavailable(
    tmp_path: Path, game, default_config
) -> None:
    config = fast_config(default_config)
    backend = ScriptedBackend([game.frame(marker="inside")])
    backend_attempts = 0
    logs: list[tuple[str, str]] = []

    def backend_factory() -> ScriptedBackend:
        nonlocal backend_attempts
        backend_attempts += 1
        return backend

    def missing_factory() -> None:
        raise EmulatorUnavailableError("未找到 MuMu 管理器")

    service = FishingService(
        make_paths(tmp_path),
        backend_factory,
        config,
        ServiceCallbacks(on_log=lambda level, message: logs.append((level, message))),
        emulator_launcher_factory=missing_factory,
    )
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.READY)
    finally:
        service.shutdown()

    assert backend_attempts == 1
    assert any(
        level == "warning" and "未找到 MuMu 管理器" in message and "直接连接" in message
        for level, message in logs
    )


def test_service_warns_and_continues_when_factory_returns_no_launcher(
    tmp_path: Path, game, default_config
) -> None:
    config = fast_config(default_config)
    backend = ScriptedBackend([game.frame(marker="inside")])
    backend_attempts = 0
    logs: list[tuple[str, str]] = []

    def backend_factory() -> ScriptedBackend:
        nonlocal backend_attempts
        backend_attempts += 1
        return backend

    service = FishingService(
        make_paths(tmp_path),
        backend_factory,
        config,
        ServiceCallbacks(on_log=lambda level, message: logs.append((level, message))),
        emulator_launcher_factory=lambda: None,
    )
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.READY)
    finally:
        service.shutdown()

    assert backend_attempts == 1
    assert any(
        level == "warning" and "未找到可用的 MuMu 管理器" in message and "直接连接" in message
        for level, message in logs
    )


def test_service_stops_before_adb_connect_on_emulator_start_failure(
    tmp_path: Path, game, default_config
) -> None:
    config = fast_config(default_config)
    launcher = FakeEmulatorLauncher(error=EmulatorStartError("启动 MuMu 实例 1 失败（退出码 3）。"))
    backend_attempts = 0
    states: list[tuple[ServiceState, str]] = []
    logs: list[tuple[str, str]] = []

    def backend_factory() -> ScriptedBackend:
        nonlocal backend_attempts
        backend_attempts += 1
        return ScriptedBackend([game.frame(marker="inside")])

    service = FishingService(
        make_paths(tmp_path),
        backend_factory,
        config,
        ServiceCallbacks(
            on_state=lambda state, message: states.append((state, message)),
            on_log=lambda level, message: logs.append((level, message)),
        ),
        emulator_launcher_factory=lambda: launcher,
    )
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.ERROR)
    finally:
        service.shutdown()

    assert backend_attempts == 0
    assert any(
        state is ServiceState.ERROR and "启动 MuMu 实例 1 失败" in message for state, message in states
    )
    assert any(level == "error" and "启动 MuMu 实例 1 失败" in message for level, message in logs)


def test_service_reports_emulator_timeout_without_connecting(tmp_path: Path, game, default_config) -> None:
    config = fast_config(default_config)
    launcher = FakeEmulatorLauncher(error=EmulatorTimeoutError("等待 MuMu 安卓与 ADB 就绪超时（0.05 秒）。"))
    backend_attempts = 0
    states: list[tuple[ServiceState, str]] = []

    def backend_factory() -> ScriptedBackend:
        nonlocal backend_attempts
        backend_attempts += 1
        return ScriptedBackend([game.frame(marker="inside")])

    service = FishingService(
        make_paths(tmp_path),
        backend_factory,
        config,
        ServiceCallbacks(on_state=lambda state, message: states.append((state, message))),
        emulator_launcher_factory=lambda: launcher,
    )
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.ERROR)
    finally:
        service.shutdown()

    assert backend_attempts == 0
    assert any(state is ServiceState.ERROR and "超时" in message for state, message in states)


def test_service_shutdown_cancels_emulator_wait_without_blocking(
    tmp_path: Path, game, default_config
) -> None:
    config = fast_config(default_config)
    launcher = FakeEmulatorLauncher(wait_for_cancel=True)
    backend_attempts = 0

    def backend_factory() -> ScriptedBackend:
        nonlocal backend_attempts
        backend_attempts += 1
        return ScriptedBackend([game.frame(marker="inside")])

    service = FishingService(
        make_paths(tmp_path),
        backend_factory,
        config,
        emulator_launcher_factory=lambda: launcher,
    )
    try:
        service.connect(config)
        assert launcher.waiting.wait(timeout=2.0)
        started_at = time.monotonic()
        service.shutdown(timeout=1.0)
        elapsed = time.monotonic() - started_at
    finally:
        service.shutdown()

    assert elapsed < 0.5
    assert launcher.cancelled.is_set()
    assert backend_attempts == 0
    assert service.state is ServiceState.DISCONNECTED
