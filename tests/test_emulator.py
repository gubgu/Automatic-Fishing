from __future__ import annotations

import json
import subprocess
import threading
import time
from pathlib import Path

import pytest


def _create_executable(root: Path, filename: str = "MuMuManager.exe") -> Path:
    executable = root / "nx_main" / filename
    executable.parent.mkdir(parents=True, exist_ok=True)
    executable.write_bytes(b"fake executable")
    return executable


def test_find_mumu_manager_is_unavailable_off_windows(tmp_path: Path) -> None:
    from automatic_fishing.emulator import find_mumu_manager

    called = False

    def registry_entries():
        nonlocal called
        called = True
        return [("MuMu Player 12", str(tmp_path))]

    assert (
        find_mumu_manager(
            platform="linux",
            registry_entries=registry_entries,
            environment={"ProgramFiles": str(tmp_path)},
            path_lookup=lambda _name: str(_create_executable(tmp_path / "path-root")),
        )
        is None
    )
    assert not called


def test_find_mumu_manager_prefers_cli_in_uninstall_registry_location(tmp_path: Path) -> None:
    from automatic_fishing.emulator import find_mumu_manager

    registry_root = tmp_path / "registry-install"
    _create_executable(registry_root)
    registry_cli = _create_executable(registry_root, "mumu-cli.exe")
    common_root = tmp_path / "common-install"
    _create_executable(common_root)
    path_executable = _create_executable(tmp_path / "path-install")

    discovered = find_mumu_manager(
        platform="win32",
        registry_entries=lambda: [("MuMu Player 12", str(registry_root))],
        environment={"ProgramFiles": str(common_root)},
        path_lookup=lambda _name: str(path_executable),
    )

    assert discovered == registry_cli


def test_find_mumu_manager_prefers_common_install_cli_over_registry_manager(
    tmp_path: Path,
) -> None:
    from automatic_fishing.emulator import find_mumu_manager

    registry_root = tmp_path / "registry-install"
    _create_executable(registry_root)
    program_files = tmp_path / "program-files"
    common_root = program_files / "Netease" / "MuMu Player 12"
    common_cli = _create_executable(common_root, "mumu-cli.exe")

    discovered = find_mumu_manager(
        platform="win32",
        registry_entries=lambda: [("MuMu Player 12", str(registry_root))],
        environment={"ProgramFiles": str(program_files)},
        path_lookup=lambda _name: None,
    )

    assert discovered == common_cli


def test_find_mumu_manager_prefers_cli_in_common_windows_location(tmp_path: Path) -> None:
    from automatic_fishing.emulator import find_mumu_manager

    invalid_registry_root = tmp_path / "invalid-registry-install"
    (invalid_registry_root / "nx_main").mkdir(parents=True)
    program_files = tmp_path / "program-files"
    common_root = program_files / "Netease" / "MuMu Player 12"
    _create_executable(common_root)
    common_cli = _create_executable(common_root, "mumu-cli.exe")

    discovered = find_mumu_manager(
        platform="win32",
        registry_entries=lambda: [
            ("Unrelated App", str(common_root)),
            ("MuMu Player 12", str(invalid_registry_root)),
        ],
        environment={"ProgramFiles": str(program_files)},
        path_lookup=lambda _name: None,
    )

    assert discovered == common_cli


def test_find_mumu_manager_prefers_path_cli_over_common_install_manager(
    tmp_path: Path,
) -> None:
    from automatic_fishing.emulator import find_mumu_manager

    program_files = tmp_path / "program-files"
    common_root = program_files / "Netease" / "MuMu Player 12"
    _create_executable(common_root)
    path_cli = _create_executable(tmp_path / "portable-tools", "mumu-cli.exe")

    discovered = find_mumu_manager(
        platform="win32",
        registry_entries=lambda: [],
        environment={"ProgramFiles": str(program_files)},
        path_lookup={"mumu-cli.exe": str(path_cli)}.get,
    )

    assert discovered == path_cli


def test_find_mumu_manager_prefers_cli_on_path(tmp_path: Path) -> None:
    from automatic_fishing.emulator import find_mumu_manager

    path_root = tmp_path / "portable-tools"
    path_manager = _create_executable(path_root)
    path_cli = _create_executable(path_root, "mumu-cli.exe")
    path_lookup = {
        "MuMuManager.exe": str(path_manager),
        "mumu-cli.exe": str(path_cli),
    }

    discovered = find_mumu_manager(
        platform="win32",
        registry_entries=lambda: [],
        environment={},
        path_lookup=path_lookup.get,
    )

    assert discovered == path_cli


@pytest.mark.parametrize("discovery_source", ["registry", "common", "path"])
def test_find_mumu_manager_falls_back_to_manager_when_cli_missing(
    tmp_path: Path,
    discovery_source: str,
) -> None:
    from automatic_fishing.emulator import find_mumu_manager

    if discovery_source == "registry":
        install_root = tmp_path / "registry-install"
        manager = _create_executable(install_root)
        discovered = find_mumu_manager(
            platform="win32",
            registry_entries=lambda: [("MuMu Player 12", str(install_root))],
            environment={},
            path_lookup=lambda _name: None,
        )
    elif discovery_source == "common":
        program_files = tmp_path / "program-files"
        install_root = program_files / "Netease" / "MuMu Player 12"
        manager = _create_executable(install_root)
        discovered = find_mumu_manager(
            platform="win32",
            registry_entries=lambda: [],
            environment={"ProgramFiles": str(program_files)},
            path_lookup=lambda _name: None,
        )
    else:
        install_root = tmp_path / "path-install"
        manager = _create_executable(install_root)
        path_lookup = {"MuMuManager.exe": str(manager)}
        discovered = find_mumu_manager(
            platform="win32",
            registry_entries=lambda: [],
            environment={},
            path_lookup=path_lookup.get,
        )

    assert discovered == manager


def test_find_mumu_manager_uses_path_last_and_swallows_registry_errors(tmp_path: Path) -> None:
    from automatic_fishing.emulator import find_mumu_manager

    path_executable = _create_executable(tmp_path / "portable-tools", "mumu-cli.exe")

    def broken_registry_entries():
        raise OSError("fake registry failure")

    discovered = find_mumu_manager(
        platform="win32",
        registry_entries=broken_registry_entries,
        environment={},
        path_lookup=lambda _name: str(path_executable),
    )

    assert discovered == path_executable
    assert (
        find_mumu_manager(
            platform="win32",
            registry_entries=lambda: [],
            environment={},
            path_lookup=lambda _name: None,
        )
        is None
    )

    def broken_path_lookup(_name: str) -> None:
        raise RuntimeError("fake PATH failure")

    assert (
        find_mumu_manager(
            platform="win32",
            registry_entries=lambda: [],
            environment={},
            path_lookup=broken_path_lookup,
        )
        is None
    )


def test_default_emulator_factory_rejects_missing_manager(monkeypatch) -> None:
    from automatic_fishing import emulator

    monkeypatch.setattr(emulator, "find_mumu_manager", lambda: None)

    with pytest.raises(emulator.EmulatorUnavailableError, match="未找到可用的 MuMu 管理器"):
        emulator.default_emulator_launcher_factory()


def test_default_emulator_factory_builds_launcher_for_discovered_manager(tmp_path: Path, monkeypatch) -> None:
    from automatic_fishing import emulator

    manager = _create_executable(tmp_path)
    monkeypatch.setattr(emulator, "find_mumu_manager", lambda: manager)

    launcher = emulator.default_emulator_launcher_factory()

    assert isinstance(launcher, emulator.EmulatorLauncher)
    assert launcher.executable == manager
    assert launcher.vm_index == 1
    assert launcher.timeout == 120.0
    assert launcher.poll_interval == 1.0
    assert launcher.command_timeout == 10.0


def test_default_emulator_factory_accepts_vm_index_override(tmp_path: Path, monkeypatch) -> None:
    from automatic_fishing import emulator

    manager = _create_executable(tmp_path)
    monkeypatch.setattr(emulator, "find_mumu_manager", lambda: manager)

    launcher = emulator.default_emulator_launcher_factory(vm_index=2)

    assert isinstance(launcher, emulator.EmulatorLauncher)
    assert launcher.executable == manager
    assert launcher.vm_index == 2


@pytest.mark.parametrize(
    "invalid_vm_index",
    [
        pytest.param(-1, id="negative"),
        pytest.param(True, id="bool-true"),
        pytest.param(False, id="bool-false"),
        pytest.param("2", id="string"),
        pytest.param(1.5, id="float"),
        pytest.param(None, id="none"),
    ],
)
def test_launcher_rejects_invalid_vm_index(invalid_vm_index: object) -> None:
    from automatic_fishing.emulator import EmulatorLauncher

    with pytest.raises(ValueError, match="实例号必须是非负整数"):
        EmulatorLauncher("MuMuManager.exe", vm_index=invalid_vm_index)


def test_info_from_payload_accepts_stopped_official_shape_without_adb_fields() -> None:
    from automatic_fishing.emulator import EmulatorInfo, _info_from_payload

    info = _info_from_payload(
        {
            "name": "MuMu Player 12",
            "index": 0,
            "is_process_started": False,
            "is_android_started": False,
        }
    )

    assert info == EmulatorInfo(
        is_process_started=False,
        is_android_started=False,
        adb_host=None,
        adb_port=None,
    )
    assert info.adb_ready is False


def test_launcher_activates_once_before_polling_ready_android_with_log_json(tmp_path: Path) -> None:
    from automatic_fishing.emulator import EmulatorLauncher

    executable = _create_executable(tmp_path)
    payload = {
        "is_process_started": True,
        "is_android_started": True,
        "adb_host_ip": "127.0.0.1",
        "adb_port": 16484,
    }
    commands: list[list[str]] = []

    def runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        assert timeout == 2.5
        commands.append(argv)
        output = f"launcher log {{not json}}\nstatus: {json.dumps(payload)}\nfinished"
        return subprocess.CompletedProcess(argv, 0, output, "")

    stages: list[str] = []
    launcher = EmulatorLauncher(
        executable,
        timeout=0.5,
        poll_interval=0.001,
        command_timeout=2.5,
        runner=runner,
    )

    info = launcher.ensure_ready(on_progress=stages.append)

    assert info.is_android_started is True
    assert info.adb_host == "127.0.0.1"
    assert info.adb_port == 16484
    assert commands == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
    ]
    assert stages == ["checking", "launching", "waiting"]


def test_launcher_runs_commands_without_shell_in_a_hidden_window(tmp_path: Path, monkeypatch) -> None:
    from automatic_fishing.emulator import EmulatorLauncher

    executable = _create_executable(tmp_path)
    payload = json.dumps(
        {
            "is_process_started": True,
            "is_android_started": True,
            "adb_host_ip": "127.0.0.1",
            "adb_port": 16484,
        }
    )
    captured: list[tuple[list[str], dict[str, object]]] = []

    def fake_run(argv, **kwargs):
        captured.append((argv, kwargs))
        return subprocess.CompletedProcess(argv, 0, payload, "")

    monkeypatch.setattr(subprocess, "run", fake_run)

    EmulatorLauncher(
        executable,
        command_timeout=7.0,
    ).ensure_ready()

    assert [argv for argv, _kwargs in captured] == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
    ]
    for _argv, kwargs in captured:
        assert kwargs["shell"] is False
        assert kwargs["capture_output"] is True
        assert kwargs["text"] is True
        assert kwargs["timeout"] == 7.0
        assert kwargs["cwd"] == executable.parent
        assert kwargs["creationflags"] == subprocess.CREATE_NO_WINDOW
        startupinfo = kwargs["startupinfo"]
        assert startupinfo.dwFlags & subprocess.STARTF_USESHOWWINDOW
        assert startupinfo.wShowWindow == subprocess.SW_HIDE


def test_launcher_launches_once_then_waits_for_android_ready(tmp_path: Path) -> None:
    from automatic_fishing.emulator import EmulatorLauncher

    executable = _create_executable(tmp_path)
    responses = iter(
        [
            {
                "is_process_started": True,
                "is_android_started": False,
                "adb_host_ip": "",
                "adb_port": 0,
            },
            {
                "is_process_started": True,
                "is_android_started": True,
                "adb_host_ip": "127.0.0.1",
                "adb_port": 16484,
            },
        ]
    )
    commands: list[list[str]] = []

    def runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        return subprocess.CompletedProcess(argv, 0, json.dumps(next(responses)), "")

    stages: list[str] = []
    info = EmulatorLauncher(
        executable,
        timeout=0.2,
        poll_interval=0.001,
        runner=runner,
    ).ensure_ready(on_progress=stages.append)

    assert info.adb_ready is True
    assert stages == ["checking", "launching", "waiting"]
    assert commands == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
        [str(executable), "info", "--vmindex", "1"],
    ]


def test_launcher_launches_once_then_waits_without_adb_fields(
    tmp_path: Path,
) -> None:
    from automatic_fishing.emulator import EmulatorLauncher

    executable = _create_executable(tmp_path)
    responses = iter(
        [
            {
                "is_process_started": True,
                "is_android_started": False,
            },
            {
                "is_process_started": True,
                "is_android_started": True,
                "adb_host_ip": "127.0.0.1",
                "adb_port": 16484,
            },
        ]
    )
    commands: list[list[str]] = []

    def runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        return subprocess.CompletedProcess(argv, 0, json.dumps(next(responses)), "")

    stages: list[str] = []
    info = EmulatorLauncher(
        executable,
        timeout=0.2,
        poll_interval=0.001,
        runner=runner,
    ).ensure_ready(on_progress=stages.append)

    assert info.adb_ready is True
    assert stages == ["checking", "launching", "waiting"]
    assert commands == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
        [str(executable), "info", "--vmindex", "1"],
    ]


def test_launcher_launches_then_polls_stopped_official_instance_without_adb_fields(
    tmp_path: Path,
) -> None:
    from automatic_fishing.emulator import EmulatorLauncher

    executable = _create_executable(tmp_path)
    responses = iter(
        [
            {
                "name": "MuMu Player 12",
                "index": 0,
                "is_process_started": False,
                "is_android_started": False,
            },
            {
                "is_process_started": True,
                "is_android_started": False,
            },
            {
                "is_process_started": True,
                "is_android_started": True,
                "adb_host_ip": "127.0.0.1",
                "adb_port": 16484,
            },
        ]
    )
    commands: list[list[str]] = []

    def runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        return subprocess.CompletedProcess(argv, 0, json.dumps(next(responses)), "")

    stages: list[str] = []
    info = EmulatorLauncher(
        executable,
        timeout=0.2,
        poll_interval=0.001,
        runner=runner,
    ).ensure_ready(on_progress=stages.append)

    assert info.adb_ready is True
    assert stages == ["checking", "launching", "waiting"]
    assert commands == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
        [str(executable), "info", "--vmindex", "1"],
        [str(executable), "info", "--vmindex", "1"],
    ]


def test_launcher_uses_explicit_vm_index_for_launch_and_polling(tmp_path: Path) -> None:
    from automatic_fishing.emulator import EmulatorLauncher

    executable = _create_executable(tmp_path)
    responses = iter(
        [
            {
                "is_process_started": False,
                "is_android_started": False,
            },
            {
                "is_process_started": True,
                "is_android_started": True,
                "adb_host_ip": "127.0.0.1",
                "adb_port": 16484,
            },
        ]
    )
    commands: list[list[str]] = []

    def runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        return subprocess.CompletedProcess(argv, 0, json.dumps(next(responses)), "")

    info = EmulatorLauncher(
        executable,
        vm_index=2,
        timeout=0.2,
        poll_interval=0.001,
        runner=runner,
    ).ensure_ready()

    assert info.adb_ready is True
    assert commands == [
        [str(executable), "control", "--vmindex", "2", "launch"],
        [str(executable), "info", "--vmindex", "2"],
        [str(executable), "info", "--vmindex", "2"],
    ]


def test_launcher_starts_cold_default_instance_once_and_waits_for_adb(tmp_path: Path) -> None:
    from automatic_fishing.emulator import EmulatorLauncher

    executable = _create_executable(tmp_path)
    info_responses = iter(
        [
            {
                "is_process_started": False,
                "is_android_started": False,
                "adb_host_ip": "",
                "adb_port": 0,
            },
            {
                "is_process_started": True,
                "is_android_started": False,
                "adb_host_ip": "",
                "adb_port": 0,
            },
            {
                "is_process_started": True,
                "is_android_started": True,
                "adb_host_ip": "127.0.0.1",
                "adb_port": 16484,
            },
        ]
    )
    commands: list[list[str]] = []

    def runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        return subprocess.CompletedProcess(argv, 0, json.dumps(next(info_responses)), "")

    stages: list[str] = []
    info = EmulatorLauncher(
        executable,
        timeout=0.2,
        poll_interval=0.001,
        runner=runner,
    ).ensure_ready(on_progress=stages.append)

    assert info.adb_host == "127.0.0.1"
    assert info.adb_port == 16484
    assert stages == ["checking", "launching", "waiting"]
    assert commands == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
        [str(executable), "info", "--vmindex", "1"],
        [str(executable), "info", "--vmindex", "1"],
    ]


@pytest.mark.parametrize(
    "poll_failure",
    ["abnormal-exit", "empty-output", "query-timeout", "spawn-error"],
)
def test_launcher_continues_polling_after_query_unavailable(
    tmp_path: Path,
    poll_failure: str,
) -> None:
    from automatic_fishing.emulator import EmulatorLauncher

    executable = _create_executable(tmp_path)
    commands: list[list[str]] = []
    info_calls = 0

    def runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        nonlocal info_calls
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        info_calls += 1
        if info_calls == 1:
            if poll_failure == "abnormal-exit":
                return subprocess.CompletedProcess(argv, 3221226505, "", "")
            if poll_failure == "empty-output":
                return subprocess.CompletedProcess(argv, 0, " \n", "")
            if poll_failure == "query-timeout":
                raise subprocess.TimeoutExpired(argv, timeout)
            raise OSError("fake process unavailable")
        return subprocess.CompletedProcess(
            argv,
            0,
            json.dumps(
                {
                    "is_process_started": True,
                    "is_android_started": True,
                    "adb_host_ip": "127.0.0.1",
                    "adb_port": 16484,
                }
            ),
            "",
        )

    stages: list[str] = []
    info = EmulatorLauncher(
        executable,
        timeout=0.2,
        poll_interval=0.001,
        runner=runner,
    ).ensure_ready(on_progress=stages.append)

    assert info.adb_ready is True
    assert stages == ["checking", "launching", "waiting"]
    assert commands == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
        [str(executable), "info", "--vmindex", "1"],
    ]


def test_launcher_times_out_when_polling_queries_stay_unavailable(tmp_path: Path) -> None:
    from automatic_fishing.emulator import EmulatorLauncher, EmulatorTimeoutError

    executable = _create_executable(tmp_path)
    commands: list[list[str]] = []

    def runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        return subprocess.CompletedProcess(argv, 3221226505, "", "")

    stages: list[str] = []
    launcher = EmulatorLauncher(
        executable,
        timeout=0.02,
        poll_interval=0.001,
        runner=runner,
    )

    with pytest.raises(EmulatorTimeoutError, match="等待 MuMu 安卓与 ADB 就绪超时"):
        launcher.ensure_ready(on_progress=stages.append)

    assert stages == ["checking", "launching", "waiting"]
    assert commands[0] == [str(executable), "control", "--vmindex", "1", "launch"]
    assert len(commands) >= 2
    assert all(command[1] == "info" for command in commands[1:])


def test_launcher_reports_launch_command_failure(tmp_path: Path) -> None:
    from automatic_fishing.emulator import EmulatorLauncher, EmulatorStartError

    executable = _create_executable(tmp_path)
    launch_commands: list[list[str]] = []

    def failed_launch(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        launch_commands.append(argv)
        return subprocess.CompletedProcess(argv, 3, "", "launch failed")

    with pytest.raises(EmulatorStartError, match=r"启动 MuMu 实例 1 失败.*launch failed"):
        EmulatorLauncher(executable, runner=failed_launch).ensure_ready()
    assert launch_commands == [[str(executable), "control", "--vmindex", "1", "launch"]]


def test_launcher_rejects_corrupt_polling_info_output(tmp_path: Path) -> None:
    from automatic_fishing.emulator import EmulatorLauncher, EmulatorStartError

    executable = _create_executable(tmp_path)
    commands: list[list[str]] = []

    def corrupt_output(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        return subprocess.CompletedProcess(argv, 0, "not-json {broken", "warning")

    with pytest.raises(EmulatorStartError, match="无法解析 MuMu 状态信息"):
        EmulatorLauncher(executable, runner=corrupt_output).ensure_ready()
    assert commands == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
    ]


def test_launcher_rejects_incomplete_polling_info(tmp_path: Path) -> None:
    from automatic_fishing.emulator import EmulatorLauncher, EmulatorStartError

    executable = _create_executable(tmp_path)
    commands: list[list[str]] = []

    def incomplete_runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        return subprocess.CompletedProcess(
            argv,
            0,
            json.dumps({"is_process_started": False}),
            "",
        )

    with pytest.raises(EmulatorStartError, match="不完整"):
        EmulatorLauncher(executable, runner=incomplete_runner).ensure_ready()
    assert commands == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
    ]


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("is_process_started", "false"),
        ("is_android_started", 0),
        ("adb_host_ip", None),
        ("adb_port", "0"),
        ("adb_port", True),
        ("adb_port", 70000),
    ],
)
def test_launcher_rejects_invalid_polling_info_types(
    tmp_path: Path, field: str, invalid_value: object
) -> None:
    from automatic_fishing.emulator import EmulatorLauncher, EmulatorStartError

    executable = _create_executable(tmp_path)
    payload: dict[str, object] = {
        "is_process_started": False,
        "is_android_started": False,
        "adb_host_ip": "",
        "adb_port": 0,
    }
    payload[field] = invalid_value
    commands: list[list[str]] = []

    def invalid_runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        return subprocess.CompletedProcess(argv, 0, json.dumps(payload), "")

    with pytest.raises(EmulatorStartError, match=r"类型|范围"):
        EmulatorLauncher(executable, runner=invalid_runner).ensure_ready()
    assert commands == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
    ]


@pytest.mark.parametrize(
    ("adb_fields", "message"),
    [
        pytest.param({}, "缺少字段 adb_host_ip、adb_port", id="missing-both"),
        pytest.param({"adb_host_ip": "127.0.0.1"}, "缺少字段 adb_port", id="missing-port"),
        pytest.param({"adb_port": 16484}, "缺少字段 adb_host_ip", id="missing-host"),
        pytest.param(
            {"adb_host_ip": "", "adb_port": 16484},
            "adb_host_ip 不能为空",
            id="empty-host",
        ),
        pytest.param(
            {"adb_host_ip": "   ", "adb_port": 16484},
            "adb_host_ip 不能为空",
            id="blank-host",
        ),
        pytest.param(
            {"adb_host_ip": "127.0.0.1", "adb_port": 0},
            "adb_port 必须在 1–65535 之间",
            id="zero-port",
        ),
        pytest.param(
            {"adb_host_ip": "127.0.0.1", "adb_port": 65536},
            "adb_port 必须在 0–65535 之间",
            id="port-overflow",
        ),
        pytest.param(
            {"adb_host_ip": "127.0.0.1", "adb_port": -1},
            "adb_port 必须在 0–65535 之间",
            id="negative-port",
        ),
    ],
)
def test_launcher_rejects_android_started_with_missing_or_invalid_adb_info(
    tmp_path: Path,
    adb_fields: dict[str, object],
    message: str,
) -> None:
    from automatic_fishing.emulator import EmulatorLauncher, EmulatorStartError

    executable = _create_executable(tmp_path)
    payload: dict[str, object] = {
        "is_process_started": True,
        "is_android_started": True,
        **adb_fields,
    }
    commands: list[list[str]] = []

    def runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        return subprocess.CompletedProcess(argv, 0, json.dumps(payload), "")

    with pytest.raises(EmulatorStartError, match=message):
        EmulatorLauncher(
            executable,
            timeout=0.02,
            poll_interval=0.001,
            runner=runner,
        ).ensure_ready()
    assert commands == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
    ]


def test_launcher_reports_launch_timeout_immediately(tmp_path: Path) -> None:
    from automatic_fishing.emulator import EmulatorLauncher, EmulatorStartError

    executable = _create_executable(tmp_path)
    commands: list[list[str]] = []

    def timed_out_launch(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        commands.append(argv)
        raise subprocess.TimeoutExpired(argv, timeout)

    with pytest.raises(EmulatorStartError, match="MuMu 实例启动超时"):
        EmulatorLauncher(
            executable,
            command_timeout=0.25,
            runner=timed_out_launch,
        ).ensure_ready()
    assert commands == [[str(executable), "control", "--vmindex", "1", "launch"]]


def test_launcher_times_out_when_android_or_adb_never_becomes_ready(tmp_path: Path) -> None:
    from automatic_fishing.emulator import (
        EmulatorLauncher,
        EmulatorTimeoutError,
    )

    executable = _create_executable(tmp_path)
    commands: list[list[str]] = []

    def waiting_runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        return subprocess.CompletedProcess(
            argv,
            0,
            json.dumps(
                {
                    "is_process_started": True,
                    "is_android_started": False,
                }
            ),
            "",
        )

    stages: list[str] = []
    launcher = EmulatorLauncher(
        executable,
        timeout=0.02,
        poll_interval=0.002,
        runner=waiting_runner,
    )

    with pytest.raises(EmulatorTimeoutError, match="等待 MuMu 安卓与 ADB 就绪超时"):
        launcher.ensure_ready(on_progress=stages.append)

    assert stages == ["checking", "launching", "waiting"]
    assert len(commands) >= 2
    assert commands[0] == [str(executable), "control", "--vmindex", "1", "launch"]
    assert all(command[1] == "info" for command in commands[1:])


def test_launcher_rejects_inconsistent_polling_process_state(
    tmp_path: Path,
) -> None:
    from automatic_fishing.emulator import EmulatorLauncher, EmulatorStartError

    executable = _create_executable(tmp_path)
    commands: list[list[str]] = []
    payload = {
        "is_process_started": False,
        "is_android_started": True,
        "adb_host_ip": "",
        "adb_port": 0,
    }

    def inconsistent_runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        return subprocess.CompletedProcess(argv, 0, json.dumps(payload), "")

    launcher = EmulatorLauncher(
        executable,
        timeout=0.05,
        poll_interval=0.005,
        runner=inconsistent_runner,
    )

    with pytest.raises(EmulatorStartError, match="不一致"):
        launcher.ensure_ready()
    assert commands == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
    ]


def test_launcher_cancellation_stops_waiting_without_stopping_emulator(tmp_path: Path) -> None:
    from automatic_fishing.emulator import EmulatorCancelled, EmulatorLauncher

    executable = _create_executable(tmp_path)
    cancel_event = threading.Event()
    commands: list[list[str]] = []

    def runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        del timeout
        commands.append(argv)
        if argv[1] == "control":
            return subprocess.CompletedProcess(argv, 0, "launch requested", "")
        cancel_event.set()
        payload = {
            "is_process_started": False,
            "is_android_started": False,
        }
        return subprocess.CompletedProcess(argv, 0, json.dumps(payload), "")

    launcher = EmulatorLauncher(
        executable,
        timeout=1.0,
        poll_interval=0.25,
        runner=runner,
    )
    started_at = time.monotonic()

    with pytest.raises(EmulatorCancelled, match="取消"):
        launcher.ensure_ready(cancel_event=cancel_event)

    assert time.monotonic() - started_at < 0.2
    assert commands == [
        [str(executable), "control", "--vmindex", "1", "launch"],
        [str(executable), "info", "--vmindex", "1"],
    ]


def test_launcher_does_not_launch_when_already_cancelled(tmp_path: Path) -> None:
    from automatic_fishing.emulator import EmulatorCancelled, EmulatorLauncher

    executable = _create_executable(tmp_path)
    cancel_event = threading.Event()
    cancel_event.set()

    def unexpected_runner(argv: list[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
        raise AssertionError(f"不应执行命令：{argv} / {timeout}")

    with pytest.raises(EmulatorCancelled):
        EmulatorLauncher(executable, runner=unexpected_runner).ensure_ready(cancel_event=cancel_event)
