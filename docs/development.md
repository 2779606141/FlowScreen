# FlowScreen 开发导航

[中文首页](../README.zh-CN.md) · [Desktop 使用说明](desktop.md) · [通用工作台适配](adapters.md)

## 先跑对界面

要改双击 FlowScreen.exe 打开的中文控制台，请从仓库根目录启动 Windows Desktop。下面的命令使用独立临时目录和随机端口，适合在实屏程序运行时开发。需要 Windows x64、Python 3.10+ 和中文字体。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
$env:FLOWSCREEN_DESKTOP_HOME = Join-Path $env:TEMP ("flowscreen-dev-" + [guid]::NewGuid())
.\.venv\Scripts\python.exe -m flowscreen.desktop preview --port 0
```

打开终端打印的本机地址。预览不会接管 USB 或注册全局快捷键。按 Ctrl+C 停止，用同一个终端重启可检查保存结果。关闭终端会丢失临时环境变量，测试文件留在临时目录。开发时不要将这个变量指向正在使用的便携版配置。

如果想改通用工作台，入口是 `python -m flowscreen`，重点看根包的 [studio.py](../flowscreen/studio.py)、[themes.py](../flowscreen/themes.py) 和 [examples/custom.py](../examples/custom.py)。下面只讲 Windows Desktop。

## 从需求找代码

下表的路径以 [flowscreen/desktop](../flowscreen/desktop) 为起点。先在浏览器开发者工具的网络面板里看 `/api/control` 请求的 `action`，再到 [commands.py](../flowscreen/desktop/commands.py) 搜索这个名字。读请求在 [server.py](../flowscreen/desktop/server.py) 的 `do_GET`。

| 要改什么 | 先看哪里 | 接着看哪里 |
|---|---|---|
| 页面切换、播放顺序、启动页 | `web/pages.js` | `commands.py`、`panel.Controller.change/step` |
| 按钮、弹窗、连接状态 | `web/index.html`、`web/app.js` | `web/api.js` 管请求队列与轮询。增加静态文件也要在 `server.WEB_FILES` 登记 |
| 保存、取消、撤销、模板 | `web/editor.js`、`web/templates.js` | `layout_editor.py`、`settings.py` |
| 选中、拖动、缩放、图层字段 | `web/gestures.js`、`web/layer-fields.js` | `web/layout.js`、`layout_model.py`、`layout.py` |
| 日期、时间、温度仪表 | `layout.widget`、`liveface.py` | `appearance.py` 管字体和色板，`wallpaper.widget` 管小号悬浮组件 |
| 玻璃光带、性能、内存和周历 | `layout.ribbon`、`performance.py`、`cards.py` | `renderer.Renderer.card`、`../core.py` 的采样历史 |
| AI 任务和未读提醒 | `status.py`、`answers.py`、`turn_stats.py` | `screen.py`、`multitask.py`、`scenes.py`、`web/scenes.js` |
| 选择素材和导入 | `web/wall.js`、`web/import.js` | `media_actions.py`、`materials.py`、`localvideo.py` |
| 视频播放、缓存、场景转换 | `wallpaper.py`、`videocache.py` | `decoder.py`、`conversion.py`、`scene_capture.py` |
| 音乐、歌词和频谱 | `music_actions.py`、`music.py`、`lyrics.py` | `music_art.py`、`native/FlowMusic.cs`、`native/Loopback.cs` |
| 新增硬件指标 | `../sensors.py`、`../windows.py`、`web/sensors.js` | `frame_inputs.py`、`layout.sensor_badge`、仓库根目录的 `packaging/windows/SensorService.cs` |
| 快捷键、休眠、USB 重连 | `controller.py` 管进程和助手，`panel.py` 管页面状态 | `native/Flow480Navigation.cs`、`native/Power.cs`、`native/PanelUsb.cs` |
| Windows 托盘、打包 | 仓库根目录的 `packaging/windows/Launcher.cs`、`build.py` | `bundle.py`、`prepare.py` |

## 一次拖动从网页到屏幕

1. `web/gestures.js` 计算位置，`web/layout.js` 的 `previewLayout` 提交 `layout`。浏览器按顺序发送修改，过期轮询不能回写新状态。
2. `server.py` 校验本机请求，`commands.dispatch` 选处理函数。常规写入持有控制器锁，文件选择框在锁外等待。
3. `layout_editor.py` 按页面和标签页管理草稿。`layout_model.validate` 校验图层和旧配置。`settings.py` 把已保存版本放在 `layouts`，只把当前页的临时效果放在 `layoutPreview`。重启读取正式布局。
4. `saveLayout` 提交本页，`cancelLayout` 恢复进入编辑前的状态。`saveTemplate` 单独写入本机的 `media-templates.json`，不保存素材路径或取景位置。
5. `renderer.py` 合成画面，`frame_inputs.py` 为同一帧的方形预览和适配画面共享按需读数。`layout.py` 决定图层顺序、坐标和透明度。
6. `frame_pipe.py` 与 `native/Flow480.cs` 交换帧头及 BGRX 像素，由原生发送端处理设备。网页读到的 `generation` 是配置版本，`ack` 是最近回执版本。两者相等说明处理了对应配置，颜色、方向和裁切仍需看实物。

## 第一项练习，新增一个内置素材模板

在 [templates](../flowscreen/desktop/templates) 新建 `top-date.json`，保存以下内容后重启开发预览。打开图片或视频页，点「编辑布局」，应看到「右上日期」。现有用户保存的模板和已经套用的页面不会被覆盖。

```json
{
  "name": "右上日期",
  "description": "全屏素材，右上角显示日期",
  "rank": 40,
  "base": "compact",
  "height": 100,
  "cover": false,
  "layers": {
    "media": {},
    "date": {"x": 90, "y": 8, "size": 24, "shade": 40}
  }
}
```

- 文件名是稳定 ID，用小写字母开头，可含数字、下划线和连字符。保留 `current`、`default`、`music`、`prior`。名称须唯一，按 `rank` 升序显示。
- `base` 用 `compact` 的小号组件或 `standard` 的常规组件。`height` 和 `media.size` 分别是画框高、宽的百分比（2 至 100）。`cover` 为 true 时套用模板会铺满并将缩放至少设为 100%，false 时沿用当前取景。
- `layers` 列出要显示的组件，须包含 `media`，不要写 `on`。对象字段覆盖预设值，默认层序由模型决定。横纵坐标按剩余可移动距离计算，50 表示居中。
- 复用已有组件只要一个 JSON。新增组件类型还要在 `catalog.py` 定义名称，在 `layout_model.py` 加默认值、旧布局迁移与校验，在 `layout.py` 绘制，并同步前端选框和编辑字段。动态组件检查 `layout.animated`。设备通信代码无需因配色或文案调整而变动。

## 在提交前验证

在仓库根目录运行，示例默认在 PowerShell 中使用已安装项目依赖的 Python。选择和改动相关的命令即可。

| 范围 | 命令 |
|---|---|
| 模板名称、字段、实例化、套用和取消 | `python -m unittest discover -s tests -p test_catalog.py` |
| 素材、缩放、模板保存与编辑会话 | `python -m unittest discover -s tests -p test_materials.py` |
| 屏幕渲染、快捷键、缓存、传感器、音乐 | `python -m unittest discover -s tests -p test_desktop.py` |
| 浏览器界面 | 首次用 Node.js 和 npm 运行 `npm install --prefix tests/browser`，之后运行 `python tests/browser/run.py` |

浏览器测试默认使用已安装的 Microsoft Edge，自动创建临时素材和独立的模拟控制台。可传入解压后的 `FlowScreen/runtime` 目录测试便携包。这里不会接管 USB 或安装服务。实屏测试前先确认当前占用设备的程序已退出。

## 打包与回退

- 本机开发和公开发行使用同一条 Git 主线。先在分支提交，再从干净的提交运行 `python packaging/windows/build.py`。依赖和编译器见 [桌面指南](desktop.md#building-a-windows-release)。打包只收录 Git 跟踪的源文件，未提交的运行时代码会阻止构建并给出路径。
- 核对 `dist` 里的 ZIP 和 SHA-256，发布标签要指向构建使用的提交。配置、订阅、用户素材、日志、厂商 DLL 和账户数据不入库。
- 将新旧版本解压到不同目录。切换前退出旧程序，备份 `%LOCALAPPDATA%\FlowScreen\Standalone\studio`。回退时先退出新版，确认配置兼容后再启动旧版。保留旧配置备份以便需要时恢复。
