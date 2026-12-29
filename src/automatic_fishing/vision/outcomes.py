"""成功/失败画面分类。

只有同时提供成功与失败模板时才启用判定，避免“只匹配到一方”造成虚假的统计。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from ..config import OutcomeConfig
from ..models import Outcome, OutcomeDetection, Rect, TemplateSummary

_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}


@dataclass(frozen=True, slots=True)
class _Template:
    label: Outcome
    name: str
    image: np.ndarray


class TemplateOutcomeClassifier:
    def __init__(
        self,
        templates_root: Path,
        config: OutcomeConfig,
    ) -> None:
        self.config = config
        self.templates_root = templates_root
        self._templates: list[_Template] = []
        self._summary = TemplateSummary()
        if config.enabled:
            success = self._load_dir(templates_root / config.success_dir, Outcome.SUCCESS)
            failure = self._load_dir(templates_root / config.failure_dir, Outcome.FAILURE)
            self._templates.extend(success)
            self._templates.extend(failure)
            self._summary = TemplateSummary(len(success), len(failure))

    @property
    def summary(self) -> TemplateSummary:
        return self._summary

    def classify(self, image_bgr: np.ndarray) -> OutcomeDetection | None:
        if not self._summary.ready or image_bgr.size == 0:
            return None
        gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
        height, width = gray.shape[:2]
        rx = round(self.config.roi[0] * width)
        ry = round(self.config.roi[1] * height)
        rw = round(self.config.roi[2] * width)
        rh = round(self.config.roi[3] * height)
        rx = max(0, min(rx, width - 1))
        ry = max(0, min(ry, height - 1))
        rw = max(1, min(rw, width - rx))
        rh = max(1, min(rh, height - ry))
        search = gray[ry : ry + rh, rx : rx + rw]

        best: dict[Outcome, tuple[float, Rect, str]] = {}
        for template in self._templates:
            template_gray = cv2.cvtColor(template.image, cv2.COLOR_BGR2GRAY)
            th, tw = template_gray.shape[:2]
            if th > search.shape[0] or tw > search.shape[1]:
                continue
            response = cv2.matchTemplate(search, template_gray, cv2.TM_SQDIFF_NORMED)
            min_value, _, min_location, _ = cv2.minMaxLoc(response)
            confidence = float(np.clip(1.0 - min_value, 0.0, 1.0))
            box = Rect(rx + min_location[0], ry + min_location[1], tw, th)
            current = best.get(template.label)
            if current is None or confidence > current[0]:
                best[template.label] = (confidence, box, template.name)

        success = best.get(Outcome.SUCCESS)
        failure = best.get(Outcome.FAILURE)
        if success is None or failure is None:
            return None
        if success[0] >= failure[0]:
            winner, runner_up, label = success, failure, Outcome.SUCCESS
        else:
            winner, runner_up, label = failure, success, Outcome.FAILURE
        if winner[0] < self.config.threshold:
            return None
        if winner[0] - runner_up[0] < self.config.class_margin:
            return None
        return OutcomeDetection(
            label=label,
            confidence=winner[0],
            rect=winner[1],
            template_name=winner[2],
        )

    def _load_dir(self, directory: Path, label: Outcome) -> list[_Template]:
        if not directory.is_dir():
            return []
        templates: list[_Template] = []
        for path in sorted(directory.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in _IMAGE_SUFFIXES:
                continue
            data = np.fromfile(path, dtype=np.uint8)
            image = cv2.imdecode(data, cv2.IMREAD_COLOR)
            if image is None or image.size == 0:
                continue
            templates.append(_Template(label=label, name=path.name, image=image))
        return templates
