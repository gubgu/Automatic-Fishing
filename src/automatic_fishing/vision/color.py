"""HSV 颜色分割、近邻合并与候选目标打分。"""

from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from ..config import ComponentSpec
from ..models import Detection, Rect


@dataclass(slots=True)
class _RawComponent:
    area: float
    x: int
    y: int
    w: int
    h: int
    color_strength: float

    @property
    def right(self) -> int:
        return self.x + self.w

    @property
    def bottom(self) -> int:
        return self.y + self.h


def hsv_mask(hsv: np.ndarray, spec: ComponentSpec) -> np.ndarray:
    """把多个 HSV 区间合成一张二值掩码。红色跨越 H=0 时由两个区间表示。"""

    mask = np.zeros(hsv.shape[:2], dtype=np.uint8)
    for lower, upper in spec.hsv_ranges:
        low = np.array(lower, dtype=np.uint8)
        high = np.array(upper, dtype=np.uint8)
        mask = cv2.bitwise_or(mask, cv2.inRange(hsv, low, high))
    if spec.morph_kernel > 1:
        kernel = np.ones((spec.morph_kernel, spec.morph_kernel), dtype=np.uint8)
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    if spec.close_width > 0 and spec.close_height > 0:
        horizontal_kernel = np.ones(
            (spec.close_height, spec.close_width),
            dtype=np.uint8,
        )
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, horizontal_kernel)
    return mask


def detect_hsv_component(
    hsv: np.ndarray,
    kind: str,
    spec: ComponentSpec,
) -> Detection | None:
    """在一帧 HSV 图像中检测指定颜色的最佳目标。

    当目标被另一种颜色遮挡时（例如红标记穿过黄色条），`merge_gap_px` 会把同一行、
    间距较小的同色轮廓合成一个框。confidence 综合填充率、面积位置与颜色强度。
    """

    height, width = hsv.shape[:2]
    frame_area = float(width * height)
    rx, ry, rw, rh = _roi_pixels(spec.roi, width, height)
    if rw <= 0 or rh <= 0:
        return None

    roi_hsv = hsv[ry : ry + rh, rx : rx + rw]
    mask = hsv_mask(roi_hsv, spec)
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    raw_components: list[_RawComponent] = []
    for contour in contours:
        contour_area = float(cv2.contourArea(contour))
        if contour_area <= 1.0:
            continue
        x, y, w, h = cv2.boundingRect(contour)
        if w <= 0 or h <= 0:
            continue
        box_mask = mask[y : y + h, x : x + w]
        pixels = roi_hsv[y : y + h, x : x + w][box_mask > 0]
        if pixels.size == 0:
            color_strength = 0.0
        else:
            mean_hsv = pixels.mean(axis=0)
            color_strength = float(np.clip((mean_hsv[1] / 255.0) * 0.65 + (mean_hsv[2] / 255.0) * 0.35, 0, 1))
        raw_components.append(
            _RawComponent(
                area=contour_area,
                x=x,
                y=y,
                w=w,
                h=h,
                color_strength=color_strength,
            )
        )

    if spec.merge_gap_px > 0:
        raw_components = _merge_nearby(raw_components, spec.merge_gap_px)

    candidates: list[Detection] = []
    for component in raw_components:
        area_ratio = component.area / frame_area
        if not spec.min_area_ratio <= area_ratio <= spec.max_area_ratio:
            continue
        bbox_area = float(component.w * component.h)
        fill_ratio = min(1.0, component.area / max(bbox_area, 1.0))
        span = max(spec.max_area_ratio / max(spec.min_area_ratio, 1e-9), 1.0)
        if span > 1.0:
            normalized = math.log(max(area_ratio, 1e-9) / max(spec.min_area_ratio, 1e-9))
            normalized /= math.log(span)
            area_score = 0.75 + 0.25 * float(np.clip(1.0 - abs(normalized - 0.5) * 2.0, 0, 1))
        else:
            area_score = 1.0
        confidence = float(
            np.clip(
                0.42 * fill_ratio + 0.18 * area_score + 0.40 * component.color_strength,
                0,
                1,
            )
        )
        if confidence < spec.min_confidence:
            continue
        candidates.append(
            Detection(
                kind=kind,
                rect=Rect(rx + component.x, ry + component.y, component.w, component.h),
                confidence=confidence,
                area_ratio=area_ratio,
            )
        )

    if not candidates:
        return None
    if spec.prefer_largest:
        return max(candidates, key=lambda item: (item.rect.area, item.confidence))
    return max(candidates, key=lambda item: (item.confidence, item.rect.area))


def _merge_nearby(
    components: list[_RawComponent],
    gap_px: int,
) -> list[_RawComponent]:
    """合并在同一水平带、间隔不超过 gap_px 的同色轮廓。"""

    merged = list(components)
    changed = True
    while changed:
        changed = False
        for left_index in range(len(merged)):
            left = merged[left_index]
            for right_index in range(left_index + 1, len(merged)):
                right = merged[right_index]
                vertical_overlap = min(left.bottom, right.bottom) - max(left.y, right.y)
                if vertical_overlap < min(left.h, right.h) * 0.5:
                    continue
                horizontal_gap = max(left.x - right.right, right.x - left.right, 0)
                if horizontal_gap > gap_px:
                    continue
                x0 = min(left.x, right.x)
                y0 = min(left.y, right.y)
                x1 = max(left.right, right.right)
                y1 = max(left.bottom, right.bottom)
                total_area = left.area + right.area
                color_strength = (left.color_strength * left.area + right.color_strength * right.area) / max(
                    total_area, 1.0
                )
                union = _RawComponent(
                    area=total_area,
                    x=x0,
                    y=y0,
                    w=x1 - x0,
                    h=y1 - y0,
                    color_strength=color_strength,
                )
                merged[left_index] = union
                merged.pop(right_index)
                changed = True
                break
            if changed:
                break
    return merged


def _roi_pixels(roi: list[float], width: int, height: int) -> tuple[int, int, int, int]:
    x = round(roi[0] * width)
    y = round(roi[1] * height)
    w = round(roi[2] * width)
    h = round(roi[3] * height)
    x = max(0, min(x, width - 1))
    y = max(0, min(y, height - 1))
    w = max(0, min(w, width - x))
    h = max(0, min(h, height - y))
    return x, y, w, h
