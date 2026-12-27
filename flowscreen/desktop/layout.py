"""Opt-in page compositions. All geometry is relative to a 480 px square."""

import io
import time
import zipfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from .. import sensors
from . import liveface, music, music_art, wallpaper
from .appearance import INK
from .catalog import CARDS as CARDS
from .config import HOST
from .layout_model import editor_defaults as editor_defaults
from .layout_model import preset as preset
from .layout_model import validate as validate


def active(cfg, key):
    spec = cfg.get("layoutPreview", {}).get(key, cfg.get("layouts", {}).get(key))
    return spec if spec and spec["enabled"] else None


def animated(spec):
    return bool(
        spec
        and (
            any(spec["layers"].get(k, {}).get("on") for k in music_art.LAYERS)
            or spec["layers"]["glass"]["on"]
            or (spec["layers"]["media"]["on"] and spec["source"].startswith("v"))
        )
    )


def framing(spec):
    view = dict(
        x=spec["panX"],
        y=spec["panY"],
        zoom=spec["zoom"],
        fit=spec["fit"],
        frameHeight=round(4.8 * spec["height"]),
    )
    # Keep existing full-width cache keys. A solid fill only affects letterboxing.
    width = round(4.8 * spec["layers"]["media"]["size"])
    if width != 480:
        view["frameWidth"] = width
    bg = spec.get("background", "#000000")
    if bg != "#000000" and (spec["fit"] == "contain" or spec["zoom"] < 100):
        view["background"] = bg
    return view


def frame(pic, view):
    """Crop only visible source pixels, avoiding zoom-sized intermediate images."""
    w, h = pic.size
    width = view.get("frameWidth", 480)
    height = view["frameHeight"]
    # 100% uses the selected fit. Zooming out stops at the complete source.
    contained = min(width / w, height / h)
    base = contained if view["fit"] == "contain" else max(width / w, height / h)
    scale = max(contained, base * view["zoom"] / 100)
    sw, sh = min(w, width / scale), min(h, height / scale)
    x = (w - sw) * view["x"] / 100
    y = (h - sh) * view["y"] / 100
    size = (max(1, round(sw * scale)), max(1, round(sh * scale)))
    out = pic.resize(
        size, Image.Resampling.BILINEAR, (x, y, min(w, x + sw), min(h, y + sh))
    )
    if size == (width, height):
        return out
    canvas = (
        Image.new("RGBA", (width, height))
        if out.mode == "RGBA"
        else Image.new("RGB", (width, height), view.get("background", "#000000"))
    )
    canvas.paste(
        out,
        (
            round((width - size[0]) * view["x"] / 100),
            round((height - size[1]) * view["y"] / 100),
        ),
    )
    return canvas


@lru_cache(48)
def aspect(file):
    try:
        with Image.open(file.with_suffix(".source")) as im:
            return (
                im.height / im.width
                if im.getexif().get(274) in (5, 6, 7, 8)
                else im.width / im.height
            )
    except (ValueError, OSError):
        return 480 / 176


def picture(file):
    source = file.with_suffix(".source")
    if not source.is_file():
        with Image.open(file) as im:
            return im.crop((0, 144, 480, 320)).convert("RGB")
    with Image.open(source) as im:
        im.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
        pic = ImageOps.exif_transpose(im)
        return pic.convert(
            "RGBA" if "A" in pic.getbands() or "transparency" in pic.info else "RGB"
        )


def ribbon():
    i = int(time.monotonic() * 15) % 150
    size = 480 * 192 * 4
    try:
        with (HOST / "ribbon480.bin").open("rb") as stream:
            stream.seek(i * size)
            return Image.frombytes("RGB", (480, 192), stream.read(size), "raw", "BGRX")
    except (OSError, ValueError):
        with zipfile.ZipFile(Path(__file__).with_name("ribbon.zip")) as archive:
            with Image.open(io.BytesIO(archive.read(f"{i}.jpg"))) as im:
                return im.crop((0, 144, 480, 336)).convert("RGB")


def cutout(pic, threshold=0):
    pic = pic.convert("RGB") if pic.mode != "RGB" else pic
    r, g, b = pic.split()
    mask = ImageChops.lighter(r, ImageChops.lighter(g, b)).point(
        lambda p: max(0, min(255, (p - threshold) * 6))
    )
    result = pic.copy()
    result.putalpha(mask)
    return result


@lru_cache(12)
def widget(key, look, value, ink, shade, font, palette, width):
    if key == "date":
        pic = Image.new("RGBA", (360, 96))
        draw = ImageDraw.Draw(pic)
        f = ImageFont.truetype("bahnschrift.ttf", 50)
        draw.text(
            (180, 50),
            value,
            font=f,
            anchor="mm",
            fill=INK[ink],
            stroke_width=2,
            stroke_fill="#111923",
        )
    elif look == "badge":
        text = value if key == "clock" else ("--" if value < 0 else f"{value}°")
        pic = wallpaper.widget(key, text, 200, ink if ink in INK else "white", 0)
    elif key == "clock":
        pic = cutout(liveface.clock(look, 100, ink, value))
    else:
        i = int(key == "gpu")
        cx = 102 if i else 138
        radius = 92 if look in ("bar", "steps") else 66
        pic = cutout(
            liveface.gauge(i, value, font, look, palette, 100, ink).crop(
                (cx - radius, 0, cx + radius, 128)
            )
        )
    if shade:
        bg = Image.new("RGBA", pic.size)
        ImageDraw.Draw(bg).rounded_rectangle(
            (0, 0, pic.width - 1, pic.height - 1),
            round(pic.height * 0.24),
            fill=(8, 14, 24, round(2.55 * shade)),
        )
        bg.alpha_composite(pic)
        pic = bg
    return resize(pic, width)


def resize(pic, width):
    if pic.width == width:
        return pic
    return pic.resize(
        (width, round(pic.height * width / pic.width)), Image.Resampling.LANCZOS
    )


def sensor_text(row, digits):
    if not row or row["value"] is None:
        return "--"
    v = row["value"]
    precision = (
        int(digits)
        if digits != "auto"
        else (
            0
            if row["kind"] in ("Clock", "Fan") or abs(v) >= 100
            else 2
            if abs(v) < 10
            else 1
        )
    )
    num = f"{v:.{precision}f}"
    if digits == "auto" and "." in num:
        num = num.rstrip("0").rstrip(".")
    unit = row["unit"]
    return num + ("" if unit in ("", "%", "°C") else " ") + unit


@lru_cache(64)
def sensor_font(n):
    try:
        return ImageFont.truetype("msyhbd.ttc", n)
    except OSError:
        return ImageFont.truetype("arialbd.ttf", n)


@lru_cache(64)
def sensor_badge(label, text, look, ink, shade, width):
    pic = Image.new("RGBA", (500, 200))
    draw = ImageDraw.Draw(pic)
    if shade:
        draw.rounded_rectangle(
            (0, 0, 499, 199), radius=39, fill=(8, 14, 24, round(2.55 * shade))
        )

    def line(content, y, height):
        font = sensor_font(height)
        n = font.getlength(content)
        if n > 452:
            font = sensor_font(max(10, int(height * 452 / n)))
        left, top, right, bottom = draw.textbbox((0, 0), content, font=font)
        draw.text(
            ((500 - left - right) / 2, y - (bottom + top) / 2),
            content,
            fill=INK[ink],
            font=font,
            stroke_width=2,
            stroke_fill="#10182a",
        )

    if look == "stack":
        line(label, 48, 51)
        line(text, 133, 90)
    else:
        line(text if look == "value" else label + "  " + text, 100, 116)
    return resize(pic, width)


def compose(
    spec, media, card, stamp, temps, size=(480, 480), *, lyric_options=(False, 0)
):
    out = Image.new("RGB", size, spec.get("background", "#000000"))
    readings = None
    track = None
    now = time.monotonic()
    for key in spec["order"]:
        item = spec["layers"][key]
        if not item["on"]:
            continue
        width = round(min(size) * item["size"] / 100)
        if key == "media":
            pic = resize(media, width)
            if (
                size[0] != size[1]
                and spec["fit"] == "cover"
                and spec["zoom"] >= 100
                and item["size"] == 100
                and spec["height"] == 100
            ):
                pic = ImageOps.fit(
                    media,
                    tuple(round(n * item["size"] / 100) for n in size),
                    centering=(spec["panX"] / 100, spec["panY"] / 100),
                )
        elif key in music_art.LAYERS:
            if track is None:
                track = music.reader.get(
                    2 if spec["layers"].get("spectrum", {}).get("on") else 1
                )
            cover = spec["layers"]["disc"]
            pic = music_art.draw(
                key,
                item,
                track,
                now,
                width,
                size,
                lyric_options,
                cover_style=cover["look"] if cover["on"] else None,
            )
        elif key.startswith("sensor_"):
            if readings is None:
                readings = sensors.snapshot()
            row = sensors.widget(item["id"], readings)
            text = sensor_text(row, item["digits"])
            pic = sensor_badge(
                item["label"], text, item["look"], item["ink"], item["shade"], width
            )
        elif key in CARDS:
            pic = resize(ribbon() if key == "glass" else card(key), width)
            if item["clear"]:
                pic = cutout(pic, 16)
        else:
            if key == "date":
                fmt = {"short": "%m / %d", "long": "%Y.%m.%d", "weekday": "%a  %m/%d"}[
                    item["look"]
                ]
                value = time.strftime(fmt)
            else:
                value = dict(clock=stamp, cpu=temps[0], gpu=temps[1])[key]
            pic = widget(
                key,
                item["look"],
                value,
                item["ink"],
                item["shade"],
                item.get("font"),
                item.get("palette"),
                width,
            )
        pos = tuple(
            round((edge - n) * item[k] / 100)
            for edge, n, k in zip(size, pic.size, ("x", "y"))
        )
        alpha = pic.getchannel("A") if pic.mode == "RGBA" else None
        if item["opacity"] < 100:
            a = item["opacity"] / 100
            alpha = (
                alpha.point(lambda p: p * a)
                if alpha
                else Image.new("L", pic.size, round(255 * a))
            )
        out.paste(pic, pos, alpha)
    return out
