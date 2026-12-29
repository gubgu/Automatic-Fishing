"""不修改系统状态的安装环境检查。"""

from __future__ import annotations

import importlib
import importlib.metadata
import shutil
import subprocess
import sys
from dataclasses import dataclass

from .config import AppConfig
from .paths import AppPaths


@dataclass(frozen=True, slots=True)
class CheckResult:
    name: str
    ok: bool
    detail: str
    required: bool = True


def run_environment_checks(
    paths: AppPaths,
    config: AppConfig,
    *,
    skip_adb: bool = False,
) -> list[CheckResult]:
    results: list[CheckResult] = []
    python_ok = sys.version_info >= (3, 11)
    results.append(
        CheckResult(
            "Python",
            python_ok,
            sys.version.split()[0],
        )
    )
    for distribution, import_name in (
        ("maafw", "maa"),
        ("opencv-python-headless", "cv2"),
        ("numpy", "numpy"),
    ):
        try:
            module = importlib.import_module(import_name)
            try:
                version = importlib.metadata.version(distribution)
            except importlib.metadata.PackageNotFoundError:
                # PyInstaller 单目录产物里模块可用，但发行包元数据可能被裁剪或改名。
                version = getattr(module, "__version__", "bundled")
            results.append(CheckResult(distribution, True, version))
        except Exception as exc:
            results.append(CheckResult(distribution, False, str(exc)))

    pyside_checked = False
    for distribution in ("PySide6-Essentials", "PySide6"):
        try:
            module = importlib.import_module("PySide6")
            try:
                version = importlib.metadata.version(distribution)
            except importlib.metadata.PackageNotFoundError:
                version = getattr(module, "__version__", "bundled")
            results.append(CheckResult(distribution, True, version))
            pyside_checked = True
            break
        except Exception:
            continue
    if not pyside_checked:
        results.append(CheckResult("PySide6", False, "未安装 PySide6-Essentials 或 PySide6"))

    adb = config.device.adb_path.strip() or shutil.which("adb") or ""
    if adb:
        adb_exe = shutil.which(adb) or adb
        try:
            completed = subprocess.run(
                [adb_exe, "version"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=8,
                check=False,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            first_line = (completed.stdout or completed.stderr).splitlines()[0]
            results.append(
                CheckResult(
                    "ADB",
                    completed.returncode == 0,
                    f"{adb_exe} | {first_line}",
                    required=not skip_adb,
                )
            )
        except Exception as exc:
            results.append(
                CheckResult(
                    "ADB",
                    False,
                    f"{adb_exe} | {exc}",
                    required=not skip_adb,
                )
            )
    else:
        results.append(
            CheckResult(
                "ADB",
                False,
                "PATH 未找到 adb"
                + ("（CI 构建检查跳过）" if skip_adb else "，请在 config/config.json 设置 device.adb_path"),
                required=not skip_adb,
            )
        )

    try:
        from maa.toolkit import Toolkit

        try:
            Toolkit.init_option(paths.project_dir)
        except Exception:
            pass
        devices = Toolkit.find_adb_devices(adb_exe if adb else None)
        detail = (
            " | ".join(f"{item.name}@{item.address}" for item in devices)
            if devices
            else "当前未发现运行中的模拟器（不影响安装检查）"
        )
        results.append(CheckResult("MuMu/ADB 设备", bool(devices), detail, required=False))
    except Exception as exc:
        results.append(CheckResult("MuMu/ADB 设备", False, f"无法枚举：{exc}", required=False))

    for name, path in (
        ("配置读取", paths.config_file),
        ("识别资源目录", paths.packaged_resource_dir),
        ("模板目录", paths.templates_dir),
    ):
        exists = path.exists()
        results.append(
            CheckResult(
                name,
                exists,
                str(path),
                required=name != "模板目录",
            )
        )
    ocr_dir = paths.ocr_model_dir(config.ocr.model)
    required_ocr = ("det.onnx", "rec.onnx", "keys.txt")
    missing_ocr = [name for name in required_ocr if not (ocr_dir / name).is_file()]
    results.append(
        CheckResult(
            "MaaCommonAssets OCR",
            not missing_ocr,
            (
                f"{ocr_dir} | det/rec/keys 完整"
                if not missing_ocr
                else f"缺少 {', '.join(missing_ocr)}：{ocr_dir}"
            ),
            required=config.ocr.enabled,
        )
    )
    return results


def format_checks(results: list[CheckResult]) -> str:
    lines = ["Automatic Fishing - 环境检查", ""]
    required_ok = True
    for item in results:
        marker = "PASS" if item.ok else ("INFO" if not item.required else "FAIL")
        requirement = "必需" if item.required else "可选"
        lines.append(f"[{marker}] {item.name}（{requirement}）: {item.detail}")
        if item.required and not item.ok:
            required_ok = False
    lines.extend(
        [
            "",
            "结论：" + ("必需项全部通过。" if required_ok else "存在未通过的必需项。"),
            "提示：环境检查通过不等于真实游戏识别已校准；后者需要实机截图与模拟器测试。",
        ]
    )
    return "\n".join(lines)
