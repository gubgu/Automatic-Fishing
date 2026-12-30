from __future__ import annotations

from conftest import make_observation

from automatic_fishing.config import StateConfig
from automatic_fishing.models import (
    ClickReason,
    Detection,
    FishingPhase,
    OCRSignals,
    Outcome,
    OutcomeDetection,
    Rect,
)
from automatic_fishing.state import FishingStateMachine


def _success() -> OutcomeDetection:
    return OutcomeDetection(Outcome.SUCCESS, 0.99, Rect(40, 40, 50, 50), "ok.png")


def _failure() -> OutcomeDetection:
    return OutcomeDetection(Outcome.FAILURE, 0.99, Rect(40, 40, 50, 50), "bad.png")


def test_clicks_only_when_marker_inside_and_button_is_reliable() -> None:
    machine = FishingStateMachine(StateConfig())
    decision = machine.step(make_observation(marker_center=(360, 760)), 1.0)
    assert decision.phase is FishingPhase.AWAITING_OUTCOME
    assert decision.action is not None
    assert decision.action.reason is ClickReason.MARKER_IN_ZONE
    assert (decision.action.x, decision.action.y) == (360, 1055)
    assert decision.action.target_kind == "purple_button"
    assert machine.stats.clicks == 1


def test_auto_starts_from_lobby_once_until_button_disappears() -> None:
    config = StateConfig(auto_start_from_lobby=True, click_cooldown_ms=500)
    machine = FishingStateMachine(config)
    lobby = Detection("next_button", Rect(262, 956, 198, 173), 0.93, 0.03)
    started = machine.step(
        make_observation(
            frame_id=1,
            marker=False,
            zone=None,
            button=None,
            next_button=lobby,
        ),
        1.0,
    )
    assert started.action is not None
    assert started.action.reason is ClickReason.START_ROUND
    assert started.action.target_kind == "next_button"
    assert machine.stats.clicks == 1

    still_lobby = machine.step(
        make_observation(
            frame_id=2,
            marker=False,
            zone=None,
            button=None,
            next_button=lobby,
        ),
        1.7,
    )
    assert still_lobby.action is None
    assert machine.stats.clicks == 1

    retried = machine.step(
        make_observation(
            frame_id=3,
            marker=False,
            zone=None,
            button=None,
            next_button=lobby,
        ),
        4.0,
    )
    assert retried.action is not None
    assert retried.action.reason is ClickReason.START_ROUND
    assert machine.stats.clicks == 2


def test_auto_entry_never_treats_bottom_dismiss_x_as_lobby_start() -> None:
    machine = FishingStateMachine(StateConfig(auto_start_from_lobby=True))
    dismiss = Detection("dismiss_button", Rect(345, 1217, 30, 30), 0.58, 0.001)
    decision = machine.step(
        make_observation(
            frame_id=1,
            marker=False,
            zone=None,
            button=None,
            dismiss_button=dismiss,
        ),
        1.0,
    )
    assert decision.action is None
    assert machine.stats.clicks == 0


def test_first_pull_prompt_clicks_once_then_marker_stage_clicks_again() -> None:
    config = StateConfig(click_cooldown_ms=500)
    machine = FishingStateMachine(config)

    prompt = machine.step(
        make_observation(frame_id=1, marker=False, button=True),
        1.0,
    )
    assert prompt.action is not None
    assert prompt.action.reason is ClickReason.PULL_PROMPT
    assert prompt.phase is FishingPhase.TRACKING
    assert machine.stats.clicks == 1

    repeated_prompt = machine.step(
        make_observation(frame_id=2, marker=False, button=True),
        1.2,
    )
    assert repeated_prompt.action is None
    assert machine.stats.clicks == 1

    marker = machine.step(
        make_observation(frame_id=3, marker=True, button=True),
        1.6,
    )
    assert marker.action is not None
    assert marker.action.reason is ClickReason.MARKER_IN_ZONE
    assert marker.phase is FishingPhase.AWAITING_OUTCOME
    assert machine.stats.clicks == 2


def test_prompt_click_can_finish_directly_as_success_reward() -> None:
    config = StateConfig(post_click_settle_ms=0, next_round_delay_ms=0)
    machine = FishingStateMachine(config)
    prompt = machine.step(
        make_observation(frame_id=1, marker=False, button=True),
        1.0,
    )
    assert prompt.action is not None
    assert prompt.action.reason is ClickReason.PULL_PROMPT
    assert machine.phase is FishingPhase.TRACKING

    success = machine.step(
        make_observation(
            frame_id=2,
            marker=False,
            zone=None,
            button=None,
            outcome=_success(),
        ),
        1.2,
    )
    assert success.phase is FishingPhase.AWAITING_NEXT_ROUND
    assert machine.stats.success == 1
    assert machine.stats.rounds_completed == 1


def test_ocr_pull_prompt_can_confirm_first_stage_without_yellow_detection() -> None:
    machine = FishingStateMachine(StateConfig())
    decision = machine.step(
        make_observation(
            frame_id=1,
            marker=False,
            zone=None,
            button=True,
            ocr=OCRSignals(pull_prompt=True, matched_texts=("就是现在!拉钩!!",)),
        ),
        1.0,
    )
    assert decision.action is not None
    assert decision.action.reason is ClickReason.PULL_PROMPT
    assert machine.stats.clicks == 1


def test_marker_occlusion_does_not_trigger_second_pull_prompt_click() -> None:
    config = StateConfig(click_cooldown_ms=0)
    machine = FishingStateMachine(config)
    prompt = machine.step(
        make_observation(frame_id=1, marker=False, button=True),
        1.0,
    )
    assert prompt.action is not None
    assert prompt.action.reason is ClickReason.PULL_PROMPT

    outside_marker = machine.step(
        make_observation(
            frame_id=2,
            marker_center=(100, 760),
            button=True,
        ),
        1.1,
    )
    assert outside_marker.action is None

    # 红标记短暂被动画遮挡、只剩黄区与紫按钮时，不能把第二段误认成新提示。
    occluded_marker = machine.step(
        make_observation(frame_id=3, marker=False, button=True),
        1.2,
    )
    assert occluded_marker.action is None
    assert machine.stats.clicks == 1


def test_marker_outside_never_clicks() -> None:
    machine = FishingStateMachine(StateConfig())
    decision = machine.step(make_observation(marker_center=(100, 760)), 1.0)
    assert decision.phase is FishingPhase.TRACKING
    assert decision.action is None
    assert machine.stats.clicks == 0


def test_marker_velocity_predicts_arrival_inside_yellow_zone() -> None:
    config = StateConfig(click_cooldown_ms=0, click_arrival_lead_ms=80)
    machine = FishingStateMachine(config)
    zone = Rect(350, 710, 140, 100)
    first = machine.step(
        make_observation(frame_id=1, marker_center=(300, 760), zone=zone),
        1.0,
    )
    assert first.action is None

    # 当前 x=370，速度 +350px/s；80ms 后预测 x=398，位于黄区内部安全边界。
    predicted = machine.step(
        make_observation(
            frame_id=2,
            marker_center=(370, 760),
            zone=zone,
        ),
        1.2,
    )
    assert predicted.action is not None
    assert predicted.action.reason is ClickReason.MARKER_IN_ZONE
    assert "预测 x=398" in predicted.events[-1].message


def test_marker_velocity_prevents_click_when_arrival_would_leave_zone() -> None:
    config = StateConfig(click_cooldown_ms=0, click_arrival_lead_ms=80)
    machine = FishingStateMachine(config)
    zone = Rect(327, 835, 156, 50)
    first = machine.step(
        make_observation(frame_id=1, marker_center=(200, 860), zone=zone),
        1.0,
    )
    assert first.action is None
    predicted_exit = machine.step(
        make_observation(
            frame_id=2,
            marker_center=(470, 860),
            zone=zone,
        ),
        1.2,
    )
    assert predicted_exit.action is None
    assert machine.stats.clicks == 0


def test_prediction_near_yellow_edge_waits_for_safer_interior_window() -> None:
    config = StateConfig(
        click_cooldown_ms=0,
        click_arrival_lead_ms=80,
        marker_confirm_frames=2,
    )
    machine = FishingStateMachine(config)
    zone = Rect(327, 835, 156, 50)
    first = machine.step(
        make_observation(frame_id=1, marker_center=(400, 860), zone=zone),
        1.0,
    )
    assert first.action is None
    near_edge = machine.step(
        make_observation(frame_id=2, marker_center=(349, 860), zone=zone),
        1.3,
    )
    assert near_edge.action is None
    assert machine.stats.clicks == 0


def test_narrowed_zone_does_not_reuse_previous_width() -> None:
    config = StateConfig(
        click_cooldown_ms=0,
        click_arrival_lead_ms=80,
        marker_confirm_frames=1,
    )
    machine = FishingStateMachine(config)
    wide_zone = Rect(327, 835, 157, 50)
    first = machine.step(
        make_observation(frame_id=1, marker_center=(300, 860), zone=wide_zone),
        1.0,
    )
    assert first.action is None

    occluded_zone = Rect(327, 835, 110, 50)
    retry = machine.step(
        make_observation(frame_id=2, marker_center=(420, 860), zone=occluded_zone),
        1.3,
    )
    assert retry.action is None
    moved_zone = Rect(400, 835, 110, 50)
    moved = machine.step(
        make_observation(frame_id=3, marker_center=(453, 860), zone=moved_zone),
        1.6,
    )
    assert moved.action is not None
    assert moved.action.reason is ClickReason.MARKER_IN_ZONE


def test_uncalibrated_profile_only_observes_and_never_clicks() -> None:
    machine = FishingStateMachine(StateConfig(), allow_click=False)
    decision = machine.step(
        make_observation(frame_id=1, marker_center=(360, 760)),
        1.0,
    )
    assert decision.phase is FishingPhase.TRACKING
    assert decision.action is None
    assert any(event.code == "calibration_required" for event in decision.events)
    repeated = machine.step(
        make_observation(frame_id=2, marker_center=(360, 760)),
        1.1,
    )
    assert repeated.action is None
    assert machine.stats.clicks == 0


def test_uncalibrated_pull_prompt_does_not_click() -> None:
    machine = FishingStateMachine(StateConfig(), allow_click=False)
    decision = machine.step(
        make_observation(frame_id=1, marker=False, button=True),
        1.0,
    )
    assert decision.phase is FishingPhase.TRACKING
    assert decision.action is None
    assert any(event.code == "calibration_required" for event in decision.events)
    assert machine.stats.clicks == 0


def test_missing_or_low_confidence_button_blocks_click() -> None:
    machine = FishingStateMachine(StateConfig(), min_button_confidence=0.7)
    missing = machine.step(make_observation(button=None), 1.0)
    assert missing.action is None
    assert missing.phase is FishingPhase.TRACKING
    assert any(event.code == "click_blocked" for event in missing.events)
    assert machine.stats.clicks == 0

    weak_button = Detection("purple_button", Rect(270, 970, 180, 170), 0.69, 0.033)
    weak = machine.step(make_observation(button=weak_button), 1.1)
    assert weak.action is None
    assert machine.stats.clicks == 0


def test_confirm_frames_prevent_single_frame_click() -> None:
    config = StateConfig(marker_confirm_frames=3)
    machine = FishingStateMachine(config)
    assert machine.step(make_observation(frame_id=1), 1.0).action is None
    assert machine.step(make_observation(frame_id=2), 1.08).action is None
    third = machine.step(make_observation(frame_id=3), 1.16)
    assert third.action is not None
    assert third.phase is FishingPhase.AWAITING_OUTCOME


def test_gauge_loss_returns_to_search_after_grace() -> None:
    config = StateConfig(scene_loss_grace_frames=2)
    machine = FishingStateMachine(config)
    machine.step(make_observation(marker_center=(100, 760)), 1.0)
    assert machine.phase is FishingPhase.TRACKING
    first_lost = machine.step(make_observation(marker=False, zone=None), 1.1)
    assert first_lost.phase is FishingPhase.TRACKING
    second_lost = machine.step(make_observation(marker=False, zone=None), 1.2)
    assert second_lost.phase is FishingPhase.SEARCHING


def test_click_failure_keeps_window_locked_until_exit() -> None:
    config = StateConfig(click_arrival_lead_ms=0, marker_hit_cooldown_ms=500)
    machine = FishingStateMachine(config)
    first = machine.step(make_observation(frame_id=1), 1.0)
    assert first.action is not None
    assert machine.stats.clicks == 1
    event = machine.on_click_failed(first.action, 1.01)
    assert event.code == "click_failed"
    assert machine.stats.clicks == 0
    assert machine.phase is FishingPhase.AWAITING_OUTCOME
    assert machine.step(make_observation(frame_id=2), 1.6).action is None
    machine.step(make_observation(frame_id=3, marker_center=(480, 760)), 1.7)
    retry = machine.step(make_observation(frame_id=4), 1.8)
    assert retry.action is not None


def test_success_then_stable_clean_scene_clicks_next_round() -> None:
    config = StateConfig(
        click_cooldown_ms=500,
        post_click_settle_ms=100,
        next_round_delay_ms=200,
        next_scene_confirm_frames=2,
    )
    machine = FishingStateMachine(config)
    clicked = machine.step(make_observation(frame_id=1), 1.0)
    assert clicked.action is not None

    settled = machine.step(
        make_observation(frame_id=2, outcome=_success(), button=False),
        1.05,
    )
    assert settled.action is None
    assert settled.phase is FishingPhase.AWAITING_OUTCOME

    success = machine.step(
        make_observation(frame_id=3, outcome=_success(), button=False),
        1.2,
    )
    assert success.phase is FishingPhase.AWAITING_NEXT_ROUND
    assert machine.stats.success == 1
    assert machine.stats.rounds_completed == 1

    first_clean = machine.step(
        make_observation(
            frame_id=4,
            marker=False,
            zone=None,
            outcome=_success(),
            button=True,
        ),
        1.5,
    )
    assert first_clean.action is None
    second_clean = machine.step(
        make_observation(
            frame_id=5,
            marker=False,
            zone=None,
            outcome=_success(),
            button=True,
        ),
        1.6,
    )
    assert second_clean.action is not None
    assert second_clean.action.reason is ClickReason.NEXT_ROUND
    assert second_clean.phase is FishingPhase.SEARCHING
    assert machine.stats.clicks == 2
    assert machine.stats.next_round_clicks == 1


def test_success_continues_through_dismiss_reward_and_lobby_buttons() -> None:
    config = StateConfig(
        click_cooldown_ms=0,
        post_click_settle_ms=0,
        next_round_delay_ms=0,
        next_scene_confirm_frames=1,
    )
    machine = FishingStateMachine(config)
    assert machine.step(make_observation(frame_id=1), 1.0).action is not None
    outcome = machine.step(
        make_observation(
            frame_id=2,
            marker=False,
            zone=None,
            button=None,
            outcome=_success(),
        ),
        1.1,
    )
    assert outcome.phase is FishingPhase.AWAITING_NEXT_ROUND

    dismiss = Detection("dismiss_button", Rect(345, 1223, 30, 30), 0.92, 0.001)
    dismissed = machine.step(
        make_observation(
            frame_id=3,
            marker=False,
            zone=Rect(226, 819, 254, 36),
            button=None,
            dismiss_button=dismiss,
        ),
        1.2,
    )
    assert dismissed.action is not None
    assert dismissed.action.target_kind == "dismiss_button"
    assert dismissed.phase is FishingPhase.AWAITING_NEXT_ROUND

    reward = Detection("next_button", Rect(201, 1085, 318, 84), 0.91, 0.028)
    claimed = machine.step(
        make_observation(
            frame_id=4,
            marker=False,
            zone=None,
            button=None,
            next_button=reward,
        ),
        1.3,
    )
    assert claimed.action is not None
    assert claimed.action.target_kind == "next_button"
    assert claimed.phase is FishingPhase.AWAITING_NEXT_ROUND

    repeated_reward = machine.step(
        make_observation(
            frame_id=5,
            marker=False,
            zone=None,
            button=None,
            next_button=reward,
        ),
        1.35,
    )
    assert repeated_reward.action is None

    lobby = Detection("next_button", Rect(262, 956, 198, 173), 0.91, 0.03)
    started = machine.step(
        make_observation(
            frame_id=6,
            marker=False,
            zone=None,
            button=None,
            next_button=lobby,
        ),
        1.4,
    )
    assert started.action is not None
    assert started.phase is FishingPhase.SEARCHING
    assert machine.stats.next_round_clicks == 3


def test_false_outcome_on_active_gauge_never_double_clicks() -> None:
    config = StateConfig(post_click_settle_ms=0, next_round_delay_ms=0)
    machine = FishingStateMachine(config)
    first = machine.step(make_observation(frame_id=1), 1.0)
    assert first.action is not None
    outcome = machine.step(
        make_observation(frame_id=2, outcome=_success()),
        1.1,
    )
    assert outcome.phase is FishingPhase.AWAITING_NEXT_ROUND
    still_gauge = machine.step(
        make_observation(frame_id=3, outcome=_success(), button=True),
        1.2,
    )
    assert still_gauge.action is None
    assert still_gauge.phase is FishingPhase.AWAITING_NEXT_ROUND


def test_failure_is_counted_and_unknown_outcome_never_guessed() -> None:
    config = StateConfig(
        post_click_settle_ms=0,
        outcome_timeout_ms=1000,
        next_round_delay_ms=0,
    )
    machine = FishingStateMachine(config)
    assert machine.step(make_observation(frame_id=1), 1.0).action is not None
    failure = machine.step(
        make_observation(frame_id=2, outcome=_failure(), button=False),
        1.1,
    )
    assert failure.phase is FishingPhase.AWAITING_NEXT_ROUND
    assert machine.stats.failure == 1
    assert machine.stats.success == 0

    machine.reset()
    assert machine.step(make_observation(frame_id=3), 2.0).action is not None
    before_timeout = machine.step(
        make_observation(
            frame_id=4,
            marker=False,
            zone=None,
            outcome=None,
            button=False,
        ),
        2.5,
    )
    assert before_timeout.phase is FishingPhase.AWAITING_OUTCOME
    timed_out = machine.step(
        make_observation(
            frame_id=5,
            marker=False,
            zone=None,
            outcome=None,
            button=False,
        ),
        3.1,
    )
    assert timed_out.phase is FishingPhase.SEARCHING
    assert machine.stats.unknown == 1
    assert machine.stats.failure == 1
    assert machine.stats.success == 0


def test_outcome_timeout_keeps_same_window_locked_while_gauge_is_visible() -> None:
    config = StateConfig(
        post_click_settle_ms=0,
        outcome_timeout_ms=500,
        click_cooldown_ms=0,
    )
    machine = FishingStateMachine(config)
    clicked = machine.step(make_observation(frame_id=1), 1.0)
    assert clicked.action is not None

    still_gauge = machine.step(
        make_observation(frame_id=2, outcome=None, button=True),
        1.8,
    )
    assert still_gauge.phase is FishingPhase.AWAITING_OUTCOME
    assert machine.stats.unknown == 0
    assert machine.stats.rounds_completed == 0
    assert still_gauge.action is None
    missing = make_observation(frame_id=3, marker=False, zone=None, button=False)
    assert machine.step(missing, 1.9).phase is FishingPhase.AWAITING_OUTCOME
    assert machine.step(make_observation(frame_id=4), 2.0).action is None
    assert machine.stats.clicks == 1


def test_marker_stage_rearms_only_after_clear_exit_and_allows_another_hit() -> None:
    config = StateConfig(
        click_arrival_lead_ms=0,
        click_cooldown_ms=500,
        post_click_settle_ms=0,
        outcome_timeout_ms=3000,
        marker_confirm_frames=1,
    )
    machine = FishingStateMachine(config)
    first = machine.step(
        make_observation(frame_id=1, marker_center=(360, 760)),
        1.0,
    )
    assert first.action is not None
    assert first.phase is FishingPhase.AWAITING_OUTCOME

    cooling = machine.step(
        make_observation(frame_id=2, marker_center=(390, 760)),
        1.3,
    )
    assert cooling.action is None

    partial = make_observation(frame_id=3, marker=False)
    assert machine.step(partial, 1.6).action is None
    edge = make_observation(frame_id=4, marker_center=(435, 760), zone=Rect(290, 710, 100, 100))
    assert not machine.step(edge, 1.7).events
    held = machine.step(make_observation(frame_id=5), 1.8)
    assert held.action is None
    exited = machine.step(make_observation(frame_id=6, marker_center=(480, 760)), 1.9)
    assert exited.action is None
    assert [event.code for event in exited.events] == ["marker_rearmed"]
    second = machine.step(make_observation(frame_id=7), 2.0)
    assert second.action is not None
    assert second.phase is FishingPhase.AWAITING_OUTCOME
    assert machine.stats.clicks == 2

    success = machine.step(
        make_observation(
            frame_id=8,
            marker=False,
            zone=None,
            button=None,
            outcome=_success(),
        ),
        2.1,
    )
    assert success.phase is FishingPhase.AWAITING_NEXT_ROUND
    assert machine.stats.success == 1
    assert machine.stats.rounds_completed == 1


def test_max_rounds_finishes_without_extra_click() -> None:
    config = StateConfig(
        max_rounds=2,
        click_cooldown_ms=0,
        post_click_settle_ms=0,
        next_round_delay_ms=0,
        next_scene_confirm_frames=1,
    )
    machine = FishingStateMachine(config)
    assert machine.step(make_observation(frame_id=1), 1.0).action is not None
    pending = machine.step(
        make_observation(frame_id=2, outcome=_success(), button=False),
        1.1,
    )
    assert pending.phase is FishingPhase.AWAITING_NEXT_ROUND
    next_click = machine.step(
        make_observation(
            frame_id=3,
            marker=False,
            zone=None,
            outcome=_success(),
            button=True,
        ),
        1.2,
    )
    assert next_click.action is not None
    assert machine.step(make_observation(frame_id=4), 1.3).action is not None
    finished = machine.step(
        make_observation(frame_id=5, outcome=_failure(), button=False),
        1.4,
    )
    assert finished.phase is FishingPhase.FINISHED
    assert finished.action is None
    assert machine.stats.rounds_completed == 2
    assert machine.stats.success == 1
    assert machine.stats.failure == 1
