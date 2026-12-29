# Automatic Fishing v0.2.1

首个对外清理版：非官方、非商业的可见界面自动化实验项目。

## 风险治理与分发清理

- 对外产品名统一为 Automatic Fishing，游戏名称只在非官方兼容性与商标声明中描述性提及。
- 公开仓库、Git 历史和 Release 不包含游戏内截图或从游戏画面裁出的模板。
- 真实成功/失败模板改由用户在本地生成，不提交、不随包分发；默认使用 PP-OCR。
- 构建后清除 `debug/maafw.log` 与本机状态文件；打包前扫描用户名、绝对路径、凭据模式
  和运行时残留，检查不通过就拒绝生成压缩包。
- 增加 TRADEMARKS、SECURITY、CONTRIBUTING 与第三方许可说明。
- 不读改游戏内存、不注入、不截获或伪造网络；不提供防封号、反检测或绕过检测保证。

## 核心能力

- MaaFramework v6.0.0、OpenCV、MaaCommonAssets PP-OCR v4、PySide6。
- 两段判定、多次命中预测、黄区安全边界、OCR/本地模板兜底。
- 配置 v2/Schema/迁移、JSONL 遥测、诊断快照、安全停机、离线回放。
- CLI、单实例、全局热键、Windows CI、模型 SHA-256 与构建清单。

## 验证

- 63 项自动测试通过；OCR 模型用完全合成文字图验证。
- 发布目录隐私审计与压缩包残留检查通过：压缩包不含本机日志、用户名、绝对路径或凭据。
- Windows GitHub Actions 构建与打包检查通过。
- PyInstaller 单目录产物包含原创 SVG 与 MIT 模型，不含游戏画面派生模板。
