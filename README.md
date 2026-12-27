# FlowScreen

[中文指南](README.zh-CN.md) · [Build an adapter](docs/adapters.md) · [MIT](LICENSE) · [Contributor guide and code map (中文)](docs/development.md)

**[Download FlowScreen Desktop for Windows x64](https://github.com/2779606141/FlowScreen/releases/latest/download/FlowScreen-Windows-x64.zip)** · [Release notes and checksum](https://github.com/2779606141/FlowScreen/releases/latest)

Extract the entire ZIP and double-click **FlowScreen.exe**. The Chinese-language dashboard opens in your browser. No Python installation or compilation required. Right-click the purple tray icon to connect a supported cooler, opt in to Codex or quit. The first launch previews locally without USB. Desktop auto-selects WinUSB or the original SDK for the MS9132 TX-360. A separate fullscreen view fits standard monitors. [Desktop guide](docs/desktop.md)

Turn a small display into a live dashboard for CPU and GPU activity, temperatures, or local AI work. Try the browser studio with no hardware attached. Switch between a square, a round panel, landscape and portrait to see the same data laid out differently.

![FlowScreen Studio with synthetic CPU and GPU data](docs/studio.png)

**[Free layout](docs/desktop.md)** · Mix photos, videos, recorded scenes, the animated ribbon, charts, AI and live widgets on any desktop page. Drag and resize layers in the preview. Preview changes live, then save the page or cancel the entire edit.

**[Media library](docs/desktop.md)** · Browse images and videos in local folders and subfolders. With Wallpaper Engine installed, play Workshop MP4s in place or record a 5–120 second scene loop. Drag to pan, scroll to zoom and place live clock and temperature widgets.

### Choose your edition

- **[Windows Desktop](docs/desktop.md)** · Full 480 × 480 controller with seven built-in pages, optional music visualization and hardware sensors, custom images, per-page settings, eight adaptive AI layouts, playlists, optional game hotkeys and native USB output.
- **Portable Studio** · Run `python -m flowscreen` for responsive panel layouts, fullscreen and file output.

### Try Portable Studio in a minute

Use Python 3.10+ in a virtual environment. Run these commands from the extracted project folder.

```sh
python -m pip install .
python -m flowscreen
```

Open [127.0.0.1:17864](http://127.0.0.1:17864/). The initial graphs use **demo data**. Choose a panel, theme, temperature gauge and accent. Use Fullscreen on a small monitor or save a PNG. Stop the server with Ctrl+C.

Studio works locally. Browser controls affect the current tab. They do not open a USB device or change an existing installation. Fullscreen fits the frame to the monitor. Use a matching aspect ratio to avoid black borders.

### What works today

| Destination | What you can do |
| --- | --- |
| Browser / HDMI secondary monitor | Preview, customize and go fullscreen. Only a loopback web server is used. |
| PNG | Save one frame or replace a file continuously for another application that reloads it. |
| JONSBO TX-360, 480 × 480 MSDisplay variant | Windows Desktop supports dual WinUSB interfaces or the vendor SDK. The separate Python CLI tx480 adapter remains SDK-only. |
| Other vendor USB controllers | Layout preview only. A compatible transport adapter is needed. |

A profile describes geometry. Identical resolutions do not guarantee identical USB protocols. Desktop integrations are optional. No vendor binaries, personal settings or conversation data are distributed.

### Real data

```sh
# Windows CPU load and memory. NVML and FlowScreen Sensors are optional.
python -m flowscreen --source windows

# CPU load and memory via optional psutil
python -m pip install ".[system]"
python -m flowscreen --source system --profile landscape

# Replace examples/metrics.json with your own local feed
python -m flowscreen --source json --metrics examples/metrics.json --profile round

# Explicit opt-in. Point to the local Codex home directory.
python -m flowscreen --source none --codex ~/.codex --theme activity
```

The Windows reader uses Windows counters, NVIDIA NVML device 0 and a read-only snapshot from the optional bundled FlowScreen Sensors service. Without the service, an existing Core Temp mapping remains supported. No driver is installed. Missing values display as `--`. The performance chart stores 61 samples in memory and samples at most about once per second while frames are requested. Extra animation frames do not advance it.

The portable Codex reader opens the local state database read-only and parses session events. It outputs counts of running and waiting tasks plus the last unexpired weekly allowance. It samples up to 16 recent threads for the most recently updated account. Internal file formats can change. A bounded initial read may miss older events. Windows Desktop has a separate opt-in mode that can show conversation text. Do not expose either studio via a network proxy.

### Export or extend

```sh
python -m flowscreen export --profile portrait --theme glass --out local/panel.png
python -m flowscreen export --profile file --source windows --dial ticks --out local/live.png --frames 0
python examples/custom.py
python -m unittest discover -s tests -v
```

Export replaces the destination, so choose a dedicated filename. Zero frames means continuous output. The [extension guide](docs/adapters.md) covers profiles, rotation, sensors, custom themes, hardware precautions and USB testing. The [working example](examples/custom.py) plugs a timer and output adapter into the same renderer.

Hardware reports and small, independently testable adapters are welcome. Include the panel model, orientation, resolution, OS and test results. Use synthetic screenshots. Keep private logs, SDK binaries and device serial numbers out of issues and pull requests.
