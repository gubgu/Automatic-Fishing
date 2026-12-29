from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import pytest

from automatic_fishing.config import AppConfig
from automatic_fishing.models import Detection, Observation, OCRSignals, Rect
from automatic_fishing.paths import AppPaths

WIDTH = 720
HEIGHT = 1280
_DEFAULT_ZONE = Rect(290, 710, 140, 100)


def _hsv_bgr(h: int, s: int, v: int) -> tuple[int, int, int]:
    pixel = np.uint8([[[h, s, v]]])
    bgr = cv2.cvtColor(pixel, cv2.COLOR_HSV2BGR)[0, 0]
    return int(bgr[0]), int(bgr[1]), int(bgr[2])


BLACK = (20, 20, 20)
PURPLE = _hsv_bgr(138, 235, 230)
RED = _hsv_bgr(2, 255, 235)
YELLOW = _hsv_bgr(28, 225, 235)
CYAN = _hsv_bgr(100, 220, 220)
GREEN = _hsv_bgr(65, 220, 220)


def make_observation(
    *,
    frame_id: int = 1,
    marker_center: tuple[int, int] = (360, 760),
    zone: Rect | None = _DEFAULT_ZONE,
    marker: Detection | bool | None = True,
    button: Detection | bool | None = True,
    next_button: Detection | None = None,
    dismiss_button: Detection | None = None,
    ocr: OCRSignals | None = None,
    outcome=None,
    width: int = WIDTH,
    height: int = HEIGHT,
) -> Observation:
    if isinstance(marker, bool):
        marker_detection = (
            Detection(
                "red_marker",
                Rect(marker_center[0] - 10, marker_center[1] - 10, 20, 20),
                0.95,
                0.001,
            )
            if marker
            else None
        )
    else:
        marker_detection = marker
    if isinstance(button, bool):
        button_detection = (
            Detection("purple_button", Rect(270, 970, 180, 170), 0.96, 0.033) if button else None
        )
    else:
        button_detection = button
    zone_detection = Detection("yellow_zone", zone, 0.94, 0.02) if zone is not None else None
    return Observation(
        frame_id=frame_id,
        timestamp=frame_id * 0.1,
        width=width,
        height=height,
        red_marker=marker_detection,
        yellow_zone=zone_detection,
        purple_button=button_detection,
        next_button=next_button,
        dismiss_button=dismiss_button,
        ocr=ocr or OCRSignals(),
        outcome=outcome,
    )


class SyntheticGame:
    def __init__(self) -> None:
        self._success_icon = _make_outcome_icon("success")
        self._failure_icon = _make_outcome_icon("failure")

    def frame(
        self,
        *,
        marker: str = "inside",
        button: bool = True,
        gauge: bool = True,
        fish_float: bool = True,
    ) -> np.ndarray:
        image = np.full((HEIGHT, WIDTH, 3), BLACK, dtype=np.uint8)
        if fish_float:
            cv2.ellipse(image, (360, 620), (24, 36), 0, 0, 360, RED, -1)
        if gauge:
            cv2.rectangle(image, (300, 835), (440, 885), YELLOW, -1)
            if marker != "prompt":
                center = (370, 860) if marker == "inside" else (220, 860)
                # 红标记贯穿整条黄区，确保测试覆盖“遮挡后两段同色区域合并”的路径。
                cv2.ellipse(image, center, (14, 30), 0, 0, 360, RED, -1)
        if button:
            cv2.rectangle(image, (270, 970), (450, 1140), PURPLE, -1)
        return image

    def result_frame(self, label: str, *, button: bool = True) -> np.ndarray:
        image = np.full((HEIGHT, WIDTH, 3), BLACK, dtype=np.uint8)
        icon = self._success_icon if label == "success" else self._failure_icon
        ih, iw = icon.shape[:2]
        y, x = 70, 70
        image[y : y + ih, x : x + iw] = icon
        if button:
            cv2.rectangle(image, (262, 956), (459, 1128), GREEN, -1)
        cv2.line(image, (345, 1223), (375, 1253), (245, 245, 245), 5)
        cv2.line(image, (375, 1223), (345, 1253), (245, 245, 245), 5)
        return image


def _make_outcome_icon(label: str) -> np.ndarray:
    icon = np.full((54, 54, 3), 8, dtype=np.uint8)
    gray = 245
    if label == "success":
        cv2.line(icon, (10, 29), (23, 42), gray, 7)
        cv2.line(icon, (23, 42), (45, 12), gray, 7)
    else:
        cv2.line(icon, (10, 10), (44, 44), gray, 7)
        cv2.line(icon, (44, 10), (10, 44), gray, 7)
    return icon


@pytest.fixture
def game() -> SyntheticGame:
    return SyntheticGame()


@pytest.fixture
def default_config() -> AppConfig:
    return AppConfig.defaults()


@pytest.fixture
def template_paths(tmp_path: Path, game: SyntheticGame) -> Path:
    root = tmp_path / "templates"
    for label in ("success", "failure"):
        directory = root / label
        directory.mkdir(parents=True)
        icon = game._success_icon if label == "success" else game._failure_icon
        # cv2.imencode 可可靠处理 Windows 临时目录中的 Unicode 路径。
        ok, encoded = cv2.imencode(".png", icon)
        assert ok
        encoded.tofile(directory / f"{label}.png")
    return root


def make_paths(root: Path, templates: Path | None = None) -> AppPaths:
    template_dir = templates or (root / "templates")
    bundle = Path(__file__).resolve().parents[1] / ("src/automatic_fishing/resources/maa_bundle")
    return AppPaths(
        project_dir=root,
        packaged_resource_dir=bundle.parent,
        config_file=root / "config.json",
        writable_config_file=root / "config.json",
        templates_dir=template_dir,
        logs_dir=root / "logs",
        samples_dir=root / "samples",
    )


def fast_config(config: AppConfig) -> AppConfig:
    result = replace(config)
    result.vision = replace(config.vision, calibrated=True)
    result.state = replace(
        config.state,
        frame_interval_ms=10,
        marker_confirm_frames=1,
        click_cooldown_ms=0,
        post_click_settle_ms=0,
        outcome_timeout_ms=200,
        next_round_delay_ms=0,
        next_scene_confirm_frames=1,
    )
    return result
