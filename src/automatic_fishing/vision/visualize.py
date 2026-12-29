"""生成供 GUI 显示的识别预览图。"""

from __future__ import annotations

import cv2
import numpy as np

from ..models import FramePacket, Outcome

_COLORS = {
    "fish_float": (255, 220, 0),
    "purple_button": (255, 80, 220),
    "red_marker": (40, 40, 255),
    "yellow_zone": (0, 220, 255),
    "next_button": (60, 230, 80),
    "dismiss_button": (230, 230, 230),
}


def annotate_frame(
    image_bgr: np.ndarray,
    packet_without_preview: FramePacket | None = None,
) -> np.ndarray:
    """返回带检测框和状态栏的副本。标签使用 ASCII，避免 OpenCV 中文乱码。"""

    if packet_without_preview is None:
        return image_bgr.copy()
    preview = image_bgr.copy()
    obs = packet_without_preview.observation
    for detection in (
        obs.fish_float,
        obs.yellow_zone,
        obs.red_marker,
        obs.purple_button,
        obs.next_button,
        obs.dismiss_button,
    ):
        if detection is None:
            continue
        color = _COLORS[detection.kind]
        r = detection.rect
        cv2.rectangle(preview, (r.x, r.y), (r.x + r.w, r.y + r.h), color, 2)
        label = f"{detection.kind} {detection.confidence:.2f}"
        cv2.putText(
            preview,
            label,
            (r.x, max(16, r.y - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            color,
            1,
            cv2.LINE_AA,
        )
    if obs.red_marker is not None:
        cv2.circle(preview, obs.red_marker.center, 4, (255, 255, 255), -1)
    for reading in obs.ocr_readings:
        r = reading.rect
        cv2.rectangle(preview, (r.x, r.y), (r.x + r.w, r.y + r.h), (255, 210, 80), 1)
        cv2.putText(
            preview,
            f"OCR {reading.confidence:.2f}",
            (r.x, max(16, r.y - 4)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.4,
            (255, 210, 80),
            1,
            cv2.LINE_AA,
        )
    if obs.outcome is not None:
        color = (50, 220, 50) if obs.outcome.label is Outcome.SUCCESS else (40, 40, 255)
        r = obs.outcome.rect
        cv2.rectangle(preview, (r.x, r.y), (r.x + r.w, r.y + r.h), color, 2)
        cv2.putText(
            preview,
            f"outcome: {obs.outcome.label.value} {obs.outcome.confidence:.2f}",
            (r.x, max(16, r.y - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.45,
            color,
            1,
            cv2.LINE_AA,
        )
    decision = packet_without_preview.decision
    if decision.action is not None:
        x, y = decision.action.x, decision.action.y
        cv2.drawMarker(preview, (x, y), (0, 255, 0), cv2.MARKER_CROSS, 26, 3)
    stats = packet_without_preview.stats
    hud = f"{decision.phase.value} | OK {stats.success} FAIL {stats.failure} UNK {stats.unknown}"
    cv2.rectangle(preview, (0, 0), (preview.shape[1], 30), (20, 20, 20), -1)
    cv2.putText(
        preview,
        hud,
        (8, 21),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.56,
        (245, 245, 245),
        1,
        cv2.LINE_AA,
    )
    return preview
