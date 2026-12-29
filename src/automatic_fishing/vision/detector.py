"""将原始截图转换为统一的 Observation。"""

from __future__ import annotations

import cv2
import numpy as np

from ..config import VisionConfig
from ..models import Detection, Observation, Rect
from .color import detect_hsv_component
from .outcomes import TemplateOutcomeClassifier


class FishVisionDetector:
    """OpenCV HSV 识别器。

    输入约定为 OpenCV BGR `numpy.ndarray`；输出矩形始终换算回原始截图坐标，
    因此缩放识别不会影响点击坐标。
    """

    def __init__(self, config: VisionConfig) -> None:
        self.config = config

    def detect(
        self,
        image_bgr: np.ndarray,
        frame_id: int,
        timestamp: float,
        outcome_classifier: TemplateOutcomeClassifier | None = None,
    ) -> Observation:
        if image_bgr is None or image_bgr.size == 0 or image_bgr.ndim != 3:
            raise ValueError("截图必须是非空的 BGR 三通道图像")
        original_h, original_w = image_bgr.shape[:2]
        if self.config.resize_to_target and (
            original_w != self.config.target_width or original_h != self.config.target_height
        ):
            work = cv2.resize(
                image_bgr,
                (self.config.target_width, self.config.target_height),
                interpolation=cv2.INTER_AREA,
            )
        else:
            work = image_bgr
        work_h, work_w = work.shape[:2]
        scale_x = original_w / float(work_w)
        scale_y = original_h / float(work_h)
        hsv = cv2.cvtColor(work, cv2.COLOR_BGR2HSV)

        components: dict[str, Detection | None] = {}
        for name in (
            "fish_float",
            "purple_button",
            "red_marker",
            "yellow_zone",
            "next_button",
            "dismiss_button",
        ):
            if name not in self.config.components:
                components[name] = None
                continue
            component = detect_hsv_component(
                hsv,
                name,
                self.config.components[name],
            )
            components[name] = _map_to_original(component, scale_x, scale_y)

        outcome = None
        if outcome_classifier is not None:
            outcome = outcome_classifier.classify(image_bgr)
            if outcome is not None and (
                outcome.rect.x < 0
                or outcome.rect.y < 0
                or outcome.rect.x + outcome.rect.w > original_w
                or outcome.rect.y + outcome.rect.h > original_h
            ):
                outcome = None
        return Observation(
            frame_id=frame_id,
            timestamp=timestamp,
            width=original_w,
            height=original_h,
            fish_float=components["fish_float"],
            purple_button=components["purple_button"],
            red_marker=components["red_marker"],
            yellow_zone=components["yellow_zone"],
            next_button=components["next_button"],
            dismiss_button=components["dismiss_button"],
            outcome=outcome,
        )


def _map_to_original(
    detection: Detection | None,
    scale_x: float,
    scale_y: float,
) -> Detection | None:
    if detection is None:
        return None
    rect = detection.rect
    x0 = round(rect.x * scale_x)
    y0 = round(rect.y * scale_y)
    x1 = round((rect.x + rect.w) * scale_x)
    y1 = round((rect.y + rect.h) * scale_y)
    return Detection(
        kind=detection.kind,
        rect=Rect(x0, y0, max(1, x1 - x0), max(1, y1 - y0)),
        confidence=detection.confidence,
        area_ratio=detection.area_ratio,
    )
