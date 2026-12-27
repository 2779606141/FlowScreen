"""Windows counters and optional local FlowScreen Sensors / NVIDIA readings, adapted from Flow480."""

import ctypes as c
import os
import time
import winreg

from . import sensors
from .core import number
from .coretemp import core_temp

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
        self.tried_nvml = False
        self.missing_since = None

    def _fallback(self):
        # Keep standalone GPU monitoring for PCs with no sensor service.
        self.tried_nvml = True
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
        self._stop_nvml()

    def _stop_nvml(self):
        if self.nv:
            self.nv.nvmlShutdown()
            self.nv = self.gpu = None

    def sample(self):

        nxt = cpu_times()
        cpu = busy(self.prev, nxt)
        self.prev = nxt
        rows = sensors.snapshot().values()
        cpu_temp = sensors.cpu_temperature(rows)
        values = sensors.graphics(rows)
        gpu_temp, gpu = values["gpu_temp"], values["gpu"]
        watts, vram = values["watts"], values["vram"]
        self.vram_total = values["vram_total"]
        ghz = None
        service = bool(rows) or sensors.service_online()
        if not service and cpu_temp is None:
            cpu_temp = core_temp()
        if service:
            self._stop_nvml()
            self.tried_nvml = False
            self.missing_since = None
        elif not self.tried_nvml:
            now = time.monotonic()
            if self.missing_since is None:
                self.missing_since = now
            if now - self.missing_since >= 5:
                self._fallback()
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

        if self.gpu and gpu_temp is None:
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
            cpu_temp=cpu_temp,
            gpu_temp=gpu_temp,
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
