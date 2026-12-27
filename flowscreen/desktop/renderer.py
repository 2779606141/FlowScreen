"""One logical 480x480 face. Native and software-only controllers share this renderer."""

import struct
import sys
import threading
import time

from PIL import Image, ImageOps

from ..core import Sampler
from ..windows import Monitor
from . import layout, liveface, multitask, panel, wallpaper
from .config import CODEX
from .status import State


def fit_screen(pic, key, size):
    """Stack a clock, center card and two separate gauges without stretching text."""
    w, h = size
    if key == "multi" or key.startswith("v"):
        return ImageOps.pad(pic, size)
    if key == "glass":
        pic = pic.copy()
        pic.paste(layout.ribbon(), (0, 144))
    if max(w, h) <= min(w, h) * 1.25:
        return ImageOps.pad(pic, size)
    if w > h:
        out = Image.new("RGB", size)
        panels = [
            pic.crop((0, 0, 480, 144)),
            pic.crop((0, 144, 480, 336)),
            pic.crop((0, 336, 480, 480)),
        ]
        if w < 3 * h:
            group = Image.new("RGB", (480, 312))
            group.paste(panels[0])
            group.paste(panels[2], (0, 168))
            panels = [group, panels[1]]
        for i, part in enumerate(panels):
            span = w // len(panels)
            block = ImageOps.contain(part, (span, h), Image.Resampling.LANCZOS)
            out.paste(
                block, (span * i + (span - block.width) // 2, (h - block.height) // 2)
            )
        return out
    center = pic.crop((0, 144, 480, 336))
    blocks = [
        pic.crop((0, 0, 480, 144)),
        center,
        pic.crop((0, 336, 240, 480)),
        pic.crop((240, 336, 480, 480)),
    ]
    fitted = [
        ImageOps.contain(b, (w, h // 4), Image.Resampling.LANCZOS) for b in blocks
    ]
    out = Image.new("RGB", size)
    gap = (h - sum(b.height for b in fitted)) / 5
    top = gap
    for block in fitted:
        out.paste(block, ((w - block.width) // 2, round(top)))
        top += block.height + gap
    return out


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
        self.cards = {}
        self.cache_key = None

    def close(self):
        if self.movie:
            self.movie.close()
        self.source.close()

    def compose(self, cfg, temperatures=None, target=None):
        self.adapted = None
        key = cfg["last"]
        spec = layout.active(cfg, key)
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
        source = spec["source"] if spec else key
        movie_id = (source, cfg.get("videos", {}).get(source, {}).get("clip"))
        media = None
        visible = not spec or spec["layers"].get("media", {}).get("on")
        if self.movie and (self.movie_id != movie_id or not visible):
            self.movie.close()
            self.movie = None
        if visible and source in cfg.get("videos", {}):
            options = layout.framing(spec) if spec else cfg["videos"][key]["options"]
            if not self.movie:
                self.movie_id = movie_id
                self.movie = wallpaper.Player(source, options=options)
            else:
                self.movie.view = wallpaper.Player.framing(options)
            media = self.movie.image
            if self.movie.error or media is None:
                return wallpaper.message(self.movie.error or "正在打开视频…")
            # Until the decoder picks up the new framing, keep the wire frame square.
            height = options.get("frameHeight", 480)
            if media.size != (480, height):
                media = media.resize((480, height))
            if not spec:
                if target:
                    background = ImageOps.fit(
                        media,
                        target,
                        centering=(options["x"] / 100, options["y"] / 100),
                    )
                    self.adapted = wallpaper.overlay(
                        background, options, temperatures, snap.stamp
                    )
                return wallpaper.overlay(
                    media.copy(), options, temperatures, snap.stamp
                )
        if spec:
            cache_key = (key, cfg.get("generation"), int(time.time()))
            if self.cache_key != cache_key:
                self.cache_key = cache_key
                self.cards.clear()
            if visible and source.startswith("u"):
                if "media" not in self.cards:
                    try:
                        self.cards["media"] = layout.frame(
                            layout.picture(panel.media_path(source)),
                            layout.framing(spec),
                        )
                    except (ValueError, OSError):
                        self.cards["media"] = wallpaper.message("图片无法读取")
                media = self.cards["media"]

            def card(name):
                if name not in self.cards:
                    self.cards[name] = (
                        self.card(name, cfg, snap, spec["layers"]["multi"]["native"]),
                        self.count,
                    )
                image, count = self.cards[name]
                if name == "multi":
                    self.count = count
                return image

            if target:
                self.adapted = layout.compose(
                    spec, media, card, snap.stamp, temperatures, target
                )
            return layout.compose(spec, media, card, snap.stamp, temperatures)
        if key == "multi":
            return self.card(key, cfg, snap)
        strip = (
            Image.new("RGB", (480, 192))
            if key == "glass"
            else self.card(key, cfg, snap)
        )
        return liveface.compose(style, snap.stamp, temperatures, strip)

    def card(self, key, cfg, snap, native=True):
        v = snap.values
        if key == "multi":
            style = liveface.resolve(cfg, key)
            if CODEX:
                pic = self.board.frame(self.state, style, cfg.get("scenes"), native)
                self.count = self.board.count
                return pic
            if self.demo:
                self.count = 3
                return multitask.example(
                    style, 3, profiles=cfg.get("scenes"), native=native
                )
            self.count = 0
            canvas = multitask.Canvas(dict(style, native=native), time.time())
            canvas.clock(240, 95, 88)
            canvas.text(240, 265, "未启用 Codex 数据", 23, align="m")
            return canvas.image.resize((480, 480), Image.Resampling.LANCZOS)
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
        data = tuple(v.get(k) for k in ("cpu", "gpu", "ghz", "ram", "watts", "vram"))
        strip = (
            panel.render(key, data, snap.history, current)
            .crop((0, 144, 480, 336))
            .convert("RGB")
        )
        return strip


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
            fields = tuple(map(int, line.split()))
            temps, target = fields[:2], fields[2:] or None
            if target not in (None, (360, 960)):
                raise ValueError("Unexpected MS9132 geometry")
            cfg = panel.read(panel.CONF)
            if not cfg:
                raise OSError("No controller settings")
            pic = renderer.compose(cfg, temps, target)
            key = cfg["last"]
            generation = cfg["generation"]
            spec = layout.active(cfg, key)
            if spec or key == "multi" or key in cfg.get("videos", {}):
                preview.publish(pic, generation, renderer.count)
            else:
                preview.close()
            # The host reserves "glass" for its fixed ribbon, and v* for streamed frames.
            if spec:
                key = "vlayout" if layout.animated(spec) else "layout"
            sys.stdout.buffer.write(
                struct.pack("<q40s", generation, key.encode("ascii"))
            )
            sys.stdout.buffer.write(pic.tobytes("raw", "BGRX"))
            if target:
                adapted = renderer.adapted or fit_screen(pic, cfg["last"], target)
                sys.stdout.buffer.write(adapted.tobytes("raw", "BGRX"))
            sys.stdout.buffer.flush()
    finally:
        preview.close()
        renderer.close()


if __name__ == "__main__":
    pipe()
