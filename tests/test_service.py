from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from conftest import fast_config, make_paths

import automatic_fishing.service as service_module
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
from automatic_fishing.replay import analyze_session_log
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


def _run_telemetry_script(paths, backend, config, *, on_log=lambda *_: None):
    def stop_after_last_frame(packet):
        if packet.observation.frame_id == len(backend.frames):
            service.stop()

    service = FishingService(
        paths, lambda: backend, config, ServiceCallbacks(on_packet=stop_after_last_frame, on_log=on_log)
    )
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.READY)
        service.start()
        assert _wait_until(
            lambda: backend.frame_index == len(backend.frames) and service.state is ServiceState.READY
        )
    finally:
        service.shutdown()

    (log,) = (paths.logs_dir / "telemetry").glob("*.jsonl")
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def advance_clock(monkeypatch):
    now_ms = 0

    def advance(milliseconds):
        nonlocal now_ms
        now_ms += milliseconds

    monkeypatch.setattr(service_module, "time", SimpleNamespace(monotonic=lambda: now_ms / 1000))
    return advance


@pytest.mark.parametrize("click_result", [True, False, None], ids=["ok", "false", "raises"])
def test_click_telemetry_timing_boundaries(
    tmp_path,
    game,
    default_config,
    monkeypatch,
    advance_clock,
    click_result,
):
    class TimedBackend(ScriptedBackend):
        def screenshot(self):
            advance_clock(7)
            return super().screenshot()

        def recognize_text(self, image, *, model, threshold):
            advance_clock(9)
            return ()

        def click(self, x, y):
            advance_clock(17)
            super().click(x, y)
            if click_result is None:
                raise RuntimeError("脚本点击异常")
            return click_result

    detect = service_module.FishVisionDetector.detect
    step = service_module.FishingStateMachine.step
    emit_events = FishingService._emit_events
    fishing_event = service_module.FishingEvent

    def timed_detect(*args, **kwargs):
        advance_clock(5)
        return detect(*args, **kwargs)

    def timed_step(*args, **kwargs):
        advance_clock(3)
        return step(*args, **kwargs)

    def timed_emit_events(*args, **kwargs):
        advance_clock(19)
        return emit_events(*args, **kwargs)

    def prepare_fishing_event(*args):
        advance_clock(11)
        return fishing_event(*args)

    def on_log(level, message):
        if message.startswith("点击调用异常"):
            advance_clock(23)

    monkeypatch.setattr(service_module.FishVisionDetector, "detect", timed_detect)
    monkeypatch.setattr(service_module.FishingStateMachine, "step", timed_step)
    monkeypatch.setattr(FishingService, "_emit_events", timed_emit_events)
    monkeypatch.setattr(service_module, "FishingEvent", prepare_fishing_event)
    backend = TimedBackend([game.frame(marker="inside")])
    records = _run_telemetry_script(make_paths(tmp_path), backend, fast_config(default_config), on_log=on_log)

    (frame,) = [row for row in records if row["kind"] == "frame"]
    (click,) = [row for row in records if row["kind"] == "click"]
    (event,) = [row for row in records if row["kind"] == "fishing_event"]
    assert len(backend.clicks) == 1
    assert frame["observation"]["timestamp"] == 0.0
    assert event["click_timestamp"] == 0.043
    assert frame["screenshot_ms"] == 7.0
    assert frame["detector_ms"] == 5.0
    assert frame["ocr_ms"] == 9.0
    assert frame["state_step_ms"] == 3.0
    assert frame["pre_submit_frame_age_ms"] == click["pre_submit_frame_age_ms"] == 54.0
    assert frame["controller_round_trip_ms"] == click["controller_round_trip_ms"] == 17.0
    assert frame["click_ok"] is click["ok"] is bool(click_result)
    assert frame["click_ms"] == click["duration_ms"] == (51.0 if click_result is None else 28.0)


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
    assert len(backend.clicks) == 1
    assert stats_seen[-1].clicks == 0
    assert stats_seen[-1].success == 0
    assert stats_seen[-1].failure == 0


@pytest.mark.parametrize("calibrated", [False, True])
def test_continuous_gauge_windows_are_logged_and_only_click_when_calibrated(
    tmp_path: Path, template_paths: Path, game, default_config, calibrated: bool
) -> None:
    config = fast_config(default_config)
    config.vision.calibrated = calibrated
    config.state.marker_hit_cooldown_ms = 0
    config.state.click_arrival_lead_ms = 0
    inside = game.frame(marker="inside")
    backend = ScriptedBackend(
        [
            inside,
            inside,
            game.frame(marker="prompt"),  # 黄区和按钮仍在，只有红标消失。
            inside,
            game.frame(marker="outside"),
            inside,
            inside,
        ]
    )
    paths = make_paths(tmp_path, template_paths)
    service = FishingService(paths, lambda: backend, config, ServiceCallbacks())
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.READY)
        service.start()
        assert _wait_until(lambda: backend.frame_index > len(backend.frames))
        service.stop()
        assert _wait_until(lambda: service.state is ServiceState.READY)
    finally:
        service.shutdown()

    (log,) = (paths.logs_dir / "telemetry").glob("*.jsonl")
    counts = analyze_session_log(log)
    expected_clicks = 2 if calibrated else 0
    assert counts["marker_window"] == 2
    assert counts["marker_rearmed"] == 1
    assert counts["click_attempts"] == counts["marker_click_reported_ok"] == expected_clicks
    assert len(backend.clicks) == expected_clicks


def test_service_logs_evaluation_separately_from_round_outcome(
    tmp_path: Path,
    template_paths: Path,
    game,
    default_config,
) -> None:
    class EvaluationBackend(ScriptedBackend):
        def recognize_text(self, image, **kwargs):
            if image.shape[0] < 200 and self.frame_index in (2, 3):
                return (OCRReading("好棒！", 0.99, Rect(20, 15, 100, 35)),)
            return ()

    config = fast_config(default_config)
    config.ocr.sample_every_n_frames = 1
    config.state.marker_hit_cooldown_ms = 0
    config.state.click_arrival_lead_ms = 0
    inside = game.frame(marker="inside")
    outside = game.frame(marker="outside")
    inside[:180] = outside[:180] = 160
    backend = EvaluationBackend([inside] * 5 + [outside, inside])
    paths = make_paths(tmp_path, template_paths)
    service = FishingService(paths, lambda: backend, config, ServiceCallbacks())
    try:
        service.connect(config)
        assert _wait_until(lambda: service.state is ServiceState.READY)
        service.start()
        assert _wait_until(lambda: backend.frame_index > len(backend.frames))
        service.stop()
        assert _wait_until(lambda: service.state is ServiceState.READY)
    finally:
        service.shutdown()

    (log,) = (paths.logs_dir / "telemetry").glob("*.jsonl")
    records = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    (start,) = [row for row in records if row["kind"] == "evaluation_start"]
    (end,) = [row for row in records if row["kind"] == "evaluation_end"]
    clicks = [row for row in records if row["kind"] == "click"]
    assert start["evaluation"] == "好棒"
    assert start["event_id"] == end["event_id"] == clicks[0]["event_id"]
    assert clicks[0]["event_id"] != clicks[1]["event_id"]
    assert any(row["kind"] == "fishing_event" and row["next_event_detected"] for row in records)
    assert not any(row["kind"] == "round_complete" for row in records)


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


def test_evaluation_ocr_telemetry_and_default_passive_observation(
    tmp_path,
    game,
    default_config,
    advance_clock,
):
    ocr_calls = []

    class EvaluationBackend(ScriptedBackend):
        def recognize_text(self, image, *, model, threshold):
            ocr_calls.append((self.frame_index, image.shape[:2]))
            if self.frame_index == 6:
                advance_clock(13)
                raise RuntimeError("脚本 OCR 异常")
            if image.shape[0] == 1280:
                advance_clock(9)
                return (OCRReading("好棒！", 0.99, Rect(253, 705, 100, 35)),)
            advance_clock(11)
            return (OCRReading("好棒！", 0.99, Rect(20, 15, 100, 35)),)

    def on_log(level, message):
        if message.startswith("评价 OCR 采样失败"):
            advance_clock(31)

    dark = game.frame(marker="inside")
    bright = dark.copy()
    bright[:180] = 160
    backend = EvaluationBackend([bright, dark, bright, bright, bright, bright])
    default_config.ocr.sample_every_n_frames = 2
    records = _run_telemetry_script(make_paths(tmp_path), backend, default_config, on_log=on_log)

    assert ocr_calls == [(2, (1280, 720)), (4, (125, 278)), (6, (125, 278))]
    frames = [row for row in records if row["kind"] == "frame"]
    assert [row["frame_id"] for row in frames] == [1, 2, 3, 4, 5, 6]
    assert [
        (row["evaluation_ocr_source"], row["evaluation_ocr_ms"], row["evaluation_ocr_ok"]) for row in frames
    ] == [
        ("none", None, None),
        ("reused", None, None),
        ("none", None, None),
        ("roi", 11.0, True),
        ("none", None, None),
        ("roi", 13.0, False),
    ]
    assert [(row["ocr_sampled"], row["ocr_ms"]) for row in frames] == [
        (False, 0.0),
        (True, 9.0),
        (False, 0.0),
        (False, 0.0),
        (False, 0.0),
        (False, 0.0),
    ]
    for row in frames:
        assert row["pre_submit_frame_age_ms"] is None
        assert row["controller_round_trip_ms"] is None
        assert row["click_ok"] is row["click_ms"] is None
    assert backend.clicks == []
    assert all(row["kind"] not in {"click", "round_complete"} for row in records)
    (start,) = [row for row in records if row["kind"] == "evaluation_start"]
    assert start["evaluation"] == "好棒"
    assert start["event_id"] is None


def test_roi_timing_is_logged_when_frame_is_not_sampled(
    tmp_path,
    game,
    default_config,
    monkeypatch,
    advance_clock,
):
    config = fast_config(default_config)
    config.ocr.sample_every_n_frames = 1
    quiet = game.frame(gauge=False, fish_float=False)
    quiet[:180] = 160
    backend = OCRScriptedBackend([quiet], [])
    recognize = backend.recognize_text

    def timed_recognize(image, **kwargs):
        assert image.shape[:2] == (125, 278)
        advance_clock(11)
        return recognize(image, **kwargs)

    monkeypatch.setattr(backend, "recognize_text", timed_recognize)
    records = _run_telemetry_script(make_paths(tmp_path), backend, config)

    assert backend.ocr_calls == 1
    assert backend.clicks == []
    assert all(row["kind"] != "frame" for row in records)
    (evaluation,) = [row for row in records if row["kind"] == "evaluation_ocr"]
    assert evaluation["frame_id"] == 1
    assert evaluation["evaluation_ocr_source"] == "roi"
    assert evaluation["evaluation_ocr_ms"] == 11.0
    assert evaluation["evaluation_ocr_ok"] is True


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
