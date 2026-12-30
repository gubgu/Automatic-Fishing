"""回放 markers JSON 轨迹并输出预测点击列表。"""

from __future__ import annotations

import argparse
from pathlib import Path

from automatic_fishing.config import AppConfig
from automatic_fishing.paths import AppPaths
from automatic_fishing.replay import (
    analyze_session_log,
    load_trace,
    observe_marker_trace,
    replay_marker_trace,
)


def main() -> int:
    parser = argparse.ArgumentParser(description="离线回放钓鱼标记轨迹")
    parser.add_argument("trace", type=Path, help="标记轨迹 JSON 或本地会话 JSONL")
    parser.add_argument("--config", type=Path, help="使用其中的 state 控制参数")
    parser.add_argument("--observe", action="store_true", help="从 JSON 轨迹回放判定窗口与重新武装")
    args = parser.parse_args()
    if args.trace.suffix.lower() == ".jsonl":
        counts = analyze_session_log(args.trace)
        for key in (
            "frames",
            "marker_window",
            "marker_rearmed",
            "click_attempts",
            "marker_click_attempts",
            "marker_click_reported_ok",
            "marker_click_failed",
            "known_rounds",
            "unknown_rounds",
        ):
            print(f"{key}={counts[key]}")
        return 0
    config = AppConfig.load(args.config or AppPaths.discover().config_file)
    rows = load_trace(args.trace)
    if args.observe:
        for elapsed, code, message in observe_marker_trace(
            rows, config.state, zone_tolerance_px=config.vision.zone_tolerance_px
        ):
            print(f"t={elapsed:.3f}s {code} {message}")
        return 0
    actions = replay_marker_trace(rows, config.state)
    print(f"回放行数读取完成，命中动作数：{len(actions)}")
    for item in actions:
        print(f"t={item.elapsed:.3f}s reason={item.reason} click=({item.x},{item.y})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
