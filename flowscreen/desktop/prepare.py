"""Build only local, non-elevated binaries. No hardware is opened here."""

import hashlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from PIL import Image

from ..tx480 import DIGEST, DLL, timings
from .appearance import atomic
from .config import DATA, HOST

SOURCE = Path(__file__).parent
NATIVE = SOURCE / "native"


def music_refs():
    root = Path(os.environ["SystemRoot"])
    fx = root / "Microsoft.NET/Framework64/v4.0.30319"
    gac = root / "Microsoft.NET/assembly/GAC_MSIL"
    refs = [
        root / "System32/WinMetadata" / ("Windows." + name + ".winmd")
        for name in ("Foundation", "Media", "Storage", "System")
    ]
    for name in ("System.Runtime", "System.Runtime.InteropServices.WindowsRuntime"):
        refs.append(next((gac / name).glob("v4.0_*/" + name + ".dll")))
    return fx, refs


def build_music(folder):
    fx, refs = music_refs()
    subprocess.run(
        [
            str(fx / "csc.exe"),
            "/nologo",
            "/unsafe",
            "/optimize+",
            "/platform:x64",
            "/codepage:65001",
            "/r:System.Web.Extensions.dll",
            *("/r:" + str(path) for path in refs),
            "/out:" + str(folder / "FlowMusic.exe"),
            str(NATIVE / "FlowMusic.cs"),
            str(NATIVE / "MediaSessions.cs"),
            str(NATIVE / "Loopback.cs"),
        ],
        check=True,
    )


def build(folder):
    build_music(folder)
    compiler = (
        Path(os.environ["SystemRoot"]) / "Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    )
    if not compiler.is_file():
        raise RuntimeError("64-bit .NET Framework compiler missing")
    for target, files in (
        ("Flow480", ["Flow480.cs", "Power.cs", "PanelUsb.cs"]),
        ("FlowArrowsV2", ["FlowArrowsV2.cs", "RawArrows.cs"]),
        ("Flow480Navigation", ["Flow480Navigation.cs", "RawArrows.cs"]),
    ):
        exe = folder / (target + ".exe")
        subprocess.run(
            [
                str(compiler),
                "/nologo",
                "/unsafe",
                "/optimize+",
                "/platform:x64",
                "/target:winexe",
                "/r:System.Drawing.dll",
                "/r:System.Windows.Forms.dll",
                "/out:" + str(exe),
                *(str(NATIVE / name) for name in files),
            ],
            check=True,
        )
        if target != "Flow480":
            subprocess.run([str(exe), "--check"], check=True, timeout=10)


def ribbon(dest):
    with zipfile.ZipFile(SOURCE / "ribbon.zip") as frames, dest.open("wb") as output:
        for i in range(150):
            with Image.open(io.BytesIO(frames.read(f"{i}.jpg"))) as pic:
                if pic.size != (480, 480):
                    raise ValueError("Unexpected ribbon size")
                output.write(
                    pic.crop((0, 144, 480, 336)).convert("RGB").tobytes("raw", "BGRX")
                )


def prepare(sdk, *, binaries=None):
    if sdk is not None:
        sdk = sdk.resolve(strict=True)
    if sdk is not None and (
        sdk.name.lower() != DLL.lower()
        or hashlib.sha256(sdk.read_bytes()).hexdigest() != DIGEST
    ):
        raise ValueError("Use the supported SDK from your original installation")
    if HOST != DATA / "tx480":
        raise RuntimeError("Cannot prepare a compatibility installation")
    if (DATA / "active.json").exists():
        raise RuntimeError("Close the controller before rebuilding")
    HOST.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=DATA) as tmp:
        temp = Path(tmp)
        if binaries is None:
            build(temp)
        else:
            for name in (
                "Flow480.exe",
                "FlowArrowsV2.exe",
                "Flow480Navigation.exe",
                "FlowMusic.exe",
            ):
                shutil.copyfile(binaries / name, temp / name)
        cache = HOST / "ribbon480.bin"
        stamp = HOST / "ribbon.sha256"
        digest = hashlib.sha256((SOURCE / "ribbon.zip").read_bytes()).digest()
        if not (
            cache.exists()
            and cache.stat().st_size == 480 * 192 * 4 * 150
            and stamp.exists()
            and stamp.read_bytes() == digest
        ):
            ribbon(temp / cache.name)
            os.replace(temp / cache.name, cache)
            atomic(stamp, digest)
        os.replace(temp / "Flow480.exe", HOST / "Flow480.exe")
        os.replace(temp / "FlowMusic.exe", HOST / "FlowMusic.exe")
        for name in ("FlowArrowsV2.exe", "Flow480Navigation.exe"):
            os.replace(temp / name, DATA / name)
    atomic(HOST / "timing.bin", timings())
    atomic(HOST / "sdk.path", (str(sdk) if sdk else "").encode())
    atomic(
        HOST / "python.path", str(Path(sys.executable).with_name("python.exe")).encode()
    )
    print("Prepared TX480. Run python -m flowscreen.desktop run to connect.")
