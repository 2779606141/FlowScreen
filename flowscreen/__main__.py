"""Use python -m flowscreen to preview with synthetic data."""

import argparse
import sys
import time
from contextlib import ExitStack
from pathlib import Path

from .core import Profile, Sampler, profiles
from .output import FileOutput, stream
from .sources import Demo, JsonSource, System
from .studio import server
from .themes import THEMES


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "action", choices=("studio", "export", "usb"), nargs="?", default="studio"
    )
    cli.add_argument(
        "--profile", default="square", help="Profile name or local profile JSON"
    )
    cli.add_argument("--theme", choices=list(THEMES), default="performance")
    cli.add_argument("--accent", default="#68e6cf")
    cli.add_argument("--dial", choices=("ring", "ticks", "bar"), default="ring")
    cli.add_argument(
        "--source",
        choices=("demo", "windows", "system", "json", "none"),
        default="demo",
    )
    cli.add_argument("--metrics", type=Path, help="JSON metrics for --source json")
    cli.add_argument(
        "--codex",
        type=Path,
        help="Opt in to aggregate counters from a Codex home directory",
    )
    cli.add_argument("--port", type=int, default=17864)
    cli.add_argument("--out", type=Path, help="PNG output, replaced on each frame")
    cli.add_argument(
        "--frames", type=int, help="Default 1 for export, continuous for usb. 0 loops."
    )
    cli.add_argument(
        "--sdk", type=Path, help="Absolute path to a compatible local TX480 SDK"
    )
    args = cli.parse_args(argv)
    if args.frames is not None and args.frames < 0:
        cli.error("Invalid --frames")
    if args.source == "demo" and args.codex:
        cli.error("Choose a real --source or none with --codex")
    if args.source == "json" and not args.metrics:
        cli.error("Specify --metrics")
    if args.action == "export" and not args.out:
        cli.error("Specify --out file.png")
    if args.action == "usb" and (not args.sdk or not args.sdk.is_absolute()):
        cli.error("Explicit USB command and --sdk path required")
    try:
        catalog = profiles()
        key = args.profile
        if key not in catalog:
            catalog["custom"] = Profile.load(key)
            key = "custom"
        profile = catalog[key]
        if args.action == "usb" and profile.driver != "tx480":
            cli.error("USB requires the tx480 driver")
        with ExitStack() as stack:
            sources = []

            def add(source):
                sources.append(source)
                stack.callback(source.close)

            if args.source == "demo":
                add(Demo())
            elif args.source == "system":
                add(System())
            elif args.source == "windows":
                if sys.platform != "win32":
                    cli.error("Windows provider requires Windows")
                from .windows import Monitor

                add(Monitor())
            elif args.source == "json":
                add(JsonSource(args.metrics))
            if args.codex:
                from .codex import Codex

                add(Codex(args.codex))
            sampler = Sampler(sources)
            if args.source == "demo":
                start = time.monotonic()
                for i in reversed(range(1, 61)):
                    sampler.poll(start - i)
            sampler.poll()
            if sampler.errors:
                print(
                    "Source unavailable:",
                    ", ".join(sorted(sampler.errors)),
                    file=sys.stderr,
                )
            if args.action == "studio":
                config = dict(
                    profile=key,
                    theme=args.theme,
                    accent=args.accent,
                    dial=args.dial,
                    source=args.source + (" + codex" if args.codex else ""),
                )
                with server(sampler, catalog, THEMES, config, args.port) as app:
                    print(
                        f"FlowScreen | http://127.0.0.1:{app.server_port}/ | Ctrl+C to stop",
                        flush=True,
                    )
                    app.serve_forever()
            else:
                if args.action == "usb":
                    from .tx480 import TX480

                    sink = TX480(profile, args.sdk)
                else:
                    sink = FileOutput(args.out)
                count = (
                    args.frames
                    if args.frames is not None
                    else int(args.action == "export")
                )
                stream(
                    sampler,
                    profile,
                    THEMES[args.theme],
                    sink,
                    accent=args.accent,
                    dial=args.dial,
                    frames=count,
                )
        return 0
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError, ValueError, ImportError) as err:
        cli.error(str(err))


if __name__ == "__main__":
    raise SystemExit(main())
