"""MuMu 实例发现、启动与 Android/ADB 就绪检查。"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

logger = logging.getLogger(__name__)

MUMU_VM_INDEX = 1
_MUMU_EXECUTABLES = ("mumu-cli.exe", "MuMuManager.exe")
_MUMU_EXECUTABLE_NAMES = frozenset(name.casefold() for name in _MUMU_EXECUTABLES)
_COMMON_INSTALL_ROOTS = ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA", "APPDATA")
_COMMON_INSTALL_RELATIVE_PATHS = (
    Path("Netease") / "MuMu Player 12",
    Path("Netease") / "MuMuPlayer-12.0",
    Path("MuMu Player 12"),
    Path("MuMuPlayer-12.0"),
    Path("Programs") / "Netease" / "MuMu Player 12",
    Path("Programs") / "Netease" / "MuMuPlayer-12.0",
)

RegistryEntryReader = Callable[[], Iterable[tuple[str, str]]]
CommandRunner = Callable[..., subprocess.CompletedProcess[str]]

_STATUS_KEYS = frozenset(
    {
        "is_android_started",
        "is_process_started",
        "player_state",
        "adb_host_ip",
        "adb_port",
    }
)
_REQUIRED_INFO_FIELDS = (
    "is_process_started",
    "is_android_started",
)
_ADB_INFO_FIELDS = (
    "adb_host_ip",
    "adb_port",
)


class EmulatorStage(StrEnum):
    CHECKING = "checking"
    LAUNCHING = "launching"
    WAITING = "waiting"


class EmulatorError(RuntimeError):
    """MuMu 自动启动相关错误的基类。"""


class EmulatorUnavailableError(EmulatorError):
    """未发现可用的 MuMu 管理器。"""


class EmulatorCancelled(EmulatorError):
    """等待 MuMu 就绪已被取消。"""


class EmulatorStartError(EmulatorError):
    """MuMu 状态查询或启动失败。"""


class EmulatorTimeoutError(EmulatorStartError):
    """等待 MuMu 安卓或 ADB 就绪超时。"""


class _EmulatorQueryUnavailable(EmulatorStartError):
    """状态查询暂时不可用，不等同于状态协议内容错误。"""


@dataclass(frozen=True, slots=True)
class EmulatorInfo:
    is_process_started: bool
    is_android_started: bool
    adb_host: str | None
    adb_port: int | None

    @property
    def adb_ready(self) -> bool:
        return bool(self.is_android_started and self.adb_host and self.adb_port)


def _find_executable_in_install_root(
    install_root: str | Path,
    filename: str,
    file_exists: Callable[[Path], bool],
) -> Path | None:
    candidate = Path(install_root) / "nx_main" / filename
    if _safe_is_file(candidate, file_exists):
        return candidate
    return None


def _safe_is_file(path: Path, file_exists: Callable[[Path], bool]) -> bool:
    try:
        return bool(file_exists(path))
    except Exception:
        return False


def _environment_value(environment: Mapping[str, str], key: str) -> str | None:
    direct = environment.get(key)
    if direct:
        return direct
    folded_key = key.casefold()
    for name, value in environment.items():
        if name.casefold() == folded_key and value:
            return value
    return None


def _parse_info_output(output: str) -> dict[str, object]:
    decoder = json.JSONDecoder()
    selected: dict[str, object] | None = None
    for index, character in enumerate(output):
        if character != "{":
            continue
        try:
            value, _end = decoder.raw_decode(output, index)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict) and _STATUS_KEYS.intersection(value):
            selected = value
    if selected is None:
        raise EmulatorStartError("无法解析 MuMu 状态信息：输出中没有有效 JSON。")
    return selected


def _info_from_payload(payload: dict[str, object]) -> EmulatorInfo:
    missing_fields = [field for field in _REQUIRED_INFO_FIELDS if field not in payload]
    if missing_fields:
        fields = "、".join(missing_fields)
        raise EmulatorStartError(f"MuMu 状态信息不完整：缺少字段 {fields}。")
    is_process_started = payload["is_process_started"]
    if not isinstance(is_process_started, bool):
        raise EmulatorStartError("MuMu 状态信息类型错误：is_process_started 应为布尔值。")
    is_android_started = payload["is_android_started"]
    if not isinstance(is_android_started, bool):
        raise EmulatorStartError("MuMu 状态信息类型错误：is_android_started 应为布尔值。")
    if is_android_started and not is_process_started:
        raise EmulatorStartError("MuMu 状态信息不一致：is_android_started=true 但 is_process_started=false。")
    if is_android_started:
        missing_adb_fields = [field for field in _ADB_INFO_FIELDS if field not in payload]
        if missing_adb_fields:
            fields = "、".join(missing_adb_fields)
            raise EmulatorStartError(f"MuMu 状态信息不完整：缺少字段 {fields}。")

    adb_host: str | None = None
    if "adb_host_ip" in payload:
        raw_host = payload["adb_host_ip"]
        if not isinstance(raw_host, str):
            raise EmulatorStartError("MuMu 状态信息类型错误：adb_host_ip 应为字符串。")
        adb_host = raw_host.strip() or None

    adb_port: int | None = None
    if "adb_port" in payload:
        raw_port = payload["adb_port"]
        if isinstance(raw_port, bool) or not isinstance(raw_port, int):
            raise EmulatorStartError("MuMu 状态信息类型错误：adb_port 应为整数。")
        if not 0 <= raw_port <= 65535:
            raise EmulatorStartError("MuMu 状态信息超出范围：adb_port 必须在 0–65535 之间。")
        adb_port = raw_port or None

    if is_android_started:
        if adb_host is None:
            raise EmulatorStartError("MuMu 状态信息不完整：adb_host_ip 不能为空。")
        if adb_port is None:
            raise EmulatorStartError("MuMu 状态信息不完整：adb_port 必须在 1–65535 之间。")

    return EmulatorInfo(
        is_process_started=is_process_started,
        is_android_started=is_android_started,
        adb_host=adb_host,
        adb_port=adb_port,
    )


def _command_failure_message(
    action: str,
    completed: subprocess.CompletedProcess[str],
) -> str:
    stderr_lines = [line.strip() for line in (completed.stderr or "").splitlines() if line.strip()]
    stdout_lines = [line.strip() for line in (completed.stdout or "").splitlines() if line.strip()]
    lines = stderr_lines or stdout_lines
    detail = lines[-1][:240] if lines else ""
    message = f"{action}失败（退出码 {completed.returncode}）"
    return f"{message}：{detail}" if detail else f"{message}。"


def _default_registry_entries() -> Iterable[tuple[str, str]]:
    if not sys.platform.startswith("win"):
        return ()
    import winreg

    views = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    entries: list[tuple[str, str]] = []
    for hive, path in views:
        try:
            uninstall_key = winreg.OpenKey(hive, path)
        except OSError:
            continue
        try:
            index = 0
            while True:
                try:
                    subkey_name = winreg.EnumKey(uninstall_key, index)
                except OSError:
                    break
                index += 1
                try:
                    with winreg.OpenKey(uninstall_key, subkey_name) as subkey:
                        display_name, _ = winreg.QueryValueEx(subkey, "DisplayName")
                        install_location, _ = winreg.QueryValueEx(subkey, "InstallLocation")
                except (OSError, TypeError, ValueError):
                    continue
                if isinstance(display_name, str) and isinstance(install_location, str):
                    entries.append((display_name, install_location))
        finally:
            winreg.CloseKey(uninstall_key)
    return entries


def find_mumu_manager(
    *,
    platform: str | None = None,
    registry_entries: RegistryEntryReader | None = None,
    environment: Mapping[str, str] | None = None,
    path_lookup: Callable[[str], str | None] | None = None,
    file_exists: Callable[[Path], bool] | None = None,
) -> Path | None:
    """发现 MuMu 管理器；非 Windows 或未找到时返回 ``None``。"""

    if not (platform or sys.platform).casefold().startswith("win"):
        return None
    is_file = file_exists or Path.is_file
    reader = registry_entries or _default_registry_entries
    try:
        entries = list(reader())
    except Exception:
        logger.debug("读取 MuMu 卸载注册表项失败", exc_info=True)
        entries = []
    install_roots: list[str | Path] = []
    for display_name, install_location in entries:
        if "mumu" not in display_name.casefold():
            continue
        location = install_location.strip().strip('"')
        if not location:
            continue
        install_roots.append(location)

    active_environment = environment if environment is not None else os.environ
    checked_roots: set[str] = set()
    for environment_name in _COMMON_INSTALL_ROOTS:
        base = _environment_value(active_environment, environment_name)
        if not base:
            continue
        for relative_path in _COMMON_INSTALL_RELATIVE_PATHS:
            root = Path(base) / relative_path
            key = str(root).casefold()
            if key in checked_roots:
                continue
            checked_roots.add(key)
            install_roots.append(root)

    lookup = path_lookup or shutil.which
    for executable_name in _MUMU_EXECUTABLES:
        for install_root in install_roots:
            executable = _find_executable_in_install_root(
                install_root,
                executable_name,
                is_file,
            )
            if executable is not None:
                return executable
        try:
            found = lookup(executable_name)
        except Exception:
            continue
        if not found:
            continue
        candidate = Path(found)
        if candidate.name.casefold() in _MUMU_EXECUTABLE_NAMES and _safe_is_file(candidate, is_file):
            return candidate
    return None


class EmulatorLauncher:
    """通过 MuMu 管理器检查指定实例并等待 Android 与 ADB 就绪。"""

    def __init__(
        self,
        executable: str | Path,
        *,
        vm_index: int = MUMU_VM_INDEX,
        timeout: float = 120.0,
        poll_interval: float = 1.0,
        command_timeout: float = 10.0,
        runner: CommandRunner | None = None,
    ) -> None:
        if isinstance(vm_index, bool) or not isinstance(vm_index, int) or vm_index < 0:
            raise ValueError(f"MuMu 实例号必须是非负整数，收到 {vm_index!r}。")
        self.executable = Path(executable)
        self.vm_index = vm_index
        self.timeout = timeout
        self.poll_interval = poll_interval
        self.command_timeout = command_timeout
        self._runner = runner

    def ensure_ready(
        self,
        *,
        cancel_event: threading.Event | None = None,
        on_progress: Callable[[EmulatorStage], None] | None = None,
    ) -> EmulatorInfo:
        self._raise_if_cancelled(cancel_event)
        self._notify(on_progress, EmulatorStage.CHECKING)
        self._notify(on_progress, EmulatorStage.LAUNCHING)
        self._raise_if_cancelled(cancel_event)
        self._launch()
        self._raise_if_cancelled(cancel_event)
        self._notify(on_progress, EmulatorStage.WAITING)
        deadline = time.monotonic() + self.timeout
        while True:
            self._raise_if_cancelled(cancel_event)
            try:
                info = self._query_info()
            except _EmulatorQueryUnavailable:
                info = None
            self._raise_if_cancelled(cancel_event)
            if info is not None and info.adb_ready:
                return info
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise EmulatorTimeoutError(f"等待 MuMu 安卓与 ADB 就绪超时（{self.timeout:g} 秒）。")
            delay = min(max(self.poll_interval, 0.0), remaining)
            if cancel_event is not None:
                if cancel_event.wait(delay):
                    raise EmulatorCancelled("已取消等待 MuMu 启动。")
            elif delay > 0:
                time.sleep(delay)

    def _query_info(self) -> EmulatorInfo:
        try:
            completed = self._execute(
                [
                    str(self.executable),
                    "info",
                    "--vmindex",
                    str(self.vm_index),
                ],
                action="MuMu 状态查询",
            )
        except EmulatorStartError as exc:
            raise _EmulatorQueryUnavailable(str(exc)) from exc
        if completed.returncode != 0:
            raise _EmulatorQueryUnavailable(_command_failure_message("读取 MuMu 状态", completed))
        output = completed.stdout or ""
        if not output.strip():
            raise _EmulatorQueryUnavailable("MuMu 状态查询暂时无输出。")
        return _info_from_payload(_parse_info_output(output))

    def _launch(self) -> None:
        completed = self._execute(
            [
                str(self.executable),
                "control",
                "--vmindex",
                str(self.vm_index),
                "launch",
            ],
            action="MuMu 实例启动",
        )
        if completed.returncode != 0:
            raise EmulatorStartError(
                _command_failure_message(
                    f"启动 MuMu 实例 {self.vm_index} ",
                    completed,
                )
            )

    def _execute(
        self,
        argv: list[str],
        *,
        action: str,
    ) -> subprocess.CompletedProcess[str]:
        try:
            if self._runner is not None:
                return self._runner(argv, timeout=self.command_timeout)
            options: dict[str, object] = {
                "shell": False,
                "capture_output": True,
                "text": True,
                "encoding": "utf-8",
                "errors": "replace",
                "timeout": self.command_timeout,
                "check": False,
                "cwd": self.executable.parent,
            }
            if sys.platform.startswith("win"):
                startupinfo = subprocess.STARTUPINFO()
                startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                startupinfo.wShowWindow = subprocess.SW_HIDE
                options["startupinfo"] = startupinfo
                options["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            return subprocess.run(argv, **options)
        except subprocess.TimeoutExpired as exc:
            raise EmulatorStartError(f"{action}超时（单次 {self.command_timeout:g} 秒）。") from exc
        except (OSError, subprocess.SubprocessError) as exc:
            raise EmulatorStartError(f"{action}失败：{exc}") from exc

    @staticmethod
    def _notify(
        callback: Callable[[EmulatorStage], None] | None,
        stage: EmulatorStage,
    ) -> None:
        if callback is not None:
            callback(stage)

    @staticmethod
    def _raise_if_cancelled(cancel_event: threading.Event | None) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise EmulatorCancelled("已取消等待 MuMu 启动。")


def default_emulator_launcher_factory(vm_index: int = MUMU_VM_INDEX) -> EmulatorLauncher:
    """发现并创建真实 MuMu 启动器；未安装时明确报告不可用。"""

    manager = find_mumu_manager()
    if manager is None:
        raise EmulatorUnavailableError("未找到可用的 MuMu 管理器，请确认已安装 MuMu 模拟器后重试。")
    return EmulatorLauncher(manager, vm_index=vm_index)
