"""Windows counters and optional local Core Temp / NVIDIA readings, adapted from Flow480."""

import ctypes as c
import os
import struct
import winreg

from .core import number


def core_temp():
    # Open existing mapping read-only. Opening a named mmap by name can create a fake source.
    k = c.WinDLL("kernel32", use_last_error=True)
    k.OpenFileMappingW.argtypes = (U, c.c_int, c.c_wchar_p)
    k.OpenFileMappingW.restype = P
    k.MapViewOfFile.argtypes = (P, U, U, U, c.c_size_t)
    k.MapViewOfFile.restype = P
    k.UnmapViewOfFile.argtypes = (P,)
    k.CloseHandle.argtypes = (P,)
    mapping = k.OpenFileMappingW(4, 0, "CoreTempMappingObjectEx")
    if not mapping:
        return None
    try:
        view = k.MapViewOfFile(mapping, 4, 0, 0, 2686)
        if not view:
            return None
        try:
            data = c.string_at(view, 2686)
        finally:
            k.UnmapViewOfFile(view)
    finally:
        k.CloseHandle(mapping)
    n, count = struct.unpack_from("<II", data, 1536)
    if not 1 <= n <= 256 or count != 1:
        return None
    maximum = struct.unpack_from("<I", data, 1024)[0]
    readings = []
    for t in struct.unpack_from(f"<{n}f", data, 1544):
        if data[2684]:
            t = (t - 32) * 5 / 9
        if data[2685]:
            t = maximum - t
        if 5 <= t <= 120:
            readings.append(round(t))
    return max(readings, default=None)


U = c.c_uint32
P = c.c_void_p
K = c.WinDLL("kernel32", use_last_error=True)


class Value(c.Structure):
    _fields_ = [("status", U), ("number", c.c_double)]


class Util(c.Structure):
    _fields_ = [("gpu", U), ("memory", U)]


class Memory(c.Structure):
    _fields_ = [
        ("total", c.c_ulonglong),
        ("free", c.c_ulonglong),
        ("used", c.c_ulonglong),
    ]


def cpu_times():
    i, k, u = c.c_ulonglong(), c.c_ulonglong(), c.c_ulonglong()
    if not K.GetSystemTimes(c.byref(i), c.byref(k), c.byref(u)):
        return None
    return k.value + u.value, i.value


def busy(before, after):
    if before and after and after[0] > before[0]:
        return min(
            100, max(0, 100 * (1 - (after[1] - before[1]) / (after[0] - before[0])))
        )


def ram_used():
    mem = (c.c_ulonglong * 8)()
    mem[0] = 64
    if K.GlobalMemoryStatusEx(c.byref(mem)):
        return (mem[1] - mem[2]) / 1073741824


class Monitor:
    def __init__(self):

        self.prev = cpu_times()

        self.gpu = None
        self.nv = None
        self.query = P()
        self.counter = P()
        self.nominal = 0
        self.vram_total = None
        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as key:
                self.nominal = winreg.QueryValueEx(key, "~MHz")[0]
            self.pdh = c.WinDLL("pdh.dll")
            if self.pdh.PdhOpenQueryW(None, 0, c.byref(self.query)) == 0:
                if (
                    self.pdh.PdhAddEnglishCounterW(
                        self.query,
                        r"\Processor Information(_Total)\% Processor Performance",
                        0,
                        c.byref(self.counter),
                    )
                    == 0
                ):
                    self.pdh.PdhCollectQueryData(self.query)
        except (OSError, AttributeError):
            pass
        try:
            nv = c.CDLL(os.path.join(os.environ["SystemRoot"], "System32", "nvml.dll"))
            if nv.nvmlInit_v2() == 0:
                self.nv = nv
                device = P()
                if nv.nvmlDeviceGetHandleByIndex_v2(0, c.byref(device)) == 0:
                    self.gpu = device
        except (OSError, AttributeError):
            pass

    def close(self):
        if self.query.value:
            self.pdh.PdhCloseQuery(self.query)
            self.query = P()
        if self.nv:
            self.nv.nvmlShutdown()
            self.nv = self.gpu = None

    def sample(self):

        nxt = cpu_times()
        cpu = busy(self.prev, nxt)
        self.prev = nxt
        gpu = watts = vram = ghz = None
        if self.gpu:
            util = Util()
            m = Memory()
            p = U()
            if (
                self.nv.nvmlDeviceGetUtilizationRates(self.gpu, c.byref(util)) == 0
                and util.gpu <= 100
            ):
                gpu = util.gpu
            if self.nv.nvmlDeviceGetMemoryInfo(self.gpu, c.byref(m)) == 0:
                vram = m.used / 1073741824
                self.vram_total = round(m.total / 1073741824)
            if self.nv.nvmlDeviceGetPowerUsage(self.gpu, c.byref(p)) == 0:
                watts = round(p.value / 1000)
        if self.counter.value and self.pdh.PdhCollectQueryData(self.query) == 0:
            v = Value()
            if self.pdh.PdhGetFormattedCounterValue(
                self.counter, 0x8200, None, c.byref(v)
            ) == 0 and v.status in (0, 1):
                value = self.nominal * v.number / 100000
                if 0 < value < 9:
                    ghz = value

        gpu_temp = None
        if self.gpu:
            t = U()
            if self.nv.nvmlDeviceGetTemperature(self.gpu, 0, c.byref(t)) == 0:
                gpu_temp = number(t.value, 1, 124)
        return dict(
            cpu=cpu,
            gpu=gpu,
            ghz=ghz,
            ram=ram_used(),
            watts=watts,
            vram=vram,
            cpu_temp=core_temp(),
            gpu_temp=gpu_temp,
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
