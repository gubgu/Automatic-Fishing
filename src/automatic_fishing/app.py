"""命令行入口：默认启动 GUI，也提供无界面环境检查和配置导出。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .config import AppConfig, ConfigError
from .config_schema import build_config_schema
from .environment_check import format_checks, run_environment_checks
from .logging_setup import configure_logging
from .paths import AppPaths


def _write(text: str, *, error: bool = False) -> None:
    """windowed 打包产物没有控制台流；有流时才输出，不影响退出码检查。"""

    stream = sys.stderr if error else sys.stdout
    if stream is not None:
        stream.write(text + "\n")
        stream.flush()


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Automatic Fishing 可见界面自动化实验项目")
    parser.add_argument("--version", action="version", version=__version__)
    parser.add_argument("--config", type=Path, help="指定 config.json 路径")
    parser.add_argument(
        "--check",
        action="store_true",
        help="只检查环境和依赖，不启动 GUI、不连接设备",
    )
    parser.add_argument(
        "--skip-adb",
        action="store_true",
        help="配合 --check：把 ADB 作为可选信息（用于无设备的 CI 构建检查）",
    )
    parser.add_argument(
        "--generate-config",
        action="store_true",
        help="把当前完整默认配置写到指定路径（配合 --config）",
    )
    parser.add_argument(
        "--export-schema",
        nargs="?",
        const=Path("config.schema.json"),
        type=Path,
        help="输出配置 JSON Schema（可选目标路径）",
    )
    parser.add_argument("--instance", default="default", help="单实例标识，默认 default")
    parser.add_argument(
        "--direct-run",
        action="store_true",
        help="启动后自动连接并开始运行",
    )
    parser.add_argument(
        "--allow-multiple",
        action="store_true",
        help="允许同配置启动多个 GUI 实例（默认复用已有实例）",
    )
    parser.add_argument("--duration", type=float, help="覆盖本次最大运行秒数")
    parser.add_argument("--max-rounds", type=int, help="覆盖本次最大轮数（0=不限）")
    parser.add_argument("--dev", action="store_true", help="控制台输出调试日志")
    return parser


def main(argv: list[str] | None = None) -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = _parser().parse_args(argv)
    paths = AppPaths.discover()
    config_path = args.config or paths.config_file
    try:
        config = AppConfig.load(config_path)
    except ConfigError as exc:
        if args.check:
            _write(f"[FAIL] 配置无效：{exc}", error=True)
            raise SystemExit(2) from exc
        config = AppConfig.defaults()
        config_problem: str | None = str(exc)
    else:
        config_problem = None

    if args.duration is not None:
        if args.duration < 0:
            _write("--duration 不能为负数", error=True)
            raise SystemExit(2)
        config.safety.max_session_seconds = args.duration
    if args.max_rounds is not None:
        if args.max_rounds < 0:
            _write("--max-rounds 不能为负数", error=True)
            raise SystemExit(2)
        config.state.max_rounds = args.max_rounds

    if args.generate_config:
        target = args.config or paths.writable_config_file
        # 明确要求“生成默认配置”时不用旧文件覆盖新默认值。
        AppConfig.defaults().save(target)
        _write(f"已生成配置：{target}")
        return
    if args.export_schema is not None:
        import json

        target = args.export_schema
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(build_config_schema(), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        _write(f"已生成配置 Schema：{target}")
        return

    log_file = configure_logging(paths.logs_dir, verbose_console=args.check or args.dev)
    if args.check:
        checks = run_environment_checks(paths, config, skip_adb=args.skip_adb)
        _write(format_checks(checks))
        _write(f"日志文件：{log_file}")
        if any(item.required and not item.ok for item in checks):
            raise SystemExit(1)
        return

    # 延迟导入 Qt，确保 --check 在没有图形桌面时也可运行。
    try:
        from .gui.main_window import run_gui
    except Exception as exc:
        _write(
            f"无法加载 PySide6 GUI：{exc}。请运行 install.bat 重新安装依赖。",
            error=True,
        )
        raise SystemExit(1) from exc
    run_gui(
        paths,
        config,
        startup_warning=config_problem,
        auto_run=args.direct_run,
        instance_id=args.instance,
        reuse_existing=not args.allow_multiple,
    )
