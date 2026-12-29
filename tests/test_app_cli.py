from __future__ import annotations

from pathlib import Path

from automatic_fishing.app import main
from automatic_fishing.config import AppConfig


def test_generate_config_replaces_old_overrides_with_current_defaults(
    tmp_path: Path,
) -> None:
    target = tmp_path / "config.json"
    old = AppConfig.defaults()
    old.state.max_rounds = 99
    old.vision.calibrated = True
    old.save(target)

    main(["--generate-config", "--config", str(target)])

    generated = AppConfig.load(target)
    assert generated.state.max_rounds == 0
    assert generated.vision.calibrated is False
    assert generated.vision.components["yellow_zone"].merge_gap_px == 48
