"""Build from a reviewed Git checkout on Windows x64. No local profiles are copied."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PYTHON = "python-3.13.17-embed-amd64.zip"
PILLOW = "pillow-13.0.0-cp313-cp313-win_amd64.whl"
CAPTURE = "windows_capture-2.0.1-cp39-abi3-win_amd64.whl"
HASHES = {
    CAPTURE: "209c2318e2168802b9afd1005e99499639e8835e71a1e188a3ddc77c7ccc3f04",
    PYTHON: "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38",
    PILLOW: "9dda0788a9932776a75d8bcc020076edc308ce2508b51f6739a45e3158b3fc42",
}


def dependency(cache, name):
    target = cache / name
    if not target.is_file():
        url = "https://www.python.org/ftp/python/3.13.17/" + name
        if name in (PILLOW, CAPTURE):
            source = "pillow/13.0.0" if name == PILLOW else "windows-capture/2.0.1"
            with urllib.request.urlopen(
                f"https://pypi.org/pypi/{source}/json", timeout=30
            ) as r:
                url = next(
                    x["url"] for x in json.load(r)["urls"] if x["filename"] == name
                )
        with urllib.request.urlopen(url, timeout=120) as r:
            content = r.read()
        if hashlib.sha256(content).hexdigest() != HASHES[name]:
            raise ValueError("Unexpected download: " + name)
        target.write_bytes(content)
    if hashlib.sha256(target.read_bytes()).hexdigest() != HASHES[name]:
        raise ValueError("Unexpected dependency: " + name)
    return target


def icon(path):
    # Trace the three curves of the web icon at high resolution.
    im = Image.new("RGBA", (320, 320))
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle((0, 0, 319, 319), radius=94, fill="#584AE9")
    for x, y, a, b, end in (
        (8, 19, 16, 15, 23),
        (8, 25, 20, 17, 28),
        (10, 31, 23, 21, 31),
    ):
        points = []
        for i in range(101):
            t = i / 100
            u = 1 - t
            xx = u**3 * x + 3 * u * u * t * a + 3 * u * t * t * b + t**3 * end
            yy = y - 9 * (3 * u * t * t + t**3)
            points.append((round(xx * 8), round(yy * 8)))
        points.append((248, (y - 9) * 8))
        draw.line(points, fill="white", width=22, joint="curve")
        for px, py in (points[0], points[-1]):
            draw.ellipse((px - 10, py - 10, px + 10, py + 10), fill="white")
    im.save(path, sizes=[(n, n) for n in (16, 24, 32, 48, 64, 128, 256)])


def check_checkout():
    """Do not silently ship a half-tracked controller or a local source edit."""
    changed = subprocess.check_output(
        [
            "git",
            "status",
            "--porcelain",
            "--untracked-files=all",
            "--",
            "flowscreen",
            "packaging/windows",
            "pyproject.toml",
            "LICENSE",
        ],
        cwd=ROOT,
    ).decode()
    if changed:
        raise SystemExit(
            "Build from a clean Git worktree. Commit or isolate these changes first:\n"
            + changed
        )


def assemble(folder, cache):
    sys.path.insert(0, str(ROOT))
    from flowscreen.desktop.prepare import build, music_refs

    app = folder / "FlowScreen"
    runtime = app / "runtime"
    runtime.mkdir(parents=True)
    for name in HASHES:
        with ZipFile(dependency(cache, name)) as z:
            if name == CAPTURE:
                # Only use the raw HWND capture binding, without OpenCV or NumPy.
                (runtime / "windows_capture.pyd").write_bytes(
                    z.read("windows_capture/windows_capture.pyd")
                )
                (app / "LICENSE-windows-capture.txt").write_bytes(
                    z.read("windows_capture-2.0.1.dist-info/licenses/LICENCE")
                )
                continue
            z.extractall(runtime)
    # The embeddable runtime's isolated ._pth includes only its own directory
    # and standard library. Never add the working directory or user site.
    files = (
        subprocess.check_output(["git", "ls-files", "-z", "--", "flowscreen"], cwd=ROOT)
        .decode()
        .split("\0")
    )
    for rel in filter(None, files):
        src = ROOT / rel
        if (
            src.is_symlink()
            or src.suffix.lower()
            not in {
                ".py",
                ".cs",
                ".ps1",
                ".html",
                ".css",
                ".js",
                ".ttf",
                ".txt",
                ".mp4",
                ".svg",
                ".png",
                ".zip",
                ".json",
            }
            or (
                src.suffix == ".json"
                and src.parent
                not in (
                    ROOT / "flowscreen/profiles",
                    ROOT / "flowscreen/desktop/templates",
                )
            )
        ):
            raise ValueError("Review before packaging: " + rel)
        dest = runtime / rel
        dest.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(src, dest)
    native = runtime / "native"
    native.mkdir()
    build(native)
    icon(folder / "FlowScreen.ico")
    csc = (
        Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    )
    from sensors_build import build_sensors

    build_sensors(app, cache, csc, folder / "FlowScreen.ico")
    exe = app / "FlowScreen.exe"
    subprocess.run(
        [
            str(csc),
            "/nologo",
            "/optimize+",
            "/platform:x64",
            "/target:winexe",
            "/main:Launcher",
            "/unsafe",
            "/codepage:65001",
            "/r:System.Drawing.dll",
            "/r:System.Windows.Forms.dll",
            "/win32icon:" + str(folder / "FlowScreen.ico"),
            "/out:" + str(exe),
            *("/r:" + str(path) for path in music_refs()[1]),
            str(HERE / "Launcher.cs"),
            str(HERE / "Playback.cs"),
            *(
                str(ROOT / "flowscreen" / "desktop" / "native" / src)
                for src in ("Flow480.cs", "PanelUsb.cs", "Power.cs", "MediaSessions.cs")
            ),
        ],
        check=True,
    )
    shutil.copyfile(ROOT / "LICENSE", app / "LICENSE")
    (app / "START.txt").write_text(
        (HERE / "START.txt").read_text(encoding="utf8"), encoding="utf-8-sig"
    )
    return app


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--cache", type=Path, default=ROOT / "build/downloads")
    cli.add_argument("--out", type=Path, default=ROOT / "dist")
    args = cli.parse_args()
    check_checkout()
    args.cache.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        app = assemble(folder, args.cache)
        output = folder / "FlowScreen-Windows-x64.zip"
        with ZipFile(output, "w", ZIP_DEFLATED, compresslevel=6) as z:
            for file in sorted(app.rglob("*")):
                if file.is_file():
                    z.write(file, file.relative_to(folder))
        check = folder / "解压 test"
        with ZipFile(output) as z:
            z.extractall(check)
        # No browser, global keyboard hook, hardware or existing user settings.
        subprocess.run(
            [str(check / "FlowScreen/FlowScreen.exe"), "--self-test"],
            cwd=check,
            timeout=50,
            check=True,
            env={**os.environ, "PATH": os.environ["SystemRoot"] + r"\System32"},
        )
        digest = hashlib.sha256(output.read_bytes()).hexdigest()
        shutil.copyfile(output, args.out / output.name)
        (args.out / (output.name + ".sha256")).write_text(
            digest + "  " + output.name + "\n", encoding="ascii"
        )
        print("Passed isolated startup:", output.name, digest)


if __name__ == "__main__":
    main()
