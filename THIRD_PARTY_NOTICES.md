# Third-Party Notices

Automatic Fishing 自身代码采用 MIT License。下列依赖/资源保留各自许可：

| 组件 | 用途 | 许可/来源 |
|---|---|---|
| MaaFramework / MaaFw v6.0.0 | ADB 控制器、Tasker、资源与动作调度 | LGPL-3.0，<https://github.com/MaaXYZ/MaaFramework> |
| MaaCommonAssets `ppocr_v4/zh_cn` | 中文 PP-OCR ONNX 模型 | MIT，固定提交与完整许可保存在 `src/automatic_fishing/resources/maa_bundle/model/ocr/` |
| OpenCV | HSV 分割、模板匹配、图像处理 | Apache-2.0，<https://github.com/opencv/opencv-python> |
| NumPy | 图像数组与数值计算 | BSD-3-Clause，<https://github.com/numpy/numpy> |
| PySide6 Essentials | Qt 中文桌面界面、本地单实例通信 | LGPL-3.0，<https://doc.qt.io/qtforpython-6/> |
| PyInstaller | 构建期单目录打包 | GPL-2.0-or-later with bootloader exception，<https://pyinstaller.org/> |

完整依赖版本见 `uv.lock` 与 `pyproject.toml`。不同许可证对再分发有不同要求，
发布二进制前请阅读对应项目许可。
