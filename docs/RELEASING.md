# 发布与回滚

## 本地发布前检查

```powershell
uv sync --frozen
uv run python scripts/validate_config.py
uv run python scripts/release_check.py
uv run ruff check .
uv run ruff format --check .
uv run pytest --cov=automatic_fishing --cov-report=term-missing -q
cmd /c build.bat
uv run python scripts/package_release.py
```

`build.bat` 会运行环境检查并生成 `dist/AutomaticFishing/BUILD_MANIFEST.json`。
它会清除自检产生的 `debug/maafw.log` 与 `config/maa_option.json`，并执行发布包隐私审计。
清单记录版本、构建时间及 exe、配置、三个 OCR 模型文件的 SHA-256。
`package_release.py` 再次审计目录后生成 zip 与 `.sha256`；审计失败时拒绝打包。

## 版本与通道

- 正式版：仅累计修复和真实设备浸泡测试后升 MINOR/PATCH。
- Beta：允许高频资源和参数调整，产物名与正式版分开，不覆盖正式配置。
- 更新前备份 `config.json` 与模板；应用运行中不允许替换资源或模型。
- 配置含 `config_version`。新程序可读旧配置；旧程序遇到更高版本必须拒绝加载。

## 发布产物

保留整个 `AutomaticFishing` 目录，至少包含：

- `AutomaticFishing.exe`
- `_internal/`（MaaFramework、Qt、OpenCV、OCR 模型）
- `config/config.json` 与 `config/config.schema.json`
- `assets/templates/`
- `BUILD_MANIFEST.json`

首次发布/签名/自动更新需要额外凭据与明确授权。本仓库当前只自动构建 CI 工件，
不自动创建公开 Release、不上传第三方商店或付费分发平台。

## 回滚

1. 停止当前任务和程序。
2. 保留当前 `config.json`、模板与 `logs/telemetry` 供诊断。
3. 恢复上一完整目录或上一个 CI 工件；不要混用新旧 `_internal`。
4. 若配置被正式版写过，确认旧版本可接受或恢复升级前的 `.bak`。
5. 用 `AutomaticFishing.exe --check` 和一轮校准只观察模式验证。
