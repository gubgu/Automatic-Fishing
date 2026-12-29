"""用 JSON Schema 与运行时校验器双重检查配置。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from jsonschema import Draft202012Validator

from automatic_fishing.config import AppConfig
from automatic_fishing.config_schema import build_config_schema


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    root = Path(__file__).resolve().parents[1]
    schema_path = root / "config" / "config.schema.json"
    config_path = root / "config" / "config.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    assert schema == build_config_schema(), "静态 Schema 已过期，请运行 --export-schema 重新生成"
    data = json.loads(config_path.read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(data)
    AppConfig.load(config_path)
    print(f"配置有效：{config_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
