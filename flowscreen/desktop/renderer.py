"""One logical 480x480 face. Native and software-only controllers share this renderer."""

import struct
import sys
import threading
import time

from PIL import Image, ImageOps

from ..core import Sampler
from ..windows import Monitor
from . import cards, layout, liveface, multitask, panel, wallpaper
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


class Renderer:
    def __init__(self, source=None, *, demo=False):
        self.board = multitask.Dashboard()
        self.state = State()
        self.source = source or SharedMonitor()
        self.sampler = Sampler([self.source], interval=0.85)
        self.demo = demo
        self.count = -1
        self.temps = (-1, -1)
        self.movie = None
        self.movie_id = None
        self.cards = {}
        self.cache_key = None
        self.image_key = self.crop = self.original = self.last_crop = None

    def clear_photo(self):
        self.image_key = self.crop = self.original = self.last_crop = None

    def photo(self, key, spec):
        view = layout.framing(spec)
        now = time.monotonic()
        if self.last_crop is not None and now - self.last_crop > 1.2:
            self.original = None
        if self.image_key != (key, view):
            fast = (
                self.image_key is not None
                and key == self.image_key[0]
                and now - self.last_crop <= 1.2
            )
            if not fast:
                self.original = None
            try:
                pic = self.original or layout.picture(panel.media_path(key))
                self.crop = layout.frame(pic, view)
                self.image_key = (key, view)
                self.last_crop = now
                # Only rapid reframing needs the large decoded source between requests.
                self.original = pic if fast else None
            except (ValueError, OSError):
                self.clear_photo()
                return wallpaper.message("图片无法读取")
        return self.crop

    def close(self):
        self.clear_photo()
        self.cards.clear()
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
        if not (spec and visible and source.startswith("u")):
            self.clear_photo()
        if not spec:
            self.cards.clear()
            self.cache_key = None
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
            frame_size = (
                options.get("frameWidth", 480),
                options.get("frameHeight", 480),
            )
            if media.size != frame_size:
                media = media.resize(frame_size)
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
                media = self.photo(source, spec)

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

            lyric_options = (
                cfg.get("lyricOnline") is True,
                cfg.get("lyricRevision", 0),
                cfg.get("lyricNetease") is True,
                cfg.get("lyricPriority", "auto"),
            )
            if target:
                self.adapted = layout.compose(
                    spec,
                    media,
                    card,
                    snap.stamp,
                    temperatures,
                    target,
                    lyric_options=lyric_options,
                )
            return layout.compose(
                spec, media, card, snap.stamp, temperatures, lyric_options=lyric_options
            )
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
        data = tuple(v.get(k) for k in ("cpu", "gpu", "ghz", "ram", "watts", "vram"))
        strip = (
            cards.render(
                key,
                data,
                snap.history,
                current,
                vram_limit=getattr(self.source, "vram_total", None),
            )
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


HEADER = struct.Struct("<q32sii")


def pipe(reader=None, writer=None, *, status=None):
    """Sender asks for a frame, then receives its matching temperatures and pixels.

    The portable WinUSB build runs this on a controller thread. The standalone
    sender uses the same protocol with a dedicated child for older SDKs.
    """
    reader = reader or sys.stdin.buffer
    writer = writer or sys.stdout.buffer
    engine = None
    preview = multitask.Preview()
    try:
        while command := reader.read(1):
            if command == b"D":
                if engine:
                    engine.close()
                    engine = None
                preview.close()
                continue
            if command in (b"B", b"X", b"F"):
                if status:
                    status(
                        {
                            b"B": "屏幕正由其他程序使用。",
                            b"X": "屏幕识别未通过，请核对型号和驱动。",
                            b"F": "屏幕重连失败，请在托盘断开并重新连接。",
                        }[command]
                    )
                continue
            if command not in (b"R", b"T", b"P"):
                raise ValueError("Unknown frame command")
            target = (360, 960) if command == b"T" else None
            try:
                if engine is None:
                    engine = Renderer()
                cfg = panel.read(panel.CONF)
                if not cfg:
                    raise OSError("Settings unavailable")
                pic = engine.compose(cfg, (39, 41) if command == b"P" else None, target)
                key = cfg["last"]
                generation = cfg["generation"]
                spec = layout.active(cfg, key)
                if spec or key == "multi" or key in cfg.get("videos", {}):
                    preview.publish(pic, generation, engine.count)
                else:
                    preview.close()
                if spec:
                    key = "vlayout" if layout.animated(spec) else "layout"
                header = HEADER.pack(generation, key.encode("ascii"), *engine.temps)
                pixels = pic.tobytes("raw", "BGRX")
                extra = (
                    (engine.adapted or fit_screen(pic, cfg["last"], target)).tobytes(
                        "raw", "BGRX"
                    )
                    if target
                    else None
                )
                if len(pixels) != 480 * 480 * 4 or (
                    target and len(extra) != 360 * 960 * 4
                ):
                    raise ValueError("Unexpected frame dimensions")
            except Exception as exc:
                # A failed frame must not desynchronise the next one or stop hotkeys.
                print("Frame failed:", type(exc).__name__, file=sys.stderr, flush=True)
                if engine:
                    engine.close()
                    engine = None
                preview.close()
                writer.write(HEADER.pack(-1, b"error", -1, -1))
                writer.flush()
                continue
            for block in (header, pixels, extra):
                if block:
                    data = memoryview(block)
                    while data:
                        n = writer.write(data)
                        if not n:
                            raise BrokenPipeError
                        data = data[n:]
            del pixels, extra, pic, block, data
            writer.flush()
    finally:
        preview.close()
        if engine:
            engine.close()


if __name__ == "__main__":
    pipe()
