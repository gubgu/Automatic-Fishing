"""为单目录 PyInstaller 产物生成不可变构建清单。"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from automatic_fishing import __version__


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "dist",
        nargs="?",
        type=Path,
        default=Path("dist/AutomaticFishing"),
    )
    args = parser.parse_args()
    root = args.dist.resolve()
    exe = root / "AutomaticFishing.exe"
    if not exe.is_file():
        raise SystemExit(f"找不到构建产物：{exe}")
    model_root = root / "_internal/automatic_fishing/resources/maa_bundle/model/ocr/ppocr_v4_zh_cn"
    files = {
        "exe": exe,
        "config": root / "config/config.json",
        "det.onnx": model_root / "det.onnx",
        "rec.onnx": model_root / "rec.onnx",
        "keys.txt": model_root / "keys.txt",
    }
    manifest = {
        "schema": 1,
        "version": __version__,
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "channel": "local-build",
        "files": {
            name: {"path": str(path.relative_to(root)), "sha256": sha256(path)}
            for name, path in files.items()
        },
    }
    output = root / "BUILD_MANIFEST.json"
    output.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"构建清单：{output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
