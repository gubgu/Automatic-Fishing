from __future__ import annotations

import threading
import time
from pathlib import Path

import numpy as np
from conftest import fast_config, make_paths

from automatic_fishing.backend import BackendCancelled
from automatic_fishing.config import AppConfig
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
