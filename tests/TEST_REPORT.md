# 测试报告

- 测试日期：2026-12-29
- 项目：Automatic Fishing 0.2.1
- 平台：Windows 10.0.26300 x64
- Python：3.11.5
- uv：0.14.0
- MaaFw：v6.0.0（`importlib.metadata` 版本字符串为 `v6.0.0`）
- ADB：Android Debug Bridge 1.0.41 / 37.0.3
- 依赖：NumPy 2.4.6、opencv-python-headless 4.14.0.94、PySide6-Essentials 6.12.1
- OCR：MaaCommonAssets `ppocr_v4/zh_cn` @ `dabcd4681ac990dc4361de26416d986abd80e4aa`（MIT）

## 结论摘要

- 自动化测试：**63 passed**，没有跳过项（包含真实 MaaFramework + MaaCommonAssets OCR 推理）。
- 覆盖率：**72%**（总体）；状态机 87%、安全预算 100%、遥测 88%、离线回放 85%、后台服务 80%。
  Maa 真机适配层主要靠单独的真实设备检查验证，普通 pytest 覆盖较低。
- 静态检查：`ruff check .` 与 `ruff format --check .` 通过；`compileall` 通过；`uv lock --check` 通过。
- 真实 MuMu：连接、720×1280 截图、一次显式坐标点击、Maa `Tasker → CustomAction` 3 帧无点击调度
  均通过。
- 真实样本：两段判定、区外扣时、成功/失败文字模板均已验证；“时间到了！”真实失败原图已取得。
- PyInstaller：单目录构建、产物 `--check`、offscreen GUI 启动冒烟均通过。

## 执行的命令与结果

| 命令/动作 | 实际结果 |
|---|---|
| `uv run pytest -q` | `63 passed in 3.01s` |
| `uv run pytest --cov=automatic_fishing --cov-report=term -q` | `63 passed`，总计 2582 条语句、712 条未覆盖、72% |
| `uv run ruff check .` | `All checks passed!` |
| `uv run ruff format --check .` | `66 files already formatted` |
| `uv run python -m compileall -q src scripts tests` | 退出码 0 |
| `uv lock --check` | 依赖锁定一致，32 个包已解析（含开发期 jsonschema） |
| `cmd.exe /c install.bat` | 依赖检查、Python/包/ADB/配置/资源检查通过 |
| `uv run python -m automatic_fishing --check` | 所有必需项 PASS；MuMu/ADB 设备项 PASS |
| `cmd.exe /c build.bat` | PyInstaller 6.22.3 构建成功；产物检查 PASS；运行日志清理和隐私审计 PASS |
| 打包 exe 设置 `QT_QPA_PLATFORM=offscreen` 启动 4 秒 | 进程持续存活；测试后只终止该测试进程 |
| Windows 原生 Qt 平台渲染主窗口并抓取 1320×860 图像 | 中文正常显示；控制区、实时/预览页、统计和日志布局无重叠 |

打包产物：`dist/AutomaticFishing/AutomaticFishing.exe`，单目录总大小约 **340 MB**
（含约 15.5 MB 的 MaaCommonAssets PP-OCR v4 中文模型）。

### 0.2.0 工程增强验证

- `scripts/validate_config.py`：静态 Schema 与运行时加载均通过。
- `scripts/release_check.py`：版本 0.2.1、3 个模型文件 SHA-256、公开模板目录无游戏图片。
- 配置迁移测试确认 v1 内存迁移到 v2、覆盖前生成 `.bak`、未来高版本拒绝加载。
- Service 假后端测试确认安全预算停机后写入 `session_start / safety_stop / session_end`
  JSONL，并生成含遮罩帧和 `metadata.json` 的诊断目录。
- 离线回放用纯控制逻辑产生多次合法命中，不访问设备。
- GitHub Actions 工作流已写入仓库；本地未执行远端 runner，首次 push 后才会实际运行。

## 自动化测试覆盖内容

| 文件 | 主要断言 |
|---|---|
| `test_config.py` | 六类 HSV 目标、v1→v2 迁移、覆盖前备份、未来版本拒绝、JSON Schema、非法 ROI |
| `test_vision.py` | 合成目标、遮挡后近邻合并、区外不触发、缩放坐标回映、绿色继续按钮、真实成功/失败模板就绪 |
| `test_state_machine.py` | 第一段拉钩只点一次、遮挡不重复触发、速度预测/内部安全边界、第二段多次命中、窄黄框宽度恢复、结果超时持续等待、结算/奖励/大厅继续、最大轮数 |
| `test_service.py` | 两轮闭环、点击失败、调度取消、OCR 提示/失败、安全预算停机、遥测 JSONL、诊断快照 |
| `test_backend_contract.py` | 已安装 MaaFw 版本为 6.0.0、官方方法/构造参数存在、真实 Maa Resource 能注册 CustomAction 并加载项目流水线 |
| `test_ocr.py` | OCR 标点归一、拉钩/成功/失败/奖励文字语义、失败优先级与最高置信度框 |
| `test_gui_smoke.py` | PySide6 offscreen 主窗口创建、异步连接、按钮状态、设备信息 |
| `test_app_cli.py` | `--generate-config` 默认值覆盖；带类型、limit、instance、dev 的 generate 参数测试在 `test_cli_options.py` |
| `test_safety_telemetry.py` | 四类安全停机、JSONL 记录、帧环上限、遮罩、诊断元数据 |
| `test_replay.py` | 离线标记轨迹多次安全命中 |
| `test_cli_options.py` | direct-run、instance、duration、max-rounds、allow-multiple、单实例命名 |
| `test_package_audit.py` | 检测运行时日志、用户名/绝对路径但不在报错中回显；发布 zip 不含日志并生成校验和 |

## 真实 MuMu / MaaFramework 验证

### 已实际通过

1. `Toolkit.find_adb_devices` / `adb connect` 发现 `127.0.0.1:7555`。
2. `AdbController.post_connection().wait()` 成功，`controller.connected` 有效。
3. `post_screencap().wait().get()` 返回真实 **720×1280 BGR** 图像。
4. `scripts/device_probe.py --click 360 1080` 发送一次用户明确指定的诊断点击，控制器返回成功；
   游戏从“钓鱼大赛”大厅进入钓鱼等待画面。没有自动连点。
5. 保持 `vision.calibrated=false`，让真实 Service 通过 Maa `Tasker → CustomAction` 调度 3 帧：
   `real_tasker_frames=3, click_attempts=0, final_state=ready`。说明真实调度和校准确认门禁都生效。
6. 零点击被动采集 40 帧，完整覆盖大厅、下钩等待、判定条、结果页、返回大厅。
   原始截图可能含玩家名，只保存在被 `.gitignore` 排除的 `samples/captures/`，不写入本报告。

### 真实样本上的识别结果

- 鱼漂：等待画面中红白鱼漂被检测；默认配置不再把大厅人物青色服饰当鱼漂。
- 紫按钮：判定帧中按钮中心稳定约为 `(361, 1054)`；ROI 排除了上方紫色判定面板和结果背景。
- 黄区 + 红标记：
  - 第 28、29、31 帧：标记中心在合并后的黄色框内，`marker_in_zone=True`。
  - 第 30、33 帧：标记中心在框外，`marker_in_zone=False`。
  - 第 32 帧是命中后的动画变化，目标不完整时选择不点击；第 34 帧黄色区不足够完整时也不点击。
- 0.2.0 本地开发阶段曾在用户环境用 3 张成功、2 张失败裁剪图验证模板分类，匹配分为
  0.982～1.000。0.2.1 已将这些游戏画面派生资源从公开仓库、历史和 Release 移除；
  它们只允许由用户本地生成，不纳入版本分发。
- 离线状态回放（真实帧序列 27→28→29→35→36→37→38；时间戳按 1.05 秒间隔模拟）：
  - 第 28 帧：动作 `marker_in_zone`，点击 `(361, 1054)` 紫按钮。
  - 第 35 帧：识别成功，进入等待下一轮。
  - 第 38 帧：动作 `next_round`，点击 `(360, 1042)` 大厅绿色按钮。
  - 统计：成功 1、失败 0、未知 0、完成轮数 1。
- 0.2.1 公共测试使用临时目录合成模板验证分类器；公开模板目录为空时明确为未就绪，
  默认状态文字由 PP-OCR 处理。
- 真实 MaaCommonAssets OCR（不依赖网络，直接使用内置 ONNX）：对失败裁图识别出
  `时间到了！`，置信度 **0.9946**；对完整失败帧识别出 `时间到了！`，置信度 **0.9909**。
- 真实设备完整闭环（当前最终代码，`vision.calibrated=true, max_rounds=3`）：
  - 正式 `FishingService → Maa Tasker → CustomAction → PP-OCR/状态机 → ADB Controller`。
  - 37.17 秒完成 3 轮：**成功 3、失败 0、未知 0**，最终回到 READY。
  - 第二轮真实出现第二段判定并连续 3 次命中：检测/预测 x 为 `398→417`、`427→416`、
    `330→320`，全部在当前及预测黄区内部安全边界，随后模板判定成功。
  - 11 次控制器点击（含大厅/奖励继续）全部成功，无奖励页重复点击。
  - CustomAction 上下文中 OCR 调用 1 次、成功 1 次、错误 0；首次冷启动 1235 ms。
    完整报告：`logs/real_closed_loop_stable_20261229_114313.json`（本地运行产物，被忽略）。
  - 更早的 3 轮压力运行中，第二段预测命中后由 OCR 直接识别“刷新团队纪录”置信度 0.99；
    该阶段 OCR 86/86 成功，中位 63 ms。最终采用 80 ms 到达位置预测、当前+预测双内点、
    内部 15 px 安全边距、81 px 横向闭运算恢复遮挡黄区、独立连击冷却和同页点击去重。

## 未验证 / 明确限制

- 已完成 2～3 轮真实自动闭环，但尚未做长时间（例如 1 小时）稳定性统计。
- **仍需更多动画样本**：当前真实模板覆盖“刷新团队纪录”“恭喜获得”“时间到了”；
  未见过的鱼种/结算动画可能返回未知，未知不会猜成功或失败。
- `vision.calibrated` 默认为 `false`，GUI 勾选框默认不勾；在用户确认真实预览前只观察不点击。
- 点击往返已测 46–63 ms；不同鱼种的第二段频率/动画差异仍需继续统计，预测参数已配置化。
- 未测试不同 MuMu 渲染模式、DPI、刘海/缩放、皮肤、其它鱼种动画和网络波动；这些场景应继续积累样本。
- OCR 只在判定/提示/结果等候选帧按 `sample_every_n_frames=4` 采样；真实首次冷启动
  1047–1235 ms、热身后约 62–78 ms，模型约 15.5 MB。第二段标记阶段跳过 OCR 以降低帧间隔，
  结果文字仍由模板/暗色结果遮罩 OCR 覆盖。

## 复现验证

```powershell
uv sync --frozen
uv run pytest -q
uv run pytest --cov=automatic_fishing --cov-report=term-missing -q
uv run ruff check .
uv run ruff format --check .
uv run python -m automatic_fishing --check
uv run python scripts/device_probe.py
cmd /c build.bat
```

`device_probe.py` 不带 `--click` 时只截图；只有显式传入 `--click X Y` 才执行一次人工诊断点击。
