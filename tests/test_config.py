from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from automatic_fishing.config import CONFIG_VERSION, AppConfig, ConfigError
from automatic_fishing.config_schema import build_config_schema


def test_defaults_contain_required_components_and_validate() -> None:
    config = AppConfig.defaults()
    config.validate()
    assert set(config.vision.components) == {
        "fish_float",
        "purple_button",
        "red_marker",
        "yellow_zone",
        "next_button",
        "dismiss_button",
    }
    assert config.vision.target_width == 720
    assert config.vision.target_height == 1280


def test_partial_json_is_merged_and_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    path.write_text(
        json.dumps(
            {
                "device": {"address": "127.0.0.1:16416"},
                "state": {"max_rounds": 7},
                "vision": {"components": {"purple_button": {"min_confidence": 0.6}}},
            }
        ),
        encoding="utf-8",
    )
    loaded = AppConfig.load(path)
    assert loaded.device.address == "127.0.0.1:16416"
    assert loaded.state.max_rounds == 7
    assert loaded.vision.components["purple_button"].min_confidence == 0.6
    assert loaded.vision.components["red_marker"].hsv_ranges

    output = tmp_path / "saved.json"
    loaded.save(output)
    again = AppConfig.load(output)
    assert again.to_dict() == loaded.to_dict()


def test_invalid_roi_is_rejected() -> None:
    config = AppConfig.defaults()
    config.vision.components["yellow_zone"].roi = [0.8, 0.1, 0.5, 0.2]
    with pytest.raises(ConfigError, match="超出图像范围"):
        config.validate()


def test_missing_file_returns_defaults(tmp_path: Path) -> None:
    config = AppConfig.load(tmp_path / "does-not-exist.json")
    assert config.to_dict() == AppConfig.defaults().to_dict()


def test_v1_config_migrates_in_memory_and_save_creates_backup(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    legacy = AppConfig.defaults().to_dict()
    legacy.pop("config_version")
    legacy.pop("safety")
    legacy.pop("diagnostics")
    legacy["state"].pop("velocity_ewma_alpha")
    legacy["state"].pop("max_marker_velocity_px_s")
    legacy["state"].pop("marker_safe_margin_px")
    path.write_text(json.dumps(legacy, ensure_ascii=False), encoding="utf-8")

    migrated = AppConfig.load(path)
    assert migrated.config_version == CONFIG_VERSION
    assert migrated.state.velocity_ewma_alpha == 0.7
    assert migrated.safety.max_session_seconds == 1800
    assert migrated.diagnostics.ring_frames == 16

    migrated.state.max_rounds = 7
    migrated.save(path)
    assert path.with_suffix(".json.bak").exists()
    backup = json.loads(path.with_suffix(".json.bak").read_text(encoding="utf-8"))
    assert "config_version" not in backup
    assert AppConfig.load(path).state.max_rounds == 7


def test_future_config_version_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    data = AppConfig.defaults().to_dict()
    data["config_version"] = CONFIG_VERSION + 1
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ConfigError, match="高于当前程序支持"):
        AppConfig.load(path)


def test_defaults_validate_against_generated_schema() -> None:
    schema = build_config_schema()
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(AppConfig.defaults().to_dict())
