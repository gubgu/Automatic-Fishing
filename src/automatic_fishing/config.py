"""配置模型、默认值与校验。"""

from __future__ import annotations

import json
import shutil
from copy import deepcopy
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

CONFIG_VERSION = 2


class ConfigError(ValueError):
    """配置文件内容不合法。"""


@dataclass(slots=True)
class DeviceConfig:
    adb_path: str = ""
    address: str = "127.0.0.1:7555"
    auto_connect_addresses: list[str] = field(
        default_factory=lambda: [
            "127.0.0.1:7555",
            "127.0.0.1:16384",
            "127.0.0.1:16416",
            "127.0.0.1:5555",
        ]
    )


@dataclass(slots=True)
class ComponentSpec:
    """一种 HSV 目标的识别参数。"""

    hsv_ranges: list[list[list[int]]]
    roi: list[float] = field(default_factory=lambda: [0.0, 0.0, 1.0, 1.0])
    min_area_ratio: float = 0.00005
    max_area_ratio: float = 0.25
    min_confidence: float = 0.42
    morph_kernel: int = 3
    merge_gap_px: int = 0
    close_width: int = 0
    close_height: int = 0
    prefer_largest: bool = False


@dataclass(slots=True)
class VisionConfig:
    target_width: int = 720
    target_height: int = 1280
    resize_to_target: bool = True
    # 默认只观察不点击；用户用真实画面确认预览后才显式开启。
    calibrated: bool = False
    zone_tolerance_px: int = 0
    components: dict[str, ComponentSpec] = field(default_factory=dict)


@dataclass(slots=True)
class StateConfig:
    auto_start_from_lobby: bool = True
    frame_interval_ms: int = 80
    click_arrival_lead_ms: int = 80
    velocity_ewma_alpha: float = 0.7
    max_marker_velocity_px_s: float = 700.0
    marker_safe_margin_px: int = 15
    marker_hit_cooldown_ms: int = 550
    marker_confirm_frames: int = 1
    scene_loss_grace_frames: int = 8
    click_cooldown_ms: int = 900
    post_click_settle_ms: int = 250
    outcome_timeout_ms: int = 4500
    next_round_delay_ms: int = 700
    next_scene_confirm_frames: int = 2
    max_rounds: int = 0


@dataclass(slots=True)
class OutcomeConfig:
    enabled: bool = True
    threshold: float = 0.86
    class_margin: float = 0.06
    roi: list[float] = field(default_factory=lambda: [0.0, 0.0, 1.0, 1.0])
    success_dir: str = "success"
    failure_dir: str = "failure"


@dataclass(slots=True)
class OCRConfig:
    enabled: bool = True
    model: str = "ppocr_v4_zh_cn"
    threshold: float = 0.35
    sample_every_n_frames: int = 4


@dataclass(slots=True)
class SafetyConfig:
    max_session_seconds: float = 1800.0
    max_consecutive_unknown: int = 3
    max_click_failures: int = 3
    max_no_progress_seconds: float = 120.0


@dataclass(slots=True)
class DiagnosticsConfig:
    enabled: bool = True
    ring_frames: int = 16
    save_on_unknown: bool = True
    save_on_click_failed: bool = True
    save_on_safety_stop: bool = True
    mask_rois: list[list[float]] = field(
        default_factory=lambda: [
            [0.0, 0.34, 0.32, 0.20],
            [0.58, 0.34, 0.42, 0.22],
        ]
    )


@dataclass(slots=True)
class AppConfig:
    config_version: int = CONFIG_VERSION
    device: DeviceConfig = field(default_factory=DeviceConfig)
    vision: VisionConfig = field(default_factory=VisionConfig)
    state: StateConfig = field(default_factory=StateConfig)
    outcome: OutcomeConfig = field(default_factory=OutcomeConfig)
    ocr: OCRConfig = field(default_factory=OCRConfig)
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    diagnostics: DiagnosticsConfig = field(default_factory=DiagnosticsConfig)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def defaults(cls) -> AppConfig:
        components = {
            # 实机大厅→等待→判定→结果被动样本用来收紧负样本；仍需人工确认后开启点击。
            "fish_float": ComponentSpec(
                hsv_ranges=[
                    [[0, 130, 90], [8, 255, 255]],
                    [[176, 130, 90], [179, 255, 255]],
                ],
                roi=[0.25, 0.42, 0.50, 0.30],
                min_area_ratio=0.0002,
                max_area_ratio=0.003,
                min_confidence=0.42,
                morph_kernel=3,
            ),
            "purple_button": ComponentSpec(
                hsv_ranges=[[[122, 70, 80], [158, 255, 255]]],
                roi=[0.30, 0.72, 0.35, 0.28],
                min_area_ratio=0.012,
                max_area_ratio=0.06,
                min_confidence=0.45,
                morph_kernel=5,
                prefer_largest=True,
            ),
            "red_marker": ComponentSpec(
                hsv_ranges=[
                    [[0, 130, 110], [9, 255, 255]],
                    [[176, 130, 110], [179, 255, 255]],
                ],
                roi=[0.12, 0.63, 0.64, 0.09],
                min_area_ratio=0.000025,
                max_area_ratio=0.035,
                min_confidence=0.40,
                morph_kernel=3,
            ),
            "yellow_zone": ComponentSpec(
                hsv_ranges=[[[24, 90, 130], [38, 255, 255]]],
                roi=[0.20, 0.64, 0.58, 0.07],
                min_area_ratio=0.0022,
                max_area_ratio=0.10,
                min_confidence=0.38,
                morph_kernel=5,
                # 红色鱼形标记会把黄色条截成两段，合并同色近邻后再计算完整矩形。
                merge_gap_px=48,
                # 横向闭运算跨越命中水花/红标记造成的空隙，恢复完整黄色目标条。
                close_width=81,
                close_height=3,
            ),
            "next_button": ComponentSpec(
                # 大厅绿色下一轮按钮与奖励页偏黄绿的“开心收下”按钮都属于继续入口。
                hsv_ranges=[[[40, 110, 110], [85, 255, 255]]],
                roi=[0.20, 0.68, 0.60, 0.32],
                min_area_ratio=0.015,
                max_area_ratio=0.08,
                min_confidence=0.45,
                morph_kernel=5,
                prefer_largest=True,
            ),
            "dismiss_button": ComponentSpec(
                # 结算/奖励遮罩底部的白色“×”，仅在已确认结果后作为继续入口。
                # 结算遮罩会把“×”压暗到 V≈66，因此同时接受低饱和灰色。
                hsv_ranges=[[[0, 0, 55], [179, 80, 255]]],
                roi=[0.42, 0.94, 0.16, 0.055],
                min_area_ratio=0.00005,
                max_area_ratio=0.003,
                min_confidence=0.40,
                morph_kernel=3,
            ),
        }
        return cls(vision=VisionConfig(components=components))

    @classmethod
    def load(cls, path: Path | None = None) -> AppConfig:
        cfg = cls.defaults()
        if path is None or not path.exists():
            return cfg
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ConfigError(f"无法读取配置 {path}: {exc}") from exc
        if not isinstance(raw, dict):
            raise ConfigError("配置文件顶层必须是 JSON 对象")
        raw, _source_version = _migrate_config(raw)
        merged = _deep_merge(cfg.to_dict(), raw)
        cfg = cls.from_dict(merged)
        cfg.validate()
        return cfg

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppConfig:
        try:
            vision_raw = data.get("vision", {})
            components_raw = vision_raw.get("components", {})
            components = {name: ComponentSpec(**spec) for name, spec in components_raw.items()}
            vision_data = {k: v for k, v in vision_raw.items() if k != "components"}
            return cls(
                config_version=int(data.get("config_version", CONFIG_VERSION)),
                device=DeviceConfig(**data.get("device", {})),
                vision=VisionConfig(**vision_data, components=components),
                state=StateConfig(**data.get("state", {})),
                outcome=OutcomeConfig(**data.get("outcome", {})),
                ocr=OCRConfig(**data.get("ocr", {})),
                safety=SafetyConfig(**data.get("safety", {})),
                diagnostics=DiagnosticsConfig(**data.get("diagnostics", {})),
            )
        except (TypeError, ValueError) as exc:
            raise ConfigError(f"配置字段类型错误: {exc}") from exc

    def save(self, path: Path, *, backup: bool = True) -> None:
        self.validate()
        path.parent.mkdir(parents=True, exist_ok=True)
        rendered = json.dumps(self.to_dict(), ensure_ascii=False, indent=2) + "\n"
        if backup and path.exists():
            old = path.read_text(encoding="utf-8", errors="replace")
            if old != rendered:
                shutil.copy2(path, path.with_suffix(path.suffix + ".bak"))
        temporary = path.with_suffix(path.suffix + ".tmp")
        temporary.write_text(rendered, encoding="utf-8")
        temporary.replace(path)

    def validate(self) -> None:
        if self.config_version != CONFIG_VERSION:
            raise ConfigError(f"config_version={self.config_version} 与程序支持的 {CONFIG_VERSION} 不一致")
        required = {"fish_float", "purple_button", "red_marker", "yellow_zone"}
        missing = required - self.vision.components.keys()
        if missing:
            raise ConfigError(f"缺少识别配置: {', '.join(sorted(missing))}")
        for name, spec in self.vision.components.items():
            if len(spec.roi) != 4 or any(not 0.0 <= v <= 1.0 for v in spec.roi):
                raise ConfigError(f"{name}.roi 必须是 0~1 范围内的 [x,y,w,h]")
            if spec.roi[0] + spec.roi[2] > 1.00001 or spec.roi[1] + spec.roi[3] > 1.00001:
                raise ConfigError(f"{name}.roi 超出图像范围")
            if not 0 <= spec.min_area_ratio <= spec.max_area_ratio <= 1:
                raise ConfigError(f"{name} 的面积比例范围不合法")
            if not 0 <= spec.min_confidence <= 1:
                raise ConfigError(f"{name}.min_confidence 必须在 0~1")
            if spec.morph_kernel not in (1, 3, 5, 7):
                raise ConfigError(f"{name}.morph_kernel 只能是 1/3/5/7")
            if not 0 <= spec.merge_gap_px <= 200:
                raise ConfigError(f"{name}.merge_gap_px 必须在 0~200")
            if not (0 <= spec.close_width <= 200 and 0 <= spec.close_height <= 31):
                raise ConfigError(f"{name} 的 close_width/close_height 超出范围")
            if bool(spec.close_width) != bool(spec.close_height):
                raise ConfigError(f"{name} 的 close_width/close_height 必须同时为 0 或同时大于 0")
            if not spec.hsv_ranges:
                raise ConfigError(f"{name}.hsv_ranges 不能为空")
            for pair in spec.hsv_ranges:
                if len(pair) != 2 or len(pair[0]) != 3 or len(pair[1]) != 3:
                    raise ConfigError(f"{name} 的 HSV 范围必须写成 [[低H,低S,低V],[高H,高S,高V]]")
                for low, high in zip(pair[0], pair[1], strict=True):
                    if low > high:
                        raise ConfigError(f"{name} 的 HSV 下界不能大于上界")
        if self.vision.target_width <= 0 or self.vision.target_height <= 0:
            raise ConfigError("目标分辨率必须为正数")
        if not 0 <= self.outcome.threshold <= 1 or not 0 <= self.outcome.class_margin <= 1:
            raise ConfigError("结果模板阈值/间隔必须在 0~1")
        if not self.ocr.model or "/" in self.ocr.model or "\\" in self.ocr.model:
            raise ConfigError("ocr.model 必须是 model/ocr 下的单级目录名")
        if not 0 <= self.ocr.threshold <= 1:
            raise ConfigError("ocr.threshold 必须在 0~1")
        if self.ocr.sample_every_n_frames < 1:
            raise ConfigError("ocr.sample_every_n_frames 必须大于等于 1")
        if self.state.frame_interval_ms < 10:
            raise ConfigError("frame_interval_ms 不能小于 10")
        if not 0 <= self.state.click_arrival_lead_ms <= 500:
            raise ConfigError("click_arrival_lead_ms 必须在 0~500")
        if not 0 <= self.state.marker_hit_cooldown_ms <= 5000:
            raise ConfigError("marker_hit_cooldown_ms 必须在 0~5000")
        if not 0.05 <= self.state.velocity_ewma_alpha <= 1:
            raise ConfigError("velocity_ewma_alpha 必须在 0.05~1")
        if not 50 <= self.state.max_marker_velocity_px_s <= 5000:
            raise ConfigError("max_marker_velocity_px_s 必须在 50~5000")
        if not 0 <= self.state.marker_safe_margin_px <= 80:
            raise ConfigError("marker_safe_margin_px 必须在 0~80")
        for field_name in (
            "marker_confirm_frames",
            "scene_loss_grace_frames",
            "next_scene_confirm_frames",
        ):
            if getattr(self.state, field_name) < 1:
                raise ConfigError(f"{field_name} 必须大于等于 1")
        if self.state.max_rounds < 0:
            raise ConfigError("max_rounds 不能为负数（0 表示无限）")
        if self.safety.max_session_seconds < 0:
            raise ConfigError("max_session_seconds 不能为负数（0 表示不限）")
        if self.safety.max_consecutive_unknown < 0:
            raise ConfigError("max_consecutive_unknown 不能为负数（0 表示不限）")
        if self.safety.max_click_failures < 0:
            raise ConfigError("max_click_failures 不能为负数（0 表示不限）")
        if self.safety.max_no_progress_seconds < 0:
            raise ConfigError("max_no_progress_seconds 不能为负数（0 表示不限）")
        if self.diagnostics.ring_frames < 1 or self.diagnostics.ring_frames > 120:
            raise ConfigError("diagnostics.ring_frames 必须在 1~120")
        for roi in self.diagnostics.mask_rois:
            if len(roi) != 4 or any(not 0 <= value <= 1 for value in roi):
                raise ConfigError("diagnostics.mask_rois 每项必须是 0~1 的 [x,y,w,h]")


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def _migrate_config(raw: dict[str, Any]) -> tuple[dict[str, Any], int]:
    data = deepcopy(raw)
    source_version = data.get("config_version", 1)
    if not isinstance(source_version, int) or source_version < 1:
        raise ConfigError("config_version 必须是正整数")
    if source_version > CONFIG_VERSION:
        raise ConfigError(f"配置版本 {source_version} 高于当前程序支持的 {CONFIG_VERSION}，拒绝加载")
    # v1 -> v2：字段全部可安全补齐；新增控制律、安全预算和诊断配置。
    if source_version < 2:
        data["config_version"] = 2
    return data, source_version
