"""已连接设备的截图与显式坐标点击诊断。

无 --click 时只连接并保存截图，不会点击。只有用户明确给出 --click X Y 才会点击一次。
用法：
    uv run python scripts/device_probe.py
    uv run python scripts/device_probe.py --click 585 1060
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2

from automatic_fishing.config import AppConfig
from automatic_fishing.logging_setup import configure_logging
from automatic_fishing.maa_backend import MaaFrameworkBackend
from automatic_fishing.paths import AppPaths


def main() -> int:
    parser = argparse.ArgumentParser(description="MaaFramework ADB 截图/显式点击测试")
    parser.add_argument("--config", type=Path, help="指定 config.json")
    parser.add_argument(
        "--click",
        nargs=2,
        type=int,
        metavar=("X", "Y"),
        help="在截图成功且坐标位于画面内时，点击用户明确指定的一个坐标",
    )
    args = parser.parse_args()
    paths = AppPaths.discover()
    configure_logging(paths.logs_dir, verbose_console=True)
    config = AppConfig.load(args.config or paths.config_file)
    backend = MaaFrameworkBackend(paths)
    try:
        info = backend.connect(config)
        print(f"已连接：{info.name} {info.address}，首帧 {info.width}×{info.height}")
        image = backend.screenshot()
        height, width = image.shape[:2]
        paths.samples_dir.mkdir(parents=True, exist_ok=True)
        output = paths.samples_dir / f"probe_{time.strftime('%Y%m%d_%H%M%S')}.png"
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            raise RuntimeError("截图 PNG 编码失败")
        encoded.tofile(output)
        print(f"截图已保存：{output}")
        if args.click:
            x, y = args.click
            if not (0 <= x < width and 0 <= y < height):
                raise ValueError(f"点击坐标 ({x}, {y}) 超出当前截图 {width}×{height}")
            print(f"按命令行明确参数点击一次：({x}, {y})")
            clicked = backend.click(x, y)
            print("点击结果：" + ("成功" if clicked else "失败"))
            return 0 if clicked else 3
        print("未提供 --click，本次只验证截图，不执行任何点击。")
        return 0
    except Exception as exc:
        print(f"设备诊断失败：{exc}", file=sys.stderr)
        return 2
    finally:
        backend.disconnect()


if __name__ == "__main__":
    raise SystemExit(main())
