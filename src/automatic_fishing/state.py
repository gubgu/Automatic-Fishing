"""钓鱼判定的纯 Python 状态机。

状态机只接收同一帧的识别结果，输出“保持/点击/结束”决策，不直接访问设备。
因此所有“禁止盲目点击”的规则都能在无模拟器环境下被测试。
"""

from __future__ import annotations

from dataclasses import replace

from .config import StateConfig
from .models import (
    ClickAction,
    ClickReason,
    FishingPhase,
    Observation,
    Outcome,
    Rect,
    RuntimeStats,
    StateEvent,
    StepDecision,
)


class FishingStateMachine:
    def __init__(
        self,
        config: StateConfig,
        *,
        zone_tolerance_px: int = 0,
        min_button_confidence: float = 0.45,
        min_next_button_confidence: float = 0.45,
        allow_click: bool = True,
    ) -> None:
        self.config = config
        self.zone_tolerance_px = max(0, zone_tolerance_px)
        self.min_button_confidence = min_button_confidence
        self.min_next_button_confidence = min_next_button_confidence
        self.allow_click = allow_click
        self.phase = FishingPhase.SEARCHING
        self._stats = RuntimeStats()
        self._in_zone_streak = 0
        self._missing_gauge_streak = 0
        self._clean_scene_streak = 0
        self._settle_until = 0.0
        self._outcome_deadline = 0.0
        self._next_click_allowed_at = 0.0
        self._next_marker_click_allowed_at = 0.0
        self._next_round_ready_at = 0.0
        self._blocked_event_emitted = False
        self._cooldown_event_emitted = False
        self._prompt_clicked = False
        self._start_click_pending = False
        self._start_click_center: tuple[int, int] | None = None
        self._start_click_last_at = 0.0
        self._intermediate_click_pending = False
        self._intermediate_click_center: tuple[int, int] | None = None
        self._last_marker_sample: tuple[float, int] | None = None
        self._marker_velocity_x = 0.0
        self._marker_sample_count = 0
        self._marker_hit_zone: Rect | None = None
        self._marker_stage_seen = False

    @property
    def stats(self) -> RuntimeStats:
        return self._stats

    def reset_stats(self) -> None:
        self._stats = RuntimeStats()

    def reset(self) -> None:
        """软复位到搜索状态；正常停止后再次开始时调用。"""

        self.phase = FishingPhase.SEARCHING
        self._in_zone_streak = 0
        self._missing_gauge_streak = 0
        self._clean_scene_streak = 0
        self._settle_until = 0.0
        self._outcome_deadline = 0.0
        self._next_click_allowed_at = 0.0
        self._next_marker_click_allowed_at = 0.0
        self._next_round_ready_at = 0.0
        self._blocked_event_emitted = False
        self._cooldown_event_emitted = False
        self._prompt_clicked = False
        self._start_click_pending = False
        self._start_click_center = None
        self._start_click_last_at = 0.0
        self._intermediate_click_pending = False
        self._intermediate_click_center = None
        self._last_marker_sample = None
        self._marker_velocity_x = 0.0
        self._marker_sample_count = 0
        self._marker_hit_zone = None
        self._marker_stage_seen = False

    def step(self, observation: Observation, now: float) -> StepDecision:
        """消费一帧；`now` 是单调时钟秒数，不能使用墙上时钟。"""

        events: list[StateEvent] = []
        old_phase = self.phase
        action: ClickAction | None = None

        if self.phase is FishingPhase.FINISHED:
            return StepDecision(phase=self.phase)
        if self.phase in (FishingPhase.SEARCHING, FishingPhase.TRACKING):
            if (
                self.phase is FishingPhase.TRACKING
                and self._prompt_clicked
                and observation.outcome is not None
            ):
                # 拉钩正确后可能直接进入奖励/结果页，也可能继续第二段；先消费 OCR/模板结果。
                self._step_outcome(observation, now, events)
            else:
                action = self._step_gauge(observation, now, events)
        elif self.phase is FishingPhase.AWAITING_OUTCOME:
            if (
                observation.outcome is None
                and observation.has_judgement_gauge
                and not observation.ocr.pull_prompt
            ):
                # 第二段需要多次命中：等待结果时只要判定条仍在，就继续捕捉后续入区窗口。
                action = self._step_gauge(observation, now, events)
            else:
                self._step_outcome(observation, now, events)
        elif self.phase is FishingPhase.AWAITING_NEXT_ROUND:
            action = self._step_next_round(observation, now, events)

        return StepDecision(
            phase=self.phase,
            action=action,
            events=tuple(events),
            state_changed=self.phase is not old_phase,
        )

    def on_click_failed(self, action: ClickAction, now: float) -> StateEvent:
        """处理控制器点击失败，避免把失败点击算入统计或卡在等待结果。"""

        self._stats = replace(self._stats, clicks=max(0, self._stats.clicks - 1))
        if action.reason is ClickReason.START_ROUND:
            self.phase = FishingPhase.SEARCHING
            self._start_click_pending = False
            self._start_click_center = None
            self._start_click_last_at = 0.0
            self._next_click_allowed_at = now + self._seconds(self.config.click_cooldown_ms)
        elif action.reason is ClickReason.PULL_PROMPT:
            self.phase = FishingPhase.TRACKING
            self._prompt_clicked = False
            self._next_click_allowed_at = now + self._seconds(self.config.click_cooldown_ms)
        elif action.reason is ClickReason.NEXT_ROUND:
            self._stats = replace(
                self._stats,
                next_round_clicks=max(0, self._stats.next_round_clicks - 1),
            )
            self.phase = FishingPhase.AWAITING_NEXT_ROUND
            self._clean_scene_streak = 0
            self._next_round_ready_at = now + self._seconds(self.config.next_round_delay_ms)
            if action.target_kind == "dismiss_button" or action.y > 1090:
                self._intermediate_click_pending = False
                self._intermediate_click_center = None
        # 判定点击返回失败时仍保留窗口锁。控制器可能已经把输入发给设备。
        return StateEvent(
            code="click_failed",
            message=f"点击失败：{action.reason.value}，不会计入成功点击。",
            level="error",
        )

    def _step_gauge(
        self,
        obs: Observation,
        now: float,
        events: list[StateEvent],
    ) -> ClickAction | None:
        entry_button = obs.next_button
        if self.phase is FishingPhase.SEARCHING and entry_button is not None:
            button = entry_button
            if self.config.auto_start_from_lobby:
                if (
                    self._start_click_pending
                    and self._start_click_center is not None
                    and (
                        abs(button.center[0] - self._start_click_center[0]) > 25
                        or abs(button.center[1] - self._start_click_center[1]) > 25
                    )
                ):
                    # 奖励页“开心收下”之后变为大厅绿色开始按钮，位置明显变化，允许继续点一次。
                    self._start_click_pending = False
                if self._start_click_pending and now - self._start_click_last_at >= 2.5:
                    # 入场/加载动画会吞掉第一次点击；同一按钮停留 2.5 秒仍未离开才重试。
                    self._start_click_pending = False
                if self._start_click_pending or now < self._next_click_allowed_at:
                    return None
                if button.confidence < self.min_next_button_confidence or not _valid_action_target(
                    button, obs.width, obs.height
                ):
                    return None
                if not self.allow_click:
                    if not self._blocked_event_emitted:
                        events.append(
                            StateEvent(
                                "calibration_required",
                                "识别配置尚未由用户确认校准，当前只观察，不执行点击。",
                                "warning",
                            )
                        )
                        self._blocked_event_emitted = True
                    return None
                self._start_click_pending = True
                self._start_click_center = button.center
                self._start_click_last_at = now
                self._blocked_event_emitted = False
                self._stats = replace(self._stats, clicks=self._stats.clicks + 1)
                self._next_click_allowed_at = now + self._seconds(self.config.click_cooldown_ms)
                action = ClickAction(
                    x=button.center[0],
                    y=button.center[1],
                    reason=ClickReason.START_ROUND,
                    frame_id=obs.frame_id,
                    target_kind=button.kind,
                    confidence=button.confidence,
                    rect=button.rect,
                )
                events.append(
                    StateEvent(
                        "click_start_round",
                        f"识别到大厅/奖励继续按钮，点击 ({action.x}, {action.y})，"
                        f"置信度 {action.confidence:.2f}。",
                    )
                )
                return action
        elif entry_button is None:
            # 按钮消失后才允许下一次自动开始，避免大厅入场动画中重复点击。
            self._start_click_pending = False
            self._start_click_center = None
            self._start_click_last_at = 0.0

        marker_stage = not obs.ocr.pull_prompt and (
            obs.red_marker is not None and obs.yellow_zone is not None
        )
        prompt_visible = not self._marker_stage_seen and (
            obs.ocr.pull_prompt or (obs.red_marker is None and obs.yellow_zone is not None)
        )
        if not prompt_visible and not marker_stage:
            self._in_zone_streak = 0
            self._blocked_event_emitted = False
            self._last_marker_sample = None
            self._marker_velocity_x = 0.0
            self._marker_sample_count = 0
            if self.phase is FishingPhase.TRACKING:
                if obs.red_marker is not None or obs.yellow_zone is not None or obs.ocr.pull_prompt:
                    self._missing_gauge_streak = 0
                else:
                    self._missing_gauge_streak += 1
                if self._missing_gauge_streak >= self.config.scene_loss_grace_frames:
                    self.phase = FishingPhase.SEARCHING
                    self._missing_gauge_streak = 0
                    self._prompt_clicked = False
                    self._marker_stage_seen = False
                    events.append(StateEvent("gauge_lost", "判定区域已消失，返回搜索状态。"))
            return None

        self._missing_gauge_streak = 0
        if self.phase is FishingPhase.SEARCHING:
            self.phase = FishingPhase.TRACKING
            self._prompt_clicked = False
            self._marker_hit_zone = None
            # 新判定周期重置第二段连击冷却，避免上一轮时间影响本次首次有效窗口。
            self._next_marker_click_allowed_at = 0.0
            events.append(
                StateEvent(
                    "gauge_found",
                    ("检测到“就是现在！拉钩！”提示。" if prompt_visible else "检测到红色标记与黄色区域。"),
                )
            )

        if prompt_visible:
            # 第一段：紫色提示面板与紫色圆按钮同时出现，尚未出现红标记。
            self._last_marker_sample = None
            self._marker_velocity_x = 0.0
            self._marker_sample_count = 0
            if self._prompt_clicked:
                return None
            if now < self._next_click_allowed_at:
                if not self._cooldown_event_emitted:
                    events.append(StateEvent("click_cooldown", "点击冷却中，本帧不点击。"))
                    self._cooldown_event_emitted = True
                return None
            self._cooldown_event_emitted = False
            button = obs.purple_button
            if (
                button is None
                or button.confidence < self.min_button_confidence
                or not _valid_action_target(button, obs.width, obs.height)
            ):
                if not self._blocked_event_emitted:
                    events.append(
                        StateEvent(
                            "pull_prompt_blocked",
                            "检测到拉钩提示，但未可靠识别到紫色按钮；禁止盲目点击。",
                            "warning",
                        )
                    )
                    self._blocked_event_emitted = True
                return None
            if not self.allow_click:
                if not self._blocked_event_emitted:
                    events.append(
                        StateEvent(
                            "calibration_required",
                            "识别配置尚未由用户确认校准，当前只观察，不执行点击。",
                            "warning",
                        )
                    )
                    self._blocked_event_emitted = True
                return None
            self._blocked_event_emitted = False
            action = ClickAction(
                x=button.center[0],
                y=button.center[1],
                reason=ClickReason.PULL_PROMPT,
                frame_id=obs.frame_id,
                target_kind="purple_button",
                confidence=button.confidence,
                rect=button.rect,
            )
            self._prompt_clicked = True
            self._stats = replace(self._stats, clicks=self._stats.clicks + 1)
            self._settle_until = now + self._seconds(self.config.post_click_settle_ms)
            self._outcome_deadline = now + self._seconds(
                self.config.post_click_settle_ms + self.config.outcome_timeout_ms
            )
            self._next_click_allowed_at = now + self._seconds(self.config.click_cooldown_ms)
            events.append(
                StateEvent(
                    "click_pull_prompt",
                    (
                        f"出现“就是现在！拉钩！”，点击紫色按钮 "
                        f"({action.x}, {action.y})，置信度 {action.confidence:.2f}。"
                    ),
                )
            )
            return action

        assert obs.red_marker is not None
        assert obs.yellow_zone is not None
        self._marker_stage_seen = True
        marker_x, marker_y = obs.red_marker.center
        if self._last_marker_sample is None:
            self._marker_velocity_x = 0.0
            self._marker_sample_count = 1
        else:
            last_time, last_x = self._last_marker_sample
            dt = now - last_time
            if 0.02 <= dt <= 1.0:
                velocity_limit = self.config.max_marker_velocity_px_s
                raw_velocity = max(
                    -velocity_limit,
                    min(velocity_limit, (marker_x - last_x) / dt),
                )
                if self._marker_sample_count == 1 or raw_velocity * self._marker_velocity_x < 0:
                    self._marker_velocity_x = raw_velocity
                else:
                    alpha = self.config.velocity_ewma_alpha
                    self._marker_velocity_x = alpha * raw_velocity + (1.0 - alpha) * self._marker_velocity_x
                self._marker_sample_count += 1
            else:
                self._marker_velocity_x = 0.0
                self._marker_sample_count = 1
        self._last_marker_sample = (now, marker_x)
        lead_seconds = self._seconds(self.config.click_arrival_lead_ms)
        # 同一条内黄区可以移动和缩窄，预测始终使用当前帧边界。
        zone_rect = obs.yellow_zone.rect
        self._observe_marker_exit(obs.red_marker.rect, zone_rect, events)
        if self._marker_hit_zone is not None:
            return None
        if self._marker_sample_count < 2:
            # 尚无速度样本时也必须处于黄区内部安全边界。
            predicted_x = marker_x
            margin = self.config.marker_safe_margin_px
            in_zone = (
                zone_rect.x + margin <= marker_x <= zone_rect.x + zone_rect.w - margin
                and zone_rect.contains(
                    (marker_x, marker_y),
                    tolerance=self.zone_tolerance_px,
                )
            )
        else:
            predicted_x = round(marker_x + self._marker_velocity_x * lead_seconds)
            # 当前点和预测到达点都必须在内部安全边界；当前在区外时绝不提前点。
            margin = self.config.marker_safe_margin_px
            current_inside = (
                zone_rect.contains((marker_x, marker_y), tolerance=self.zone_tolerance_px)
                and zone_rect.x + margin <= marker_x <= zone_rect.x + zone_rect.w - margin
            )
            predicted_inside = (
                zone_rect.contains((predicted_x, marker_y), tolerance=self.zone_tolerance_px)
                and zone_rect.x + margin <= predicted_x <= zone_rect.x + zone_rect.w - margin
            )
            in_zone = current_inside and predicted_inside
        if not in_zone:
            self._in_zone_streak = 0
            self._blocked_event_emitted = False
            self._cooldown_event_emitted = False
            return None

        self._in_zone_streak += 1
        if self._in_zone_streak < self.config.marker_confirm_frames:
            return None

        if now < self._next_marker_click_allowed_at:
            if not self._cooldown_event_emitted:
                events.append(StateEvent("click_cooldown", "点击冷却中，本帧不点击。"))
                self._cooldown_event_emitted = True
            return None
        self._cooldown_event_emitted = False

        button = obs.purple_button
        if (
            button is None
            or button.confidence < self.min_button_confidence
            or not _valid_action_target(button, obs.width, obs.height)
        ):
            if not self._blocked_event_emitted:
                events.append(
                    StateEvent(
                        "click_blocked",
                        "标记已进入黄区，但没有可靠识别到紫色按钮；禁止盲目点击。",
                        "warning",
                    )
                )
                self._blocked_event_emitted = True
            return None

        self._record_marker_window(zone_rect, marker_x, predicted_x, now, events)
        if not self.allow_click:
            if not self._blocked_event_emitted:
                events.append(
                    StateEvent(
                        "calibration_required",
                        "识别配置尚未由用户确认校准，当前只观察，不执行点击。",
                        "warning",
                    )
                )
                self._blocked_event_emitted = True
            return None

        self._blocked_event_emitted = False
        action = ClickAction(
            x=button.center[0],
            y=button.center[1],
            reason=ClickReason.MARKER_IN_ZONE,
            frame_id=obs.frame_id,
            target_kind="purple_button",
            confidence=button.confidence,
            rect=button.rect,
        )
        self.phase = FishingPhase.AWAITING_OUTCOME
        self._stats = replace(self._stats, clicks=self._stats.clicks + 1)
        self._settle_until = now + self._seconds(self.config.post_click_settle_ms)
        self._outcome_deadline = now + self._seconds(
            self.config.post_click_settle_ms + self.config.outcome_timeout_ms
        )
        events.append(
            StateEvent(
                "click_marker_in_zone",
                (
                    f"预测标记到达时位于黄区（检测 x={marker_x}，预测 x={predicted_x}，"
                    f"速度 {self._marker_velocity_x:.0f}px/s），点击紫色按钮 "
                    f"({action.x}, {action.y})，置信度 {action.confidence:.2f}。"
                ),
            )
        )
        return action

    def _observe_marker_exit(self, marker: Rect, zone: Rect, events: list[StateEvent]) -> None:
        hit_zone = self._marker_hit_zone
        if hit_zone is None:
            return
        # 使用命中时和当前黄区的外缘。遮挡造成的黄区缩窄不能视为红标离区。
        margin = max(self.config.marker_safe_margin_px, self.zone_tolerance_px)
        left = min(hit_zone.x, zone.x) - margin
        right = max(hit_zone.x + hit_zone.w, zone.x + zone.w) + margin
        marker_x, marker_y = marker.center
        if not zone.y - self.zone_tolerance_px <= marker_y <= zone.y + zone.h + self.zone_tolerance_px:
            return
        if marker.x + marker.w < left or marker.x > right:
            self._marker_hit_zone = None
            self._in_zone_streak = 0
            events.append(
                StateEvent(
                    "marker_rearmed",
                    f"红标完整离开黄区（红标 x={marker_x}，离区边界 {left}～{right}），等待下一次进区。",
                )
            )

    def _record_marker_window(
        self, zone: Rect, marker_x: int, predicted_x: int, now: float, events: list[StateEvent]
    ) -> None:
        self._marker_hit_zone = zone
        self._next_marker_click_allowed_at = now + self._seconds(self.config.marker_hit_cooldown_ms)
        self._in_zone_streak = 0
        events.append(
            StateEvent(
                "marker_window",
                f"识别到判定窗口（红标 x={marker_x}，预测 x={predicted_x}，"
                f"速度 {self._marker_velocity_x:.0f}px/s）。",
            )
        )

    def _step_outcome(
        self,
        obs: Observation,
        now: float,
        events: list[StateEvent],
    ) -> None:
        if not obs.has_judgement_gauge or obs.ocr.pull_prompt:
            self._in_zone_streak = 0
            self._last_marker_sample = None
            self._marker_velocity_x = 0.0
            self._marker_sample_count = 0
        gauge_visible = obs.red_marker is not None or obs.yellow_zone is not None or obs.ocr.pull_prompt
        if gauge_visible:
            self._missing_gauge_streak = 0
        else:
            self._missing_gauge_streak += 1
        if now < self._settle_until:
            return
        outcome = obs.outcome
        if outcome is not None and outcome.label in (Outcome.SUCCESS, Outcome.FAILURE):
            if outcome.label is Outcome.SUCCESS:
                self._stats = replace(self._stats, success=self._stats.success + 1)
                label = "成功"
            else:
                self._stats = replace(self._stats, failure=self._stats.failure + 1)
                label = "失败"
            self._stats = replace(
                self._stats,
                rounds_completed=self._stats.rounds_completed + 1,
            )
            events.append(
                StateEvent(
                    "outcome_detected",
                    f"判定结果：{label}（模板 {outcome.template_name}，置信度 {outcome.confidence:.2f}）。",
                )
            )
            if self._max_rounds_reached():
                self.phase = FishingPhase.FINISHED
                events.append(StateEvent("max_rounds_reached", "已达到设定轮数，自动停止。"))
            else:
                self.phase = FishingPhase.AWAITING_NEXT_ROUND
                self._next_round_ready_at = now + self._seconds(self.config.next_round_delay_ms)
                self._clean_scene_streak = 0
                events.append(StateEvent("awaiting_next_round", "等待结果画面稳定并识别下一轮按钮。"))
            return

        if (
            now >= self._outcome_deadline
            and self._missing_gauge_streak >= self.config.next_scene_confirm_frames
        ):
            self._stats = replace(
                self._stats,
                unknown=self._stats.unknown + 1,
                rounds_completed=self._stats.rounds_completed + 1,
            )
            events.append(
                StateEvent(
                    "outcome_unknown",
                    "结果模板超时或不足够可信，记为未知；不会猜测成功或失败。",
                    "warning",
                )
            )
            if self._max_rounds_reached():
                self.phase = FishingPhase.FINISHED
                events.append(StateEvent("max_rounds_reached", "已达到设定轮数，自动停止。"))
            else:
                self.phase = FishingPhase.SEARCHING
                self._in_zone_streak = 0
                self._missing_gauge_streak = 0
                self._prompt_clicked = False
                self._marker_stage_seen = False

    def _step_next_round(
        self,
        obs: Observation,
        now: float,
        events: list[StateEvent],
    ) -> ClickAction | None:
        if now < self._next_round_ready_at:
            return None

        gauge_visible = (
            (obs.red_marker is not None and obs.yellow_zone is not None)
            or (obs.yellow_zone is not None and obs.purple_button is not None)
        ) or obs.ocr.pull_prompt
        gauge_absent = not gauge_visible
        if not gauge_absent:
            # 结果模板若在旧判定画面误命中，这里等待旧仪表消失，防止连续双击。
            self._clean_scene_streak = 0
            return None
        self._clean_scene_streak += 1
        if self._clean_scene_streak < self.config.next_scene_confirm_frames:
            return None

        # 继续入口优先级：绿色“开始/开心收下” → 紫色兼容回退 → 结算页白色“×”。
        button = obs.next_button or obs.purple_button or obs.dismiss_button
        if button is None:
            self._intermediate_click_pending = False
            self._intermediate_click_center = None
        required_confidence = (
            self.min_next_button_confidence if obs.next_button is not None else self.min_button_confidence
        )
        if (
            button is None
            or button.confidence < required_confidence
            or not _valid_action_target(button, obs.width, obs.height)
        ):
            if not self._blocked_event_emitted:
                events.append(
                    StateEvent(
                        "next_round_blocked",
                        "尚未可靠识别到下一轮按钮，继续等待。",
                        "warning",
                    )
                )
                self._blocked_event_emitted = True
            return None
        is_intermediate_continue = button.kind == "dismiss_button" or (
            button.kind == "next_button" and button.center[1] > 1090
        )
        if is_intermediate_continue:
            if (
                self._intermediate_click_pending
                and self._intermediate_click_center is not None
                and abs(button.center[0] - self._intermediate_click_center[0]) <= 25
                and abs(button.center[1] - self._intermediate_click_center[1]) <= 25
            ):
                return None
            if self._intermediate_click_pending and self._intermediate_click_center is not None:
                self._intermediate_click_pending = False
                self._intermediate_click_center = None
        else:
            self._intermediate_click_pending = False
            self._intermediate_click_center = None
        if now < self._next_click_allowed_at:
            return None
        if not self.allow_click:
            return None

        self._blocked_event_emitted = False
        action = ClickAction(
            x=button.center[0],
            y=button.center[1],
            reason=ClickReason.NEXT_ROUND,
            frame_id=obs.frame_id,
            target_kind=button.kind,
            confidence=button.confidence,
            rect=button.rect,
        )
        self._stats = replace(
            self._stats,
            clicks=self._stats.clicks + 1,
            next_round_clicks=self._stats.next_round_clicks + 1,
        )
        if is_intermediate_continue:
            # 结算“×”和奖励页“开心收下”之后还需等待大厅绿色开始按钮。
            self._next_round_ready_at = now + self._seconds(self.config.next_round_delay_ms)
            self._intermediate_click_pending = True
            self._intermediate_click_center = button.center
        else:
            self.phase = FishingPhase.SEARCHING
            self._prompt_clicked = False
            self._marker_stage_seen = False
            self._in_zone_streak = 0
            self._missing_gauge_streak = 0
        self._in_zone_streak = 0
        self._missing_gauge_streak = 0
        self._clean_scene_streak = 0
        self._next_click_allowed_at = now + self._seconds(self.config.click_cooldown_ms)
        message = (
            f"点击继续页面按钮 {button.kind} ({action.x}, {action.y})，置信度 {action.confidence:.2f}。"
            if is_intermediate_continue
            else f"结果画面稳定，点击下一轮按钮 {button.kind} ({action.x}, {action.y})，"
            f"置信度 {action.confidence:.2f}。"
        )
        events.append(StateEvent("click_next_round", message))
        return action

    def _max_rounds_reached(self) -> bool:
        return self.config.max_rounds > 0 and self._stats.rounds_completed >= self.config.max_rounds

    @staticmethod
    def _seconds(milliseconds: int) -> float:
        return milliseconds / 1000.0


def _valid_action_target(target, width: int, height: int) -> bool:
    rect = target.rect
    x, y = target.center
    return (
        rect.w > 0
        and rect.h > 0
        and 0 <= rect.x < width
        and 0 <= rect.y < height
        and rect.x + rect.w <= width
        and rect.y + rect.h <= height
        and 0 <= x < width
        and 0 <= y < height
    )
