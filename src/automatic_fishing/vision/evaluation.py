"""连续判定文字与本地点击尝试的会话关联。"""

from dataclasses import dataclass

from ..models import OCRReading
from .ocr import normalize_ocr_text

EVALUATIONS = {"完美", "好棒", "酷"}


def evaluation_label(readings: tuple[OCRReading, ...]) -> str | None:
    matches = [
        (reading.confidence, text)
        for reading in readings
        if (text := normalize_ocr_text(reading.text)) in EVALUATIONS and reading.confidence >= 0.55
    ]
    return max(matches)[1] if matches else None


@dataclass(slots=True)
class FishingEvent:
    event_id: int
    click_timestamp: float
    red_x: int
    yellow_left: int
    yellow_right: int
    evaluation: str | None = None
    evaluation_timestamp: float | None = None
    next_event_detected: bool = False


class EvaluationTracker:
    def __init__(self, association_seconds: float) -> None:
        self.association_seconds = association_seconds
        self.pending: list[FishingEvent] = []
        self.linked: FishingEvent | None = None
        self._candidate: tuple[str | None, float] | None = None
        self._visible: str | None = None
        self._visible_event_id: int | None = None

    def record_click(self, event: FishingEvent) -> None:
        self.pending = [
            prior
            for prior in self.pending
            if event.click_timestamp - prior.click_timestamp <= self.association_seconds
        ]
        self.pending.append(event)

    def sample(self, label: str | None, timestamp: float) -> list[tuple[str, dict]]:
        """两次间隔非零的 OCR 采样确认文字出现、变化或离开。"""
        if self._candidate is None or self._candidate[0] != label:
            self._candidate = (label, timestamp)
            return []
        onset = self._candidate[1]
        if onset >= timestamp or label == self._visible:
            return []
        events: list[tuple[str, dict]] = []
        if self._visible is not None:
            events.append(
                (
                    "evaluation_end",
                    {
                        "event_id": self._visible_event_id,
                        "evaluation": self._visible,
                        "first_absent_timestamp": onset,
                    },
                )
            )
        self._visible = label
        self._visible_event_id = None
        if label is None:
            return events
        eligible = [
            event for event in self.pending if 0 <= onset - event.click_timestamp <= self.association_seconds
        ]
        self.pending = [event for event in self.pending if event.click_timestamp > onset]
        event = eligible[0] if len(eligible) == 1 else None
        self.linked = event
        if event is not None:
            event.evaluation = label
            event.evaluation_timestamp = onset
            self._visible_event_id = event.event_id
        events.append(
            (
                "evaluation_start",
                {
                    "event_id": event.event_id if event is not None else None,
                    "evaluation": label,
                    "evaluation_timestamp": onset,
                    "association_candidates": len(eligible),
                },
            )
        )
        return events

    def new_window(self) -> FishingEvent | None:
        event, self.linked = self.linked, None
        if event is not None:
            event.next_event_detected = True
        return event

    def end_round(self) -> None:
        self.pending.clear()
        self.linked = None
