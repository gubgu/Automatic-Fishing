from __future__ import annotations

from automatic_fishing.models import Observation, OCRReading, Rect
from automatic_fishing.vision.evaluation import EvaluationTracker, FishingEvent, evaluation_label
from automatic_fishing.vision.ocr import (
    interpret_ocr,
    normalize_ocr_text,
    ocr_outcome,
)


def _reading(text: str, confidence: float = 0.95) -> OCRReading:
    return OCRReading(text=text, confidence=confidence, rect=Rect(10, 20, 300, 60))


def test_normalize_ocr_text_removes_game_punctuation_and_spaces() -> None:
    assert normalize_ocr_text(" 就是现在! 拉勾！！ ") == "就是现在拉钩"


def test_interpret_ocr_recognizes_all_game_text_states() -> None:
    prompt = interpret_ocr((_reading("就是现在!拉钩!!"), _reading("钓鱼大赛")))
    assert prompt.pull_prompt is True
    assert prompt.failure is False

    failure = interpret_ocr((_reading("时间到了!"),))
    assert failure.failure is True

    record = interpret_ocr((_reading("刷新团队纪录!"),))
    reward = interpret_ocr((_reading("恭喜获得"), _reading("开心收下")))
    assert record.success is True
    assert reward.success is True
    assert reward.reward_claim is True


def test_ocr_outcome_prefers_explicit_failure_and_returns_best_box() -> None:
    low = _reading("时间到了!", 0.82)
    high = _reading("时 间 到 了 ！", 0.97)
    observation = Observation(
        frame_id=1,
        timestamp=1.0,
        width=720,
        height=1280,
        ocr_readings=(low, high, _reading("恭喜获得", 0.99)),
    )
    outcome = ocr_outcome(observation)
    assert outcome is not None
    assert outcome.label.value == "failure"
    assert outcome.confidence == 0.97
    assert outcome.template_name == "ocr:时间到了"
    assert outcome.rect == Rect(10, 20, 300, 60)


def test_evaluation_is_independent_of_final_result() -> None:
    reading = OCRReading("完美！", 0.95, Rect(240, 700, 100, 35))
    assert evaluation_label((reading,)) == "完美"
    assert not interpret_ocr((reading,)).success


def test_evaluation_requires_confirmation_and_links_one_click() -> None:
    tracker = EvaluationTracker(2)
    click = FishingEvent(7, 1.0, 300, 260, 340)
    tracker.record_click(click)
    assert tracker.sample("酷", 1.1) == []
    assert tracker.sample("酷", 1.1) == []
    (change,) = tracker.sample("酷", 1.2)
    assert change[1]["event_id"] == 7
    assert click.evaluation_timestamp == 1.1
    assert tracker.new_window() == click
    assert click.next_event_detected
    assert tracker.sample(None, 1.3) == []
    (end,) = tracker.sample(None, 1.4)
    assert end[1]["event_id"] == 7
    assert end[1]["first_absent_timestamp"] == 1.3


def test_evaluation_preserves_ambiguous_association() -> None:
    tracker = EvaluationTracker(2)
    tracker.record_click(FishingEvent(1, 1.0, 300, 260, 340))
    tracker.record_click(FishingEvent(2, 1.1, 310, 260, 340))
    tracker.sample("好棒", 1.2)
    (start,) = tracker.sample("好棒", 1.3)
    assert start[1]["association_candidates"] == 2
    assert start[1]["event_id"] is None
