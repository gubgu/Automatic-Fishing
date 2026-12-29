# 参与开发

感谢提交问题、样本或改进。

## 开发流程

```powershell
uv sync --frozen
uv run python scripts/validate_config.py
uv run python scripts/release_check.py
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

修改识别或控制逻辑时，请同时添加：

- 能复现问题的最小合成测试。
- 不包含玩家名的脱敏样本或离线轨迹。
- 失败/未知时的遥测字段说明。

禁止提交账号凭据、Cookie、密钥、带玩家名的实机截图和 `logs/` 运行数据。

## Pull Request

- 说明问题、行为和验证命令。
- GUI 或识别参数变化请更新 README/CHANGELOG。
- 新模型或第三方素材必须写明来源、版本、SHA-256 与许可。
- 不接受绕过检测、隐藏自动化、读取游戏内存或伪造网络通信的功能。
