"""后台连接、MaaFramework 调度循环与线程安全控制。"""

from __future__ import annotations

import logging
import queue
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from enum import StrEnum
from typing import Any

import numpy as np

from . import __version__
from .backend import BackendCancelled, BackendError, BackendFactory
from .config import AppConfig
from .emulator import (
    EmulatorCancelled,
    EmulatorLauncher,
    EmulatorStage,
    EmulatorStartError,
    EmulatorTimeoutError,
    EmulatorUnavailableError,
)
from .models import (
    ClickReason,
    DeviceInfo,
    FishingPhase,
    FramePacket,
    RuntimeStats,
    StateEvent,
    TemplateSummary,
)
from .paths import AppPaths
from .safety import SafetyBudget, SafetyStop
from .state import FishingStateMachine
from .telemetry import (
    DiagnosticsRecorder,
    SessionTelemetry,
    decision_summary,
    observation_summary,
    stats_summary,
)
from .vision import (
    FishVisionDetector,
    TemplateOutcomeClassifier,
    interpret_ocr,
    ocr_outcome,
)
from .vision.evaluation import EvaluationTracker, FishingEvent, evaluation_label
from .vision.visualize import annotate_frame

logger = logging.getLogger(__name__)

_EMULATOR_STAGE_MESSAGES = {
    EmulatorStage.CHECKING: "正在检查 MuMu 运行状态…",
    EmulatorStage.LAUNCHING: "正在启动 MuMu 实例…",
    EmulatorStage.WAITING: "正在等待 MuMu 安卓与 ADB 就绪…",
}


class ServiceState(StrEnum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    READY = "ready"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPING = "stopping"
    ERROR = "error"


def _noop(*args: object, **kwargs: object) -> None:
    return None


@dataclass(slots=True)
class ServiceCallbacks:
    on_state: Callable[[ServiceState, str], None] = field(default=_noop)
    on_device: Callable[[DeviceInfo], None] = field(default=_noop)
    on_packet: Callable[[FramePacket], None] = field(default=_noop)
    on_stats: Callable[[RuntimeStats], None] = field(default=_noop)
    on_log: Callable[[str, str], None] = field(default=_noop)
    on_templates: Callable[[TemplateSummary], None] = field(default=_noop)


class FishingService:
    """所有设备调用都串行发生在同一个工作线程里。"""

    def __init__(
        self,
        paths: AppPaths,
        backend_factory: BackendFactory,
        config: AppConfig,
        callbacks: ServiceCallbacks | None = None,
        emulator_launcher_factory: Callable[[], EmulatorLauncher | None] | None = None,
    ) -> None:
        self.paths = paths
        self._backend_factory = backend_factory
        self._config = config
        self.callbacks = callbacks or ServiceCallbacks()
        self._emulator_launcher_factory = emulator_launcher_factory
        self._backend: Any = None
        self._detector: FishVisionDetector | None = None
        self._classifier: TemplateOutcomeClassifier | None = None
        self._machine: FishingStateMachine | None = None
        self._frame_id = 0
        self._ocr_failure_logged = False
        self._telemetry: SessionTelemetry | None = None
        self._evaluations: EvaluationTracker | None = None
        self._diagnostics: DiagnosticsRecorder | None = None
        self._budget: SafetyBudget | None = None
        self._pending_safety_stop: SafetyStop | None = None
        self._ocr_sampled_this_frame = False
        self._ocr_duration_ms = 0.0
        self._screenshot_duration_ms = 0.0
        self._commands: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._stop_event = threading.Event()
        self._pause_event = threading.Event()
        self._shutdown_event = threading.Event()
        self._state_lock = threading.RLock()
        self._state = ServiceState.DISCONNECTED
        self._connect_cancel_event: threading.Event | None = None
        self._worker = threading.Thread(
            target=self._command_loop,
            name="fishing-service",
            daemon=True,
        )
        self._worker.start()

    @property
    def state(self) -> ServiceState:
        with self._state_lock:
            return self._state

    def configure(self, config: AppConfig) -> None:
        config.validate()
        self._config = config

    def connect(self, config: AppConfig) -> None:
        self.configure(config)
        cancel_event = threading.Event()
        with self._state_lock:
            previous = self._connect_cancel_event
            self._connect_cancel_event = cancel_event
        if previous is not None:
            previous.set()
        self._commands.put(("connect", cancel_event))

    def start(self) -> None:
        self._commands.put(("start", None))

    def pause(self) -> None:
        if self.state is ServiceState.RUNNING:
            self._pause_event.set()

    def resume(self) -> None:
        if self.state in (ServiceState.PAUSED, ServiceState.RUNNING):
            self._pause_event.clear()

    def stop(self) -> None:
        if self.state in (
            ServiceState.RUNNING,
            ServiceState.PAUSED,
            ServiceState.STOPPING,
        ):
            self._stop_event.set()
            self._emit_state(ServiceState.STOPPING, "正在安全停止…")
            if self._backend is not None:
                self._backend.request_stop()

    def disconnect(self) -> None:
        self.stop()
        self._cancel_connect_wait()
        self._commands.put(("disconnect", None))

    def reset_stats(self) -> None:
        self._commands.put(("reset_stats", None))

    def shutdown(self, timeout: float = 8.0) -> None:
        self.stop()
        self._cancel_connect_wait()
        self._commands.put(("shutdown", None))
        self._worker.join(timeout=timeout)
        if self._worker.is_alive():
            logger.warning("后台工作线程未在 %.1f 秒内退出", timeout)

    def _command_loop(self) -> None:
        while not self._shutdown_event.is_set():
            command, payload = self._commands.get()
            try:
                if command == "connect":
                    self._handle_connect(payload)
                elif command == "start":
                    self._run_loop()
                elif command == "disconnect":
                    self._handle_disconnect()
                elif command == "reset_stats":
                    self._handle_reset_stats()
                elif command == "shutdown":
                    self._shutdown_event.set()
                    self._handle_disconnect()
            except Exception:
                logger.exception("后台命令 %s 处理失败", command)
                self._emit_log("error", f"后台命令失败：{command}，详见日志文件。")

    def _handle_connect(self, cancel_event: threading.Event | None = None) -> None:
        if self._backend is not None:
            self._handle_disconnect()
        if cancel_event is not None and cancel_event.is_set():
            return
        if self._emulator_launcher_factory is not None and not self._prepare_emulator(cancel_event):
            return
        self._emit_state(ServiceState.CONNECTING, "正在连接 MuMu / ADB…")
        backend = self._backend_factory()
        try:
            self._prepare_components()
            info = backend.connect(self._config)
        except Exception as exc:
            logger.exception("连接失败")
            try:
                backend.disconnect()
            except Exception:
                logger.exception("清理失败的连接时出错")
            self._emit_log("error", f"连接失败：{exc}")
            self._emit_state(ServiceState.ERROR, str(exc))
            return
        self._backend = backend
        self.callbacks.on_device(info)
        self._emit_log(
            "info",
            (
                f"已连接 {info.name}（{info.address}），"
                f"首帧分辨率 {info.width}×{info.height}，后端 {backend.name}。"
            ),
        )
        self._emit_state(ServiceState.READY, "设备已连接，可开始自动钓鱼。")

    def _prepare_emulator(self, cancel_event: threading.Event | None) -> bool:
        factory = self._emulator_launcher_factory
        if factory is None:
            return True

        last_message = _EMULATOR_STAGE_MESSAGES[EmulatorStage.CHECKING]
        self._emit_state(ServiceState.CONNECTING, last_message)

        def on_progress(stage: EmulatorStage) -> None:
            nonlocal last_message
            message = _EMULATOR_STAGE_MESSAGES.get(stage)
            if message is not None and message != last_message:
                last_message = message
                self._emit_state(ServiceState.CONNECTING, message)

        try:
            launcher = factory()
        except EmulatorUnavailableError as exc:
            self._warn_emulator_unavailable(exc)
            return True
        except EmulatorCancelled:
            return False
        except Exception as exc:
            logger.exception("创建 MuMu 启动器失败")
            self._emit_emulator_error(exc)
            return False

        if cancel_event is not None and cancel_event.is_set():
            return False
        if launcher is None:
            self._warn_emulator_unavailable()
            return True

        try:
            launcher.ensure_ready(cancel_event=cancel_event, on_progress=on_progress)
        except EmulatorCancelled:
            return False
        except EmulatorUnavailableError as exc:
            self._warn_emulator_unavailable(exc)
            return True
        except (EmulatorTimeoutError, EmulatorStartError) as exc:
            self._emit_emulator_error(exc)
            return False
        except Exception as exc:
            logger.exception("MuMu 自动启动出现未预期错误")
            self._emit_emulator_error(exc)
            return False
        return True

    def _warn_emulator_unavailable(self, exc: Exception | None = None) -> None:
        detail = str(exc).strip() if exc is not None else ""
        reason = detail or "未找到可用的 MuMu 管理器"
        if not reason.endswith(("。", ".", "！", "!")):
            reason += "。"
        self._emit_log("warning", f"{reason}跳过自动启动，继续原有直接连接。")

    def _emit_emulator_error(self, exc: Exception) -> None:
        detail = str(exc).strip() or "未知错误"
        message = f"自动启动 MuMu 失败：{detail}"
        self._emit_log("error", message)
        self._emit_state(ServiceState.ERROR, message)

    def _cancel_connect_wait(self) -> None:
        with self._state_lock:
            cancel_event = self._connect_cancel_event
        if cancel_event is not None:
            cancel_event.set()

    def _prepare_components(self) -> None:
        self._config.validate()
        self._detector = FishVisionDetector(self._config.vision)
        self._classifier = TemplateOutcomeClassifier(
            self.paths.templates_dir,
            self._config.outcome,
        )
        self._machine = FishingStateMachine(
            self._config.state,
            zone_tolerance_px=self._config.vision.zone_tolerance_px,
            min_button_confidence=self._config.vision.components["purple_button"].min_confidence,
            min_next_button_confidence=self._config.vision.components.get(
                "next_button",
                self._config.vision.components["purple_button"],
            ).min_confidence,
            allow_click=self._config.vision.calibrated,
        )
        self._ocr_failure_logged = False
        summary = self._classifier.summary
        self.callbacks.on_templates(summary)
        if not self._config.vision.calibrated:
            self._emit_log(
                "warning",
                "识别配置尚未标记为已校准：当前只显示画面与识别结果，不会自动点击。"
                "请在识别预览确认目标后，在 GUI 勾选“已用真实截图校准”。",
            )
        if self._config.outcome.enabled and not summary.ready:
            self._emit_log(
                "warning",
                (
                    "成功/失败模板不完整：不会猜测判定结果。请向 "
                    f"{self.paths.templates_dir} 的 success 与 failure 目录放入截图。"
                ),
            )
        elif not self._config.outcome.enabled:
            self._emit_log("warning", "结果模板判定已在配置中关闭，所有结果将记为未知。")

    def _run_loop(self) -> None:
        if self._backend is None:
            self._emit_log("warning", "尚未连接设备，无法开始。")
            return
        # 每次开始都按最新 GUI 配置重建识别器和状态机，避免上一次运行的阈值残留。
        self._prepare_components()
        assert self._machine is not None
        assert self._backend is not None
        self._stop_event.clear()
        self._pause_event.clear()
        self._backend.clear_stop()
        self._machine.reset()
        started_at = time.monotonic()
        self._pending_safety_stop = None
        self._budget = SafetyBudget(self._config.safety, started_at)
        self._telemetry = SessionTelemetry(self.paths.logs_dir / "telemetry")
        self._evaluations = EvaluationTracker(self._config.state.outcome_timeout_ms / 1000)
        self._diagnostics = DiagnosticsRecorder(
            self.paths.logs_dir / "diagnostics",
            self._config.diagnostics,
        )
        self._telemetry.event(
            "session_start",
            app_version=__version__,
            config_version=self._config.config_version,
            calibrated=self._config.vision.calibrated,
            max_rounds=self._config.state.max_rounds,
            safety=asdict(self._config.safety),
            session_id=self._telemetry.session_id,
        )
        self._emit_state(ServiceState.RUNNING, "自动钓鱼运行中。")
        self._emit_stats()
        finished_normally = False
        safety_message: str | None = None
        try:
            while not self._stop_event.is_set():
                if self._pause_event.is_set():
                    self._emit_state(ServiceState.PAUSED, "已暂停；不会截图或点击。")
                    while self._pause_event.is_set() and not self._stop_event.is_set():
                        if self._stop_event.wait(0.05):
                            break
                    if self._stop_event.is_set():
                        break
                    self._emit_state(ServiceState.RUNNING, "已继续。")
                    self._emit_log("info", "用户继续运行。")

                tick_started = time.monotonic()
                packet = self._backend.run_scheduled_tick(self._process_frame)
                if packet is not None:
                    self.callbacks.on_packet(packet)
                    self._emit_stats()
                    if packet.decision.phase is FishingPhase.FINISHED:
                        finished_normally = True
                        break
                    if self._pending_safety_stop is not None:
                        safety_message = self._pending_safety_stop.message
                        self._emit_log("warning", f"安全停机：{safety_message}")
                        if self._telemetry is not None:
                            self._telemetry.event(
                                "safety_stop",
                                reason=self._pending_safety_stop.reason,
                                message=safety_message,
                            )
                        if self._diagnostics is not None and self._config.diagnostics.save_on_safety_stop:
                            self._diagnostics.save(
                                "safety_stop",
                                self._pending_safety_stop.reason,
                                message=safety_message,
                            )
                        break
                interval = self._config.state.frame_interval_ms / 1000.0
                remaining = interval - (time.monotonic() - tick_started)
                if remaining > 0 and self._stop_event.wait(remaining):
                    break
        except BackendCancelled:
            if self._stop_event.is_set():
                self._emit_state(ServiceState.READY, "已停止，设备保持连接。")
                self._emit_log("info", "自动钓鱼已停止。")
            else:
                self._emit_log("error", "MaaFramework 调度被意外取消。")
                self._abort_backend()
                self._emit_state(ServiceState.ERROR, "调度被意外取消")
        except Exception as exc:
            logger.exception("运行循环异常")
            self._emit_log("error", f"运行失败：{exc}")
            if self._diagnostics is not None:
                self._diagnostics.save("runtime_error", str(exc))
            if self._telemetry is not None:
                self._telemetry.event("runtime_error", error=str(exc))
            self._abort_backend()
            self._emit_state(ServiceState.ERROR, str(exc))
        else:
            if self._stop_event.is_set():
                self._emit_state(ServiceState.READY, "已停止，设备保持连接。")
                self._emit_log("info", "自动钓鱼已停止。")
            elif finished_normally:
                self._emit_state(ServiceState.READY, "已达到设定轮数，自动停止。")
            elif safety_message is not None:
                self._emit_state(ServiceState.READY, f"安全停机：{safety_message}")
            else:
                self._emit_state(ServiceState.READY, "运行已结束。")
        finally:
            if self._telemetry is not None:
                self._telemetry.event(
                    "session_end",
                    stats=stats_summary(self._machine.stats) if self._machine else None,
                    frames=self._frame_id,
                )
                self._telemetry.close()
            self._telemetry = None
            self._evaluations = None
            self._diagnostics = None
            self._budget = None
            self._pending_safety_stop = None
            self._pause_event.clear()

    def _process_frame(self) -> FramePacket:
        backend = self._backend
        detector = self._detector
        classifier = self._classifier
        machine = self._machine
        if backend is None or detector is None or classifier is None or machine is None:
            raise BackendError("识别组件尚未初始化")
        timestamp = time.monotonic()
        screenshot_started = time.monotonic()
        image = backend.screenshot()
        self._screenshot_duration_ms = (time.monotonic() - screenshot_started) * 1000.0
        self._ocr_sampled_this_frame = False
        self._ocr_duration_ms = 0.0
        self._frame_id += 1
        detector_started = time.monotonic()
        observation = detector.detect(
            image,
            self._frame_id,
            timestamp,
            outcome_classifier=classifier,
        )
        detector_ms = (time.monotonic() - detector_started) * 1000.0
        observation = self._apply_ocr(backend, image, observation)
        step_started = time.monotonic()
        decision = machine.step(observation, timestamp)
        state_step_ms = (time.monotonic() - step_started) * 1000.0
        self._emit_events(decision.events)

        click_ok: bool | None = None
        click_duration_ms: float | None = None
        pre_submit_frame_age_ms: float | None = None
        controller_round_trip_ms: float | None = None
        fishing_event = None
        if decision.action is not None:
            action = decision.action
            click_started = time.monotonic()
            if (
                action.reason is ClickReason.MARKER_IN_ZONE
                and observation.red_marker is not None
                and observation.yellow_zone is not None
            ):
                zone_rect = observation.yellow_zone.rect
                fishing_event = FishingEvent(
                    action.frame_id,
                    click_started,
                    observation.red_marker.center[0],
                    zone_rect.x,
                    zone_rect.x + zone_rect.w,
                )
            try:
                submit_started = time.monotonic()
                try:
                    clicked = backend.click(action.x, action.y)
                finally:
                    submit_finished = time.monotonic()
            except Exception as exc:
                self._emit_log("error", f"点击调用异常：{exc}")
                clicked = False
            click_duration_ms = (time.monotonic() - click_started) * 1000.0
            # 帧参考时刻来自本地截图前，控制器返回也只代表本地调用结束。
            pre_submit_frame_age_ms = round((submit_started - timestamp) * 1000.0, 2)
            controller_round_trip_ms = round((submit_finished - submit_started) * 1000.0, 2)
            click_ok = clicked
            if self._telemetry is not None:
                marker = observation.red_marker
                zone = observation.yellow_zone
                self._telemetry.event(
                    "click",
                    frame_id=action.frame_id,
                    event_id=None if fishing_event is None else fishing_event.event_id,
                    reason=action.reason.value,
                    target_kind=action.target_kind,
                    x=action.x,
                    y=action.y,
                    ok=clicked,
                    duration_ms=round(click_duration_ms, 2),
                    pre_submit_frame_age_ms=pre_submit_frame_age_ms,
                    controller_round_trip_ms=controller_round_trip_ms,
                    marker_center=None if marker is None else list(marker.center),
                    zone_rect=None if zone is None else asdict(zone.rect),
                    ocr_texts=[item.text for item in observation.ocr_readings],
                )
            if self._budget is not None:
                stop = self._budget.record_click(clicked, timestamp)
                if stop is not None:
                    self._pending_safety_stop = stop
            if not clicked:
                failed_event = machine.on_click_failed(action, timestamp)
                self._emit_events((failed_event,))
                decision = StepDecisionCompat.without_action(
                    decision,
                    phase=machine.phase,
                    event=failed_event,
                )

        codes = {event.code for event in decision.events}
        evaluation_source, evaluation_ms, evaluation_ok = self._track_evaluation(
            backend, image, observation, codes, fishing_event
        )
        evaluation_ocr = {
            "evaluation_ocr_source": evaluation_source,
            "evaluation_ocr_ms": evaluation_ms,
            "evaluation_ocr_ok": evaluation_ok,
        }

        if self._budget is not None:
            stop = self._budget.record_decision(decision, timestamp)
            if stop is not None:
                self._pending_safety_stop = stop

        stats = machine.stats
        placeholder = FramePacket(
            raw_image=image,
            preview_image=image,
            observation=observation,
            decision=decision,
            stats=stats,
        )
        preview = annotate_frame(image, placeholder)
        packet = FramePacket(
            raw_image=image,
            preview_image=preview,
            observation=observation,
            decision=decision,
            stats=stats,
        )
        if self._diagnostics is not None:
            self._diagnostics.append(packet)

        if self._telemetry is not None and (
            not self._config.vision.calibrated
            or observation.has_judgement_gauge
            or decision.action is not None
            or decision.events
            or self._ocr_sampled_this_frame
            or self._frame_id % 20 == 0
        ):
            self._telemetry.event(
                "frame",
                frame_id=self._frame_id,
                phase=decision.phase.value,
                screenshot_ms=round(self._screenshot_duration_ms, 2),
                detector_ms=round(detector_ms, 2),
                state_step_ms=round(state_step_ms, 2),
                ocr_sampled=self._ocr_sampled_this_frame,
                ocr_ms=round(self._ocr_duration_ms, 2),
                click_ok=click_ok,
                click_ms=None if click_duration_ms is None else round(click_duration_ms, 2),
                pre_submit_frame_age_ms=pre_submit_frame_age_ms,
                controller_round_trip_ms=controller_round_trip_ms,
                observation=observation_summary(observation),
                decision=decision_summary(decision),
                **evaluation_ocr,
            )
        elif self._telemetry is not None and evaluation_source == "roi":
            # 记录已发生的 ROI 调用，同时维持原有 frame 日志采样频率。
            self._telemetry.event("evaluation_ocr", frame_id=self._frame_id, **evaluation_ocr)
        if "outcome_detected" in codes or "outcome_unknown" in codes:
            if self._telemetry is not None:
                self._telemetry.event(
                    "round_complete",
                    known="outcome_detected" in codes,
                    stats=stats_summary(stats),
                    outcome=observation.outcome.template_name if observation.outcome is not None else None,
                    ocr_jsons=[item.text for item in observation.ocr_readings],
                )
            if (
                "outcome_unknown" in codes
                and self._diagnostics is not None
                and self._config.diagnostics.save_on_unknown
            ):
                self._diagnostics.save(
                    "outcome_unknown",
                    "结果模板与 OCR 均未给出可信结果",
                    phase=decision.phase.value,
                )
        if (
            "click_failed" in codes
            and self._diagnostics is not None
            and self._config.diagnostics.save_on_click_failed
        ):
            self._diagnostics.save(
                "click_failed",
                "控制器点击返回失败",
                phase=decision.phase.value,
            )
        return packet

    def _track_evaluation(
        self, backend, image, observation, codes, fishing_event
    ) -> tuple[str, float | None, bool | None]:
        sample: tuple[str, float | None, bool | None] = ("none", None, None)
        tracker = self._evaluations
        telemetry = self._telemetry
        if tracker is None or telemetry is None:
            return sample
        if "marker_window" in codes:
            previous = tracker.new_window()
            if previous is not None:
                telemetry.event("fishing_event", **asdict(previous))
        if fishing_event is not None:
            tracker.record_click(fishing_event)
            telemetry.event("fishing_event", **asdict(fishing_event))
        if {"gauge_lost", "outcome_detected", "outcome_unknown"} & codes:
            tracker.end_round()
        if (
            not self._config.ocr.enabled
            or not hasattr(backend, "recognize_text")
            or observation.frame_id % self._config.ocr.sample_every_n_frames != 0
        ):
            return sample
        if observation.purple_button is None:
            label = None
        else:
            # 录屏中的反馈文字固定在判定条上方，使用原图比例以支持缩放。
            height, width = image.shape[:2]
            top, bottom = round(height * 690 / 1280), round(height * 815 / 1280)
            left, right = round(width * 233 / 720), round(width * 511 / 720)
            if self._ocr_sampled_this_frame:
                sample = ("reused", None, None)
                readings = tuple(
                    reading
                    for reading in observation.ocr_readings
                    if left <= reading.rect.center[0] < right and top <= reading.rect.center[1] < bottom
                )
            else:
                crop = np.ascontiguousarray(image[top:bottom, left:right])
                if not crop.size:
                    return sample
                ocr_started = time.monotonic()
                try:
                    readings = backend.recognize_text(
                        crop, model=self._config.ocr.model, threshold=self._config.ocr.threshold
                    )
                except Exception as exc:
                    ocr_ms = round((time.monotonic() - ocr_started) * 1000.0, 2)
                    if not self._ocr_failure_logged:
                        self._ocr_failure_logged = True
                        self._emit_log("warning", f"评价 OCR 采样失败：{exc}")
                    return "roi", ocr_ms, False
                sample = ("roi", round((time.monotonic() - ocr_started) * 1000.0, 2), True)
            label = evaluation_label(readings)
        for kind, detail in tracker.sample(label, observation.timestamp):
            telemetry.event(kind, frame_id=observation.frame_id, **detail)
            if kind == "evaluation_start" and tracker.linked is not None:
                telemetry.event("fishing_event", **asdict(tracker.linked))
        return sample

    def _apply_ocr(self, backend, image, observation):
        """仅在文字状态相关帧采样官方 PP-OCR，并用结果增强/兜底模板分类。"""

        if not self._config.ocr.enabled or not hasattr(backend, "recognize_text"):
            return observation
        frame_step = self._config.ocr.sample_every_n_frames
        top_mean = float(image[:180].mean())
        marker_active = observation.red_marker is not None and observation.yellow_zone is not None
        prompt_candidate = observation.yellow_zone is not None and observation.red_marker is None
        overlay_candidate = observation.outcome is None and top_mean < 95.0
        awaiting_outcome = self._machine is not None and self._machine.phase is FishingPhase.AWAITING_OUTCOME
        should_sample = overlay_candidate or (
            not marker_active and (prompt_candidate or awaiting_outcome) and self._frame_id % frame_step == 0
        )
        if not should_sample:
            return observation
        ocr_started = time.monotonic()
        try:
            readings = backend.recognize_text(
                image,
                model=self._config.ocr.model,
                threshold=self._config.ocr.threshold,
            )
        except Exception as exc:
            if not self._ocr_failure_logged:
                self._ocr_failure_logged = True
                self._emit_log(
                    "warning",
                    f"OCR 采样失败，保留 HSV/模板兜底：{exc}",
                )
            return observation
        self._ocr_sampled_this_frame = True
        self._ocr_duration_ms = (time.monotonic() - ocr_started) * 1000.0
        signals = interpret_ocr(readings)
        enriched = replace(observation, ocr_readings=readings, ocr=signals)
        detected = ocr_outcome(enriched)
        if detected is not None and (
            enriched.outcome is None or detected.confidence >= enriched.outcome.confidence
        ):
            enriched = replace(enriched, outcome=detected)
        return enriched

    def _handle_disconnect(self) -> None:
        backend = self._backend
        self._backend = None
        if backend is not None:
            try:
                backend.disconnect()
            except Exception as exc:
                logger.exception("断开连接时出错")
                self._emit_log("warning", f"断开连接时出现警告：{exc}")
        self._stop_event.clear()
        self._pause_event.clear()
        self._emit_state(ServiceState.DISCONNECTED, "未连接。")

    def _handle_reset_stats(self) -> None:
        if self._machine is not None and not self._stop_event.is_set():
            self._machine.reset_stats()
        self._emit_stats()

    def _abort_backend(self) -> None:
        backend = self._backend
        self._backend = None
        if backend is not None:
            try:
                backend.disconnect()
            except Exception:
                logger.exception("异常后断开后端失败")
        self._stop_event.clear()
        self._pause_event.clear()

    def _emit_events(self, events: tuple[StateEvent, ...]) -> None:
        for event in events:
            self._emit_log(event.level, event.message)

    def _emit_log(self, level: str, message: str) -> None:
        log_method = getattr(logger, level, logger.info)
        log_method(message)
        self.callbacks.on_log(level, message)

    def _emit_stats(self) -> None:
        if self._machine is not None:
            self.callbacks.on_stats(self._machine.stats)

    def _emit_state(self, state: ServiceState, message: str) -> None:
        with self._state_lock:
            self._state = state
        self.callbacks.on_state(state, message)


class StepDecisionCompat:
    """局部兼容函数，避免业务代码直接依赖 dataclasses.replace 的细节。"""

    @staticmethod
    def without_action(decision, *, phase, event):
        from .models import StepDecision

        return StepDecision(
            phase=phase,
            action=None,
            events=(*decision.events, event),
            state_changed=decision.state_changed or decision.phase is not phase,
        )
