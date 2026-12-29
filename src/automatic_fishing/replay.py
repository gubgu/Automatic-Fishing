"""离线回放标记轨迹，用真实时序回归预测/安全边界/冷却参数。"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .config import StateConfig
from .models import Detection, Observation, Rect
from .state import FishingStateMachine


@dataclass(frozen=True, slots=True)
class ReplayAction:
    elapsed: float
    reason: str
    x: int
    y: int


def load_trace(path: Path) -> list[dict[str, Any]]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    rows = raw.get("rows", []) if isinstance(raw, dict) else raw
    if not isinstance(rows, list):
        raise ValueError("轨迹必须是行数组或包含 rows 数组")
    return [row for row in rows if isinstance(row, dict)]


def replay_marker_trace(
    rows: list[dict[str, Any]],
    state_config: StateConfig,
) -> list[ReplayAction]:
    if not rows:
        return []
    machine = FishingStateMachine(state_config, allow_click=True)
    base_time = float(rows[0]["t"])
    actions: list[ReplayAction] = []
    for index, row in enumerate(rows):
        elapsed = float(row["t"]) - base_time
        marker_x = int(row["mx"])
        marker_y = int(row.get("my", 860))
        zone_x = int(row["zx"])
        zone_w = int(row["zw"])
        zone_y = int(row.get("zy", 835))
        zone_h = int(row.get("zh", 50))
        button_center = row.get("button_center", [361, 1054])
        observation = Observation(
            frame_id=index + 1,
            timestamp=elapsed,
            width=720,
            height=1280,
            red_marker=Detection(
                "red_marker",
                Rect(marker_x - 10, marker_y - 20, 20, 40),
                0.95,
                0.001,
            ),
            yellow_zone=Detection(
                "yellow_zone",
                Rect(zone_x, zone_y, zone_w, zone_h),
                0.95,
                0.004,
            ),
            purple_button=Detection(
                "purple_button",
                Rect(button_center[0] - 80, button_center[1] - 80, 160, 160),
                0.95,
                0.03,
            ),
        )
        decision = machine.step(observation, elapsed)
        if decision.action is not None:
            actions.append(
                ReplayAction(
                    elapsed=elapsed,
                    reason=decision.action.reason.value,
                    x=decision.action.x,
                    y=decision.action.y,
                )
            )
    return actions
