"""Windows desktop edition. The default command only runs a separate local preview."""

import argparse
import os
import sys
import time
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        nargs="?",
        choices=(
            "preview",
            "prepare",
            "run",
            "open",
            "stop",
            "enable-codex",
            "disable-codex",
        ),
        default="preview",
    )
    parser.add_argument("--port", type=int, default=17865)
    parser.add_argument("--sdk", type=Path)
    parser.add_argument("--codex", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--login", action="store_true")
    args = parser.parse_args()
    if os.name != "nt":
        parser.error(
            "Use the Windows edition on Windows, or python -m flowscreen for the portable studio"
        )
    from .appearance import store
    from .config import DATA, HOST, options, private

    if args.action == "open":
        import ctypes
        import json
        import subprocess
        import urllib.request

        url = "http://127.0.0.1:17863/"
        client = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        for attempt in range(45):
            try:
                with client.open(url + "api/state", timeout=0.5) as res:
                    if json.load(res).get("edition") == "FlowScreen Desktop":
                        os.startfile(url)
                        return
            except (OSError, ValueError):
                pass
            if attempt == 0 and (HOST / "Flow480.exe").exists():
                subprocess.Popen(
                    [
                        str(Path(sys.executable).with_name("pythonw.exe")),
                        "-B",
                        "-m",
                        "flowscreen.desktop",
                        "run",
                        "--resume",
                    ],
                    cwd=DATA,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            time.sleep(0.12)
        ctypes.windll.user32.MessageBoxW(
            None, "控制台未启动，请检查安装和本机端口 17863。", "FlowScreen", 48
        )
        return

    if args.action in ("enable-codex", "disable-codex"):
        if args.action == "enable-codex":
            if not args.codex or not (args.codex / "state_5.sqlite").is_file():
                parser.error("Select your own local Codex directory with --codex")
            private["codex"] = str(args.codex.resolve())
            private.setdefault("since", int(time.time()))
        else:
            for name in ("codex", "since", "anchor", "alias"):
                private.pop(name, None)
        DATA.mkdir(parents=True, exist_ok=True)
        store(options, private)
        print("Updated local preferences. Restart the desktop app to apply.")
        return
    if args.action == "prepare":
        if not args.sdk:
            parser.error("Supply the absolute path to the original SDK via --sdk")
        from .prepare import prepare

        prepare(args.sdk)
        return
    if args.action in ("run", "stop"):
        from . import controller

        if args.action == "stop":
            controller.stop()
            if (HOST / "Flow480.exe").is_file():
                import subprocess

                subprocess.run(
                    [str(HOST / "Flow480.exe"), "stop"], cwd=HOST, check=True
                )
            return
        if not (HOST / "Flow480.exe").is_file():
            parser.error("Run prepare first")
        sys.argv.append("--device")
        try:
            controller.start()
        except KeyboardInterrupt:
            import subprocess

            subprocess.run([str(HOST / "Flow480.exe"), "stop"], cwd=HOST, check=True)
        return

    preview(args.port)


def preview(port, *, standalone=False, ready=None, stopped=None):
    from . import panel
    from .config import DATA
    from .renderer import Renderer, Simulator

    # Only the standalone launcher owns both modes of its private workspace.
    panel.RES = DATA / ("studio" if standalone else "preview")
    # Decoder children need the same scene revision as the preview controller.
    os.environ["FLOWSCREEN_PREVIEW"] = "0" if standalone else "1"
    panel.CONF = panel.RES / "settings.json"
    panel.MEDIA = panel.RES / "media"
    renderer = Renderer(demo=True)
    panel.simulator = Simulator(renderer)
    ctrl = panel.Controller()
    server = panel.serve(ctrl, port)
    try:
        ctrl.save()
        if ready is None:
            print(
                f"FlowScreen Desktop  http://127.0.0.1:{server.server_port}/",
                flush=True,
            )
        generation = None
        due = 0
        while stopped is None or not stopped():
            if ctrl.generation != generation or time.monotonic() >= due:
                generation = ctrl.generation
                panel.simulator.update(ctrl)
                if ready is not None:
                    ready(server.server_port)
                    ready = None
                spec = ctrl.layouts.get(ctrl.mode, {})
                motion = (
                    panel.layout.animated(spec)
                    if spec.get("enabled")
                    else ctrl.mode in ctrl.videos
                )
                due = time.monotonic() + (0.055 if motion else 1)
            time.sleep(0.012 if motion else 0.075)
    except KeyboardInterrupt:
        pass
    finally:
        server.closing.set()
        server.shutdown()
        server.server_close()
        ctrl.conversion.shutdown()
        renderer.close()


if __name__ == "__main__":
    main()
