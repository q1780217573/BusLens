# BusLens · 观澜 4.0.0

Windows x64 CAN / CAN FD 多通道调试与离线分析工作台。

[下载正式版](https://github.com/q1780217573/BusLens/releases/tag/v4.0.0) · [使用说明](使用说明.md) · [更新记录](CHANGELOG.md)

## 快速使用

1. 将 BusLens-4.0.0.zip **完整解压到新的可写目录**，保留 `_internal`。不需要 Python。不要单独替换 EXE。建议使用普通用户权限。
2. 双击 BusLens.exe，首次可用「演示双通道」体验。默认只枚举设备，不连接、不恢复发送任务。`--offline` 可跳过启动枚举。使用 PCAN 硬件需自行安装匹配的 PEAK 驱动和 PCAN-Basic。占用状态只提示，不共享接管。
3. 在授权台架上选择通道并核对位时序。只观察已有总线时优先使用硬件只监听模式。正常模式参与 ACK。**保存并连接、普通及 DBC 发送不再二次确认。** F12 请求停止发送任务和诊断，不是硬件急停。
4. Ctrl+D 加载数据库，新增视图查看报文、信号及曲线。Ctrl+Shift+S 另存 .blws，Ctrl+Shift+O 打开。工作区记录数据库引用，转交同事前请检查路径及数据授权。

## 主要能力

- 多通道分屏、悬浮置顶、跨屏 DPI、布局撤销及工作区管理。
- DBC 信号搜索、物理值组帧、按选中时刻取帧、多任务发送、UDS 诊断。
- 双轴、分组、独立量程、3D 瀑布和同单位共轴，支持区间统计及详情。
- BLF / ASC / TRC 2.1 / CSV 录制与分卷，BLF / ASC / TRC 离线分析、Bit 矩阵与基线对比。

## 源码运行与构建

使用 Windows x64 Python 3.13 虚拟环境。运行依赖见 requirements.txt，测试和构建锁定版本见 环境锁定.txt。在依赖已就绪的环境运行：

```powershell
python main.py --offline
python -m unittest tests.test_core tests.test_wide
python -m tests.reference
python main.py --check-release
python -m PyInstaller BusLens.spec
```

部分开发验收脚本按原工程约定写入平级输出目录，显示及浮窗测试需双屏。源码仅附合成样例和用于回归的旧版参考函数。许可见 LICENSE。
