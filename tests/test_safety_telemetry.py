from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from automatic_fishing.config import DiagnosticsConfig, SafetyConfig
from automatic_fishing.models import (
    Detection,
    FishingPhase,
    FramePacket,
    Observation,
    Rect,
    RuntimeStats,
    StateEvent,
    StepDecision,
)
from automatic_fishing.safety import SafetyBudget
from automatic_fishing.telemetry import DiagnosticsRecorder, SessionTelemetry, mask_image


def test_safety_budget_stops_on_unknown_click_failure_session_and_no_progress() -> None:
    unknown_decision = StepDecision(
        phase=FishingPhase.SEARCHING,
        events=(StateEvent("outcome_unknown", "x"),),
    )
    unknown_budget = SafetyBudget(SafetyConfig(max_consecutive_unknown=2), 0.0)
    assert unknown_budget.record_decision(unknown_decision, 1.0) is None
    stop = unknown_budget.record_decision(unknown_decision, 2.0)
    assert stop is not None and stop.reason == "consecutive_unknown"

    click_budget = SafetyBudget(SafetyConfig(max_click_failures=2), 0.0)
    assert click_budget.record_click(False, 1.0) is None
    assert click_budget.record_click(False, 2.0).reason == "click_failures"

    session_budget = SafetyBudget(SafetyConfig(max_session_seconds=5), 0.0)
    assert session_budget.check(5.0).reason == "max_session_seconds"

    progress_budget = SafetyBudget(SafetyConfig(max_no_progress_seconds=4), 0.0)
    assert progress_budget.check(4.0).reason == "no_progress"


def test_session_telemetry_writes_jsonl_and_closes(tmp_path: Path) -> None:
    telemetry = SessionTelemetry(tmp_path, "test_session")
    telemetry.event("session_start", calibrated=True)
    telemetry.event("click", x=360, y=1054, ok=True)
    telemetry.close()
    lines = telemetry.path.read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines]
    assert [row["kind"] for row in rows] == ["session_start", "click"]
    assert rows[1]["x"] == 360


def test_diagnostics_ring_saves_masked_original_frames(tmp_path: Path) -> None:
    config = DiagnosticsConfig(
        ring_frames=2,
        mask_rois=[[0.0, 0.0, 0.5, 0.5]],
    )
    recorder = DiagnosticsRecorder(tmp_path, config)
    for frame_id, intensity in ((1, 180), (2, 220), (3, 255)):
        image = np.full((80, 60, 3), intensity, dtype=np.uint8)
        observation = Observation(
            frame_id=frame_id,
            timestamp=float(frame_id),
            width=60,
            height=80,
            yellow_zone=Detection("yellow_zone", Rect(10, 40, 20, 10), 0.9, 0.1),
        )
        packet = FramePacket(
            raw_image=image,
            preview_image=image,
            observation=observation,
            decision=StepDecision(FishingPhase.TRACKING),
            stats=RuntimeStats(),
        )
        recorder.append(packet)
    assert recorder.frame_count == 2
    target = recorder.save("outcome_unknown", "测试")
    assert target is not None
    metadata = json.loads((target / "metadata.json").read_text(encoding="utf-8"))
    assert len(metadata["frames"]) == 2
    assert metadata["frames"][0]["observation"]["frame_id"] == 2
    image = cv2.imdecode(
        np.fromfile(target / "frame_000.png", dtype=np.uint8),
        cv2.IMREAD_COLOR,
    )
    assert int(image[0, 0].mean()) == 0
    assert int(image[60, 40].mean()) == 220


def test_mask_image_handles_normalized_roi() -> None:
    image = np.full((20, 40, 3), 200, dtype=np.uint8)
    masked = mask_image(image, [[0.0, 0.0, 0.5, 0.5]])
    assert int(masked[0, 0].mean()) == 0
    assert int(masked[15, 30].mean()) == 200
