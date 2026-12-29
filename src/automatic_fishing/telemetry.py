"""本地 JSONL 遥测、内存环形缓冲和失败现场快照。"""

from __future__ import annotations

import json
import os
import threading
import time
from collections import deque
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .config import DiagnosticsConfig
from .models import FramePacket, Observation, RuntimeStats, StepDecision


class SessionTelemetry:
    def __init__(self, root: Path, session_id: str | None = None) -> None:
        root.mkdir(parents=True, exist_ok=True)
        self.session_id = session_id or time.strftime("%Y%m%d_%H%M%S")
        safe_pid = f"{self.session_id}_{os.getpid()}"
        self.path = root / f"{safe_pid}.jsonl"
        self._lock = threading.Lock()
        self._stream = self.path.open("a", encoding="utf-8", buffering=1)

    def event(self, kind: str, **payload: Any) -> None:
        record = {
            "wall_time": time.time(),
            "monotonic": time.monotonic(),
            "kind": kind,
            **payload,
        }
        line = json.dumps(record, ensure_ascii=False, default=_json_default)
        with self._lock:
            if not self._stream.closed:
                self._stream.write(line + "\n")

    def close(self) -> None:
        with self._lock:
            if not self._stream.closed:
                self._stream.close()


class DiagnosticsRecorder:
    """保存触发错误前的原始帧，并按配置遮罩玩家名区域。"""

    def __init__(self, root: Path, config: DiagnosticsConfig) -> None:
        self.root = root
        self.config = config
        self._frames: deque[dict[str, Any]] = deque(maxlen=config.ring_frames)

    @property
    def frame_count(self) -> int:
        return len(self._frames)

    def append(self, packet: FramePacket) -> None:
        if not self.config.enabled:
            return
        self._frames.append(
            {
                "captured_at": packet.observation.timestamp,
                "image": packet.raw_image.copy(),
                "observation": observation_summary(packet.observation),
                "decision": decision_summary(packet.decision),
                "stats": asdict(packet.stats),
            }
        )

    def save(self, trigger: str, reason: str, **detail: Any) -> Path | None:
        if not self.config.enabled or not self._frames:
            return None
        stamp = time.strftime("%Y%m%d_%H%M%S")
        target = self.root / f"{stamp}_{trigger}"
        suffix = 1
        while target.exists():
            suffix += 1
            target = self.root / f"{stamp}_{trigger}_{suffix}"
        target.mkdir(parents=True, exist_ok=True)
        metadata: list[dict[str, Any]] = []
        for index, frame in enumerate(self._frames):
            filename = f"frame_{index:03d}.png"
            image = mask_image(frame["image"], self.config.mask_rois)
            ok, encoded = cv2.imencode(".png", image)
            if ok:
                encoded.tofile(target / filename)
            metadata.append(
                {
                    "file": filename,
                    "captured_at": frame["captured_at"],
                    "observation": frame["observation"],
                    "decision": frame["decision"],
                    "stats": frame["stats"],
                }
            )
        (target / "metadata.json").write_text(
            json.dumps(
                {
                    "trigger": trigger,
                    "reason": reason,
                    "detail": detail,
                    "frames": metadata,
                },
                ensure_ascii=False,
                indent=2,
                default=_json_default,
            ),
            encoding="utf-8",
        )
        return target


def mask_image(image: np.ndarray, rois: list[list[float]]) -> np.ndarray:
    masked = image.copy()
    height, width = masked.shape[:2]
    for x, y, w, h in rois:
        x0, y0 = round(x * width), round(y * height)
        x1, y1 = round((x + w) * width), round((y + h) * height)
        masked[max(0, y0) : min(height, y1), max(0, x0) : min(width, x1)] = 0
    return masked


def observation_summary(obs: Observation) -> dict[str, Any]:
    def detection(name: str) -> dict[str, Any] | None:
        item = getattr(obs, name)
        if item is None:
            return None
        return {
            "center": list(item.center),
            "rect": asdict(item.rect),
            "confidence": round(item.confidence, 4),
        }

    return {
        "frame_id": obs.frame_id,
        "timestamp": obs.timestamp,
        "size": [obs.width, obs.height],
        "fish_float": detection("fish_float"),
        "purple_button": detection("purple_button"),
        "red_marker": detection("red_marker"),
        "yellow_zone": detection("yellow_zone"),
        "next_button": detection("next_button"),
        "dismiss_button": detection("dismiss_button"),
        "outcome": None if obs.outcome is None else asdict(obs.outcome),
        "ocr": [asdict(item) for item in obs.ocr_readings],
        "ocr_signals": asdict(obs.ocr),
    }


def decision_summary(decision: StepDecision) -> dict[str, Any]:
    return {
        "phase": decision.phase.value,
        "state_changed": decision.state_changed,
        "action": None if decision.action is None else asdict(decision.action),
        "events": [asdict(event) for event in decision.events],
    }


def stats_summary(stats: RuntimeStats) -> dict[str, int]:
    return asdict(stats)


def _json_default(value: Any) -> Any:
    if is_dataclass(value):
        return asdict(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, np.generic):
        return value.item()
    return str(value)
