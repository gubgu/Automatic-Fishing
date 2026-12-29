"""路径安全小工具。"""

from __future__ import annotations

from pathlib import Path


def ensure_within(path: Path, parent: Path) -> Path:
    """解析路径并确认它位于指定目录内；用于未来写入用户捕获帧。"""

    resolved = path.resolve()
    root = parent.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError(f"路径越出允许目录：{resolved}")
    return resolved
