from __future__ import annotations

from automatic_fishing.models import Observation, OCRReading, Rect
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
