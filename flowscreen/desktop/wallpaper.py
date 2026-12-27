"""Local Steam Workshop video references, playback and full-screen overlays."""

import io
import json
import os
import re
import threading
import time
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .appearance import INK

FPS = 15
KEY = re.compile(r"v[0-9]{1,20}")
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


def project(root, key):
    if not isinstance(key, str) or not KEY.fullmatch(key):
        return None
    try:
        folder = (root / key[1:]).resolve()
        if folder.parent != root.resolve() or folder.name != key[1:]:
            return None
        manifest = local_file(folder, "project.json", {".json"})
        if not manifest or manifest.stat().st_size > 4_000_000:
            return None
        obj = json.loads(manifest.read_text(encoding="utf-8-sig"))
        if not isinstance(obj, dict) or str(obj.get("type")).lower() != "video":
            return None
        source = local_file(folder, obj.get("file"), {".mp4"})
        if source is None:
            return None
        preview = local_file(
            folder, obj.get("preview"), {".jpg", ".jpeg", ".png", ".gif", ".webp"}
        )
        name = " ".join(str(obj.get("title") or key[1:]).split())[:100]
        return source, preview, name
    except (ValueError, OSError, RuntimeError, RecursionError):
        return None


def resolve(key):
    for root in libraries():
        result = project(root, key)
        if result:
            return result
    raise ValueError("本机没有找到原视频，请检查 Steam 订阅是否已下载")


def catalog():
    items = {}
    for root in libraries():
        try:
            for folder in root.iterdir():
                key = "v" + folder.name
                row = project(root, key)
                if row:
                    items[key] = {"id": key, "name": row[2]}
        except OSError:
            continue
    return sorted(items.values(), key=lambda x: int(x["id"][1:]), reverse=True)


def jpeg(pic):
    output = io.BytesIO()
    pic.save(output, "JPEG", quality=86)
    return output.getvalue()


def thumb(key):
    try:
        path = resolve(key)[1]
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
    output = crop(pic, options)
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
        x = (21, (480 - badge.width) // 2, 459 - badge.width)[pos % 3]
        y = (22, (480 - badge.height) // 2, 458 - badge.height)[pos // 3]
        output.paste(badge, (x, y), badge)
    return output


class Player:
    """Keep only the most recent video frame. Release the reader on page changes."""

    def __init__(self, key):
        self.stop = threading.Event()
        self.image = None
        self.error = ""
        self.thread = threading.Thread(target=self.play, args=(key,), daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        self.thread.join(timeout=0.45)

    def play(self, key):
        from .winvideo import frames

        try:
            source = resolve(key)[0]
        except ValueError:
            self.error = "原视频不在本机，请检查订阅"
            return
        for accelerated in (True, False):
            if self.stop.is_set():
                return
            try:
                start = None
                for index, image in frames(source, FPS, accelerated, self.stop):
                    now = time.monotonic()
                    if start is None or abs(start + index / FPS - now) > 0.65:
                        start = now - index / FPS
                    if self.stop.wait(max(0, start + index / FPS - now)):
                        return
                    self.image = image
                if self.stop.is_set():
                    return
            except (ValueError, OSError, RuntimeError, OverflowError):
                continue
        self.error = "视频解码失败，请尝试其他壁纸"
