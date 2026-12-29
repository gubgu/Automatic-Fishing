from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = PROJECT_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


def _load_script(name: str):
    path = SCRIPTS_DIR / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


audit_package_module = _load_script("audit_package")
package_release_module = _load_script("package_release")


def test_clean_package_passes_privacy_audit(tmp_path: Path) -> None:
    package = tmp_path / "AutomaticFishing"
    (package / "config").mkdir(parents=True)
    (package / "config" / "config.json").write_text('{"address":"127.0.0.1:7555"}', encoding="utf-8")

    issues = audit_package_module.audit_package(
        package,
        home=Path("C:/Users/Example"),
        workspace=Path("E:/work/AutomaticFishing"),
    )

    assert issues == []


def test_runtime_log_and_private_path_are_rejected_without_echoing_value(tmp_path: Path) -> None:
    package = tmp_path / "AutomaticFishing"
    log = package / "debug" / "maafw.log"
    log.parent.mkdir(parents=True)
    log.write_text(
        "Working E:/work/AutomaticFishing; user=Example; home=C:/Users/Example",
        encoding="utf-8",
    )

    issues = audit_package_module.audit_package(
        package,
        home=Path("C:/Users/Example"),
        workspace=Path("E:/work/AutomaticFishing"),
    )
    joined = "\n".join(issues)

    assert any("运行时残留" in issue for issue in issues)
    assert any("构建用户目录" in issue for issue in issues)
    assert "Example" not in joined
    assert "E:/work/AutomaticFishing" not in joined


def test_release_archive_excludes_runtime_logs_and_writes_checksum(tmp_path: Path) -> None:
    package = tmp_path / "AutomaticFishing"
    (package / "config").mkdir(parents=True)
    (package / "config" / "config.json").write_text("{}", encoding="utf-8")
    output = tmp_path / "Automatic-Fishing-v0.2.1-windows-x64.zip"

    digest = package_release_module.create_release_archive(package, output)

    content = output.read_bytes()
    assert b"AutomaticFishing/config/config.json" in content
    assert b"AutomaticFishing/debug/maafw.log" not in content
    assert (tmp_path / f"{output.name}.sha256").read_text(encoding="ascii").startswith(digest)
