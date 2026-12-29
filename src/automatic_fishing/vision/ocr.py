"""MaaCommonAssets OCR 结果到游戏语义的纯 Python 映射。"""

from __future__ import annotations

import re

from ..models import Observation, OCRReading, OCRSignals, Outcome, OutcomeDetection

_NOISE = re.compile(r"[\s!！?？。,.，:：;；、\"'“”‘’（）()]+")


def normalize_ocr_text(text: str) -> str:
    return _NOISE.sub("", text).replace("拉勾", "拉钩")


def interpret_ocr(readings: tuple[OCRReading, ...]) -> OCRSignals:
    pull_prompt = False
    failure = False
    success = False
    reward_claim = False
    matched: list[str] = []
    for reading in readings:
        normalized = normalize_ocr_text(reading.text)
        if not normalized:
            continue
        hit = False
        if "拉钩" in normalized or ("就是现在" in normalized and "拉" in normalized):
            pull_prompt = True
            hit = True
        if "时间到了" in normalized:
            failure = True
            hit = True
        if "刷新团队纪录" in normalized or "恭喜获得" in normalized:
            success = True
            hit = True
        if "开心收下" in normalized:
            reward_claim = True
            success = True
            hit = True
        if hit:
            matched.append(reading.text)
    return OCRSignals(
        pull_prompt=pull_prompt,
        failure=failure,
        success=success,
        reward_claim=reward_claim,
        matched_texts=tuple(matched),
    )


def ocr_outcome(observation: Observation) -> OutcomeDetection | None:
    """返回 OCR 支持的结果；失败文字优先于一般成功文字。"""

    targets = (
        ("时间到了", Outcome.FAILURE),
        ("刷新团队纪录", Outcome.SUCCESS),
        ("恭喜获得", Outcome.SUCCESS),
        ("开心收下", Outcome.SUCCESS),
    )
    for keyword, label in targets:
        candidates = [
            reading for reading in observation.ocr_readings if keyword in normalize_ocr_text(reading.text)
        ]
        if not candidates:
            continue
        best = max(candidates, key=lambda item: item.confidence)
        return OutcomeDetection(
            label=label,
            confidence=best.confidence,
            rect=best.rect,
            template_name=f"ocr:{keyword}",
        )
    return None
