"""Shared hardware sampling and per-frame lazy reads for optional widgets."""

import threading
import time
from functools import cached_property

from .. import sensors
from ..windows import Monitor
from . import music


class FrameInputs:
    """Share the same optional measurements between square and adapted views."""

    def __init__(self, spec):
        self.layers = spec["layers"]
        self.now = time.monotonic()

    @cached_property
    def track(self):
        return music.reader.get(2 if self.layers.get("spectrum", {}).get("on") else 1)

    @cached_property
    def readings(self):
        return sensors.snapshot()

    def sensor(self, uid):
        return sensors.widget(uid, self.readings)


class SharedMonitor:
    """One Windows counter set and hardware snapshot for USB, preview and HDMI readers."""

    lock = threading.Lock()
    readers = 0
    monitor = None
    last = None
    values = None

    def __init__(self):
        cls = type(self)
        with cls.lock:
            if cls.monitor is None:
                cls.monitor = Monitor()
            cls.readers += 1
        self.closed = False

    def sample(self):
        cls = type(self)
        with cls.lock:
            now = time.monotonic()
            if cls.last is None or now - cls.last >= 0.35:
                cls.values = cls.monitor.sample()
                cls.last = now
            self.vram_total = cls.monitor.vram_total
            return cls.values.copy()

    def close(self):
        cls = type(self)
        with cls.lock:
            if not self.closed:
                self.closed = True
                cls.readers -= 1
                if not cls.readers:
                    cls.monitor.close()
                    cls.monitor = cls.last = cls.values = None
