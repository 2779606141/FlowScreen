# FlowScreen Desktop · Windows 完整控制台

[中文首页](../README.zh-CN.md) · [English overview](../README.md)

Desktop 把原有 Flow480 的控制台、六页渲染器、键盘助手和原生发送器迁入同一个 Python 包。专为 Windows x64 和 480 × 480 布局设计。通用工作台继续支持其他尺寸。

| 功能 | Windows Desktop |
| --- | --- |
| 页面库 | 动态玻璃光带、AI 监控、AI 多任务、性能曲线、内存空间、一周日历、自定义 JPG、PNG、WebP |
| 外观 | 每页独立的时间与温度字体、配色、字号、圆环、刻度环、横条和分段条 |
| AI 多任务 | 空闲到 7 项以上共 8 种布局、时间轴、Token、周额度、待回答、审批、失败和未读摘要 |
| 切页 | 右 Ctrl 配合左右方向键，支持排序、启动页和上次显示 |
| 运行 | 玻璃动画 15 FPS，指标约每秒更新一次，当前进程内保留 61 个性能采样点 |
| 电源 | 监听系统显示器状态，兼容已有的休眠与离家关屏联动 |

## Preview without USB · 独立预览

Install on Windows x64 from the project folder using Python 3.10+ with Pillow, Windows fonts including Microsoft YaHei and Bahnschrift, and the .NET Framework 4.x compiler for native builds. The preview command requires no compiler.

```powershell
python -m pip install .
python -m flowscreen.desktop preview
```

Open [127.0.0.1:17865](http://127.0.0.1:17865/). This preview reads available Windows sensors. It stores settings and images in a separate preview folder and does not claim USB or global hotkeys. AI uses examples unless local text reading has been enabled. Switching sample states only changes the browser. Ctrl+C exits.

预览和实屏设置分开保存。工作台内选择的布局、提醒开关、字体和页面顺序按所选环境保存。默认配置目录为 `%LOCALAPPDATA%\FlowScreen\desktop`，其中 `preview` 是模拟环境，`studio` 是实际设备配置。请勿提交此目录。

## Codex content is opt-in · 本地会话授权

```powershell
python -m flowscreen.desktop enable-codex --codex "$HOME/.codex"
# Revoke and restart the app to clear the current renderer
python -m flowscreen.desktop disable-codex
```

Run only the command you intend. Restart the relevant app to apply. Unlike the portable numeric reader, this option displays task titles, visible progress and final answer excerpts on the local screen and in its browser preview. Anyone who can see either surface may see private material. Text filters are best effort. Do not share screenshots containing your data.

启用后只读访问本机 Codex 数据库和会话事件。首次启用前的历史回答不会批量出现。未读判断依赖本机版本的发布和已读回执，按会话展示最新一轮，读取失败或格式变化可能导致漏报。Token 取当前轮次使用量增量，周额度取最近一次有效记录。摘要由原文摘取，程序不会调用模型。可在本机 desktop.local.json 中设置 anchor 为希望固定账号的一条本地会话 ID，以及 alias 为该会话的显示名称。不要把这些值发到 GitHub。

## Physical display · 实屏接管

Only for a single matching MSDisplay TX-360 variant. Check the [SDK requirements](adapters.md). Supply a trusted original DLL. No vendor DLL, driver, Core Temp installer or elevated executable is bundled.

```powershell
python -m flowscreen.desktop prepare --sdk "C:\path\to\MSDISPLAYSDKWRRAPER.dll"
python -m flowscreen.desktop run
```

Prepare compiles the included C# sources and expands 150 glass frames under your private app directory. It runs keyboard routing self-tests without installing a global hook. Close other display controllers before running. Hardware mode uses [127.0.0.1:17863](http://127.0.0.1:17863/). Changes apply to the device and the control panel reports the last frame accepted by the SDK. This cannot confirm physical orientation by itself.

首次测试前请关闭其他占用设备的软件。恢复旧控制器前，运行 `python -m flowscreen.desktop stop` 并确认发送器退出。重启并保持上一次画面可用 `python -m flowscreen.desktop run --resume`。已安装的设备可通过 `pythonw -m flowscreen.desktop open` 唤起控制台。USB 重连有重试上限，用户主动停止后不会立即抢回设备。

## Optional Windows integrations · 可选联动

- **Auto-start**. With the project extracted and the package installed, run the reviewed script `flowscreen/desktop/native/Enable-Startup.ps1` with `-Pythonw` pointing to the installed environment's pythonw.exe. Remove the FlowScreen Desktop shortcut in the Windows Startup folder to undo. Disable any competing vendor startup separately.
- **Keyboard**. Normal use needs no elevation. For games running above desktop integrity, optionally review and run `flowscreen/desktop/native/Install-GameKeys.ps1` from an administrator PowerShell as the same user. It builds a fixed helper in Program Files and creates the Flow480 Navigation login task. It forwards page direction and heartbeat messages only. Restart Desktop with pythonw.exe. Some games still block shortcuts. Remove that task and helper only if you installed them for this purpose. Existing installations are left alone.
- **Power**. Windows monitor-off pauses rendering and sending. An existing manual-reset event named `Local\Flow480.PanelDark.v1` takes priority when present. The external service owns physical backlight, DDC and RGB control. Desktop does not install that service or send generic backlight commands. Performance history restarts when the renderer is stopped.
- **Sensors**. NVIDIA NVML and Core Temp are optional. Configure Core Temp separately for login if CPU temperature is needed. Missing readings remain unavailable. No temperature driver, pump or fan control is installed.

## Assets

The reusable numeric fonts ClockElectro and FlowReadout are renamed subsets derived from Electrolize by Cyreal. They remain under [SIL Open Font License 1.1](../flowscreen/desktop/fonts/OFL.txt). The remaining custom digits and the silent glass animation are project assets. Windows system fonts are loaded locally. The MIT license covers project code, not third-party components.
