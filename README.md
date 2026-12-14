# BusLens · 观澜 4.0 Beta2

Windows CAN / CAN FD 多视图工作台，基于 PySide6 和 python-can。`v4` 是测试分支，`main` 保留 V3 稳定版。

[下载 Windows 便携版](https://github.com/q1780217573/BusLens/releases/tag/v4.0.0-beta.2) · [更新记录](CHANGELOG.md)

完整解压，保留 `_internal`，从可写目录运行 `BusLens.exe`。无需安装 Python，实机通信需另装 PEAK 官方驱动。启动不自动连接或发送。建议先用双通道演示和样例日志，再在授权测试台架核对物理通道、速率与监听模式。Beta 版尚未完成真实板卡及长时间负载验收。

## 使用

- 设备管理 → 演示双通道；新增视图可同时查看原始帧、DBC 信号、波形和关注信号。视图可独立过滤、暂停、浮动及停靠。
- Ctrl+O 打开日志，Ctrl+D 载入主 DBC，Ctrl+N 新视图，Ctrl+S 保存布局。支持 TRC / ASC / BLF、离线回放、分卷录制和转换回读。曲线是刷新采样，不替代原始记录。
- 发送工具支持普通与 DBC 任务页。切页不停止任务，关闭发送窗口会停止该窗口任务；F12 请求停止发送及诊断，不是硬件急停。UDS 仅部分服务支持在线执行。
- 设置 → 显示与缩放：自动跟随系统 DPI，额外缩放 80%–200%，可单独调整 DATA 字号、紧凑布局、高对比度和分屏记忆。Ctrl+滚轮或 Ctrl+加减键缩放，Ctrl+0 恢复 100%。

## 从源码运行（Windows，建议使用独立虚拟环境）

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

完整测试和构建依赖见 `环境锁定.txt`。在项目根目录使用已安装这些依赖的虚拟环境运行：

```powershell
python -m unittest tests.test_core
python -m tests.reference
python main.py --check-beta
python -m PyInstaller BusLens.spec
```

显示验收和浮窗验收脚本需要双显示器。部分开发验收脚本使用原工程的输出目录约定。仅提供合成样例，旧版回归参照仅保留两个计算函数。MIT 许可见 LICENSE。
