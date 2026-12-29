"""OpenCV HSV 识别与模板结果分类。"""

from .detector import FishVisionDetector
from .ocr import interpret_ocr, normalize_ocr_text, ocr_outcome
from .outcomes import TemplateOutcomeClassifier

__all__ = [
    "FishVisionDetector",
    "TemplateOutcomeClassifier",
    "interpret_ocr",
    "normalize_ocr_text",
    "ocr_outcome",
]
