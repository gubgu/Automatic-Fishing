# Mirror 酱 MaaFramework 生态调研

- 调研日期：2026-12-29
- 目标：从 Mirror 酱应用一览中的官方项目和活跃 MaaFramework 项目提炼工程优点，
  评估对 Automatic Fishing 的适用性。
- 方法：解析 <https://mirrorchyan.com/zh/projects> 的项目清单，优先阅读项目官方
  README、文档、目录树、工作流和关键源码。只做只读研究，不复制其它项目实现。
- 落地状态：0.2.0 已实现配置 v2/Schema/备份、遥测与诊断快照、四类自动停机、
  控制参数外置与离线回放、CLI/单实例/热键、Windows CI 与发布清单。

## 1. 清单概况

调研当天页面共列出 **121** 项：

- 115 个应用/游戏工具。
- 6 个依赖或通用组件：.NET Desktop Runtime 10、MaaFramework、
  MaaCommonAssets、MFAAvalonia、MFW-PyQt6、MXU。
- 页面中大量项目由 MaaFramework 驱动，说明其共同问题已经形成较稳定的生态分工：
  设备控制、图像/OCR、任务编排、通用 GUI、资源分发和游戏业务彼此解耦。

来源：<https://mirrorchyan.com/zh/projects>

## 2. 重点样本与一手证据

### 2.1 MaaFramework：稳定的底座边界

仓库与文档：

- <https://github.com/MaaXYZ/MaaFramework>
- <https://github.com/MaaXYZ/MaaFramework/blob/v6.0.0/sample/python/demo1.py>
- <https://github.com/MaaXYZ/MaaFramework/tree/v6.0.0/docs/zh_cn>
- <https://github.com/MaaXYZ/MaaFramework/tree/v6.0.0/source/binding/Python>

值得学习：

1. **控制器、资源、Tasker 三层分离**。AdbController/Resource/Tasker 各自负责设备、
   资源与调度，自定义识别和动作通过稳定扩展点接入。
2. **协议先于业务**。Pipeline、OCR、模板、颜色、自定义动作、Project Interface
   都有公开文档，资源包与 GUI 可独立演进。
3. **多语言绑定共享同一核心**。C/Python/NodeJS 等接口不各自重写设备与识别逻辑。
4. **调试与诊断是一等功能**。官方提供资源包、日志级别、识别可视化、节点详情和
   事件回调，而不是只提供“运行成功/失败”。

对当前项目的判断：继续以 MaaFramework 为设备/调度底座；不要在业务层直接堆
ADB 命令或复制截图循环。

### 2.2 MaaCommonAssets：模型也要像代码一样治理

仓库：<https://github.com/MaaXYZ/MaaCommonAssets>

当前使用的中文模型：

<https://github.com/MaaXYZ/MaaCommonAssets/tree/dabcd4681ac990dc4361de26416d986abd80e4aa/OCR/ppocr_v4/zh_cn>

值得学习：

1. OCR 模型按语言和 PP-OCR 版本分目录，文件结构固定为 `det.onnx`、`rec.onnx`、
   `keys.txt`，便于资源加载器发现。
2. 仓库提供转换方法、模型来源和 README，模型不是来源不明的二进制附件。
3. 项目使用 MIT 许可；我们在资源目录保留了模型许可、固定提交和 Git 对象哈希。

对当前项目的判断：继续保持模型固定版本、哈希和许可随包保存。以后更新模型必须作为
显式变更重新跑真实图片回归，不能在启动时静默拉取最新版。

### 2.3 MaaPracticeBoilerplate：用 Schema 和工具约束资源

仓库：<https://github.com/MaaXYZ/MaaPracticeBoilerplate>

目录证据：

- `deps/tools/pipeline.schema.json`
- `deps/tools/interface.schema.json`
- `deps/tools/custom.action.schema.json`
- `deps/tools/custom.recognition.schema.json`
- `tools/validate_schema.py`
- `tools/configure.py`
- `tools/install.py`
- `assets/interface.json`
- `agent/main.py`
- `assets/MaaCommonAssets`

链接前缀：<https://github.com/MaaXYZ/MaaPracticeBoilerplate/tree/main/>

值得学习：

1. 模板项目自带 Pipeline、Interface、自定义动作/识别的 JSON Schema。
2. 校验、配置生成、依赖安装是独立工具，CI/本地使用同一约束。
3. 明确区分 `assets/resource`、`agent`、工具和外部依赖。
4. 以模板和清单文件约束新项目，而不是依赖开发者记忆字段名。

对当前项目的判断：我们的 `config.json` 只有运行时 Python 校验，缺少版本号和迁移；
可借鉴其“Schema/版本先行”的做法，而不是只增加更多字段。

### 2.4 MFAAvalonia：通用 GUI 与业务资源解耦

仓库：<https://github.com/MaaXYZ/MFAAvalonia>

一手材料：

- README：<https://github.com/MaaXYZ/MFAAvalonia#readme>
- PI V2 兼容：<https://github.com/MaaXYZ/MFAAvalonia/blob/main/docs/zh/PI_V2兼容性.md>
- 配置迁移：<https://github.com/MaaXYZ/MFAAvalonia/blob/main/docs/zh/资源默认值与配置迁移.md>
- 自定义布局：<https://github.com/MaaXYZ/MFAAvalonia/blob/main/docs/zh/自定义布局.md>
- 工作流目录：<https://github.com/MaaXYZ/MFAAvalonia/tree/main/.github/workflows>

值得学习：

1. **GUI 不包含具体业务**。资源作者通过 Project Interface V2 描述任务、选项、
   控制器、预设、多语言和资源公告。
2. 任务状态不是单纯运行/停止：区分运行、成功、失败、已取消、未执行，并记录耗时。
3. 明确维护 PI 兼容性与资源默认值/配置迁移文档，升级不等同于要求用户重填配置。
4. 多实例、定时、全局热键、命令行启动、并发实例请求转交。
5. 更新有安全边界：运行任务时不执行拖放更新；遥测必须由资源声明且用户可关闭。
6. CI 将 Test、background tests、content tests、release 分开。

对当前项目的判断：不必迁移到 Avalonia，但应学习配置迁移、任务状态细分、热键/单实例
和“运行中禁止更新”。通用 GUI 重写不符合当前单功能工具的成本收益。

### 2.5 MXU：协议客户端、宿主边界和可验证设计

仓库：<https://github.com/MaaXYZ/MXU>

一手材料：

- README：<https://github.com/MaaXYZ/MXU#readme>
- 皮肤系统设计：<https://github.com/MaaXYZ/MXU/tree/main/docs/design/skin-system>
- 构建与格式工作流：<https://github.com/MaaXYZ/MXU/tree/main/.github/workflows>

值得学习：

1. 通用客户端解析 PI V2，不为每个游戏写一套 GUI。
2. 控制器能力显式声明；多实例之间状态独立。
3. README 对目录结构、控制器版本要求、平台差异和命令行参数解释清楚。
4. 设计文档区分“协议、Demo、已实现、后续门槛”；素材注明来源和许可，派生文件由
   生成器产生并自动检查。
5. 验证范围写得克制：Linux 原生截图不代表 Windows/macOS/真实设备已经验证。

对当前项目的判断：可借鉴“能力声明、验证范围明确、生成物可复现”；暂不需要 Tauri、
WebUI、多实例、皮肤系统或十几种控制器。

### 2.6 MFW-PyQt6 / 链程助手：核心状态快照与运行规则

仓库：<https://github.com/overflow65537/MFW-PyQt6>

一手材料：

- README：<https://github.com/overflow65537/MFW-PyQt6#readme>
- 开发与打包：<https://github.com/overflow65537/MFW-PyQt6/blob/main/docs/development.md>
- 核心快照：<https://github.com/overflow65537/MFW-PyQt6/blob/main/app/core/facade/_snapshot.py>
- 运行规则：<https://github.com/overflow65537/MFW-PyQt6/tree/main/app/core/run_rule>
- 工作流：<https://github.com/overflow65537/MFW-PyQt6/tree/main/.github/workflows>

值得学习：

1. **Facade 层**把 GUI 与核心对象隔离，`_snapshot.py` 返回深拷贝，避免 GUI 改到
   Core 内部可变状态。
2. `config_facade`、`interface_facade`、`runtime_facade`、`schedule_facade`、
   `task_facade` 按职责拆分，而不是一个全局对象包办。
3. 运行规则有独立 engine/evaluator/state/periods/legacy 模块，明确“规则只决定是否
   放行，定时启动是另一功能”，旧格式可迁移。
4. CLI 支持 `--config-id`、`--direct-run`、`--dev`、单实例复用/重启。
5. 通知、热更新、内嵌 Agent、计划任务均为独立能力。
6. CI 包含 test、i18n sync、install、更新发布。

对当前项目的判断：高价值的是状态快照、运行规则/时长限制、CLI 与单实例；无需把
外部通知、更新器或计划任务一次全部引入。

### 2.7 MAA：成熟助手的产品与生态边界

仓库：<https://github.com/MaaAssistantArknights/MaaAssistantArknights>

README：<https://github.com/MaaAssistantArknights/MaaAssistantArknights#readme>

值得学习：

1. 核心能力之外提供 CLI、多语言 API、文档站、作业协议和数据工具，形成稳定生态。
2. 功能按完整业务闭环组织，且明确外服/不同客户端适配风险，不把“能启动”当适配完成。
3. 多语言、文档站、CLI 与 GUI 共用核心，避免多套行为不一致。
4. 独立 MaaAI 仓库承担深度学习能力，不把所有模型推理堆进主仓库。

对当前项目：当前规模不需要多语言 SDK/数据上传。可借鉴的是“核心可 CLI 调用、文档和
版本边界清晰、风险如实说明”。

### 2.8 MaaNTE：与钓鱼最接近的分层控制实践

仓库：<https://github.com/1bananachicken/MaaNTE>

README：<https://github.com/1bananachicken/MaaNTE#readme>

AutoFish 目录：

<https://github.com/1bananachicken/MaaNTE/tree/main/agent/custom/action/AutoFish>

直接相关文件：

- `auto_fish.py`：Agent CustomAction 入口、动作参数和业务流程编排。
- `fish_control.py`：纯控制逻辑。
- `fish_params.py`：参数与常量。
- `fish_vision.py`：钓鱼视觉。

`fish_control.py` 中值得借鉴的算法思想：

1. 用 EWMA 估计相对速度，并限制最大速度，降低单帧噪声。
2. 用 lookahead 预测未来误差，而不是只对当前帧做阈值判断。
3. 进入死区与退出死区分开，形成滞回，避免在边界反复切换。
4. 纯控制函数与截图/按键分离，可以脱离设备测试。
5. 对安全边距、中心带比例、切换边距显式参数化。

注意：MaaNTE 为 AGPL-3.0，且 README 明确提示第三方工具仍可能触发账号风险。
本项目只学习其“视觉/控制/参数分离、预测和滞回”的工程思想，不复制代码。

对当前项目：我们的速度预测、内部安全边界和连击冷却与这一方向一致；下一步应把控制
参数和“命中后结果、耗时、命中次数”诊断进一步配置化和可回归化，并考虑滞回而非只看
单帧阈值。

### 2.9 MaaNikki：可信状态、诊断和性能工程

仓库：<https://github.com/architect9331/MaaNikki>

架构文档：<https://github.com/architect9331/MaaNikki/blob/main/docs/architecture.md>

README：<https://github.com/architect9331/MaaNikki#readme>

值得学习：

1. 文档明确“任务层描述做什么，共用模块负责截图、识别、输入和持久化”。
2. `Pose.position_reliable`、`heading is None` 等显式可信状态；调用方必须检查，
   不能用“最后已知值”冒充当前值。
3. 位置连续性、候选冲突、场景恢复、输入所有权、停稳复核和超时预算都有单独规则。
4. 失败现场保存阶段、原因、尺寸、帧龄、OCR 原文、模板阈值与分数；不拿恢复后的
   画面冒充失败原帧。
5. 性能日志拆成 `capture.post`、预取、丢弃、决策、检查到期等指标，强调真机数据。
6. 钓鱼等常驻流程明确规定独占输入、识别 ROI、阈值和命中冷却。
7. CI 分 Windows/macOS 构建与 CI test；README 有用户手册、构建、架构、变更记录。

对当前项目：这是最值得学习的“工程成熟度”样本。应立即增加失败/未知时最近帧与识别
上下文快照、阶段耗时和每轮命中统计，并保持 `unknown` 不猜测。

### 2.10 MFABD2：风险声明、渠道与发布纪律

仓库：<https://github.com/sunyink/MFABD2>

README：<https://github.com/sunyink/MFABD2#readme>

值得学习：

1. 清楚声明只操作可见界面，不读写内存、不注入、不截取/伪造网络；同时仍明确提示
   第三方工具风险，而不是承诺不封号。
2. 稳定版与 Beta 更新通道的迭代策略、降级限制、配置/存档备份说明完整。
3. Issue 模板、依赖更新、AI/DeepSeek review、Android/Windows build、渠道发布工作流。
4. 有独立 README 截图、用户文档和构建状态徽章。

对当前项目：保留“不读写游戏内存、不注入、不伪造网络、不承诺防封号”的边界；
版本说明应写清兼容的 MaaFramework、MuMu、分辨率、模型和资源变化。

## 3. 横向提炼：成熟项目的共同点

### 3.1 分层而非单文件

稳定项目普遍存在这些边界：

```text
任务/业务策略
  -> 运行规则与调度
    -> Maa Tasker / Pipeline / Agent
      -> 自定义识别、自定义动作、视觉/控制
        -> Controller（ADB/Win32/Custom）
```

GUI 只是这些能力的视图和输入层，不拥有视觉算法和点击决策。

### 3.2 协议和 Schema 是产品的一部分

- Pipeline/Interface/参数有 Schema 或协议文档。
- 配置有默认值、版本、迁移和回滚边界。
- CLI 与 GUI 使用同一核心。
- 资源包可校验，模型/素材有来源与许可。

### 3.3 可信状态比“识别到框”重要

成熟项目会区分：

- 识别候选与已接受状态。
- 当前帧与历史锚点。
- 可信位置与仅用于恢复的旧位置。
- 成功、失败、取消、未知、未执行。
- 控制器返回成功与游戏实际生效。

### 3.4 诊断必须保存“决策现场”

只记“识别失败”价值有限。应同时保存：

- 阶段、原因、帧号、截图时间、尺寸。
- OCR 原文/分数、模板名/分数、HSV 区域与阈值。
- 当前/预测位置、速度、安全边距、冷却状态。
- 已发送动作、动作结果、控制器耗时。
- 该帧是原始失败帧还是恢复后的替代帧。

### 3.5 更新与发布是独立工程

- 测试、构建、发布、更新说明分开。
- 运行中不更新资源和模型。
- 正式/Beta 通道和兼容版本明确。
- 更新可失败但不能破坏现有配置和离线运行。

### 3.6 对账号风险保持诚实

MaaNTE、MFABD2 等项目都明确提示第三方自动化存在账号风险。它们能做的通常是：

- 不读内存、不注入、不修改客户端/网络。
- 只点击可见 UI、保守停止、日志透明。

它们没有承诺“防封号”。本项目也不应宣传或实现所谓反检测保证。

## 4. 对当前钓鱼助手的具体建议

### P0：立即采用，风险低、直接改善稳定性

1. **诊断快照环**
   - 在内存保留最近 20～30 帧及每帧 Observation、OCR、速度、黄区、动作。
   - 出现未知、连续 miss、控制器失败或停止时写 `logs/diagnostics/<session>/`。
   - 保存失败原帧，不能用后续恢复帧覆盖。
   - 玩家名区域写盘前可配置遮罩。

2. **版本化配置与迁移**
   - `config_version`、默认值补齐、字段迁移、未知字段告警。
   - 保存旧配置备份；迁移失败时默认只观察。
   - 为配置生成 JSON Schema，IDE 可补全，启动前统一验证。

3. **轮次级遥测**
   - 每轮记录：prompt 耗时、marker 进入次数、实际点击次数、预测 x/速度/区边界、
     点击耗时、最终 OCR/模板结果、成功/失败/未知原因。
   - 汇总 P50/P95 帧间隔、截图、OCR、点击耗时。
   - 这比只统计成功/失败更能发现“为什么漏点/出区点”。

4. **控制参数外置与纯函数测试**
   - 把速度 EWMA alpha、最大速度、lookahead、进入/退出安全边距、连击冷却外置。
   - 保持 `vision -> parameters -> control -> action` 边界。
   - 为真实速度轨迹做离线回放，验证每轮命中次数与是否出区。

5. **安全停机预算**
   - 最大运行时间、连续未知次数、连续点击失败次数、连续零命中时长。
   - 任一超限自动停止在 READY/ERROR，不能无限重试。

### P1：中期采用，明显提升产品完整度

1. **CLI 与单实例**
   - `--config-id`、`--direct-run`、`--max-rounds`、`--duration`、`--dev`。
   - 同目录单实例复用或明确重启；不同实例 ID 隔离日志/配置。

2. **运行规则**
   - 周期限次、时段限制、单次最大时长与成功/失败预算。
   - “允许运行”与“定时启动”分开，后者以后再做。

3. **热键与托盘**
   - 全局暂停/停止热键、关闭窗口最小化到托盘。
   - 停止时保证截图作业等待/丢弃和输入状态清理。

4. **发布/CI**
   - Windows 固定环境测试、构建产物 smoke、模型哈希校验、测试报告模板。
   - 标签发布、变更记录、正式/Beta 通道和回滚说明。
   - 没有远程仓库前不必接 MirrorChyan 或自动更新。

5. **界面信息架构**
   - 当前界面已覆盖核心功能；下一步优先展示每轮命中时间线、最近错误和诊断入口，
     而不是先做换肤。

### P2：按规模决定，当前不优先

- Project Interface V2 通用资源化、直接接入 MFAAvalonia/MXU：适合未来发布多款
  MaaFramework 工具时采用；当前定制 PySide6 更轻。
- 多实例、WebUI、十多种控制器：当前只有 Windows+MuMu，收益低。
- 计划任务、外部通知、自动更新、遥测平台：先有稳定发布和用户规模。
- 皮肤/动效系统：体验优化，不改善识别正确性。
- 通用插件市场、复杂 Agent 多进程：当前状态机易测、启动快，保持单进程更简单。

## 5. 不应照搬的部分

1. 不复制其它项目源码。MaaNTE、MaaNikki、MXU、MAA、MFW 等为 AGPL/GPL 系许可，
   直接复制会改变本项目的分发与开源义务。
2. 不引入“模拟真人/反脚本检测/防封号”保证。生态成熟项目也没有提供这种保证。
3. 不为增加功能数量引入多 GUI、多平台、多控制器和大而全的插件系统。
4. 不用更多阈值掩盖缺少诊断的问题；先记录真实轨迹，再调参数。
5. 不把模板/OCR 单次命中当作结果事实；保留未知状态。

## 6. 建议的下一轮开发顺序

1. 配置版本化 + Schema + 迁移。
2. 诊断快照环 + 轮次 JSONL 遥测 + 性能统计。
3. 连续未知/零命中/点击失败自动停止。
4. 30～60 分钟真实浸泡测试，覆盖不同鱼种、成功、失败和动画遮挡。
5. 再评估 CLI/热键/运行规则；最后才考虑通用 PI V2 GUI 或自动更新。

这些改进与当前真实问题直接相关：近期“只点一次、黄框被遮挡变窄、预测出区、奖励页
重复点击”都是通过逐帧轨迹才定位；把它们产品化为诊断和回归资产，收益高于继续堆叠
更多识别规则。
