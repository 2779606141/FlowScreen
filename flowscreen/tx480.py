"""Experimental, explicitly enabled Windows x64 MSDisplay adapter for one TX-480 panel."""

import ctypes as c
import hashlib
import os
import struct
import subprocess
import threading
import time
from pathlib import Path

DLL = "MSDISPLAYSDKWRRAPER.dll"
DIGEST = "63e55470ea068faadffb70bda4f5afdadaD36cdd521e803aeaeF6b7f6b2c6a04".lower()
TIMINGS = (
    (143, 7, 600, 490, 480, 480, 1764, 6000, 100, 8, 50, 4),
    (147, 7, 452, 568, 240, 320, 1540, 6000, 190, 206, 5, 20),
    (148, 7, 568, 452, 320, 240, 1540, 6000, 206, 190, 20, 5),
    (156, 7, 640, 352, 240, 240, 1350, 6000, 190, 51, 10, 10),
    (159, 7, 600, 375, 480, 272, 1350, 6000, 100, 90, 50, 5),
    (160, 7, 472, 996, 360, 960, 2820, 6000, 88, 33, 32, 10),
    (171, 7, 488, 996, 376, 960, 2916, 6000, 312, 66, 112, 10),
    (177, 7, 672, 1684, 600, 1600, 5658, 5000, 32, 44, 2, 4),
)


def timings():
    out = bytearray(904)
    struct.pack_into("<I", out, 0, 2)
    struct.pack_into("<I", out, 132, len(TIMINGS))
    for i, row in enumerate(TIMINGS):
        struct.pack_into("<12I", out, 136 + i * 48, *row)
    return bytes(out)


class Mode(c.Structure):
    _fields_ = [("width", c.c_int), ("height", c.c_int), ("hz", c.c_int)]


class Picture(c.Structure):
    _fields_ = [("width", c.c_int), ("height", c.c_int), ("data", c.c_void_p)]


Attach = c.CFUNCTYPE(None, c.c_uint, c.POINTER(Mode), c.c_int)
Detach = c.CFUNCTYPE(None, c.c_uint)


def pixels(frame):
    if frame.size != (480, 480) or frame.mode != "RGB":
        raise ValueError("TX480 needs oriented 480x480 RGB")
    return frame.convert("RGBA").tobytes("raw", "BGRA")


def check_exclusive():
    listing = subprocess.check_output(
        [
            os.path.join(os.environ["SystemRoot"], "System32", "tasklist.exe"),
            "/FO",
            "CSV",
            "/NH",
        ],
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=5,
    ).lower()
    if any(
        name in listing
        for name in (b'"jonsbo-aio.exe"', b'"flow480.exe"', b'"flow480live.exe"')
    ):
        raise RuntimeError("Display in use. Exit JONSBO / Flow480 first.")


class TX480:
    def __init__(self, profile, dll_path):
        if (
            profile.driver != "tx480"
            or profile.size != (480, 480)
            or profile.shape != "rect"
        ):
            raise ValueError("TX480 only supports a square 480x480 profile")
        if os.name != "nt" or c.sizeof(c.c_void_p) != 8:
            raise RuntimeError("Requires 64-bit Windows")
        path = Path(dll_path).resolve(strict=True)
        if (
            path.name.lower() != DLL.lower()
            or hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST
        ):
            raise ValueError("Unsupported SDK file or version")
        self.k = c.WinDLL("kernel32", use_last_error=True)
        self.k.CreateMutexW.argtypes = [c.c_void_p, c.c_int, c.c_wchar_p]
        self.k.CreateMutexW.restype = c.c_void_p
        self.k.CloseHandle.argtypes = [c.c_void_p]
        self.handle = self.k.CreateMutexW(None, False, r"Local\FlowScreen.TX480")
        self.started = False
        try:
            if not self.handle or c.get_last_error() == 183:
                raise RuntimeError("TX480 already in use")
            check_exclusive()
            self.dll = c.CDLL(str(path), winmode=0x900)
            self.open()
        except BaseException:
            self.close()
            raise

    def api(self, name, *args):
        fn = getattr(self.dll, "Wrraper_MSDisplay" + name)
        fn.argtypes = args
        fn.restype = None if name == "RegisterCallback" else c.c_int
        return fn

    def open(self):
        found = threading.Event()
        self.disconnected = threading.Event()
        self.device = None
        self.checked = time.monotonic()

        def attached(device, modes, count):
            if not modes or not 0 < count <= 128:
                return
            for m in modes[:count]:
                if (m.width, m.height, m.hz) == (480, 480, 60):
                    if self.device not in (None, device):
                        self.disconnected.set()
                        return
                    self.device = device
                    found.set()
                    break

        def detached(device):
            if device == self.device:
                self.disconnected.set()

        self.attach, self.detach = Attach(attached), Detach(detached)
        self.block = c.create_string_buffer(timings())
        self.stop = self.api("Stop")
        self.write = self.api("SendPicture", c.c_uint, c.POINTER(Picture), c.c_bool)
        self.api("RegisterCallback", Attach, Detach)(self.attach, self.detach)
        if self.api("Start", c.c_int, c.c_void_p)(1, self.block) != 0:
            raise RuntimeError("MSDisplay startup failed")
        self.started = True
        if not found.wait(5.5):
            raise RuntimeError("No eligible display")
        time.sleep(0.2)
        mode = Mode(480, 480, 60)
        if (
            self.disconnected.is_set()
            or self.api("SetVideoParam", c.c_uint, c.POINTER(Mode))(
                self.device, c.byref(mode)
            )
            != 0
        ):
            raise RuntimeError("Cannot select a single 480x480 display")
        time.sleep(0.18)
        self.buffers = [c.create_string_buffer(480 * 480 * 4) for _ in range(3)]
        self.slot = 0

    def send(self, frame):
        if self.disconnected.is_set():
            raise RuntimeError("Display disconnected or ambiguous")
        if time.monotonic() - self.checked >= 3:
            check_exclusive()
            self.checked = time.monotonic()
        buf = self.buffers[self.slot]
        self.slot = (self.slot + 1) % len(self.buffers)
        buf.raw = pixels(frame)
        pic = Picture(480, 480, c.addressof(buf))
        if self.write(self.device, c.byref(pic), False) != 0:
            raise RuntimeError("Frame rejected")

    def close(self):
        try:
            if self.started:
                self.started = False
                self.stop()
                time.sleep(0.18)
        finally:
            if self.handle:
                self.k.CloseHandle(self.handle)
                self.handle = None
