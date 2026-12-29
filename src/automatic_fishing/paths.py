"""开发环境与 PyInstaller 打包环境下的路径解析。"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class AppPaths:
    project_dir: Path
    packaged_resource_dir: Path
    config_file: Path
    writable_config_file: Path
    templates_dir: Path
    logs_dir: Path
    samples_dir: Path

    @classmethod
    def discover(cls) -> AppPaths:
        package_dir = Path(__file__).resolve().parent
        packaged_resources = package_dir / "resources"
        if getattr(sys, "frozen", False):
            app_dir = Path(sys.executable).resolve().parent
            local_data = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
            writable_dir = local_data / "AutomaticFishing"
            project_dir = app_dir
            portable_config = app_dir / "config" / "config.json"
            user_config = writable_dir / "config.json"
            bundled_config = packaged_resources / "default_config.json"
            config_file = next(
                (path for path in (portable_config, user_config, bundled_config) if path.exists()),
                bundled_config,
            )
            writable_config_file = user_config
            logs_dir = writable_dir / "logs"
            samples_dir = writable_dir / "captures"
        else:
            project_dir = package_dir.parents[1]
            config_file = project_dir / "config" / "config.json"
            writable_config_file = config_file
            logs_dir = project_dir / "logs"
            samples_dir = project_dir / "samples" / "captures"
        return cls(
            project_dir=project_dir,
            packaged_resource_dir=packaged_resources,
            config_file=config_file,
            writable_config_file=writable_config_file,
            templates_dir=project_dir / "assets" / "templates",
            logs_dir=logs_dir,
            samples_dir=samples_dir,
        )

    @property
    def default_config_file(self) -> Path:
        return self.packaged_resource_dir / "default_config.json"

    @property
    def pipeline_dir(self) -> Path:
        return self.packaged_resource_dir / "maa_bundle"

    def ocr_model_dir(self, model: str) -> Path:
        return self.pipeline_dir / "model" / "ocr" / model
