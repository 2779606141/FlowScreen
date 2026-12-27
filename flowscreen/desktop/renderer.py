"""One logical 480x480 face. Native and software-only controllers share this renderer."""

import struct
import sys
import threading
import time

from PIL import Image

from ..core import Sampler
from ..windows import Monitor
from . import liveface, multitask, panel, wallpaper
from .config import CODEX
from .status import State


class Renderer:
    def __init__(self, source=None, *, demo=False):
        self.board = multitask.Dashboard()
        self.state = State()
        self.source = source or Monitor()
        self.sampler = Sampler([self.source], interval=0.85)
        self.demo = demo
        self.count = -1
        self.temps = (-1, -1)
        self.movie = None
        self.movie_id = None

    def close(self):
        if self.movie:
            self.movie.close()
        self.source.close()

    def compose(self, cfg, temperatures=None):
        key = cfg["last"]
        style = liveface.resolve(cfg, key)
        snap = self.sampler.poll()
        v = snap.values
        if temperatures is None:
            temperatures = tuple(
                -1 if v.get(k) is None else round(v[k])
                for k in ("cpu_temp", "gpu_temp")
            )
        self.temps = temperatures
        self.count = -1
        movie_id = (key, cfg.get("videos", {}).get(key, {}).get("clip"))
        if self.movie and self.movie_id != movie_id:
            self.movie.close()
            self.movie = None
        if key in cfg.get("videos", {}):
            options = cfg["videos"][key]["options"]
            if not self.movie:
                self.movie_id = movie_id
                self.movie = wallpaper.Player(key, options=options)
            else:
                self.movie.view = wallpaper.Player.framing(options)
            if self.movie.error or self.movie.image is None:
                return wallpaper.message(self.movie.error or "正在打开视频…")
            return wallpaper.overlay(
                self.movie.image.copy(), options, temperatures, snap.stamp
            )
        if key == "multi":
            if CODEX:
                pic = self.board.frame(self.state, style, cfg.get("scenes"))
                self.count = self.board.count
                return pic
            if self.demo:
                self.count = 3
                return multitask.example(style, 3, profiles=cfg.get("scenes"))
            self.count = 0
            canvas = multitask.Canvas(style, time.time())
            canvas.clock(240, 95, 88)
            canvas.text(240, 265, "未启用 Codex 数据", 23, align="m")
            return canvas.image.resize((480, 480), Image.Resampling.LANCZOS)
        if key == "glass":
            # The sender advances the ribbon at 15 fps independently of sensor polling.
            strip = Image.new("RGB", (480, 192))
        else:
            current = None
            if key == "ai":
                if CODEX:
                    try:
                        current = self.state.sample()
                    except Exception:
                        current = (0, "暂时无法读取", "", 0, 0, None, None)
                elif not self.demo:
                    current = (0, "未启用 Codex 数据", "", 0, 0, None, None)
            panel.vram_limit = getattr(self.source, "vram_total", None)
            data = tuple(
                v.get(k) for k in ("cpu", "gpu", "ghz", "ram", "watts", "vram")
            )
            strip = (
                panel.render(key, data, snap.history, current)
                .crop((0, 144, 480, 336))
                .convert("RGB")
            )
        return liveface.compose(style, snap.stamp, temperatures, strip)


class Simulator:
    """A private in-memory preview with no host events, named mappings or key hooks."""

    def __init__(self, renderer):
        self.renderer = renderer
        self.guard = threading.Lock()
        self.generation = None
        self.count = None
        self.pic = None
        self.stamp = 0

    def update(self, ctrl):
        with ctrl.lock:
            cfg = panel.read(panel.CONF)
        if not cfg:
            return
        pic = self.renderer.compose(cfg)
        with self.guard:
            self.pic = pic
            self.count = self.renderer.count if self.renderer.count >= 0 else None
            self.generation = cfg["generation"]
            self.stamp = time.time_ns() // 1000000

    def receipt(self, band):
        with self.guard:
            data = (
                self.pic.crop((0, 144, 480, 336)).tobytes("raw", "BGRX")
                if band and self.pic
                else None
            )
            return self.generation, self.renderer.temps, self.stamp, data

    def fetch(self, gen):
        with self.guard:
            return self.pic if self.generation == gen else None


def pipe():
    """Flow480-compatible worker. stdout carries headers and BGRX pixels only."""
    renderer = Renderer()
    preview = multitask.Preview()
    try:
        for line in sys.stdin.buffer:
            temps = tuple(map(int, line.split()))
            cfg = panel.read(panel.CONF)
            if not cfg:
                raise OSError("No controller settings")
            pic = renderer.compose(cfg, temps)
            key = cfg["last"]
            generation = cfg["generation"]
            if key == "multi" or key in cfg.get("videos", {}):
                preview.publish(pic, generation, renderer.count)
            else:
                preview.close()
            sys.stdout.buffer.write(
                struct.pack("<q40s", generation, key.encode("ascii"))
            )
            sys.stdout.buffer.write(pic.tobytes("raw", "BGRX"))
            sys.stdout.buffer.flush()
    finally:
        preview.close()
        renderer.close()


if __name__ == "__main__":
    pipe()
