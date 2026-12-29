"""回放 markers JSON 轨迹并输出预测点击列表。"""

from __future__ import annotations

import argparse
from pathlib import Path

from automatic_fishing.config import AppConfig
from automatic_fishing.paths import AppPaths
from automatic_fishing.replay import load_trace, replay_marker_trace


def main() -> int:
    parser = argparse.ArgumentParser(description="离线回放钓鱼标记轨迹")
    parser.add_argument("trace", type=Path, help="包含 rows 的 JSON 轨迹文件")
    parser.add_argument("--config", type=Path, help="使用其中的 state 控制参数")
    args = parser.parse_args()
    config = AppConfig.load(args.config or AppPaths.discover().config_file)
    actions = replay_marker_trace(load_trace(args.trace), config.state)
    print(f"回放行数读取完成，命中动作数：{len(actions)}")
    for item in actions:
        print(f"t={item.elapsed:.3f}s reason={item.reason} click=({item.x},{item.y})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
