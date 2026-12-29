"""MaaFramework v6.0.0 ADB 控制器与 Tasker 适配层。

接口依据 MaaXYZ/MaaFramework 的 v6.0.0 官方示例和 Python 绑定：
- Toolkit.find_adb_devices(adb_path)
- AdbController(adb_path=..., address=..., screencap_methods=..., input_methods=..., config=...)
- controller.post_connection().wait()
- controller.post_screencap().wait().get()
- controller.post_click(x, y).wait()
- Resource.register_custom_action(...) + Resource.post_bundle(...)
- Tasker.bind(resource, controller) + Tasker.post_task(...).wait()

每一帧的 Python 状态机处理被包装成 Maa 流水线中的 CustomAction，由 Tasker 调度。
"""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Any

import numpy as np

from .backend import BackendCancelled, BackendError
from .config import AppConfig
from .models import DeviceInfo, OCRReading, Rect
from .paths import AppPaths

logger = logging.getLogger(__name__)
_CONNECTED_PATTERN = re.compile(r"\b(?:already )?connected to\b", re.IGNORECASE)


class MaaFrameworkBackend:
    name = "MaaFramework v6.0.0 / ADB"

    def __init__(self, paths: AppPaths) -> None:
        self.paths = paths
        self._controller: Any = None
        self._resource: Any = None
        self._tasker: Any = None
        self._callback_action: Any = None
        self._tick_handler: Any = None
        self._active_context: Any = None
        self._stop_requested = threading.Event()
        self._lock = threading.RLock()

    def connect(self, config: AppConfig) -> DeviceInfo:
        with self._lock:
            if self._tasker is not None:
                raise BackendError("后端已经连接")
            self._stop_requested.clear()
        try:
            from maa.controller import AdbController
            from maa.custom_action import CustomAction
            from maa.resource import Resource
            from maa.tasker import Tasker
            from maa.toolkit import Toolkit
        except Exception as exc:
            raise BackendError(f"无法加载 MaaFramework 6.0.0：{exc}。请先运行 install.bat。") from exc

        adb_path = self._resolve_adb(config.device.adb_path)
        try:
            initialized = Toolkit.init_option(self.paths.project_dir)
            if not initialized:
                logger.warning("Toolkit.init_option 返回 False，继续尝试连接")
        except Exception as exc:
            raise BackendError(f"MaaFramework 初始化失败：{exc}") from exc

        device = self._choose_device(Toolkit, adb_path, config)
        if device is None:
            connected_address = self._try_adb_connect(adb_path, config)
            if connected_address:
                device = self._choose_device(
                    Toolkit,
                    adb_path,
                    config,
                    preferred_address=connected_address,
                )
                if device is None:
                    device = {
                        "name": "MuMu / ADB 手动连接",
                        "adb_path": Path(adb_path),
                        "address": connected_address,
                        "screencap_methods": None,
                        "input_methods": None,
                        "config": {},
                    }
        if device is None:
            raise BackendError(
                "未发现可用的 MuMu/ADB 设备。请先启动 MuMu，确认游戏已进入，并在设置中开启 ADB 调试后重试。"
            )

        try:
            if device["screencap_methods"] is None:
                controller = AdbController(
                    adb_path=device["adb_path"],
                    address=device["address"],
                )
            else:
                controller = AdbController(
                    adb_path=device["adb_path"],
                    address=device["address"],
                    screencap_methods=device["screencap_methods"],
                    input_methods=device["input_methods"],
                    config=device["config"],
                )
            self._controller = controller
            connection_job = controller.post_connection()
            connection_job.wait()
            if not connection_job.succeeded or not controller.connected:
                raise BackendError("ADB 控制器连接测试失败")

            # 真实截图测试：连接成功后再确认图像数据可读，避免只连上却无法截图。
            capture_job = controller.post_screencap()
            capture_job.wait()
            if not capture_job.succeeded:
                raise BackendError("ADB 控制器截图测试失败")
            image = capture_job.get()
            if not isinstance(image, np.ndarray) or image.size == 0 or image.ndim != 3 or image.shape[2] < 3:
                raise BackendError("MaaFramework 返回了空截图或通道数异常")
            height, width = image.shape[:2]

            self._setup_scheduler(CustomAction, Resource, Tasker)
            return DeviceInfo(
                name=str(device["name"]),
                address=str(device["address"]),
                adb_path=str(device["adb_path"]),
                width=width,
                height=height,
            )
        except BackendError:
            self._release_references()
            raise
        except Exception as exc:
            self._release_references()
            raise BackendError(f"连接 MaaFramework/ADB 控制器失败：{exc}") from exc

    def disconnect(self) -> None:
        self.request_stop()
        with self._lock:
            self._release_references()

    def screenshot(self) -> np.ndarray:
        controller = self._controller
        if controller is None:
            raise BackendError("尚未连接设备")
        if self._stop_requested.is_set():
            raise BackendCancelled("截图前收到停止请求")
        job = controller.post_screencap()
        job.wait()
        if not job.succeeded:
            raise BackendError("MaaFramework 截图失败")
        image = job.get()
        if not isinstance(image, np.ndarray) or image.size == 0:
            raise BackendError("MaaFramework 返回空截图")
        return image

    def click(self, x: int, y: int) -> bool:
        controller = self._controller
        if controller is None:
            raise BackendError("尚未连接设备")
        if self._stop_requested.is_set():
            return False
        job = controller.post_click(int(x), int(y))
        job.wait()
        return bool(job.succeeded)

    def run_scheduled_tick(self, handler):
        tasker = self._tasker
        if tasker is None:
            raise BackendError("MaaFramework Tasker 尚未初始化")
        if self._stop_requested.is_set():
            raise BackendCancelled("调度前收到停止请求")
        result_box: dict[str, object] = {}

        def callback() -> bool:
            try:
                result_box["value"] = handler()
                return True
            except BackendCancelled:
                result_box["cancelled"] = True
                return False
            except Exception as exc:
                result_box["error"] = exc
                return False

        self._tick_handler = callback
        job = tasker.post_task("AutoFishTick")
        job.wait()
        if result_box.get("cancelled") or self._stop_requested.is_set():
            raise BackendCancelled("Tasker 调度已停止")
        if "error" in result_box:
            exc = result_box["error"]
            if isinstance(exc, BackendError):
                raise exc
            raise BackendError(f"Tasker 单帧处理失败：{exc}") from exc
        if not job.succeeded:
            raise BackendError("MaaFramework Tasker 调度单帧任务失败")
        if "value" not in result_box:
            raise BackendError("自定义动作未返回单帧结果")
        return result_box["value"]

    def request_stop(self) -> None:
        self._stop_requested.set()
        tasker = self._tasker
        if tasker is not None:
            try:
                # 不在这里阻塞等待；MaaFramework 的停止作业会中断当前任务。
                tasker.post_stop()
            except Exception:
                logger.exception("向 Tasker 发送停止请求失败")

    def recognize_text(
        self,
        image: np.ndarray,
        *,
        model: str,
        threshold: float,
    ) -> tuple[OCRReading, ...]:
        """在 Tasker CustomAction 上下文中同步运行官方 PP-OCR。"""

        context = self._active_context
        if context is None:
            raise BackendError("OCR 只能在 MaaFramework Tasker 单帧调度上下文中运行")
        detail = context.run_recognition(
            "OCRProbe",
            image,
            pipeline_override={
                "OCRProbe": {
                    "recognition": "OCR",
                    "model": model,
                    "threshold": threshold,
                }
            },
        )
        if detail is None:
            raise BackendError("MaaFramework OCR 识别未能启动")
        readings: list[OCRReading] = []
        for result in detail.all_results:
            text = getattr(result, "text", None)
            if not isinstance(text, str) or not text.strip():
                continue
            confidence = float(getattr(result, "score", 0.0))
            if confidence < threshold:
                continue
            box = result.box
            if hasattr(box, "x"):
                x, y, w, h = int(box.x), int(box.y), int(box.w), int(box.h)
            else:
                x, y, w, h = (int(value) for value in box[:4])
            readings.append(
                OCRReading(
                    text=text,
                    confidence=confidence,
                    rect=Rect(x, y, w, h),
                )
            )
        return tuple(readings)

    def clear_stop(self) -> None:
        self._stop_requested.clear()

    def _setup_scheduler(self, custom_action_base, resource_cls, tasker_cls) -> None:
        backend = self

        class CallbackAction(custom_action_base):
            def run(self, context, argv):
                handler = backend._tick_handler
                if handler is None:
                    return False
                backend._active_context = context
                try:
                    return bool(handler())
                finally:
                    backend._active_context = None

        self._callback_action = CallbackAction()
        resource = resource_cls()
        self._resource = resource
        if not resource.register_custom_action("AutoFishTick", self._callback_action):
            raise BackendError("注册 MaaFramework 自定义动作 AutoFishTick 失败")
        bundle_job = resource.post_bundle(self.paths.pipeline_dir)
        bundle_job.wait()
        if not bundle_job.succeeded or not resource.loaded:
            raise BackendError(f"加载 MaaFramework 资源包失败：{self.paths.pipeline_dir}")
        tasker = tasker_cls()
        self._tasker = tasker
        if not tasker.bind(resource, self._controller) or not tasker.inited:
            raise BackendError("MaaFramework Tasker.bind / inited 失败")

    def _resolve_adb(self, configured: str) -> str:
        if configured.strip():
            path = Path(configured.strip()).expanduser()
            if path.is_file():
                return str(path.resolve())
            found = shutil.which(configured.strip())
            if found:
                return str(Path(found).resolve())
            raise BackendError(f"配置的 adb 不存在：{configured}")
        found = shutil.which("adb")
        if not found:
            raise BackendError(
                "未找到 adb。请安装 Android platform-tools，或在 config/config.json "
                "的 device.adb_path 中填写 adb.exe 完整路径。"
            )
        return str(Path(found).resolve())

    def _choose_device(
        self,
        toolkit,
        adb_path: str,
        config: AppConfig,
        *,
        preferred_address: str | None = None,
    ) -> dict[str, object] | None:
        try:
            devices = list(toolkit.find_adb_devices(adb_path))
        except Exception as exc:
            raise BackendError(f"Toolkit.find_adb_devices 失败：{exc}") from exc
        if not devices:
            return None
        wanted = preferred_address or config.device.address.strip()
        selected = next(
            (item for item in devices if str(item.address).strip() == wanted),
            None,
        )
        if selected is None and not wanted:
            selected = devices[0]
        if selected is None:
            # MuMu 的端口变化时，接受 MaaFramework 已识别出的第一个本地模拟器。
            selected = next(
                (
                    item
                    for item in devices
                    if str(item.address).strip() in config.device.auto_connect_addresses
                ),
                None,
            )
        if selected is None:
            return None
        return {
            "name": selected.name,
            "adb_path": selected.adb_path,
            "address": selected.address,
            "screencap_methods": selected.screencap_methods,
            "input_methods": selected.input_methods,
            "config": selected.config,
        }

    def _try_adb_connect(self, adb_path: str, config: AppConfig) -> str | None:
        candidates: list[str] = []
        for address in [config.device.address, *config.device.auto_connect_addresses]:
            value = address.strip()
            if value and value not in candidates:
                candidates.append(value)
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        for address in candidates:
            try:
                completed = subprocess.run(
                    [adb_path, "connect", address],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=8,
                    check=False,
                    creationflags=creation_flags,
                )
            except (OSError, subprocess.SubprocessError) as exc:
                logger.warning("adb connect %s 调用失败：%s", address, exc)
                continue
            output = f"{completed.stdout}\n{completed.stderr}".strip()
            logger.info("adb connect %s -> %s", address, output)
            if completed.returncode == 0 and _CONNECTED_PATTERN.search(output):
                return address
        return None

    def _release_references(self) -> None:
        self._tick_handler = None
        self._active_context = None
        self._tasker = None
        self._resource = None
        self._callback_action = None
        self._controller = None
