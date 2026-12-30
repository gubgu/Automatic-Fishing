<div align="center">
  <img src="docs/images/logo.svg" width="148" alt="Automatic Fishing logo">
  <h1>Automatic Fishing</h1>
  <p><strong>非官方、非商业的可见界面自动化实验项目</strong><br>
  MaaFramework · OpenCV · MaaCommonAssets PP-OCR · Python 状态机 · PySide6</p>
  <p>
    <a href="https://github.com/gubgu/Automatic-Fishing/actions/workflows/ci.yml"><img src="https://github.com/gubgu/Automatic-Fishing/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
    <a href="https://github.com/gubgu/Automatic-Fishing/releases"><img src="https://img.shields.io/github/v/release/gubgu/Automatic-Fishing?include_prereleases" alt="Release"></a>
    <img src="https://img.shields.io/badge/platform-Windows%2010%2F11-0078D7" alt="Windows">
    <img src="https://img.shields.io/badge/Python-3.11-3776AB" alt="Python 3.11">
    <img src="https://img.shields.io/badge/MaaFramework-v6.0.0-4B8BBE" alt="MaaFramework v6.0.0">
    <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT License"></a>
  </p>
  <p>
    <a href="#快速开始">快速开始</a> ·
    <a href="#可靠性与诊断">可靠性与诊断</a> ·
    <a href="docs/RELEASING.md">发布与回滚</a> ·
    <a href="docs/ECOSYSTEM_RESEARCH.md">生态调研</a> ·
    <a href="CHANGELOG.md">变更记录</a> ·
    <a href="CONTRIBUTING.md">参与开发</a>
  </p>
</div>

![Automatic Fishing banner](docs/images/banner.svg)

> [!WARNING]
> Automatic Fishing 是第三方可见界面自动化工具，与游戏官方无关。它只通过 MaaFramework
> 截图和点击可见控件，不读取/修改游戏内存、不注入进程、不截取或伪造网络通信；但这不构成
> 账号安全承诺，使用第三方自动化仍可能违反游戏规则并产生账号风险。本项目不提供防封号、
> 反检测、模拟真人绕过检测或隐藏自动化特征的功能。

## 非官方与兼容性声明

Automatic Fishing 是独立、非官方、非商业的学习实验项目，与游戏开发商、发行商、运营方及
GitHub 均无隶属、合作、赞助或授权关系。为说明兼容对象，本文可能以描述性方式提及
《塔塔冒险队》；该名称及相关商标、角色、画面和游戏内容归其权利人所有。

- 公开仓库不包含游戏安装包、客户端文件、官方 Logo、角色立绘或游戏内截图。
- 公开仓库不随包附带从游戏画面裁出的成功/失败模板；真实模板由用户在本地自行采集和生成。
- 本项目不读取或修改游戏内存、不注入进程、不截获或伪造网络通信、不绕过技术措施。
- 使用者应自行确认当地法律和游戏用户协议；本项目不保证账号安全，也不构成法律意见。

详见 [TRADEMARKS.md](TRADEMARKS.md) 与 [SECURITY.md](SECURITY.md)。

## 项目简介

Automatic Fishing 面向 Windows 10/11、MuMu 与 720×1280 画面。MaaFramework 通过 ADB
负责截图、输入和任务调度，OpenCV 完成 HSV/模板识别，内置 MaaCommonAssets 中文 PP-OCR
理解游戏状态文字，Python 状态机控制两段判定、多次命中与安全边界，PySide6 提供中文 GUI。

仓库首页只使用原创 SVG Logo、横幅和架构图，不展示游戏内截图、实机采集帧或带玩家名的图片。

![架构图](docs/images/architecture.svg)

## 下载与状态

- 正式版与预构建包：[GitHub Releases](https://github.com/gubgu/Automatic-Fishing/releases)
- 当前源码版本为 **0.5.0b1**，仅计划以源码 Beta 标签 `v0.5.0b1` 发布，未经 MuMu 实机验证，
  不提供二进制包。运行环境要求 Windows 10/11、Python 3.11、uv、MuMu ADB。
- 现有正式版为 **v0.4.0**，整理 MuMu 实例 1 自动启动/激活与连接能力，包含
  [GitHub Release v0.4.0](https://github.com/gubgu/Automatic-Fishing/releases/tag/v0.4.0)、
  Windows x64 ZIP 与 SHA-256 校验文件，详见 [v0.4.0 发布说明](docs/RELEASE_NOTES_v0.4.0.md)。
- 0.3.0 为历史源码版本升级，新增浅色 MAA 风格界面与扩展 GUI 回归验证，详见
  [v0.3.0 源码发布说明](docs/RELEASE_NOTES_v0.3.0.md)。
- 默认 `vision.calibrated=false`，首次使用只观察；必须确认识别预览后才允许自动点击。

> **截至 v0.4.0 的验证记录**
>
> 项目已通过合成画面、假设备、真实 MaaFw v6.0.0 本地 API/资源包及 GUI 冒烟测试。
> 开发过程中也对运行中的 MuMu 做了真实连接、截图、一次显式坐标点击，并被动采集了
> 大厅→等待→两段判定→成功/失败→奖励→大厅的完整流程，并取得了“时间到了！”真实失败原图。
> 本地真实测试曾使用从用户环境裁出的成功/失败模板验证模板分类；公开 0.2.1 包已移除这些
> 游戏画面派生资源，默认依靠 PP-OCR，模板改由用户本地生成。默认 `vision.calibrated=false`
> 仍只观察；没有可靠目标或未确认校准时绝不盲点。
>
> MuMu 自动启动默认目标为实例 1：点击“连接 MuMu”后，首个外部命令直接且仅执行一次实例
> 启动/激活，随后才轮询 `info` 等待安卓与 ADB 就绪；不会自动选择其他实例。
> Windows 宿主环境真实验收已通过：实例 1 为“运行中”并进入安卓桌面，实例 0 全程“未开机”；
> 同时出现 1 个“MuMu模拟器”管理器窗口和 1 个“MuMu安卓设备-1”设备窗口属于官方启动的
> 正常组合，没有第二个管理器窗口。真实连接日志为 `127.0.0.1:7555`，首帧 `720×1280`，
> MaaFramework v6.0.0/ADB；校准确认保持未勾选，未点击“开始”或执行游戏内点击。
> 自动测试使用假命令执行器和假 launcher，不访问真实注册表或启动真实 MuMu；v0.4.0 的
> 全量自动化测试 127 项通过。

## 已实现功能

- 自动发现 MuMu/ADB；支持常见本地端口 `7555/16384/16416/5555`，也可手动填写地址。
- 点击“连接 MuMu”后，首个外部命令直接且仅执行一次 `control --vmindex 1 launch`；实例
  已运行则激活同一实例，不会新建另一实例，随后才轮询 `info` 等待安卓与 ADB 就绪。程序
  优先使用 `mumu-cli.exe`，缺失时回退 `MuMuManager.exe`，命令在管理器所在目录运行，
  不在项目根生成 `debug.log`。当前默认固定为实例 1，不会自动选择其他实例。等待阶段
  上限约 120 秒，不含单次状态查询/启动命令最多 10 秒；关闭程序可取消等待，不自动打开
  游戏，也不会关闭已打开的 MuMu。找不到管理器时记录警告并回退原有直接连接。
- 连接时真实执行一次 MaaFramework 截图测试；运行中每帧由 `Tasker → CustomAction` 调度。
- OpenCV HSV 识别红色鱼漂、紫色按钮、红色鱼形标记、黄色判定区域，以及大厅绿色下一轮按钮。
- 第一段出现“就是现在！拉钩！！”（紫面板+黄条+紫按钮）时点击一次紫按钮；第二段才按
  “红色标记中心是否进入黄色区域”判断，且同帧必须可靠识别到紫按钮。
- 第二段支持多次命中：用连续帧估计标记速度（实测约 ±230 px/s），按 `click_arrival_lead_ms=80`
  预测点击到达时的位置；当前点和预测点都必须距黄区两侧至少 15 px 才点击。黄色区用
  81 px 横向闭运算跨越红标记/水花遮挡；窄框时复用最近稳定宽度，并以独立 550 ms 连击冷却
  持续捕捉后续窗口直到成功/失败。
- **默认校准门禁关闭自动点击**：只有用户确认真实预览并勾选“已用真实截图校准”后才允许输入。
- `marker_confirm_frames` 可要求连续多帧入区；带点击冷却、点击失败回滚、场景抖动宽限。
- 内置 MaaCommonAssets PP-OCR v4 中文模型，识别“就是现在！拉钩！！”“时间到了！”
  “刷新团队纪录！”“恭喜获得”“开心收下”；成功/失败模板继续作为兜底。
- 实机结果页可点底部“×”，普通奖励页点“开心收下”，回到大厅后点中央绿色按钮开始下一轮。
- 中文 GUI：连接、开始、暂停、继续、停止、实时截图、识别预览、统计、日志。
- 配置保存、滚动日志、无界面环境检查、独立设备截图/显式点击诊断。
- 可从大厅绿色按钮或奖励“开心收下”自动进入；入场动画吞掉首次点击时，同一按钮停留
  2.5 秒后才安全重试。
- `install.bat`、`start.bat`、`build.bat` 与 PyInstaller 单目录打包配置。
- 配置 v2 自动迁移、覆盖前 `.bak`、JSON Schema 与 CI 校验。
- 本地 JSONL 遥测、每轮摘要、内存帧环和失败/未知原帧诊断快照。
- 最大时长、连续未知、连续点击失败、无进展自动安全停机。
- 速度 EWMA、最大速度、安全边距外置，支持离线标记轨迹回放。
- CLI 直接运行、实例标识、单实例转交、时长/轮数覆盖、全局暂停/停止热键。
- GitHub Actions Windows 测试构建、发布一致性检查及 SHA-256 构建清单。
- 发布目录隐私审计：构建后清除本机运行日志与状态，打包前检查用户名、绝对路径、
  凭据模式和运行时残留；检查失败时拒绝生成公开压缩包。

## 为什么这样设计

MaaFramework 擅长稳定的 ADB 截图、点击与流水线调度，但游戏判定规则需要频繁调整。
因此每帧由 MaaFramework 的 `CustomAction` 回调 Python 状态机：既保留 Maa 的设备/调度能力，
又能用纯 Python 单元测试覆盖“何时允许点击”。OpenCV 只输出带置信度的候选框；
状态机只接收同一帧的结果，不直接访问设备，从结构上避免“识别缺一项还照常点击”。

## 环境要求

- Windows 10/11 x64
- Python 3.11
- [uv](https://docs.astral.sh/uv/)（安装依赖和创建 `.venv`）
- MuMu V6.8.23 或兼容版本，已开启 ADB 调试
- Android platform-tools 的 `adb.exe`
- 项目固定依赖：`maafw==6.0.0`、OpenCV headless、NumPy、`PySide6-Essentials`
- 内置模型：MaaCommonAssets `ppocr_v4/zh_cn`（`det.onnx`、`rec.onnx`、`keys.txt`，约 15.5 MB）

先确认命令可用：

```powershell
python --version
uv --version
adb version
```

如果 `uv` 不在 PATH，请按 uv 官方文档安装后重新打开终端。

## 快速开始

1. 双击 `install.bat`。它会执行 `uv sync --frozen`，还原 `uv.lock` 中的固定版本，然后做必需项检查。
2. 双击 `start.bat`，在 GUI 确认“ADB 地址”后点击“连接 MuMu”。程序优先使用
   `mumu-cli.exe`，缺失时回退 `MuMuManager.exe`；首个外部命令直接且仅执行一次实例 1 的
   `control --vmindex 1 launch` 启动/激活，随后才轮询 `info` 等待安卓与 ADB 就绪。等待
   阶段上限约 120 秒，不含单次命令最多 10 秒。
3. 实例 1 已运行时会激活同一实例，不会新建另一实例；不会自动打开游戏，也不会关闭已打开的
   MuMu；关闭程序可取消正在进行的等待。启动后同时出现 1 个“MuMu模拟器”管理器窗口和
   1 个“MuMu安卓设备-1”设备窗口属于官方启动的正常组合，没有第二个管理器窗口。连接就绪
   后请自行进入游戏。若实例 1 自动启动失败，可先手动启动 MuMu 实例 1 和游戏，在 GUI 确认
   原 ADB 地址后重新连接。若找不到管理器，程序会记录警告并回退原有直接连接。
4. 若使用其他实例，不能依赖本自动启动路径。当前自动路径会固定启动/激活实例 1，界面没有
   改选或关闭自动启动的开关；在确认不会误激活实例 1 前，不要点击“连接 MuMu”。
5. 按下一节确认 ADB 端口与 720×1280 分辨率。
6. 在“实时截图 / 识别预览”确认真实目标框准确，勾选“已用真实截图校准（允许自动点击）”，
   再点击“开始”。不勾选时程序只观察、不点击。

也可以在 PowerShell 中运行：

```powershell
uv sync --frozen
uv run python -m automatic_fishing
uv run python -m automatic_fishing --check
```

### MuMu 与 ADB

1. 在 MuMu 设置中开启 ADB 调试，并确认 ADB 端口；常见本地端口为
   `7555/16384/16416/5555`。当前默认目标是 MuMu 实例 1；Windows 宿主真实验收连接为
   `127.0.0.1:7555`。`16416/7555` 等只是自动连接候选或实例配置可能上报端口，其他环境
   请以实际为准。
2. 点击“连接 MuMu”时，程序会按 Windows 卸载注册表中的安装位置、常见安装目录和 PATH
   查找 MuMu 管理器，优先使用 `mumu-cli.exe`，缺失时回退 `MuMuManager.exe`。程序的首个
   外部命令直接且仅执行一次实例 1 的 `control --vmindex 1 launch`：实例已运行则激活同一
   实例，不会新建另一实例；之后才轮询 `info` 等待安卓与 ADB 就绪。轮询查询暂时不可用会
   继续等待。当前默认固定为实例 1，不会自动选择其他实例。等待阶段上限约 120 秒，不含
   单次状态查询/启动命令最多 10 秒；关闭程序可取消等待。管理命令在管理器所在目录运行，
   不在项目根生成 `debug.log`。
3. 自动启动/等待完成后，程序会先调用官方
   `Toolkit.find_adb_devices(adb_path)`；找不到时，才对本机候选端口执行 `adb connect`，
   再交给 MaaFramework 枚举。
4. 程序默认只自动操作 MuMu 实例 1，不会自动打开游戏，也不会关闭已打开的 MuMu。若实例 1
   自动启动失败，可先手动启动 MuMu 实例 1 和游戏，在 GUI 的“ADB 地址”中确认
   `127.0.0.1:端口` 后按原方式重连。实例 1 启动成功后，同时出现 1 个管理器窗口和 1 个
   实例 1 设备窗口属于官方启动的正常组合，没有第二个管理器窗口。
5. 若使用其他实例，不能依赖本自动启动路径。当前界面没有改选或关闭自动启动的开关；
   “连接 MuMu”会固定启动/激活实例 1，在确认不会误激活实例 1 前不要点击连接。
6. 如果未找到管理器，程序会记录警告并回退原有直接连接；实例 1 已手动启动时仍可按原 ADB
   地址重试。
7. 如果找不到 `adb`，在 `config/config.json` 的 `device.adb_path` 填 `adb.exe` 完整路径。
8. 把模拟器画面设为 **720×1280**。不同 MuMu 版本的设置名称可能是“分辨率 / 显示设置”；
   连接日志会显示首帧实际像素尺寸，必须与识别预览坐标一致。

### 建议操作顺序

为了避免程序在未知首页乱点：

1. 进入一局钓鱼，看到“就是现在！拉钩！！”提示或第二段红/黄判定条即可。
2. 确认识别预览正确并勾选“已用真实截图校准”，然后点击 GUI“开始”。
3. 第一段“拉钩”提示出现时只点一次紫色按钮；红标记短暂被遮挡不会被误认成新提示。
4. 第二段仅在红色标记中心进入黄色区域、紫按钮可靠时点击；区外绝不作为正常点击时机。
5. 点击后进入等待结果；显示“时间到了！”计失败，“刷新团队纪录！”或“恭喜获得”计成功。
6. 结算页点底部“×”，奖励页点“开心收下”，大厅点绿色开始按钮；达到最大轮数自动停止。

## 校准真实游戏

### 1. 提供截图

请按 [samples/inbox/README.md](samples/inbox/README.md) 的清单提供原始 720×1280 截图。
最关键的是“红标记在黄区外”和“刚进入黄区”的连续帧。只有拿到这些动态样本，才能确定：

- 鱼漂、判定条、紫按钮、绿色下一轮按钮各自稳定的 OpenCV HSV 范围；
- 各对象所在 ROI 和合理的最小/最大面积；
- 标记进入黄区的边界/容差、确认帧数和点击延迟；
- 成功/失败标志的裁剪模板与灵敏度。

### 2. 读取 HSV

用看图软件确认目标中心像素后，可运行：

```powershell
uv run python scripts/hsv_probe.py samples\inbox\03_outside_01.png 360 760 --radius 3
```

它打印该点及邻域的 BGR、OpenCV HSV 最小值/最大值/中位数。OpenCV 中 H 的范围是 0～179，
S/V 是 0～255；红色跨 0 时使用配置里已有的两个 H 区间。

### 3. 修改识别参数

编辑 `config/config.json` 的 `vision.components`：

- `hsv_ranges`：每组是 `[[低H,低S,低V],[高H,高S,高V]]`，可有多个区间。
- `roi`：归一化 `[x, y, 宽, 高]`，`0～1`；缩小 ROI 比放宽全局颜色更安全。
- `min_area_ratio/max_area_ratio`：轮廓面积 / 整帧面积，过滤噪点与大片同色背景。
- `min_confidence`：HSV 填充率、面积位置、颜色强度综合分，不是实机准确率。
- `morph_kernel`：形态学开/闭运算核，只允许 `1/3/5/7`。
- `zone_tolerance_px`：黄色框向外扩张的像素，默认 0，即严格用标记中心判断。

GUI 保存的配置会覆盖 `config/config.json`。修改前建议备份；改坏了可在该文件运行
`uv run python -m automatic_fishing --generate-config` 重新生成完整默认值。

`vision.calibrated` 默认为 `false`：即使颜色上检测到“红标记在黄区”，状态机也只记录
“等待校准”而不会点击。确认真实动态画面无误后，可在 GUI 勾选校准确认；该勾选会随其他参数
写入配置。只有在你亲自验证过各目标及点击时机后才勾选，不要为了“先跑起来”跳过它。

### 4. 添加成功/失败模板

把只包含结果标志的小图放入：

```text
assets/templates/success/
assets/templates/failure/
```

两类都至少有图片才会启用分类。**公开仓库默认不附带游戏画面派生模板**；请只从你本地有权
使用的截图生成模板，并不要提交到 Git。默认 PP-OCR 已覆盖主要结果文字，模板是可选兜底。
`threshold` 控制最低匹配置信度，`class_margin` 控制成功与失败最佳分数的差距；
`outcome.roi` 可把搜索范围缩到结果标志所在区域。模板说明见
[assets/templates/README.md](assets/templates/README.md)。

### 5. MaaCommonAssets OCR

中文 OCR 模型来自官方仓库 `MaaXYZ/MaaCommonAssets` 固定提交
`dabcd4681ac990dc4361de26416d986abd80e4aa`，放在：

```text
src/automatic_fishing/resources/maa_bundle/model/ocr/ppocr_v4_zh_cn/
```

`config/config.json` 的 `ocr.enabled=true` 默认启用，`sample_every_n_frames=4` 仅在判定条、
拉钩提示或结果遮罩等文字相关帧采样，避免每帧都跑 OCR。OCR 与模板同时存在时，失败文字
“时间到了”优先；其余情况采用置信度更高者。模型来源、对象哈希和 MIT 许可随资源一同保存；
PyInstaller 会自动把模型打进 `_internal/.../maa_bundle/model/ocr`。

## GUI 说明

- **连接 MuMu**：优先使用 `mumu-cli.exe`，缺失时回退 `MuMuManager.exe`；首个外部命令
  直接且仅执行一次实例 1 的启动/激活，实例已运行则激活同一实例，不会新建另一实例，之后
  才轮询 `info` 等待安卓与 ADB 就绪并连接做截图测试。等待阶段上限约 120 秒，不含单次
  状态查询/启动命令最多 10 秒；关闭程序可取消等待，不自动打开游戏，也不会关闭已打开的
  MuMu。找不到管理器时记录警告并回退原有直接连接。管理命令在管理器所在目录运行，不在
  项目根生成 `debug.log`。同时出现 1 个管理器窗口和 1 个实例 1 设备窗口属于官方启动的
  正常组合，没有第二个管理器窗口。当前默认固定为实例 1，不会自动选择其他实例；使用其他
  实例时不能依赖本自动启动路径，避免误激活实例 1。
- **开始 / 暂停 / 继续 / 停止**：暂停后不截图也不点击；停止是安全停止，设备保持连接。
- **已用真实截图校准**：默认不勾选，只观察；勾选才允许状态机提交点击。
- **实时截图**：MaaFramework 返回的原始 BGR 画面。
- **识别预览**：青框为鱼漂、黄框为判定区域、红框为红标记、洋红框为紫按钮、绿框为下一轮按钮；
  绿色十字是本次点击。
- **成功 / 失败 / 结果未知 / 完成轮数 / 有效点击 / 下一轮点击**：只统计实际控制器确认成功的点击。
- **运行日志**：与 `logs/assistant.log` 同步；异常时先看这里。日志轮转上限约 8 MB，不记录密钥。

## 可靠性与诊断

### 配置版本与 Schema

当前配置为 `config_version: 2`。v1 配置缺少的新字段会按默认值迁移；程序遇到高于自身
支持版本的配置会拒绝加载。保存覆盖已有配置前会生成 `config.json.bak`，写入使用临时
文件替换，避免写到一半损坏。

```powershell
# 检查静态 Schema、JSON 数据和运行时约束
uv run python scripts/validate_config.py

# 重新生成 IDE 可识别的 Schema
uv run python -m automatic_fishing --export-schema config\config.schema.json
```

### 遥测与诊断快照

每次运行生成 `logs/telemetry/*.jsonl`，记录：

- session_start / session_end、配置版本与安全预算。
- 每次点击的原因、坐标、结果与控制器耗时。
- 帧号、阶段、截图耗时、OCR 是否采样与耗时。
- `marker_window` 记录通过判定的进区窗口及预测位置，`marker_rearmed` 记录离区证据。
  未校准时记录全部帧，校准后记录判定条可见的帧及原有关键事件。
- `evaluation_start` 和 `evaluation_end` 记录「完美」「好棒」「酷」的确认与结束观测。
  判定点击和 `fishing_event` 共用事件编号，多个点击可能匹配时保留空编号。单次评价与最终结算分别统计。
- round_complete：结果来自模板/OCR、成功/失败/未知及累计统计。
- safety_stop / runtime_error 及原因。

内存保留最近 16 帧（可配置）。出现连续未知、点击失败或安全停机时，把触发前的原始帧、
识别框、OCR 原文、阶段、策略事件和统计写入 `logs/diagnostics/<时间_触发原因>/`。
写入前默认遮罩两块玩家信息区域；可在 `diagnostics.mask_rois` 调整。

### 安全停机

`config.json` 的 `safety` 默认值：

- `max_session_seconds=1800`
- `max_consecutive_unknown=3`
- `max_click_failures=3`
- `max_no_progress_seconds=120`

设置为 `0` 可关闭对应单项限制。触发后停止继续点击、保持设备连接并回到就绪状态，
同时写遥测与诊断快照。

### 控制参数与离线回放

`velocity_ewma_alpha`、`max_marker_velocity_px_s`、`click_arrival_lead_ms`、
`marker_safe_margin_px`、`marker_hit_cooldown_ms` 已进入配置。轨迹 JSON 的 `rows`
至少包含 `t,mx,zx,zw`：

```powershell
uv run python scripts/replay_trace.py logs\my_motion_trace.json
```

回放复用正式状态机，不会访问模拟器或发点击。

先在 GUI 保持「已用真实截图校准（允许自动点击）」未勾选，连接设备后开始运行，并手动操作游戏。
停止后用以下命令查看本地日志中的窗口数、重新武装次数和点击次数。也可以直接观察旧轨迹：

```powershell
uv run python scripts/replay_trace.py logs\telemetry\你的会话文件.jsonl
uv run python scripts/replay_trace.py --observe logs\my_motion_trace.json
```

连续判定条内，每个有效进区窗口最多发送一次点击。只有完整检测到红标离开本次命中黄区和当前黄区的外缘，
并再次通过进区判定时，才会发送下一次。冷却时间、红标暂时丢失及控制器返回失败都不会单独解锁。
观察日志确认判断符合实际画面后，可在 GUI 勾选校准并重新开始。取消勾选即可回到被动观察。

### CLI、单实例与热键

```powershell
# 指定实例，启动后自动连接并开始
uv run python -m automatic_fishing --instance main --direct-run

# 本次最多运行 20 分钟、3 轮；不覆盖磁盘配置
uv run python -m automatic_fishing --duration 1200 --max-rounds 3

# 默认复用同配置已有实例；确实需要并行才允许
uv run python -m automatic_fishing --allow-multiple
```

同配置新进程会通过本地通道通知已有窗口显示/直接运行。Windows 全局热键：
`Ctrl+Alt+F9` 暂停/继续，`Ctrl+Alt+F10` 停止；若被其他程序占用会在日志提示并降级。

### CI 与发布

[`.github/workflows/ci.yml`](.github/workflows/ci.yml) 在 Windows 上还原锁定依赖，
执行 Schema/发布检查、Ruff、覆盖率测试和 PyInstaller 构建。版本号完整匹配三段 ASCII 数字
时才上传工件，保留 7 天。源码 Beta 同样运行测试与构建。
`build.bat` 末步生成 `BUILD_MANIFEST.json`，记录版本与 exe、配置、三个 OCR 模型文件的
SHA-256。发布/回滚步骤见 [docs/RELEASING.md](docs/RELEASING.md)，本仓库不会擅自发布
公开 Release 或上传第三方平台。

## 安全规则

- 默认 `vision.calibrated=false`，未人工确认时只观察，即使所有识别框都存在也不点击。
- 第一段提示在一个判定周期最多触发一次点击，红标记遮挡/动画缺帧不会让提示重复触发。
- 第二段进入黄区只代表“时机满足”，还必须同一帧识别到高置信度、位于画面内的紫色按钮。
- 紫色按钮缺失/低置信度/框越界时记录一次警告并跳过，不用固定坐标兜底。
- 点击前由 MaaFramework 控制器发送到识别框中心；控制器返回失败会撤销该次点击统计并回到跟踪。
- OCR 先识别明确文字；OCR 未采样/未命中时再由模板分类。两条路径都不足够可信才记未知。
- “下一轮”只有在判定结果已确认、旧标记/黄区同时消失、连续稳定若干帧，且绿色下一轮按钮
  （或兼容回退的紫色按钮）可靠时才点击。
- `--click X Y` 诊断脚本只有用户显式给坐标才点击一次；普通设备诊断只保存截图。

## 设备诊断

连接检查通过后，可单独验证“真实截图”和“用户指定坐标点击”：

```powershell
# 只连接、保存截图，不点击
uv run python scripts/device_probe.py

# 明确指定坐标，截图成功后点击一次
uv run python scripts/device_probe.py --click 585 1060
```

截图保存在 `samples/captures/`。第一条命令不会点击；第二条是人工诊断，不是自动钓鱼状态机。

## 测试与代码质量

```powershell
uv run pytest -q
uv run pytest --cov=automatic_fishing --cov-report=term-missing -q
uv run ruff check .
uv run ruff format --check .
```

测试覆盖：配置合并/校验、HSV、真实 MaaCommonAssets OCR 推理与文本语义、成功/失败模板、
两段判定、区外误触防重复、结算/奖励继续流程、点击失败回滚、多轮与最大轮数、后台服务闭环、
真实 Maa API/资源包、PySide6 冒烟。详细结果见
[tests/TEST_REPORT.md](tests/TEST_REPORT.md)。

## 打包

双击 `build.bat`。脚本会：

1. 校验配置 Schema 与发布输入。
2. 用 `AutomaticFishing.spec` 收集 `maa`、`MaaAgentBinary`、Qt、资源和模型。
3. 生成单目录程序，复制配置、Schema 与模板。
4. 运行产物 `--check`，然后删除自检生成的本机日志与状态。
5. 写入 `BUILD_MANIFEST.json` 并执行发布目录隐私审计。

生成公开压缩包使用 `uv run python scripts/package_release.py`；脚本会再次审计，
失败时不会生成 zip。

保留整个 `dist\AutomaticFishing` 文件夹一起分发，不要只复制 exe。PyInstaller 单目录模式
启动比单文件快，也避免每次启动把 Maa、OpenCV、Qt 解压到临时目录。

## 项目结构

```text
config/config.json                         用户可编辑配置
config/config.schema.json                  JSON Schema
assets/templates/{success,failure}/        成功/失败模板
samples/inbox/                             待提供的实机截图
scripts/device_probe.py                    截图/显式坐标点击诊断
scripts/hsv_probe.py                       像素 HSV 辅助读取
scripts/validate_config.py                 Schema + 运行时配置校验
scripts/release_check.py                   版本/模型哈希/模板发布检查
scripts/build_manifest.py                  构建产物 SHA-256 清单
scripts/audit_package.py                   发布目录隐私与运行时残留审计
scripts/package_release.py                 审计后生成 zip 与 SHA-256
scripts/replay_trace.py                    离线标记轨迹回放
src/automatic_fishing/
  maa_backend.py                           MaaFramework AdbController + Tasker 适配
  service.py                               后台命令、调度循环、暂停/停止
  safety.py                                运行时长/未知/点击失败/无进展预算
  telemetry.py                             JSONL 遥测、帧环与失败快照
  replay.py                                离线控制回归
  single_instance.py                       本地单实例转交
  hotkeys.py                               Windows 全局暂停/停止热键
  config_schema.py                         配置 Schema 生成
  vision/color.py                          HSV 掩码、轮廓、置信度
  vision/detector.py                       四目标统一观察结果与坐标回映
  vision/outcomes.py                       成功/失败模板分类
  vision/ocr.py                            PP-OCR 文本 → 游戏状态语义
  state.py                                 纯 Python 多轮状态机
  gui/main_window.py                       PySide6 中文界面
  resources/maa_bundle/pipeline/           Maa CustomAction 流水线
tests/                                     单元、合约、集成冒烟、测试报告
```

## 已核实的 MaaFramework 官方接口

核实日期：2026-12-29。以官方仓库稳定标签 `v6.0.0`（release 发布时间 2026-12-06）、
其 `sample/python/demo1.py` 和 `source/binding/Python/maa/` 源码为准：

- 仓库：<https://github.com/MaaXYZ/MaaFramework>
- v6.0.0 Python 示例：<https://github.com/MaaXYZ/MaaFramework/blob/v6.0.0/sample/python/demo1.py>
- Python 绑定：<https://github.com/MaaXYZ/MaaFramework/tree/v6.0.0/source/binding/Python>
- PyPI 包：<https://pypi.org/project/MaaFw/>（发行名 `MaaFw`，导入名 `maa`）
- OCR 模型：<https://github.com/MaaXYZ/MaaCommonAssets/tree/dabcd4681ac990dc4361de26416d986abd80e4aa/OCR/ppocr_v4/zh_cn>

本项目实际使用的稳定接口：

```python
from maa.controller import AdbController
from maa.custom_action import CustomAction
from maa.resource import Resource
from maa.tasker import Tasker
from maa.toolkit import Toolkit

Toolkit.init_option(user_path)
devices = Toolkit.find_adb_devices(adb_path)
controller = AdbController(
    adb_path=device.adb_path,
    address=device.address,
    screencap_methods=device.screencap_methods,
    input_methods=device.input_methods,
    config=device.config,
)
controller.post_connection().wait()
image = controller.post_screencap().wait().get()  # BGR ndarray
click_job = controller.post_click(x, y)
click_job.wait()

resource = Resource()
resource.register_custom_action("AutoFishTick", my_action)
resource.post_bundle(pipeline_dir).wait()
tasker = Tasker()
tasker.bind(resource, controller)
tasker.post_task("AutoFishTick").wait()
tasker.post_stop()
```

适配层集中在 `src/automatic_fishing/maa_backend.py`。真实 Maa 测试会加载本项目资源包并注册
CustomAction；没有模拟器时不会伪造 ADB 连接或点击结果。

## 已知限制与待办验证

- **已完成被动实机样本验证**：MaaFramework 已通过真实 MuMu 连接、720×1280 截图、显式坐标点击；
  被动采集覆盖大厅、下钩等待、判定条、结果页和返回大厅，默认配置在判定帧能识别进入/离开黄区。
  没有运行自动点击闭环，因此“真实点击是否稳定命中每次判定”仍未验证。
- **仍需长时间统计**：真实成功/失败帧分类已验证，但不同鱼种动画、奖励动画和持续多轮的准确率
  还要继续采样统计；OCR 与模板都未命中时仍记未知，不猜测。
- **点击时延未测**：实机帧率、截图耗时、网络 ADB 延迟需要实测后再调 `click_cooldown_ms` 等值。
- **打包产物**：以 `tests/TEST_REPORT.md` 中记录的最终构建结果为准；未运行的实机项不会写成通过。
