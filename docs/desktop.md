# FlowScreen Desktop · Windows 完整控制台

[中文首页](../README.zh-CN.md) · [English overview](../README.md)

Desktop 把原有 Flow480 的控制台、六页渲染器、键盘助手和原生发送器迁入同一个 Python 包。专为 Windows x64 和 480 × 480 布局设计。通用工作台继续支持其他尺寸。

## Windows x64 · 双击启动

1. 下载 [FlowScreen-Windows-x64.zip](https://github.com/2779606141/FlowScreen/releases/latest/download/FlowScreen-Windows-x64.zip)，选择「全部解压」，保留 `runtime` 文件夹和主程序的相对位置。GitHub 自动生成的 Source code 压缩包只含源码。
2. 双击 **FlowScreen.exe**。默认浏览器会打开本机预览，端口由系统分配。第一次运行不会占用 USB、注册全局快捷键或读取会话。需要 Windows x64、.NET Framework 4.x 和 Windows 中文字体。此版本未做代码签名，可在[发布页](https://github.com/2779606141/FlowScreen/releases/latest)核对 SHA-256。
3. 在右下角托盘（可能在折叠菜单里）右键紫色图标。要连接上述型号，请先退出原厂软件再选「连接乔思伯 TX-360」。程序会查找并校验本机原厂 DLL，找不到时可手动选择。控制台出现「USB 直连」后可用右 Ctrl + ← / → 切页。选择「断开实屏，切回预览」取消下次自动连接。
4. 如需显示真实 AI 内容，选择「启用 Codex 会话读取」。任务标题和回答摘要可能被旁人看到，随时可从同一菜单停用。CPU 温度由用户另行运行的 Core Temp 提供，NVIDIA 指标依赖 NVML。
5. 关闭网页后后台继续运行。要停止控制台和屏幕刷新，点击右上角「退出程序」并确认，或从系统托盘退出。下次双击即可重新启动。更新前先退出，解压新版到新目录再启动。便携包的预览和实屏共用 `%LOCALAPPDATA%\FlowScreen\Standalone` 下的配置和素材，独立于源码版。程序不会安装驱动、创建自启任务或自动申请管理员权限。

如果希望登录后静默启动，把指向 `FlowScreen.exe` 的快捷方式放入 `shell:startup`，在「目标」中路径的结束引号后追加一个空格和 `--background`。再次双击不带参数的程序可打开控制台。另建带 `--exit` 的快捷方式可正常退出。迁移时请先停用旧控制器的启动项，保留需要的传感器和游戏按键助手。

The ZIP includes the Python runtime, Pillow and prebuilt display and keyboard helpers. Extract it and run **FlowScreen.exe**. The tray menu controls optional USB, Codex and shutdown. Use `--background` for a login shortcut without opening the browser and `--exit` to request a graceful shutdown. Exit before replacing the application folder. The CLI instructions below are for source installs. For the separate responsive studio, the ZIP also supports `runtime\python.exe -m flowscreen` from its extracted folder.

| 功能 | Windows Desktop |
| --- | --- |
| 页面库 | 动态玻璃光带、AI 监控、AI 多任务、性能曲线、内存空间、一周日历、自定义 JPG、PNG、WebP |
| 外观 | 每页独立的时间与温度字体、配色、字号、圆环、刻度环、横条和分段条 |
| AI 多任务 | 空闲到 7 项以上共 8 种布局、时间轴、Token、周额度、待回答、审批、失败和未读摘要 |
| 切页 | 右 Ctrl 配合左右方向键，支持排序、启动页和上次显示 |
| 运行 | 玻璃动画 15 FPS，指标约每秒更新一次，当前进程内保留 61 个性能采样点 |
| 电源 | 监听系统显示器状态，兼容已有的休眠与离家关屏联动 |

## Wallpaper Engine · 全屏视频

1. 打开「页面库 → Wallpaper Engine」，按标题或订阅编号搜索，点星标收藏。每次打开都会重新读取本机 Steam 库，也能手动刷新。只列出已下载的 MP4 视频项目。场景和网页壁纸需要各自的渲染环境。
2. 点缩略图可静音预览，点「加入页面库」保存引用。两步都不切换实屏。点「切换到此页」才会显示视频。勾选页面后可用右 Ctrl 和方向键切换。
3. 默认按比例裁切铺满 480 × 480。拖动预览或调节缩放和偏移量取景。可以单独设置时间、CPU 和 GPU 温度的位置，也可点击「纯视频」。原有玻璃光带页保持独立。
4. 播放时使用 Windows Media Foundation 直接读取 Steam 里的原视频，目标 15 FPS。优先使用硬件解码，软件解码可能增加 CPU 占用。需要系统安装相应的视频解码器。切到其他页面后释放播放器。关闭浏览器不影响实屏播放。
5. FlowScreen 只保存订阅编号、页面名称和显示设置，收藏的编号保存在当前浏览器。视频不会复制或转码到磁盘。移除页面不会删除原文件或更改 Steam 订阅。若取消订阅导致原文件移除，需重新下载或从轮换列表移除该页。

首轮播放仍需解码原分辨率的视频。实屏播放时，程序尝试把裁好的 480 × 480 背景帧用 JPEG 压缩后暂存在内存，细节可能略有损失。整段在 120 秒以内且能放进 48 MiB 帧缓存时，首轮结束后关闭解码进程，后续循环只读小帧。时间和温度仍实时绘制。更长或超出容量的视频继续直读原文件。缓存回放中重新取景会从头读取原片，切走后释放缓存和解码器，再次进入会重新解码。48 MiB 仅限制帧缓存，首轮解码和应用本身另占内存。

Open **Wallpaper Engine** in the Windows page library to browse downloaded Steam Workshop MP4 videos, preview them silently and add references. Select the page to start full-screen playback. Drag to pan, adjust zoom and place clock and temperature widgets independently. This requires a compatible Windows Media Foundation decoder. No Steam credentials or additional media copies are needed. Removing a page leaves the original subscription untouched.

The first pass decodes the original resolution. Clips up to 120 seconds that fit a 48 MiB frame cache can then loop from cropped 480 × 480 JPEG backgrounds in memory, with a possible small loss of detail. Widgets stay live. Larger clips keep streaming from the original. Reframing a cached loop restarts decoding. Leaving the page releases the cache and the decoder. The cache limit excludes decoder and application memory.

## Preview from source · 从源码独立预览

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

## Building a Windows release

From a reviewed Git checkout on Windows x64 with Git, Python 3.10+, Pillow and the .NET Framework 4.x compiler, run `python packaging/windows/build.py`. The builder verifies pinned Python embeddable and Pillow downloads, compiles the launcher and helpers, then tests the extracted ZIP with a temporary profile, a restricted PATH and no USB. It writes the ZIP and SHA-256 file to `dist`. Keep these binaries in GitHub Releases. Use the same asset name for future versions so the download links stay valid.
