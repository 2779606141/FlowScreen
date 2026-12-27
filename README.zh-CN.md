# FlowScreen · 水冷屏与小屏仪表盘

[English](README.md) · [设备适配指南](docs/adapters.md) · [MIT 许可](LICENSE) · [开发导航与改动示例](docs/development.md)

**[下载 Windows x64 完整版 ZIP](https://github.com/2779606141/FlowScreen/releases/latest/download/FlowScreen-Windows-x64.zip)** · [版本说明与校验文件](https://github.com/2779606141/FlowScreen/releases/latest)

完整解压后双击 **FlowScreen.exe**，浏览器会自动打开中文控制台。无需安装 Python 或编译。第一次启动只做本机预览，无需水冷屏。右键系统托盘里的紫色图标可连接实屏、启用 Codex 或退出。

Windows 完整版支持乔思伯 TX-360 的 MS9132 版本，自动选择 WinUSB 或原厂 SDK。普通扩展显示器可点击「扩展屏」进入全屏，按屏幕宽高自动排版。内置 LibreHardwareMonitor 采集服务，支持自由摆放硬件数据。[查看连接和更新方法](docs/desktop.md)

从一个 480 × 480 水冷屏项目中提取的独立版本。可以用浏览器预览性能曲线、动态光带和 AI 活动页，切换圆环、刻度环或横条，并调整配色。不同形状的屏幕会重新排列内容。

![使用演示数据的控制台](docs/studio.png)

**[编辑布局](docs/desktop.md)** · 每一页都能组合图片、视频、场景、玻璃光带、性能曲线、AI 与实时小组件。拖动、缩放时实屏同步预览，保存后成为本页的常用布局，取消可退回编辑前。

**[素材库](docs/desktop.md)** · 自动读取所选文件夹及子文件夹中的图片和视频。安装 Wallpaper Engine 后还可以直读订阅 MP4，或录制 5～120 秒的场景循环。都能拖动取景、滚轮缩放、叠加时间与温度小组件、加入快捷键轮换。

## 选择工作台

- **[Windows 完整控制台](docs/desktop.md)** 适用于 480 × 480 布局，支持 7 个内置页面、音乐律动和传感器组件、素材库、页面轮换、独立外观、8 种 AI 布局、可选游戏快捷键和电源联动。完整会话信息需单独开启。
- **通用工作台** 支持多种尺寸、全屏与文件输出。以下命令适用于通用工作台。

## 从这里开始

准备 Python 3.10 或更高版本，建议使用虚拟环境。在解压后的项目目录中运行以下命令。

```powershell
python -m pip install .
python -m flowscreen
```

打开 [本机工作台](http://127.0.0.1:17864/)。默认使用演示数据，选中设备也只在网页中预览。接了 HDMI 小屏的话，把窗口拖到对应屏幕，再点 Fullscreen。点击 Save frame 可保存图片。按 Ctrl+C 退出服务。

## 接入真实数据

```powershell
# Windows 读数
python -m flowscreen --source windows

# 读取自定义 JSON 数据
python -m flowscreen --source json --metrics examples/metrics.json --profile round

# 显示本机 Codex 的运行数、待处理数和本周剩余额度
python -m flowscreen --source none --codex "$HOME/.codex" --theme activity

# 输出一张图片，路径相同时会替换旧文件
python -m flowscreen export --profile landscape --source windows --out local/panel.png
```

Windows 模式直接获取 CPU 占用率和内存数据。CPU、GPU 温度来自可选的 FlowScreen Sensors 服务，没有该服务时，仍可读取已运行的 Core Temp 和 NVIDIA NVML。程序不会安装驱动，缺少读数会显示双横线。其他系统可安装 `python -m pip install ".[system]"` 后使用 `--source system` 获取 CPU 占用率和内存。

Codex 数据源需要显式开启。它以只读方式检查本地数据库和会话事件，仅把汇总数字交给界面。统计范围为最近更新账号的近期任务，最多检查 16 条会话，记录格式变化或超长任务可能造成漏计。周额度取最近一次未过期的记录，可能存在延迟。

## 支持哪些设备

- 浏览器和系统能识别的扩展显示器可直接使用。浏览器设置只在当前标签页内生效。
- 方屏、圆屏、横屏和竖屏可以通过配置文件适配。按设备实际安装方向设置旋转和边距。
- Windows 完整版支持 TX-360 480 × 480 的两种驱动组合。通用工作台的命令行 tx480 输出仍使用原厂组件。
- 新品牌需要先确认通信协议。能上传 GIF 或视频，并不意味着该型号能接收实时画面。支持重新加载 PNG 的软件可使用连续文件输出。

欢迎提交设备适配和主题。请附型号、分辨率、安装方向和实测情况，避免上传私有日志、会话、序列号或厂商二进制文件。

参考 [自定义数据源、主题和输出示例](examples/custom.py) 以及 [适配指南](docs/adapters.md)。
