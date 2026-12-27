"""Local Steam Workshop video references, playback and full-screen overlays."""

import io
import json
import mmap
import os
import re
import subprocess
import sys
import threading
import time
from contextlib import closing
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .appearance import INK, RES, read
from .config import DATA
from .decoder import HEADER

FPS = 15
WORKSHOP = re.compile(r"vs?[0-9]{1,20}")
LOCAL = re.compile(r"vl[0-9a-f]{24}")
KEY = re.compile(f"(?:{WORKSHOP.pattern}|{LOCAL.pattern})")
SCENE = re.compile(r"vs[0-9]{1,20}")
LOOPS = DATA / "scene-loops"
REFERENCES = DATA / "local-videos"
FORMATS = (".mp4", ".m4v", ".mov", ".mkv", ".avi", ".wmv", ".webm")


def duration(seconds):
    if type(seconds) is not int or not 5 <= seconds <= 120:
        raise ValueError("循环时长应为 5～120 秒的整数")
    return seconds


DEFAULT = {
    "x": 50,
    "y": 50,
    "zoom": 100,
    "clock": 1,
    "cpu": 6,
    "gpu": 8,
    "size": 100,
    "ink": "white",
    "shade": 60,
}


def checked(options):
    if not isinstance(options, dict) or set(options) != set(DEFAULT):
        raise ValueError("视频设置不完整")
    for key in options:
        values = {
            "x": range(101),
            "y": range(101),
            "zoom": range(100, 201),
            "shade": range(101),
            "size": (80, 100, 120),
            "ink": INK,
        }.get(key, range(-1, 9))
        if type(options[key]) is not type(DEFAULT[key]) or options[key] not in values:
            raise ValueError("视频设置无效")
    positions = [options[k] for k in ("clock", "cpu", "gpu") if options[k] >= 0]
    if len(set(positions)) != len(positions):
        raise ValueError("小组件位置重叠")
    return dict(options)


def libraries():
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as reg:
            steam = Path(winreg.QueryValueEx(reg, "SteamPath")[0])
    except OSError:
        steam = (
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
            / "Steam"
        )
    paths = [steam]
    try:
        text = (steam / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8-sig")
        paths.extend(
            Path(s.replace("\\\\", "\\"))
            for s in re.findall(r'"path"\s*"([^"]+)"', text)
        )
    except (OSError, UnicodeError):
        pass
    for path in dict.fromkeys(paths):
        if path.is_absolute() and not str(path).startswith("\\\\"):
            yield path / "steamapps/workshop/content/431960"


def local_file(folder, name, extensions):
    if (
        not isinstance(name, str)
        or not name
        or Path(name).drive
        or ":" in name
        or Path(name).root
    ):
        return None
    item = (folder / name).resolve()
    if (
        item.is_relative_to(folder)
        and item.suffix.lower() in extensions
        and item.is_file()
    ):
        return item
    return None


def project(root, key, *, discover=False):
    if not isinstance(key, str) or not WORKSHOP.fullmatch(key):
        return None
    try:
        number = key[2:] if key.startswith("vs") else key[1:]
        folder = (root / number).resolve()
        if folder.parent != root.resolve() or folder.name != number:
            return None
        manifest = local_file(folder, "project.json", {".json"})
        if not manifest or manifest.stat().st_size > 4_000_000:
            return None
        obj = json.loads(manifest.read_text(encoding="utf-8-sig"))
        if not isinstance(obj, dict):
            return None
        kind = str(obj.get("type")).lower()
        if kind == "scene" and (discover or SCENE.fullmatch(key)):
            entry = obj.get("file")
            if not isinstance(entry, str) or not entry.lower().endswith(".json"):
                return None
            source = local_file(folder, entry[:-5] + ".pkg", {".pkg"})
        elif kind == "video" and not SCENE.fullmatch(key):
            source = local_file(folder, obj.get("file"), {".mp4"})
        else:
            return None
        if source is None:
            return None
        preview = local_file(
            folder, obj.get("preview"), {".jpg", ".jpeg", ".png", ".gif", ".webp"}
        )
        name = " ".join(str(obj.get("title") or key[1:]).split())[:100]
        return source, preview, name
    except (ValueError, OSError, RuntimeError, RecursionError):
        return None


def subscription(key):
    for root in libraries():
        result = project(root, key)
        if result:
            return result
    raise ValueError("本机没有找到原视频，请检查 Steam 订阅是否已下载")


def loop_path(key, revision=None):
    if not isinstance(key, str) or not SCENE.fullmatch(key):
        raise ValueError("场景编号无效")
    if revision is None:
        # The recorder only publishes a new revision after verifying the MP4.
        directory = (
            DATA / "preview" if os.environ.get("FLOWSCREEN_PREVIEW") == "1" else RES
        )
        cfg = read(directory / "settings.json", {})
        revision = cfg.get("videos", {}).get(key, {}).get("clip", "")
    if revision and not re.fullmatch("[0-9a-f]{16}", revision):
        raise ValueError("场景文件编号无效")
    return LOOPS / (key + ("-" + revision if revision else "") + ".mp4")


def resolve(key):
    if isinstance(key, str) and LOCAL.fullmatch(key):
        src = read(REFERENCES / (key + ".json"))
        if not isinstance(src, str):
            raise ValueError("找不到本地视频记录")
        path = local_video(src)
        return path, REFERENCES / (key + ".jpg"), path.stem
    if isinstance(key, str) and SCENE.fullmatch(key):
        clip = loop_path(key)
        if not clip.is_file():
            raise ValueError("场景尚未转换")
        return clip, clip.with_suffix(".jpg"), key[2:]
    return subscription(key)


def local_video(source):
    path = Path(source)
    if (
        not path.is_absolute()
        or len(path.drive) != 2
        or ":" in str(path)[2:]
        or path.suffix.lower() not in FORMATS
        or not path.is_file()
    ):
        raise ValueError("请选择本机上的视频文件")
    return path


def catalog():
    items = {}
    for root in libraries():
        try:
            for folder in root.iterdir():
                key = "v" + folder.name
                row = project(root, key, discover=True)
                if row:
                    if row[0].suffix.lower() == ".pkg":
                        key = "vs" + folder.name
                    items[key] = {"id": key, "name": row[2]}
        except OSError:
            continue
    return sorted(items.values(), key=lambda x: int(x["id"].lstrip("vs")), reverse=True)


def jpeg(pic):
    output = io.BytesIO()
    pic.save(output, "JPEG", quality=86)
    return output.getvalue()


def thumb(key):
    try:
        path = (
            subscription(key)
            if SCENE.fullmatch(key) and not loop_path(key).is_file()
            else resolve(key)
        )[1]
        if path and path.stat().st_size < 32 * 1024 * 1024:
            with Image.open(path, formats=("JPEG", "GIF", "PNG", "WEBP")) as pic:
                if pic.width * pic.height <= 24000000:
                    pic.thumbnail((320, 200))
                    return jpeg(pic.convert("RGB"))
    except (ValueError, OSError, Image.DecompressionBombError):
        pass
    return jpeg(message("暂无预览"))


def message(text):
    pic = Image.new("RGB", (480, 480), "#121829")
    d = ImageDraw.Draw(pic)
    d.text(
        (240, 240),
        text,
        font=ImageFont.truetype("msyh.ttc", 19),
        anchor="mm",
        fill="#DFE7FF",
    )
    return pic


def crop(pic, options):
    if "frameHeight" in options:
        from .layout import frame

        return frame(pic, options)
    w, h = pic.size
    edge = round(min(w, h) * 100 / options["zoom"])
    x = round((w - edge) * options["x"] / 100)
    y = round((h - edge) * options["y"] / 100)
    box = (x, y, x + edge, y + edge)
    if edge == 480:
        return pic.crop(box)
    return pic.resize((480, 480), Image.Resampling.BILINEAR, box)


@lru_cache(maxsize=40)
def widget(label, value, size, ink, shade):
    clock = label == "clock"
    w, h = [round(x * size / 100) for x in ((122, 53) if clock else (106, 43))]
    badge = Image.new("RGBA", (w * 2, h * 2))
    d = ImageDraw.Draw(badge)
    if shade:
        d.rounded_rectangle(
            (0, 0, w * 2 - 1, h * 2 - 1),
            radius=h * 0.58,
            fill=(9, 15, 27, round(2.55 * shade)),
            outline=(255, 255, 255, round(0.55 * shade)),
            width=2,
        )

    def draw(x, text, sz, color, anchor="mm"):
        f = ImageFont.truetype("bahnschrift.ttf", round(sz * 2 * size / 100))
        d.text(
            (round(x * w * 2), h + 1),
            text,
            anchor=anchor,
            font=f,
            fill=color,
            stroke_width=2 if shade < 35 else 0,
            stroke_fill="#131B29",
        )

    if clock:
        draw(0.5, value, 36, INK[ink])
    else:
        draw(0.115, label.upper(), 13, "#BDECF9" if label == "cpu" else "#B7F4D5", "lm")
        draw(0.89, value, 23, INK[ink], "rm")
    return badge.resize((w, h), Image.Resampling.LANCZOS)


def compose(pic, options, temps, stamp):
    return overlay(crop(pic, options), options, temps, stamp)


def overlay(output, options, temps, stamp):
    for key, value in zip(("clock", "cpu", "gpu"), (stamp, *temps)):
        pos = options[key]
        if pos < 0:
            continue
        text = (
            value
            if key == "clock"
            else ("--" if value is None or value < 0 else f"{value}°")
        )
        badge = widget(key, text, options["size"], options["ink"], options["shade"])
        if min(output.size) != 480:
            badge = badge.resize(
                tuple(max(1, round(i * min(output.size) / 480)) for i in badge.size),
                Image.Resampling.LANCZOS,
            )
        x = (21, (output.width - badge.width) // 2, output.width - 21 - badge.width)[
            pos % 3
        ]
        y = (
            22,
            (output.height - badge.height) // 2,
            output.height - 22 - badge.height,
        )[pos // 3]
        output.paste(badge, (x, y), badge)
    return output


class Loop:
    """Bounded anonymous memory for scaled backgrounds, never sensor overlays."""

    BLOCK = 1024 * 1024
    LIMIT = 48 * BLOCK
    MAX_SECONDS = 120

    def __init__(self):
        self.blocks = []
        self.frames = []
        self.used = 0

    def close(self):
        self.frames.clear()
        for block in self.blocks:
            block.close()
        self.blocks.clear()
        self.used = 0

    def add(self, index, image, seconds=0):
        if index >= FPS * self.MAX_SECONDS:
            return False
        with io.BytesIO() as buf:
            image.save(buf, "JPEG", quality=87 if seconds > 60 else 91)
            data = buf.getvalue()
        if len(data) > self.BLOCK:
            return False
        if not self.blocks or self.used + len(data) > self.BLOCK:
            if (len(self.blocks) + 1) * self.BLOCK > self.LIMIT:
                return False
            try:
                self.blocks.append(mmap.mmap(-1, self.BLOCK))
            except (OSError, MemoryError):
                return False
            self.used = 0
        end = self.used + len(data)
        self.blocks[-1][self.used : end] = data
        self.frames.append((index, self.blocks[-1], self.used, end))
        self.used = end
        return True

    @staticmethod
    def decode(block, start, end):
        with Image.open(io.BytesIO(block[start:end]), formats=("JPEG",)) as pic:
            return pic.convert("RGB")


class Player:
    """Drop the decoder after one cacheable loop, or on leaving the page."""

    def __init__(self, key, *, options=None):
        self.stop = threading.Event()
        self.image = None
        self.error = ""
        self.process = None
        self.view = self.framing(options) if options else None
        self.replaying = False
        self.thread = threading.Thread(target=self.play, args=(key,), daemon=True)
        self.thread.start()

    @staticmethod
    def framing(options):
        fields = (
            ("x", "y", "zoom", "fit", "frameHeight")
            if "frameHeight" in options
            else ("x", "y", "zoom")
        )
        return {k: options[k] for k in fields}

    def close(self):
        self.stop.set()
        self.thread.join(timeout=0.45)
        child = self.process
        if child and child.poll() is None:
            child.kill()
            self.thread.join(timeout=0.3)
        self.image = None

    def show(self, index, image):
        now = time.monotonic()
        if self.start is None or abs(self.start + index / FPS - now) > 0.65:
            self.start = now - index / FPS
        if not self.stop.wait(max(0, self.start + index / FPS - now)):
            self.image = image

    def read(self, key, loop):
        python = Path(sys.executable).with_name("python.exe")
        child = subprocess.Popen(
            [str(python), "-B", "-m", "flowscreen.desktop.decoder"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        self.process = child
        view = self.view
        caching = view is not None
        oversized = False
        base = 0
        try:
            child.stdin.write(key.encode("ascii") + b"\n")
            child.stdin.flush()
            while not self.stop.is_set():
                packet = child.stdout.read(HEADER.size)
                if len(packet) != HEADER.size:
                    raise OSError("Video reader stopped")
                index, w, h, seconds = HEADER.unpack(packet)
                if not w and not h:
                    if caching and loop.frames and index > base and self.view == view:
                        return index, index - base, view
                    # A pan midway through the first pass invalidates that partial
                    # crop. Keep reading the original and try again at the boundary.
                    loop.close()
                    view = self.view
                    caching = view is not None and not oversized
                    base = index
                    child.stdin.write(b"+")
                    child.stdin.flush()
                    continue
                if not (0 < w <= 1440 and 0 < h <= 1440 and min(w, h) <= 720):
                    raise ValueError("Unexpected scaled size")
                image = Image.frombytes("RGB", (w, h), child.stdout.read(w * h * 3))
                current = self.view
                if current is not None:
                    image = crop(image, current)
                self.show(index, image)
                if caching and current != view:
                    loop.close()
                    caching = False
                if caching and (
                    seconds > loop.MAX_SECONDS
                    or not loop.add(index - base, image, seconds)
                ):
                    oversized = True
                    loop.close()
                    caching = False
        finally:
            for pipe in (child.stdin, child.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass
            try:
                child.wait(timeout=0.22)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
            self.process = None
        return None

    def play(self, key):
        try:
            source = resolve(key)[0]
        except (ValueError, OSError):
            self.error = (
                "请移除并重新添加场景"
                if SCENE.fullmatch(key)
                else "本地视频已移动或不可用"
                if LOCAL.fullmatch(key)
                else "原视频不在本机，请检查订阅"
            )
            return
        self.start = None
        try:
            with closing(Loop()) as loop:
                while not self.stop.is_set():
                    stamp = source.stat().st_mtime_ns
                    result = self.read(key, loop)
                    if not result:
                        return
                    offset, count, view = result
                    self.replaying = True
                    while (
                        not self.stop.is_set()
                        and self.view == view
                        and source.stat().st_mtime_ns == stamp
                    ):
                        for index, block, start, end in loop.frames:
                            if self.stop.is_set():
                                return
                            if self.view != view:
                                break
                            self.show(offset + index, loop.decode(block, start, end))
                        offset += count
                    self.replaying = False
                    loop.close()
                    self.start = None
        except (ValueError, OSError, RuntimeError, OverflowError):
            if not self.stop.is_set():
                self.error = "视频解码失败，请检查文件或视频编码"
        finally:
            self.replaying = False
