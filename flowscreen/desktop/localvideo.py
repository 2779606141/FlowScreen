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
from .appearance import store, atomic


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


def choose():
    python = Path(sys.executable).with_name("python.exe")
    with subprocess.Popen(
        [str(python), "-B", "-m", "flowscreen.desktop.localvideo"],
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
    for suffix in (".json", ".jpg"):
        (w.REFERENCES / (key + suffix)).unlink(missing_ok=True)


def pick(ctrl):
    selected = choose()
    if not selected:
        return ""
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
            ctrl.add_movie(key, path.stem[:32])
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
    show_picker(send)
