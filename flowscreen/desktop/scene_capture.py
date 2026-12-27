"""One off-screen Wallpaper Engine pop-out. Never capture the desktop."""

import ctypes as c
import importlib.util
import json
import subprocess
import sys
import time
from ctypes import wintypes as wt
from pathlib import Path

from PIL import Image

from . import wallpaper as w
from .winencode import encoder

SIZE = (1280, 720)
OVERLAP = w.FPS


def binding():
    # Source installs supply the full wheel. Portable builds carry just its
    # ABI3 module and license, and read the mapped BGRA rows directly.
    spec = importlib.util.find_spec("windows_capture")
    if not spec:
        raise ValueError("缺少窗口捕获组件，请安装场景依赖或使用完整版")
    if spec.submodule_search_locations:
        native = Path(spec.origin).with_name("windows_capture.pyd")
        spec = importlib.util.spec_from_file_location("windows_capture", native)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.NativeWindowsCapture


def running_engine():
    valid = {
        (lib.parents[2] / "common" / "wallpaper_engine" / name).resolve()
        for lib in w.libraries()
        for name in ("wallpaper32.exe", "wallpaper64.exe")
    }
    kernel = c.WinDLL("kernel32")
    kernel.OpenProcess.restype = wt.HANDLE
    pids = (wt.DWORD * 8192)()
    length = wt.DWORD()
    if kernel.K32EnumProcesses(pids, c.sizeof(pids), c.byref(length)):
        buf = c.create_unicode_buffer(32768)
        for pid in pids[: length.value // 4]:
            handle = kernel.OpenProcess(0x1000, False, pid)
            if not handle:
                continue
            try:
                n = wt.DWORD(len(buf))
                if kernel.QueryFullProcessImageNameW(
                    wt.HANDLE(handle), 0, buf, c.byref(n)
                ):
                    if buf.value.lower().endswith(
                        ("\\wallpaper32.exe", "\\wallpaper64.exe")
                    ):
                        engine = Path(buf.value).resolve()
                        if engine in valid:
                            return engine, pid
            finally:
                kernel.CloseHandle(wt.HANDLE(handle))
    raise ValueError("请先启动 Steam 版 Wallpaper Engine，再重试转换")


def window(name, pid):
    user = c.windll.user32
    handle = user.FindWindowW(None, name)
    if handle:
        owner = wt.DWORD()
        user.GetWindowThreadProcessId(handle, c.byref(owner))
        if owner.value == pid:
            return handle
    return 0


def close_window(name, pid):
    handle = window(name, pid)
    if handle:
        c.windll.user32.PostMessageW(handle, 0x10, 0, 0)


def report(**status):
    print(json.dumps(status), flush=True)


def record(key, token, seconds):
    frames = seconds * w.FPS
    source = w.subscription(key)[0]
    capture = binding()
    engine, pid = running_engine()
    name = "FlowScreen-" + token
    user = c.windll.user32
    user.SetProcessDpiAwarenessContext(c.c_void_p(-4))
    x = user.GetSystemMetrics(76) - 1800

    def control(*args):
        subprocess.run(
            [str(engine), "-control", *args],
            cwd=engine.parent,
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=True,
        )

    last = None
    stop = None

    def incoming(frame, length, width, height, stop_list, stamp):
        nonlocal last
        if (width, height) == SIZE:
            pitch = frame.bytes_per_row
            if 4 * width <= pitch <= 8 * width and length == pitch * height:
                last = (time.monotonic(), bytes(frame.buffer_view()), pitch)

    def image():
        stamp, data, pitch = last
        if time.monotonic() - stamp > 1.2:
            raise ValueError("场景停止刷新，请检查 Wallpaper Engine 播放设置")
        return Image.frombytes("RGB", SIZE, data, "raw", "BGRX", pitch)

    folder = w.LOOPS / token

    def check_cancel():
        if (folder / "cancel").exists():
            raise ValueError("已取消转换")

    check_cancel()
    report(pid=pid, stage="正在打开独立场景窗口")
    try:
        control(
            "openWallpaper",
            "-file",
            str(source),
            "-playInWindow",
            name,
            "-width",
            "1280",
            "-height",
            "720",
            "-x",
            str(x),
            "-y",
            "0",
            "-borderless",
        )
        for _ in range(250):
            handle = window(name, pid)
            if handle:
                break
            time.sleep(0.02)
        else:
            raise ValueError("未能打开场景，请确认 Wallpaper Engine 正在运行")
        if not user.SetWindowPos(handle, 1, x, 0, *SIZE, 0x10):
            raise ValueError("无法定位独立窗口，请让两个程序以相同权限运行")
        native = capture(
            incoming, lambda: None, False, None, None, 55, None, None, None, handle
        )
        stop = native.start_free_threaded()
        report(stage="正在等待场景画面")
        for _ in range(200):
            check_cancel()
            if last and image().resize((24, 14)).convert("L").getextrema()[1] > 4:
                break
            time.sleep(0.025)
        else:
            raise ValueError("没有收到有效画面，请检查场景或系统窗口捕获支持")
        time.sleep(0.45)
        report(stage="正在录制完整画面", progress=0)
        with encoder(folder / "loop.mp4", SIZE, w.FPS) as write:
            # Hold one second of the head for a cross-fade into the next loop.
            head = []
            start = time.monotonic()
            updates = 0
            previous = 0
            for i in range(frames + OVERLAP):
                check_cancel()
                time.sleep(max(0, start + i / w.FPS - time.monotonic()))
                frame = image()
                if last[0] != previous:
                    updates += 1
                    previous = last[0]
                if i == 0:
                    frame.resize((480, 270), Image.Resampling.LANCZOS).save(
                        folder / "cover.jpg", quality=90
                    )
                if i < OVERLAP:
                    head.append(frame)
                else:
                    if i >= frames:
                        j = i - frames
                        frame = Image.blend(frame, head[j], (j + 1) / (OVERLAP + 1))
                    write(i - OVERLAP, frame)
                if i % 5 == 4:
                    report(progress=100 * (i + 1) // (frames + OVERLAP))
            if updates < 8:
                raise ValueError(
                    "场景刷新过慢，请检查 Wallpaper Engine 的暂停设置后重试"
                )
            report(stage="正在保存循环视频")
    finally:
        if window(name, pid):
            try:
                control("closeWallpaper", "-location", name)
            except (OSError, subprocess.SubprocessError):
                pass
            close_window(name, pid)
        if stop and not stop.is_finished():
            stop.stop()


def main():
    import re

    key, token, length = sys.stdin.readline().strip().split()
    if not w.SCENE.fullmatch(key) or not re.fullmatch("[a-f0-9]{32}[a-z0-9_]+", token):
        return 1
    try:
        seconds = w.duration(int(length))
        record(key, token, seconds)
        from .winvideo import frames

        clip = w.LOOPS / token / "loop.mp4"
        report(stage="正在校验视频")
        count = 0
        for _ in frames(clip, w.FPS):
            count += 1
            if count % w.FPS == 0 and (clip.parent / "cancel").exists():
                raise ValueError("已取消转换")
        if count != seconds * w.FPS:
            raise ValueError("视频帧数异常，请重试")
        report(done=True)
        return 0
    except ValueError as exc:
        report(error=str(exc))
    except (OSError, RuntimeError, ImportError, subprocess.SubprocessError):
        report(error="场景转换失败，请检查窗口捕获、视频编码器和磁盘空间")
    return 1


if __name__ == "__main__":
    sys.exit(main())
