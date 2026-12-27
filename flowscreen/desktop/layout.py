"""Opt-in page compositions. All geometry is relative to a 480 px square."""

import io
import re
import time
import zipfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

from .. import sensors
from . import liveface, music, music_art, wallpaper
from .appearance import INK, OPTIONS
from .config import HOST

CARDS = ("glass", "perf", "memory", "week", "ai", "multi")
RANGES = {"x": (0, 100), "y": (0, 100), "size": (20, 100), "opacity": (5, 100)}
FRAME = {"height": (2, 100), "zoom": (1, 400), "panX": (0, 100), "panY": (0, 100)}


def preset(page, style, kind="current", video=None, fit="cover"):
    media = page.startswith(("u", "v"))
    primary = "media" if media else page
    full = (
        kind == "full"
        or (kind == "plain" and media)
        or (kind == "current" and video is not None)
    )
    plain = kind == "plain"
    multi = page == "multi"
    layers = {}

    def add(key, on, x, y, size, **extra):
        layers[key] = dict(on=on, x=x, y=y, size=size, opacity=100, **extra)

    add("media", media, 50, 50, 100)
    for key in CARDS:
        add(
            key,
            key == primary,
            50,
            50,
            100,
            clear=False,
            **({"native": True} if key == "multi" else {}),
        )
    show = not plain and not multi and page != "music"
    add(
        "clock",
        show,
        50,
        5 if full else 0,
        27 if full else style["size"],
        look="badge" if full else style["clock"],
        ink=style["ink"],
        shade=55 if full else 0,
    )
    add("date", show and full, 50, 19, 27, look="short", ink="white", shade=45)
    for key, x in (("cpu", 21), ("gpu", 79)):
        add(
            key,
            show and not full,
            x,
            96,
            23 if full else 27,
            look="badge" if full else style["dial"],
            font=style["temp"],
            palette=style["palette"],
            ink=style["digits"] if not full else "white",
            shade=60 if full else 0,
        )
        if not full and style["dial"] in ("bar", "steps"):
            layers[key].update(size=39, x=15 if key == "cpu" else 85)
    options = video if video and kind == "current" else {}
    if options:
        for key in ("clock", "cpu", "gpu"):
            slot = options[key]
            obj = layers[key]
            obj.update(
                on=slot >= 0,
                x=(6, 50, 94)[slot % 3],
                y=(5, 50, 95)[slot // 3],
                shade=options["shade"],
                ink=options["ink"],
                size=max(20, round(obj["size"] * options["size"] / 100)),
            )
        layers["date"]["on"] = False
    for name, (x, y, width, look) in music_art.LAYERS.items():
        extra = (
            {}
            if name in ("disc", "aura")
            else {
                "ink": "auto"
                if name in ("spectrum", "songProgress", "songTime")
                else "white"
            }
        )
        if name == "lyrics":
            extra.update(scale=100, offset=0, shade=0)
        add(name, page == "music", x, y, width, look=look, **extra)
    return dict(
        enabled=True,
        source=page if media else "",
        fit=fit,
        height=100 if full or plain or kind == "band" else 40,
        background="#000000",
        panX=options.get("x", 50),
        panY=options.get("y", 50),
        zoom=options.get("zoom", 100),
        layers=layers,
        order=list(layers),
        **({"musicAlt": music_art.alternate(True)} if page == "music" else {}),
    )


def editor_defaults(page, style, spec):
    """Use the same geometry as the renderer, including the no-lyrics page."""
    if not spec:
        return None
    full = bool(spec["source"] and spec["height"] == 100)
    defaults = preset(page, style, "full" if full else "current")
    if page == "music" and not spec["layers"]["lyrics"]["on"]:
        for name, pos in defaults["musicAlt"].items():
            defaults["layers"][name].update(pos)
    return {k: defaults[k] for k in (*FRAME, "fit", "layers")}


def validate(page, spec, sources):
    template = preset(page, liveface.preset(page))

    def check(value, expected, limits, choices):
        if not isinstance(value, dict) or value.keys() != expected.keys():
            raise ValueError("布局字段不完整")
        for k, default in expected.items():
            v = value[k]
            if (
                type(v) is not type(default)
                or (k in limits and not limits[k][0] <= v <= limits[k][1])
                or (k in choices and v not in choices[k])
            ):
                raise ValueError("布局参数无效")

    if page == "music" and isinstance(spec, dict) and "musicAlt" not in spec:
        spec = dict(spec, musicAlt={})
    if isinstance(spec, dict) and "background" not in spec:
        # Old height was a percentage of frame width, not screen height.
        try:
            width = spec["layers"]["media"]["size"]
            ratio = spec["height"]
            if (
                type(width) is not int
                or type(ratio) is not int
                or not 10 <= ratio <= 100
            ):
                raise ValueError("旧版画框尺寸无效")
            spec = dict(spec, background="#000000", height=round(width * ratio / 100))
        except (KeyError, TypeError):
            raise ValueError("旧版画框尺寸无效") from None
    check(spec, template, FRAME, {"fit": ("cover", "contain")})
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", spec["background"]):
        raise ValueError("背景颜色无效")
    # Upgrade older saved pages without changing layer positions or visibility.
    if page != "music" and not music_art.LAYERS.keys() & spec["layers"].keys():
        spec = dict(
            spec,
            layers={
                **spec["layers"],
                **{k: template["layers"][k] for k in music_art.LAYERS},
            },
            order=[*spec["order"], *music_art.LAYERS],
        )
    if "lyrics" not in spec["layers"]:
        # Only reflow the stock music page. Never cover a hand-positioned component.
        stock = page == "music" and spec["order"] == template["order"][:-1]
        if stock:
            for name, layer in template["layers"].items():
                if name == "lyrics":
                    continue
                expected = layer.copy()
                if name in music_art.ORIGINAL:
                    x, y, width, look = music_art.ORIGINAL[name]
                    expected.update(x=x, y=y, size=width, look=look)
                if spec["layers"].get(name) != expected:
                    stock = False
                    break
        if stock:
            spec = dict(spec, layers=template["layers"], order=template["order"])
        else:
            spec = dict(
                spec,
                layers={
                    **spec["layers"],
                    "lyrics": dict(template["layers"]["lyrics"], on=False),
                },
                order=[*spec["order"], "lyrics"],
            )
    if page == "music" and not spec["enabled"]:
        raise ValueError("音乐页需要启用自由布局")
    for key, item in spec["layers"].items():
        if key in template["layers"]:
            continue
        if (
            len(template["order"]) >= len(CARDS) + 5 + len(music_art.LAYERS) + 32
            or not isinstance(key, str)
            or not re.fullmatch(r"sensor_[0-9a-f]{16}", key)
            or not isinstance(item, dict)
        ):
            raise ValueError("传感器图层无效，每页最多 32 个")
        template["layers"][key] = dict(
            on=True,
            x=50,
            y=50,
            size=38,
            opacity=100,
            id="",
            label="",
            ink="white",
            shade=60,
            look="stack",
            digits="auto",
        )
        template["order"].append(key)
    if not all(isinstance(k, str) for k in spec["order"]) or sorted(
        spec["order"]
    ) != sorted(template["order"]):
        raise ValueError("图层顺序无效")
    check(spec["layers"], template["layers"], {}, {})
    for key, item in spec["layers"].items():
        choices = {
            "ink": OPTIONS["ink"],
            "palette": OPTIONS["palette"],
            "font": OPTIONS["temp"],
        }
        if key == "date":
            choices["look"] = ("short", "long", "weekday")
        elif key == "clock":
            choices["look"] = ("badge", *OPTIONS["clock"])
        elif key in ("cpu", "gpu"):
            choices.update(
                look=("badge", *OPTIONS["dial"]), ink=liveface.FIELDS["digits"]
            )
        if key in music_art.LAYERS:
            choices.update(look=music_art.LOOKS[key], ink=(*OPTIONS["ink"], "auto"))
        if key.startswith("sensor_"):
            choices.update(
                look=("stack", "line", "value"), digits=("auto", "0", "1", "2", "3")
            )
        check(
            item,
            template["layers"][key],
            dict(
                RANGES,
                size=(2, 100) if key == "media" else RANGES["size"],
                shade=(0, 100),
                scale=(70, 145),
                offset=(-10000, 10000),
            ),
            choices,
        )
        if key.startswith("sensor_") and (
            not re.fullmatch(r"[0-9a-f]{24}", item["id"])
            or not 1 <= len(item["label"]) <= 32
            or not item["label"].isprintable()
            or not item["label"].strip()
        ):
            raise ValueError("请填写 1 到 32 个可打印字符作为名称")
    if (spec["source"] or spec["layers"]["media"]["on"]) and spec[
        "source"
    ] not in sources:
        raise ValueError("请从页面库选择可用的图片、视频或场景")
    if page == "music":
        if not spec["musicAlt"]:
            spec = dict(
                spec, musicAlt=music_art.alternate(spec["layers"]["lyrics"]["on"])
            )
        expected = template["musicAlt"]
        check(spec["musicAlt"], expected, {}, {})
        for key, position in spec["musicAlt"].items():
            check(position, expected[key], RANGES, {"look": music_art.LOOKS[key]})
    return spec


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
