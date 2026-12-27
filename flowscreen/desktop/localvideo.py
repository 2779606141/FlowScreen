"""Native file picker and private local references. No file path in HTTP requests."""

import ctypes as c
import json
import os
import secrets
import subprocess
import sys
import threading
import time
from ctypes import wintypes as wt
from pathlib import Path

from . import wallpaper as w
from .appearance import atomic, store


class OpenFile(c.Structure):
    _fields_ = [
        ("size", wt.DWORD),
        ("owner", wt.HWND),
        ("instance", wt.HINSTANCE),
        ("filters", wt.LPCWSTR),
        ("custom", wt.LPWSTR),
        ("customSize", wt.DWORD),
        ("filterIndex", wt.DWORD),
        ("file", wt.LPWSTR),
        ("limit", wt.DWORD),
        ("fileTitle", wt.LPWSTR),
        ("titleSize", wt.DWORD),
        ("folder", wt.LPCWSTR),
        ("caption", wt.LPCWSTR),
        ("flags", wt.DWORD),
        ("offset", wt.WORD),
        ("extension", wt.WORD),
        ("defaultExt", wt.LPCWSTR),
        ("data", wt.LPARAM),
        ("hook", c.c_void_p),
        ("template", wt.LPCWSTR),
        ("reserved", c.c_void_p),
        ("reservedSize", wt.DWORD),
        ("flagsEx", wt.DWORD),
    ]


def show_picker(send):
    dialog = c.WinDLL("comdlg32")
    ole = c.WinDLL("ole32")
    initialized = ole.CoInitializeEx(None, 2) >= 0
    try:
        buf = c.create_unicode_buffer(32768)
        ofn = OpenFile()
        ofn.size = c.sizeof(ofn)
        ofn.filterIndex = 1
        ofn.filters = "视频文件\0" + ";".join("*" + ext for ext in w.FORMATS) + "\0\0"
        ofn.caption = "FlowScreen · 选择本机视频"
        ofn.file = c.cast(buf, wt.LPWSTR)
        ofn.limit = len(buf)
        # Explorer style, existing files only, no cwd or recent-files changes.
        ofn.flags = 0x02000000 | 0x80000 | 0x1000 | 0x800 | 0x8 | 0x4
        accepted = None

        @c.WINFUNCTYPE(c.c_ssize_t, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
        def hook(hwnd, msg, wp, lp):
            # A dialog can finish selection long before shell extensions unwind.
            # Only report a confirmed CDN_FILEOK after this dialog is destroyed.
            nonlocal accepted
            if (
                msg == 0x4E
                and lp
                and c.c_int.from_address(lp + 2 * c.sizeof(c.c_void_p)).value == -606
            ):
                accepted = buf.value
            if msg == 0x82:
                send(accepted)
            return 0

        ofn.hook = c.cast(hook, c.c_void_p)
        ofn.flags |= 0x20
        ok = dialog.GetOpenFileNameW(c.byref(ofn))
        if not ok and dialog.CommDlgExtendedError():
            raise ValueError("无法打开视频选择器，请重试")
        send(buf.value if ok else None)
    finally:
        if initialized:
            ole.CoUninitialize()


def folder_picker():
    """Use Explorer's folder-only dialog in the disposable STA picker."""
    from .winvideo import P, U, call, check, guid, interface

    ole = c.WinDLL("ole32")
    check(ole.CoInitializeEx(None, 2))
    try:
        with interface() as dialog, interface() as item:
            check(
                ole.CoCreateInstance(
                    guid("dc1c5a9c-e88a-4dde-a5a1-60f82a20aef7"),
                    None,
                    1,
                    guid("d57c7288-d4ad-4768-be02-9d969532d960"),
                    c.byref(dialog),
                )
            )
            options = U()
            call(dialog, 10, (P,), c.byref(options))
            # Pick folders, filesystem only, do not add to Recent.
            call(dialog, 9, (U,), options.value | 0x20 | 0x40 | 0x02000000)
            call(dialog, 17, (wt.LPCWSTR,), "FlowScreen · 选择素材文件夹（含子文件夹）")
            try:
                call(dialog, 3, (wt.HWND,), None)
            except OSError as exc:
                if "800704c7" in str(exc):
                    return None
                raise
            call(dialog, 20, (P,), c.byref(item))
            value = P()
            call(item, 5, (U, P), 0x80058000, c.byref(value))
            try:
                return c.wstring_at(value)
            finally:
                ole.CoTaskMemFree(value)
    finally:
        ole.CoUninitialize()


def choose(*, folder=False):
    python = Path(sys.executable).with_name("python.exe")
    with subprocess.Popen(
        [
            str(python),
            "-B",
            "-m",
            "flowscreen.desktop.localvideo",
            *(["--folder"] if folder else []),
        ],
        creationflags=subprocess.CREATE_NO_WINDOW,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as child:
        line = child.stdout.readline()
        try:
            child.wait(timeout=1)
        except subprocess.TimeoutExpired:
            child.kill()
        if not line:
            raise ValueError("无法打开系统文件选择器，请重试")
        return json.loads(line)


def forget(key):
    if not w.LOCAL.fullmatch(key):
        raise ValueError("本地视频编号无效")
    w.video_aspects.pop(key, None)
    for suffix in (".json", ".jpg"):
        (w.REFERENCES / (key + suffix)).unlink(missing_ok=True)


def pick(ctrl):
    selected = choose()
    if not selected:
        return ""
    return add(ctrl, selected)


def add(ctrl, selected, asset=None):
    path = w.local_video(selected)
    key = "vl" + secrets.token_hex(12)
    w.REFERENCES.mkdir(parents=True, exist_ok=True)
    store(w.REFERENCES / (key + ".json"), str(path))
    try:
        player = w.Player(key)
        try:
            deadline = time.monotonic() + 12
            while (
                player.image is None
                and not player.error
                and time.monotonic() < deadline
            ):
                time.sleep(0.025)
            if player.image is None or player.error:
                raise ValueError(
                    "无法播放该视频，请检查 Windows 解码器，或选用 H.264 编码的 MP4"
                )
            cover = player.image.copy()
            cover.thumbnail((320, 200))
            atomic(w.REFERENCES / (key + ".jpg"), w.jpeg(cover))
        finally:
            player.close()
        with ctrl.lock:
            ctrl.add_movie(key, path.stem[:32], asset=asset)
    except Exception:
        forget(key)
        raise
    return key


if __name__ == "__main__":

    def parent_closed():
        if not os.read(sys.stdin.fileno(), 1):
            os._exit(0)

    def send(value):
        if not sent.is_set():
            print(json.dumps(value), flush=True)
            sent.set()

    sent = threading.Event()
    threading.Thread(target=parent_closed, daemon=True).start()
    if "--folder" in sys.argv:
        send(folder_picker())
    else:
        show_picker(send)
