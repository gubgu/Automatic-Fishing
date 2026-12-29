from __future__ import annotations

from automatic_fishing.config import StateConfig
from automatic_fishing.replay import replay_marker_trace


def test_replay_trace_produces_multiple_safe_marker_hits() -> None:
    zone_x, zone_w = 327, 157
    positions = [200, 300, 380, 460, 510, 470, 400, 330, 240, 300, 390, 470, 320, 250]
    rows = [{"t": index * 0.2, "mx": x, "zx": zone_x, "zw": zone_w} for index, x in enumerate(positions)]
    actions = replay_marker_trace(
        rows,
        StateConfig(
            click_cooldown_ms=0,
            marker_hit_cooldown_ms=300,
            marker_safe_margin_px=15,
            click_arrival_lead_ms=80,
        ),
    )
    marker_actions = [item for item in actions if item.reason == "marker_in_zone"]
    assert len(marker_actions) >= 2
    assert all(item.x == 361 and item.y == 1054 for item in marker_actions)
