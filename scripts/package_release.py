"""审计并生成可公开分发的 Windows 发布压缩包及 SHA-256。"""

from __future__ import annotations

import hashlib
import os
import sys
import zipfile
from pathlib import Path

from audit_package import audit_package

from automatic_fishing import __version__


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def create_release_archive(package_root: Path, output: Path) -> str:
    package_root = package_root.resolve()
    output = output.resolve()
    issues = audit_package(package_root, workspace=Path(__file__).resolve().parents[1])
    if issues:
        raise RuntimeError("发布包审计失败：" + "；".join(issues))

    temporary = output.with_suffix(output.suffix + ".tmp")
    with zipfile.ZipFile(
        temporary,
        mode="w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=6,
        allowZip64=True,
    ) as archive:
        for path in sorted(package_root.rglob("*")):
            if path.is_file():
                arcname = (Path(package_root.name) / path.relative_to(package_root)).as_posix()
                archive.write(path, arcname)
    os.replace(temporary, output)
    digest = sha256(output)
    (output.parent / f"{output.name}.sha256").write_text(
        f"{digest}  {output.name}\n",
        encoding="ascii",
        newline="\n",
    )
    return digest


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    project_root = Path(__file__).resolve().parents[1]
    package_root = project_root / "dist" / "AutomaticFishing"
    if not package_root.is_dir():
        print(f"打包失败：目录不存在：{package_root}")
        return 1
    output = project_root / "dist" / f"Automatic-Fishing-v{__version__}-windows-x64.zip"
    try:
        digest = create_release_archive(package_root, output)
    except RuntimeError as exc:
        print(str(exc))
        return 1
    print(f"发布包已生成：{output}")
    print(f"SHA-256：{digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
