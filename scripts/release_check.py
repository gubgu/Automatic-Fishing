"""发布前一致性、模型完整性与模板检查。"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tomllib
from pathlib import Path

from automatic_fishing import __version__
from automatic_fishing.config_schema import build_config_schema

MODEL_SHA256 = {
    "det.onnx": "767e663dded50813dca0abc9a49859e345e0f74a48b387661188f096a9211d74",
    "rec.onnx": "da4815ea386ee8083be319da8d20e70f4fdb0b6404ba0d2da7f675831e1b37fa",
    "keys.txt": "28b2362ad4ab2dc38769aa72feb535e3a9ddb3fd2a7585a05920e6393b1dc7f7",
}


def sha256(path: Path, *, normalize_text: bool = False) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            if normalize_text:
                block = block.replace(b"\r\n", b"\n")
            digest.update(block)
    return digest.hexdigest()


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    root = Path(__file__).resolve().parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["version"] == __version__, "pyproject 与包版本不一致"
    schema = json.loads((root / "config/config.schema.json").read_text(encoding="utf-8"))
    assert schema == build_config_schema(), "配置 Schema 未同步"
    model_dir = root / "src/automatic_fishing/resources/maa_bundle/model/ocr/ppocr_v4_zh_cn"
    for name, expected in MODEL_SHA256.items():
        path = model_dir / name
        assert path.is_file() and path.stat().st_size > 0, f"缺少模型文件：{name}"
        if expected:
            actual = sha256(path, normalize_text=name.endswith(".txt"))
            assert actual == expected, f"模型哈希变化：{name}"
    for label in ("success", "failure"):
        assert (root / "assets/templates" / label / "README.md").is_file()
    try:
        tracked = subprocess.check_output(
            ["git", "ls-files", "assets/templates"],
            cwd=root,
            text=True,
        ).splitlines()
    except (OSError, subprocess.CalledProcessError):
        tracked = []
    tracked_pictures = [
        path for path in tracked if Path(path).suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
    ]
    assert not tracked_pictures, f"公开仓库不得跟踪游戏画面派生模板：{tracked_pictures}"
    print(f"发布检查通过：版本 {__version__}，模型 3 个，公开模板目录无游戏图片")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
