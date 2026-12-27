"""Explicit sources only. No account IDs, prompts, replies or background downloads."""

import json
import math
import time
from pathlib import Path

from .core import number


class Demo:
    """Predictable values for screenshots and computers without sensors."""

    def __init__(self):
        self.i = 0

    def sample(self):
        self.i += 1
        t = self.i
        cpu = 34 + 16 * math.sin(t * 0.36) + 8 * math.sin(t * 1.26)
        gpu = 60 + 21 * math.cos(t * 0.28) + 6 * math.sin(t * 1.61)
        return dict(
            cpu=cpu,
            gpu=gpu,
            cpu_temp=round(39 + cpu * 0.36),
            gpu_temp=round(43 + gpu * 0.33),
            watts=round(gpu * 3.2),
            ram=14.6,
            vram=5.8,
            active=2,
            waiting=1,
            weekly=72,
        )

    def close(self):
        pass


class JsonSource:
    """Small exchange format for home automation, other OSes and monitoring tools."""

    limits = dict(
        cpu=100,
        gpu=100,
        cpu_temp=130,
        gpu_temp=130,
        watts=10000,
        ram=100000,
        vram=100000,
        active=999,
        waiting=999,
        weekly=100,
    )

    def __init__(self, path):
        self.path = Path(path)

    def sample(self):
        with self.path.open("rb") as f:
            data = json.loads(f.read(16385))
        if not isinstance(data, dict):
            raise ValueError("Expected a JSON object")
        if "expires" in data and (number(data["expires"], 0, 1e11) or 0) <= time.time():
            return {}
        return {
            k: v
            for k, maximum in self.limits.items()
            if (v := number(data.get(k), 0, maximum)) is not None
        }

    def close(self):
        pass


class System:
    """Portable real measurements. Optional psutil keeps preview installs small."""

    def __init__(self):
        import psutil

        self.api = psutil
        self.api.cpu_percent()

    def sample(self):
        ram = self.api.virtual_memory()
        return {
            "cpu": self.api.cpu_percent(),
            "ram": (ram.total - ram.available) / 2**30,
        }

    def close(self):
        pass
