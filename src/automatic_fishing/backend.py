"""设备后端协议与通用异常。

真实实现使用 MaaFramework；测试使用内存假后端，因此状态机、调度循环和 GUI
不需要启动 MuMu 就能验证。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol, TypeVar

import numpy as np

from .config import AppConfig
from .models import DeviceInfo, OCRReading

T = TypeVar("T")


class BackendError(RuntimeError):
    """设备连接、截图或输入失败。"""


class BackendCancelled(BackendError):
    """当前调度步骤被停止请求取消。"""


class FishingBackend(Protocol):
    name: str

    def connect(self, config: AppConfig) -> DeviceInfo: ...

    def disconnect(self) -> None: ...

    def screenshot(self) -> np.ndarray: ...

    def click(self, x: int, y: int) -> bool: ...

    def run_scheduled_tick(self, handler: Callable[[], T]) -> T: ...

    def recognize_text(
        self,
        image: np.ndarray,
        *,
        model: str,
        threshold: float,
    ) -> tuple[OCRReading, ...]: ...

    def request_stop(self) -> None: ...

    def clear_stop(self) -> None: ...


BackendFactory = Callable[[], FishingBackend]
AnyBackend = Any
