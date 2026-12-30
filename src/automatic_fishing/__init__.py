"""Automatic Fishing 可见界面自动化实验项目。"""

from __future__ import annotations

__version__ = "0.5.0b1"


def main() -> None:
    """包入口：延迟导入，避免无界面环境仅导入包时加载 Qt。"""

    from .app import main as app_main

    app_main()


__all__ = ["__version__", "main"]
