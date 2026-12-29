"""配置 JSON Schema 生成。"""

from __future__ import annotations

from typing import Any

from .config import CONFIG_VERSION

_ROI = {
    "type": "array",
    "prefixItems": [{"type": "number", "minimum": 0, "maximum": 1} for _ in range(4)],
    "minItems": 4,
    "maxItems": 4,
}

_HSV_PAIR = {
    "type": "array",
    "prefixItems": [
        {
            "type": "array",
            "prefixItems": [{"type": "integer"} for _ in range(3)],
            "minItems": 3,
            "maxItems": 3,
        },
        {
            "type": "array",
            "prefixItems": [{"type": "integer"} for _ in range(3)],
            "minItems": 3,
            "maxItems": 3,
        },
    ],
    "minItems": 2,
    "maxItems": 2,
}

_COMPONENT = {
    "type": "object",
    "required": ["hsv_ranges", "roi"],
    "additionalProperties": False,
    "properties": {
        "hsv_ranges": {"type": "array", "minItems": 1, "items": _HSV_PAIR},
        "roi": _ROI,
        "min_area_ratio": {"type": "number", "minimum": 0, "maximum": 1},
        "max_area_ratio": {"type": "number", "minimum": 0, "maximum": 1},
        "min_confidence": {"type": "number", "minimum": 0, "maximum": 1},
        "morph_kernel": {"type": "integer", "enum": [1, 3, 5, 7]},
        "merge_gap_px": {"type": "integer", "minimum": 0, "maximum": 200},
        "close_width": {"type": "integer", "minimum": 0, "maximum": 200},
        "close_height": {"type": "integer", "minimum": 0, "maximum": 31},
        "prefer_largest": {"type": "boolean"},
    },
}


def build_config_schema() -> dict[str, Any]:
    """返回与当前 AppConfig 字段一致、可供 IDE/CI 使用的 Schema。"""

    scoring = {"type": "number", "minimum": 0, "maximum": 1}
    nonnegative_int = {"type": "integer", "minimum": 0}
    positive_int = {"type": "integer", "minimum": 1}
    nonnegative_number = {"type": "number", "minimum": 0}
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Automatic Fishing 配置",
        "type": "object",
        "additionalProperties": False,
        "required": [
            "config_version",
            "device",
            "vision",
            "state",
            "outcome",
            "ocr",
            "safety",
            "diagnostics",
        ],
        "properties": {
            "config_version": {"const": CONFIG_VERSION},
            "device": {
                "type": "object",
                "additionalProperties": False,
                "required": ["adb_path", "address", "auto_connect_addresses"],
                "properties": {
                    "adb_path": {"type": "string"},
                    "address": {"type": "string", "minLength": 1},
                    "auto_connect_addresses": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1},
                    },
                },
            },
            "vision": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "target_width",
                    "target_height",
                    "resize_to_target",
                    "calibrated",
                    "zone_tolerance_px",
                    "components",
                ],
                "properties": {
                    "target_width": positive_int,
                    "target_height": positive_int,
                    "resize_to_target": {"type": "boolean"},
                    "calibrated": {"type": "boolean"},
                    "zone_tolerance_px": nonnegative_int,
                    "components": {
                        "type": "object",
                        "required": [
                            "fish_float",
                            "purple_button",
                            "red_marker",
                            "yellow_zone",
                        ],
                        "additionalProperties": _COMPONENT,
                    },
                },
            },
            "state": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "auto_start_from_lobby",
                    "frame_interval_ms",
                    "click_arrival_lead_ms",
                    "velocity_ewma_alpha",
                    "max_marker_velocity_px_s",
                    "marker_safe_margin_px",
                    "marker_hit_cooldown_ms",
                    "marker_confirm_frames",
                    "scene_loss_grace_frames",
                    "click_cooldown_ms",
                    "post_click_settle_ms",
                    "outcome_timeout_ms",
                    "next_round_delay_ms",
                    "next_scene_confirm_frames",
                    "max_rounds",
                ],
                "properties": {
                    "auto_start_from_lobby": {"type": "boolean"},
                    "frame_interval_ms": {"type": "integer", "minimum": 10},
                    "click_arrival_lead_ms": {"type": "integer", "minimum": 0, "maximum": 500},
                    "velocity_ewma_alpha": {"type": "number", "minimum": 0.05, "maximum": 1},
                    "max_marker_velocity_px_s": {"type": "number", "minimum": 50, "maximum": 5000},
                    "marker_safe_margin_px": {"type": "integer", "minimum": 0, "maximum": 80},
                    "marker_hit_cooldown_ms": {"type": "integer", "minimum": 0, "maximum": 5000},
                    "marker_confirm_frames": positive_int,
                    "scene_loss_grace_frames": positive_int,
                    "click_cooldown_ms": nonnegative_int,
                    "post_click_settle_ms": nonnegative_int,
                    "outcome_timeout_ms": positive_int,
                    "next_round_delay_ms": nonnegative_int,
                    "next_scene_confirm_frames": positive_int,
                    "max_rounds": nonnegative_int,
                },
            },
            "outcome": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "enabled",
                    "threshold",
                    "class_margin",
                    "roi",
                    "success_dir",
                    "failure_dir",
                ],
                "properties": {
                    "enabled": {"type": "boolean"},
                    "threshold": scoring,
                    "class_margin": scoring,
                    "roi": _ROI,
                    "success_dir": {"type": "string", "minLength": 1},
                    "failure_dir": {"type": "string", "minLength": 1},
                },
            },
            "ocr": {
                "type": "object",
                "additionalProperties": False,
                "required": ["enabled", "model", "threshold", "sample_every_n_frames"],
                "properties": {
                    "enabled": {"type": "boolean"},
                    "model": {"type": "string", "pattern": "^[^/\\\\]+$"},
                    "threshold": scoring,
                    "sample_every_n_frames": positive_int,
                },
            },
            "safety": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "max_session_seconds",
                    "max_consecutive_unknown",
                    "max_click_failures",
                    "max_no_progress_seconds",
                ],
                "properties": {
                    "max_session_seconds": nonnegative_number,
                    "max_consecutive_unknown": nonnegative_int,
                    "max_click_failures": nonnegative_int,
                    "max_no_progress_seconds": nonnegative_number,
                },
            },
            "diagnostics": {
                "type": "object",
                "additionalProperties": False,
                "required": [
                    "enabled",
                    "ring_frames",
                    "save_on_unknown",
                    "save_on_click_failed",
                    "save_on_safety_stop",
                    "mask_rois",
                ],
                "properties": {
                    "enabled": {"type": "boolean"},
                    "ring_frames": {"type": "integer", "minimum": 1, "maximum": 120},
                    "save_on_unknown": {"type": "boolean"},
                    "save_on_click_failed": {"type": "boolean"},
                    "save_on_safety_stop": {"type": "boolean"},
                    "mask_rois": {"type": "array", "items": _ROI},
                },
            },
        },
    }
