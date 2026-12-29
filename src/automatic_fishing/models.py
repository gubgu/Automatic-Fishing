"""跨模块共享的数据模型。

这里不依赖 Qt、OpenCV 或 MaaFramework，因此状态机和统计逻辑可以用普通单元测试
稳定验证，也方便以后替换 GUI 或识别实现。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np


@dataclass(frozen=True, slots=True)
class Rect:
    """图像坐标系中的矩形，单位为像素。"""

    x: int
    y: int
    w: int
    h: int

    @property
    def center(self) -> tuple[int, int]:
        return self.x + self.w // 2, self.y + self.h // 2

    @property
    def area(self) -> int:
        return max(0, self.w) * max(0, self.h)

    def contains(
        self,
        point: tuple[int, int],
        tolerance: int = 0,
    ) -> bool:
        px, py = point
        return (
            self.x - tolerance <= px <= self.x + self.w + tolerance
            and self.y - tolerance <= py <= self.y + self.h + tolerance
        )


@dataclass(frozen=True, slots=True)
class Detection:
    """单个 HSV 目标的识别结果。"""

    kind: str
    rect: Rect
    confidence: float
    area_ratio: float

    @property
    def center(self) -> tuple[int, int]:
        return self.rect.center


class Outcome(StrEnum):
    SUCCESS = "success"
    FAILURE = "failure"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class OutcomeDetection:
    label: Outcome
    confidence: float
    rect: Rect
    template_name: str


@dataclass(frozen=True, slots=True)
class OCRReading:
    text: str
    confidence: float
    rect: Rect


@dataclass(frozen=True, slots=True)
class OCRSignals:
    """由 MaaCommonAssets OCR 文本归纳出的关键游戏状态。"""

    pull_prompt: bool = False
    failure: bool = False
    success: bool = False
    reward_claim: bool = False
    matched_texts: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Observation:
    """同一帧上的全部识别结果。"""

    frame_id: int
    timestamp: float
    width: int
    height: int
    fish_float: Detection | None = None
    purple_button: Detection | None = None
    red_marker: Detection | None = None
    yellow_zone: Detection | None = None
    next_button: Detection | None = None
    dismiss_button: Detection | None = None
    outcome: OutcomeDetection | None = None
    ocr_readings: tuple[OCRReading, ...] = ()
    ocr: OCRSignals = field(default_factory=OCRSignals)

    @property
    def marker_in_zone(self) -> bool | None:
        if self.red_marker is None or self.yellow_zone is None:
            return False if self.red_marker is not None else None
        return self.yellow_zone.rect.contains(self.red_marker.center)

    @property
    def has_judgement_gauge(self) -> bool:
        return self.red_marker is not None and self.yellow_zone is not None


class FishingPhase(StrEnum):
    SEARCHING = "searching"
    TRACKING = "tracking"
    AWAITING_OUTCOME = "awaiting_outcome"
    AWAITING_NEXT_ROUND = "awaiting_next_round"
    FINISHED = "finished"


class ClickReason(StrEnum):
    START_ROUND = "start_round"
    PULL_PROMPT = "pull_prompt"
    MARKER_IN_ZONE = "marker_in_zone"
    NEXT_ROUND = "next_round"


@dataclass(frozen=True, slots=True)
class ClickAction:
    """已通过安全门校验的点击指令。"""

    x: int
    y: int
    reason: ClickReason
    frame_id: int
    target_kind: str
    confidence: float
    rect: Rect


@dataclass(frozen=True, slots=True)
class StateEvent:
    code: str
    message: str
    level: str = "info"


@dataclass(frozen=True, slots=True)
class StepDecision:
    phase: FishingPhase
    action: ClickAction | None = None
    events: tuple[StateEvent, ...] = ()
    state_changed: bool = False


@dataclass(frozen=True, slots=True)
class RuntimeStats:
    success: int = 0
    failure: int = 0
    unknown: int = 0
    rounds_completed: int = 0
    clicks: int = 0
    next_round_clicks: int = 0


@dataclass(frozen=True, slots=True)
class FramePacket:
    """从工作线程送往 GUI 的一帧数据。"""

    raw_image: np.ndarray
    preview_image: np.ndarray
    observation: Observation
    decision: StepDecision
    stats: RuntimeStats


@dataclass(frozen=True, slots=True)
class DeviceInfo:
    name: str
    address: str
    adb_path: str
    width: int = 0
    height: int = 0


@dataclass(slots=True)
class TemplateSummary:
    success_count: int = 0
    failure_count: int = 0

    @property
    def ready(self) -> bool:
        return self.success_count > 0 and self.failure_count > 0


@dataclass(frozen=True, slots=True)
class ServiceSnapshot:
    state: str
    message: str = ""
    fields: dict[str, object] = field(default_factory=dict)
