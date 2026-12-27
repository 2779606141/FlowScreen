# FlowScreen Desktop · Windows 完整控制台

[中文首页](../README.zh-CN.md) · [English overview](../README.md) · [开发导航](development.md)

Desktop 把原有 Flow480 的控制台、七页渲染器、键盘助手和原生发送器迁入同一个 Python 包。专为 Windows x64 和 480 × 480 布局设计。通用工作台继续支持其他尺寸。

## Windows x64 · 双击启动

1. 下载 [FlowScreen-Windows-x64.zip](https://github.com/2779606141/FlowScreen/releases/latest/download/FlowScreen-Windows-x64.zip)，选择「全部解压」，保留 `runtime` 文件夹和主程序的相对位置。GitHub 自动生成的 Source code 压缩包只含源码。
2. 双击 **FlowScreen.exe**。默认浏览器会打开本机预览，端口由系统分配。第一次运行不会占用 USB、注册全局快捷键或读取会话。需要 Windows x64、.NET Framework 4.x 和 Windows 中文字体。此版本未做代码签名，可在[发布页](https://github.com/2779606141/FlowScreen/releases/latest)核对 SHA-256。
3. 在右下角托盘（可能在折叠菜单里）右键紫色图标。要连接上述型号，请先退出其他控制程序再选「自动识别 USB 屏幕」。WinUSB 模式无需原厂 DLL，使用原厂驱动时程序会查找并校验 DLL。控制台出现「WinUSB」或「MSDisplay」后可用右 Ctrl + ← / → 切页。选择「断开实屏，切回预览」取消下次自动连接。
4. 如需显示真实 AI 内容，选择「启用 Codex 会话读取」。任务标题和回答摘要可能被旁人看到，随时可从同一菜单停用。硬件传感器与会话读取相互独立。
5. 右键 FlowScreen 托盘图标 → 硬件传感器 → 安装或修复采集服务。Windows 会要求管理员确认。也可直接运行随包的 FlowScreenSensorSetup.exe。服务使用随包的 LibreHardwareMonitorLib 0.9.7-pre769，无需运行其他监控软件。CPU 等底层数据可能需要另行安装 [PawnIO](https://pawnio.eu/)，本程序不会安装或卸载驱动。
6. 选页面 → 编辑布局 → 添加传感器。按设备分组显示常用指标，支持搜索和多选。优先展示显存较大的显卡。网速复用采集服务的实时读数，按上传与下载的合计速度选择实体以太网或 Wi-Fi 网卡。另一张网卡连续领先 2 秒后切换，两项始终来自同一张卡。并列或空闲时保留当前选择，当前卡消失时直接选可用网卡。没有有效读数时显示 --。逐核心数据、虚拟内存、未标明用途的风扇接口等不再列出，已添加的非网速组件仍按原传感器读取。拖动改位置，滚轮调大小，右侧可改名、设小数位、样式、颜色、底色和透明度。每页最多 32 项。点「保存」保留布局。缺少数据时显示 --，主板风扇显示 0 时请核实插座和驱动支持。

从旧版升级后，请在托盘菜单里运行一次「安装或修复采集服务」以使用新版采集策略。普通页面只保持 CPU 和显卡采集，显卡温度、功耗、占用率和显存来自同一个设备。采集服务存在时主程序不再单独初始化 NVML。没有服务时仍可单独读取 NVIDIA 显卡和已经运行的 Core Temp。

打开传感器列表时会临时开启内存、硬盘、网络和主板检测，部分选项可能需要几秒才出现。关闭列表后约 6 秒，采集服务会关闭当前组件不需要的额外设备。旧版保存的特殊读数会按需触发兼容模式。界面只列常用项，底层硬件库可能一次读取同一设备的多个值。

本版包含更新后的可选采集服务。请使用新版的「安装或修复采集服务」完成更新，主程序无需重启。服务在首次发布读数、额外硬件检测结束或关闭硬件后，会请求 Windows 缩减服务自身的工作集。两次请求至少间隔 15 秒。采样期间只在托管堆增长达到阈值时尝试回收短期对象。系统可能根据需要将页面重新调入，任务管理器中的驻留内存和私有提交量会不同。

FlowScreenSensors 以 LocalSystem 自动启动，收到本机请求后约每秒采样一次，停止请求约 15 秒后关闭硬件。仅向交互登录的本机用户提供只读硬件快照，不提供调速指令。卸载时先在托盘的硬件传感器菜单选择卸载采集服务，或运行 FlowScreenSensorSetup.exe remove，再删除便携目录。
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

## 编辑布局 · Free layout

在屏幕预览上方点「编辑布局」。调整会实时显示在水冷屏上。点「保存」将设计设为当前页面的布局，点「取消」放弃本轮编辑。「撤销」只退回上一步。「恢复默认布局」需要确认，恢复后仍可撤销或取消。切页时草稿保留，回到标有「草稿」的页面即可继续。刷新或关闭网页前请先保存。模板单独存储，取消布局编辑不会删除新建的模板。AI 场景细节和视频名称等独立设置仍在浏览时调整。

- 点击预览或图层名称选中组件，拖动改变位置，滚轮调整宽度。可调不透明度、置顶、置底、隐藏。最近的修改可以撤销，刷新网页会清空撤销历史。
- 从「添加组件」选择时间、日期、CPU、GPU、光带、性能、内存、日历或 AI 卡片。温度可以单独选择样式和配色。卡片可去除暗底，AI 多任务可隐藏内置时钟，另加独立时间。卡片内部的曲线、文字和任务行仍随卡片一起排版。
- 从「添加组件」下方选取页面库中的图片、视频或已录制场景。每页可用一个媒体画框，同一素材可以在多页复用。选「调整取景」可拖动或缩放素材，选「移动画框」可调整外框。画框宽度和高度分别按屏幕的百分比调整。铺满会按比例裁切，完整显示会保留素材的四边。原版视频仍按原有方式取景。
- 双温仪表默认把时间、CPU 和 GPU 温度透明叠加在全屏素材上。选中图片或视频图层，点「居中窄条」即可恢复黑底、宽 100%、高 40% 的原布局，也可以在「画布底色」选择预设色或点击色值自定义。全屏不透明的素材会遮住画布底色。
- 新导入的图片会将完整源文件保存在本机配置目录，用于重新取景。旧版仅保存了裁切结果，需重新导入才能找回画外部分。移除图片会保留本机备份。视频引用和场景录制规则不变。

Use **编辑布局** above the preview to edit any desktop page. Select layers in the preview or list, drag to move and scroll to resize. Add one media source from the library and combine it with live cards or independent clock, date and temperature layers. Adjust frame width and height independently without stretching the source. Choose a canvas color for uncovered areas. 双温仪表 overlays transparent widgets on full-screen media. Use 居中窄条 to restore the centered strip. Click 保存 to commit the page or 取消 to discard its draft. Switching pages keeps drafts open until you close the tab. Saved templates are independent. New image imports keep a local original for reframing. To recover pixels outside a legacy crop, import the original again.

## 素材库

打开「页面库 → 素材库」。用「导入文件」单独选择图片或视频，图片也可以拖入预览区，也可以点「添加文件夹」选择多个本机目录。素材库会记住所选目录，包含子文件夹，只在窗口可见时每 8 秒刷新。每个目录最多列出 2,000 份素材，最多检查 25,000 个条目。隐藏文件、离线文件和链接会跳过。选择文件夹标签后点 × 可停止扫描，已有页面和原文件保留。

浏览素材不会切换水冷屏。点「加入页面库」后再点「切换到此页」。JPG、PNG、WebP 图片加入时保存本机副本，限制为 8 MB 和 2,400 万像素。视频引用原文件。检测到 Steam 库中的 Wallpaper Engine 程序时才显示订阅入口。

### 取景与样式

素材库预览保留完整画面。新加的图片、视频和场景上屏默认居中铺满，只显示素材。点「编辑布局」，选中素材图层，在「调整取景」中拖动、滚轮缩放，或点「完整显示」「铺满画框」重新居中。完整显示会按比例保留所有边缘，长宽比不同时上下或左右会留空。

在「布局模板」里选择「纯画面」「简约时钟」或「双温仪表」。调好组件和图层后点「保存为模板」，输入名称。切到另一个素材页，选中保存的模板并点「套用」。模板包含画框、画布底色、图层顺序、组件位置和外观，保存在本机的 media-templates.json。套用时保留目标素材、缩放和取景位置，可以撤销。删除模板不影响已套用的页面。现有页面保留原有布局，旧版页面可先点「编辑布局」。

### 本地视频与 Wallpaper Engine

在「素材库 → 导入文件 → 视频」中点「选择视频并加入」，从 Windows 对话框选择本机文件。支持选择 MP4、M4V、MOV、MKV、AVI、WMV、WebM，能否播放取决于文件编码和已安装的 Windows 解码器，推荐 H.264 MP4。导入时检查首帧，只在本机数据目录 `local-videos` 保存路径记录和封面。请保留原文件的位置，移动后需重新导入。移除页面不删除原视频。视频按原时长静音循环播放。

1. 打开「素材库 → Wallpaper Engine」，筛选本机已下载的场景或视频，按标题或订阅编号搜索。星标保存在当前浏览器。暂不支持网页和应用壁纸。
2. **视频**。选中后可静音预览。点「加入页面库」只保存引用。首次播放时读取本机 MP4，取消订阅后若原文件被删除，需重新下载。
3. **场景**。先启动 Steam 版 Wallpaper Engine，选中场景封面，点「转换并加入页面库」。转换时会短暂打开独立窗口并移到屏幕外，只捕获该窗口的画面。关闭网页不影响后台转换，也可在库内取消。一次转换一个场景。
4. 添加不会切换实屏。点「切换到此页」后，拖动预览取景，滚轮或滑块缩放至 100%～200%。勾选页面即可加入快捷键轮换。时间和温度小组件独立保存，随时可切回「纯视频」。

场景可选常用时长，也可输入 5～120 的整数秒，默认 5 秒。按 1280 × 720、15 FPS 实时录制，额外录制 1 秒用于首尾交叠，另需启动和校验时间。生成的静音 MP4 和封面保存在数据目录的 `scene-loops` 下。已添加的场景可在编辑区点「调整时长」重新录制。新片通过校验后才替换旧片，保留取景、小组件与轮换顺序。

保留完整的 16:9 画面，其他比例的场景以 Wallpaper Engine 在此窗口中的构图为准。取景时才裁成 480 × 480。重新取景、重启或切换页面都无需重新录制。播放时可关闭 Wallpaper Engine。录制结果不保留实时交互，首尾过渡效果取决于素材。移除页面会删除生成的 MP4 和封面，保留原订阅。

便携版已包含窗口捕获组件。Windows x64 源码安装可使用 `python -m pip install -e ".[scenes]"`。需要 Windows 窗口捕获和 Media Foundation H.264 编码器。若系统无法捕获或壁纸被暂停，请检查系统组件和 Wallpaper Engine 播放设置，并让两个程序以相同权限运行。若场景包含声音，转换时原程序可能播放声音，生成的视频只含画面。

首次播放会解码原视频，并把取景后的背景帧写入本机数据目录下的 `video-cache`。默认 480 × 480，15 帧/秒，JPEG 压缩可能略损细节。完整播放一轮后关闭解码进程，切页或重启后可直接复用。时间、温度等组件仍实时绘制。重新取景或原文件发生变化后会匹配新的缓存，首次播放中途切走会丢弃未完成的部分。请保留原文件。

所有视频共用 1 GiB（1024 MiB）磁盘空间，包括写入中的临时文件。控制台预览下方显示总用量。空间不够时优先淘汰最久未用的缓存。单片过大、缓存目录不可写或磁盘剩余空间过低时，继续直读原片。移除视频页面时会清理对应缓存。退出程序后也可删除 `video-cache` 目录清空缓存。原片、场景录制文件和封面另计。

Use **素材库 → 添加文件夹** for local folders and their subfolders. The library refreshes every eight seconds while visible. Disconnecting a folder keeps the original files and existing pages. Use **素材库 → 导入文件 → 视频** to select a local video with the Windows file picker. Keep the original file in place. The app saves a private reference and thumbnail. Playback depends on installed Windows codecs.

Open **素材库 → Wallpaper Engine** when the Steam app is installed to play Workshop MP4s or add scenes. Run Wallpaper Engine from Steam and choose a loop length of 5–120 seconds. FlowScreen records only its named pop-out window at 1280 × 720 and 15 FPS, with a one-second crossfade. Re-recording preserves page settings and replaces the loop only after successful validation. The local video and cover in `scene-loops` are removed with the page. Original subscriptions stay untouched. Playback works without the engine and does not retain interactive behavior. The Windows x64 portable build includes the capture binding. Source users can install the `scenes` extra. Requires Windows Graphics Capture and Media Foundation H.264 support.

The first pass decodes the source and saves cropped JPEG backgrounds (normally 480 × 480 at 15 fps) in `video-cache`. JPEG compression can slightly reduce detail. After a complete pass the decoder exits. Subsequent loops, page switches and restarts reuse the cache. Keep the original file available. Changing the crop or replacing the source selects a new cache entry. Live widgets stay independent. All videos share 1 GiB including partial files, with least-recently-used eviction. Oversized clips and disk errors fall back to direct playback. Removing a video page clears its entries. To clear everything, exit FlowScreen and delete `video-cache`. Source files, scene recordings and covers are separate.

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

## 常驻内存与采集

便携版在 WinUSB 直连时由托盘程序负责送帧，控制台后台负责渲染。温度和画面随同一帧返回，扩展屏与主屏共用硬件采集。原厂 SDK 仍在单独的进程中运行，游戏热键助手独立运行。静态图片平时只缓存取景结果，连续调整时短暂复用大图，切换页面即释放。源文件保留在磁盘，后续仍可重新取景。

The portable WinUSB path combines rendering with the control server and sends frames from the tray process. The vendor SDK stays isolated. Keep the controller and native sender from the same build together. For source installs, run prepare again before starting the updated sender.

## Physical display · 实屏接管

桌面版一次控制一块 MS9132 屏幕。仅当同一 USB 父设备的控制接口 0 和视频接口 3 均为 WinUSB，且读到支持的型号和分辨率，才启用直连。保留原厂驱动时使用旧版 SDK 路径。程序不会改驱动。设备忙或匹配失败时先退出其他控制器，再在托盘断开并重新连接。不要同时运行 Libre Panel 和 FlowScreen。

| WinUSB 型号前缀 | 原生像素 | 输出补偿 | 验证 |
| --- | --- | --- | --- |
| VMAXB05 · TX-360 | 480 × 480 | 顺时针 90° | 实机 |
| MCVKC03 · VK03 | 360 × 960 | 0° | 仅模拟 |
| MCVKA12 · B360-GT | 480 × 480 | 0° | 仅模拟 |

宽高来自设备标识中的像素字段，安装方向按已知型号匹配。未知前缀和不匹配的尺寸会停止输出。相同芯片也可能用于普通转接器，不能只用 USB 编号确定型号。协议参数参考 [Libre Panel 的 MS9132 设备说明和实测记录](https://github.com/syntensa/libre-panel/blob/v1.0.0/docs/HARDWARE.md#jonsbo-tx360) 及[协议实现](https://github.com/syntensa/libre-panel/blob/v1.0.0/rust/devices/src/ms9132.rs)。本程序直接调用 Windows WinUSB，无需 Libre Panel 进程。

普通扩展屏可用主界面「扩展屏」，把弹窗移到目标显示器后点击「全屏显示」。画面跟随当前页。系统缩放和浏览器窗口大小决定输出尺寸，渲染长边上限 2048 像素，短边至少 120 像素，支持 6:1 以内。AI 多任务保持方形等比显示，仪表重新排列，视频铺满时按比例取景。编辑布局按相对坐标重新锚定，编辑器仍使用 480 方形基准。按 Esc 停止该窗口输出。显示内容可能包含本地 AI 会话。在没有活动扩展屏窗口时不启动额外渲染。

For WinUSB, run the prepare command below without --sdk. For the vendor branch see [SDK requirements](adapters.md). No vendor DLL or driver is bundled. The optional sensor service has a separate installer.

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
- **Sensors**. NVML and the bundled LibreHardwareMonitor service are optional. Use the tray sensor menu to install or remove the service. Low-level readings may require PawnIO. Missing readings remain unavailable. No temperature driver, pump or fan control is installed.

## Assets

The reusable numeric fonts ClockElectro and FlowReadout are renamed subsets derived from Electrolize by Cyreal. They remain under [SIL Open Font License 1.1](../flowscreen/desktop/fonts/OFL.txt). The remaining custom digits and the silent glass animation are project assets. Windows system fonts are loaded locally. The MIT license covers project code, not third-party components.

## Building a Windows release

From a clean Git checkout on Windows x64 with Git, Python 3.10+, Pillow and the .NET Framework 4.x compiler, run `python packaging/windows/build.py`. The builder verifies pinned Python, Pillow, Windows Capture and sensor dependencies, compiles the launcher and helpers, then tests the extracted ZIP with a temporary profile, a restricted PATH and no USB. It writes the ZIP and SHA-256 file to `dist`. Keep these binaries in GitHub Releases. Use the same asset name for future versions so the download links stay valid.


## 音乐律动

在页面库点「音乐律动」预览，再点「编辑布局」。点击「唱片封面」可以选择旋转黑胶、圆形、圆角或方形封面。点「播放进度」可切换沿封面轮廓、横向或竖向。轮廓会跟随封面形状。默认轮廓随封面移动和缩放，单独调整轮廓后可独立摆放。长歌名和歌手默认滚动。其他页面也可在「编辑布局 → 添加组件 → 音乐组件」单独加入任一图层。点击「恢复默认布局」会恢复预设，可撤销。

「播放音乐时自动切页」默认关闭，和快捷键轮换分开。开启后，识别到音乐会自动切到音乐页，暂停或停止 4 秒后回到原页面。手动切走后，本次连续播放不会再抢回页面。关闭开关会结束自动切入并立即返回，手动选择的页面保留。

在音乐页右侧切换「歌词版」和「唱片版 · 无歌词」。关闭同步歌词时改成居中的大唱片，重新打开会恢复歌词版。两版分别保存唱片、进度、歌名、歌手、频谱和播放时间的位置及大小。点眼睛可以单独开关组件，其他组件保持原位。歌词匹配失败时保留所选排版。

数据来自 Windows 媒体会话（GSMTC）。优先跟随正在播放的 QQ 音乐或网易云音乐，两个都在播放时优先采用 Windows 当前选中的音乐会话。如果两者都没有在播放，就使用系统当前会话。有些播放器不提供时长、封面或音乐类型。显式标为视频的会话不触发切页，类型不明时只识别部分常用音乐应用。手动切到音乐页仍可看当前会话。实时频谱通过 WASAPI 分析默认多媒体输出的混音，其他应用声音也会计入。无输出或无法读取时频谱会回落。程序不录麦克风，不把声音或歌曲信息写入配置。Windows 便携版在开启自动切页时由托盘程序检查播放状态。离开音乐页且其他页面也没有显示音乐组件时，音乐辅助进程会在几秒内退出，并清理封面、频谱和歌词的内存缓存。本地 LRC 与磁盘匹配缓存保留。


## 同步歌词

在「音乐律动」选「同步歌词」，或在其他页面选「编辑布局 → 添加组件 → 同步歌词」。图层可拖动、滚轮缩放，可选单行、三行或五行，字号、底色和透明度可独立调整。同步微调每步 0.1 秒，向右让歌词提前，向左让歌词延后。时间跟随播放器提供的位置，暂停时停止，跳转时重新定位。播放器必须提供曲目和有效时间轴。

「导入 LRC」将带时间戳的 UTF-8、UTF-16 或 GB18030 歌词关联到当前歌曲，文件上限 512 KB。支持同一句多个时间戳和 offset。请为每首歌导入对应版本，重新导入会替换该曲的本地歌词。歌词文件保存在本机配置目录的 lyrics 文件夹中。

新安装默认关闭联网。显示歌词图层时，先读对应的本地 LRC 和已验证的本地缓存。开启「联网匹配歌词」后默认跟随播放器。QQ 音乐先查本平台，再查 [LRCLIB](https://lrclib.net/docs)。勾选「允许使用网易云音乐」后，网易云播放时先查网易云、再查 LRCLIB，其他播放器可用网易云兜底。未识别的音乐会话默认从 LRCLIB 开始。「歌词优先」可以手动指定首选歌词服务，不会控制播放器。只向对应服务查询歌名、歌手及匹配出的曲目编号，专辑和时长在本机比对。服务可以看到请求 IP。程序不上传音频、账号或播放列表。QQ 音乐和网易云音乐的在线接口可能变化，不需要登录，不打开受保护的歌词缓存。

匹配时统一简繁体、全半角和歌手分隔符，保留现场、伴奏和混音等版本信息。无法确定唯一版本时，水冷屏上的歌词区域保持透明，不弹选择框。可在控制台的「同步歌词」查看来源或未显示的原因。点「重试」可跳过本次缓存，重新查询。自动匹配成功的歌词保存在本机配置目录下的 lyrics/matched，最多 256 首，超过 30 天不复用。手动导入的歌词独立保存。
