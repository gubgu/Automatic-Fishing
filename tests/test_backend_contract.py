from __future__ import annotations

import importlib.metadata
import inspect
from pathlib import Path

import cv2
import numpy as np

from automatic_fishing.vision.ocr import normalize_ocr_text


def test_installed_maafw_version_and_official_api_surface() -> None:
    assert importlib.metadata.version("maafw").lstrip("v") == "6.0.0"
    from maa.controller import AdbController
    from maa.resource import Resource
    from maa.tasker import Tasker
    from maa.toolkit import Toolkit

    assert callable(Toolkit.find_adb_devices)
    assert callable(Toolkit.init_option)
    assert callable(Resource.post_bundle)
    assert callable(Resource.register_custom_action)
    assert callable(Tasker.bind)
    assert callable(Tasker.post_task)
    assert callable(Tasker.post_stop)
    assert callable(AdbController.post_connection)
    assert callable(AdbController.post_screencap)
    assert callable(AdbController.post_click)
    parameters = inspect.signature(AdbController).parameters
    for name in (
        "adb_path",
        "address",
        "screencap_methods",
        "input_methods",
        "config",
    ):
        assert name in parameters


def test_pipeline_bundle_loads_and_custom_action_registers() -> None:
    from maa.custom_action import CustomAction
    from maa.resource import Resource

    class NoopAction(CustomAction):
        def run(self, context, argv):
            return True

    pipeline_dir = Path(__file__).resolve().parents[1] / "src/automatic_fishing/resources/maa_bundle"
    resource = Resource()
    assert resource.register_custom_action("AutoFishTick", NoopAction())
    job = resource.post_bundle(pipeline_dir)
    job.wait()
    assert job.succeeded
    assert resource.loaded


def test_bundled_maa_common_assets_ocr_reads_synthetic_text() -> None:
    from maa.library import Library
    from maa.pipeline import JOCR, JRecognitionType
    from maa.resource import Resource
    from maa.tasker import Tasker

    project = Path(__file__).resolve().parents[1]
    pipeline_dir = project / "src/automatic_fishing/resources/maa_bundle"
    # 使用完全合成的文字图验证模型推理，不在公开仓库中携带游戏画面派生样本。
    image = np.full((100, 420, 3), 255, dtype=np.uint8)
    cv2.putText(
        image,
        "TIME UP",
        (25, 70),
        cv2.FONT_HERSHEY_SIMPLEX,
        2.0,
        (0, 0, 0),
        6,
        cv2.LINE_AA,
    )
    resource = Resource()
    bundle_job = resource.post_bundle(pipeline_dir)
    bundle_job.wait()
    assert bundle_job.succeeded and resource.loaded

    tasker = Tasker()
    assert Library.framework().MaaTaskerBindResource(
        tasker._handle,
        resource._handle,
    )
    job = tasker.post_recognition(
        JRecognitionType.OCR,
        JOCR(model="ppocr_v4_zh_cn", threshold=0.35),
        image,
    )
    job.wait()
    assert job.succeeded
    detail = job.get()
    recognition = detail.nodes[0].recognition
    assert recognition is not None and recognition.hit
    texts = [normalize_ocr_text(result.text) for result in recognition.all_results]
    assert any("TIME" in text for text in texts)
    assert any("UP" in text for text in texts)
    assert max(result.score for result in recognition.all_results) > 0.9
