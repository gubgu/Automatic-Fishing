"""审计 PyInstaller 发布目录，阻止运行时日志和本机信息随包分发。"""

from __future__ import annotations

import re
import sys
from pathlib import Path

RUNTIME_DIRECTORIES = ("debug", "logs", "samples/captures")
FORBIDDEN_FILES = {"config/maa_option.json"}
TEXT_SUFFIXES = {
    ".cfg",
    ".csv",
    ".html",
    ".ini",
    ".json",
    ".log",
    ".md",
    ".txt",
    ".toml",
    ".xml",
    ".yaml",
    ".yml",
}
SENSITIVE_SUFFIXES = {
    ".har",
    ".jsonl",
    ".kdbx",
    ".key",
    ".p12",
    ".pcap",
    ".pem",
    ".pfx",
}
CONTENT_RULES = {
    "Windows 用户目录": re.compile(r"[A-Za-z]:[\\/]Users[\\/][^\\/\s]+", re.IGNORECASE),
    "Unix 用户目录": re.compile(r"/(?:home|Users)/[^/\s]+"),
    "邮箱地址": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "GitHub 令牌": re.compile(r"(?:ghp_|github_pat_)[A-Za-z0-9_]{20,}"),
    "API 密钥": re.compile(r"(?:sk-|AKIA)[A-Za-z0-9_-]{16,}"),
    "私钥": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "凭据赋值": re.compile(
        r"(?i)\b(?:password|passwd|api[_-]?key|secret|cookie)\b\s*[:=]\s*['\"]?[^\s'\"]{6,}"
    ),
}


def _relative(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _encoded_tokens(value: str) -> tuple[bytes, ...]:
    variants = {value, value.replace("\\", "/")}
    encoded: list[bytes] = []
    for variant in variants:
        encoded.append(variant.encode("utf-8", errors="ignore"))
        encoded.append(variant.encode("utf-16le", errors="ignore"))
    return tuple(encoded)


def _private_tokens(home: Path, workspace: Path) -> dict[str, tuple[bytes, ...]]:
    tokens: dict[str, tuple[bytes, ...]] = {
        "构建工作区绝对路径": _encoded_tokens(str(workspace)),
        "构建用户目录": _encoded_tokens(str(home)),
    }
    if len(home.name) >= 4:
        tokens["构建用户名"] = _encoded_tokens(home.name)
    return tokens


def audit_package(
    package_root: Path,
    *,
    home: Path | None = None,
    workspace: Path | None = None,
) -> list[str]:
    """返回面向用户的审计问题列表；问题文本不包含命中的敏感值。"""

    package_root = package_root.resolve()
    home = (home or Path.home()).resolve()
    workspace = (workspace or Path(__file__).resolve().parents[1]).resolve()
    issues: set[str] = set()
    private_tokens = _private_tokens(home, workspace)

    for path in package_root.rglob("*"):
        if not path.is_file():
            continue
        relative = _relative(path, package_root)
        lower = relative.lower()
        parts = tuple(part.lower() for part in Path(relative).parts)

        for runtime_dir in RUNTIME_DIRECTORIES:
            prefix = tuple(runtime_dir.split("/"))
            if parts[: len(prefix)] == prefix:
                issues.add(f"运行时残留不应随包分发：{relative}")

        if lower in FORBIDDEN_FILES or path.name.lower() == ".env" or path.name.lower().startswith(".env."):
            issues.add(f"本机状态或环境文件不应随包分发：{relative}")

        suffix = path.suffix.lower()
        if suffix in SENSITIVE_SUFFIXES:
            issues.add(f"敏感类型文件不应随包分发：{relative}")

        # 第三方依赖位于 _internal 下，可能自带构建机器路径；这里重点审计本项目
        # 会直接产生或复制的文件，以及可执行的入口与自有资源。
        own_file = parts[0] != "_internal" or parts[:2] == ("_internal", "automatic_fishing")
        if not own_file:
            continue

        try:
            payload = path.read_bytes()
        except OSError:
            issues.add(f"无法审计文件：{relative}")
            continue
        for label, encoded_values in private_tokens.items():
            if any(token and token in payload for token in encoded_values):
                issues.add(f"{label}不应出现在发布文件：{relative}")

        if suffix in TEXT_SUFFIXES and len(payload) <= 2 * 1024 * 1024:
            text = payload.decode("utf-8", errors="ignore")
            for label, rule in CONTENT_RULES.items():
                if rule.search(text):
                    issues.add(f"{label}不应出现在发布文件：{relative}")

    return sorted(issues)


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    project_root = Path(__file__).resolve().parents[1]
    package_root = project_root / "dist" / "AutomaticFishing"
    if not package_root.is_dir():
        print(f"发布包隐私审计失败：目录不存在：{package_root}")
        return 1
    issues = audit_package(package_root, workspace=project_root)
    if issues:
        print("发布包隐私审计失败：")
        for issue in issues:
            print(f"- {issue}")
        return 1
    print("发布包隐私审计通过：无运行时日志、本机路径、用户名或凭据")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
