"""运行时安全预算：防止无限重试或持续未知。"""

from __future__ import annotations

from dataclasses import dataclass

from .config import SafetyConfig
from .models import StepDecision


@dataclass(frozen=True, slots=True)
class SafetyStop:
    reason: str
    message: str


class SafetyBudget:
    def __init__(self, config: SafetyConfig, started_at: float) -> None:
        self.config = config
        self.started_at = started_at
        self.last_progress_at = started_at
        self.consecutive_unknown = 0
        self.consecutive_click_failures = 0

    def record_click(self, ok: bool, now: float) -> SafetyStop | None:
        if ok:
            self.consecutive_click_failures = 0
            self.last_progress_at = now
            return None
        self.consecutive_click_failures += 1
        limit = self.config.max_click_failures
        if limit > 0 and self.consecutive_click_failures >= limit:
            return SafetyStop(
                "click_failures",
                f"连续 {self.consecutive_click_failures} 次控制器点击失败，自动停止。",
            )
        return None

    def record_decision(self, decision: StepDecision, now: float) -> SafetyStop | None:
        codes = {event.code for event in decision.events}
        if "outcome_detected" in codes:
            self.consecutive_unknown = 0
            self.last_progress_at = now
        if "outcome_unknown" in codes:
            self.consecutive_unknown += 1
            limit = self.config.max_consecutive_unknown
            if limit > 0 and self.consecutive_unknown >= limit:
                return SafetyStop(
                    "consecutive_unknown",
                    f"连续 {self.consecutive_unknown} 轮结果未知，自动停止。",
                )
        return self.check(now)

    def check(self, now: float) -> SafetyStop | None:
        elapsed = now - self.started_at
        limit_seconds = self.config.max_session_seconds
        if limit_seconds > 0 and elapsed >= limit_seconds:
            return SafetyStop(
                "max_session_seconds",
                f"已达到最大运行时长 {limit_seconds:.0f} 秒，自动停止。",
            )
        no_progress = self.config.max_no_progress_seconds
        if no_progress > 0 and now - self.last_progress_at >= no_progress:
            return SafetyStop(
                "no_progress",
                f"连续 {no_progress:.0f} 秒没有有效进展，自动停止。",
            )
        return None
