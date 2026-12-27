"""Small composable music layers. Artwork stays in memory for the current session."""

import colorsys
import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import lyrics
from .appearance import INK

# horizontal position, vertical position, size, style
ORIGINAL = {
    "aura": (50, 50, 100, "flow"),
    "disc": (50, 14, 53, "vinyl"),
    "songProgress": (50, 9, 59, "ring"),
    "songTitle": (50, 70, 78, "scroll"),
    "songArtist": (50, 78, 53, "scroll"),
    "spectrum": (50, 90, 62, "mirror"),
    "songTime": (50, 98, 34, "time"),
}
LAYERS = {
    "aura": ORIGINAL["aura"],
    "disc": (50, 9, 38, "vinyl"),
    "songProgress": (50, 6, 42, "ring"),
    "songTitle": (50, 51, 70, "scroll"),
    "songArtist": (50, 58, 51, "scroll"),
    "spectrum": (50, 90, 50, "mirror"),
    "songTime": (50, 98, 42, "time"),
    "lyrics": (50, 76, 86, "three"),
}
# The two arrangements share visibility, styling and the non-music layers.
# Leave lyric geometry intact while the lyric layer is hidden.
DISC_PAGE = {
    "disc": (50, 12, 52, "vinyl"),
    "songProgress": (50, 9, 56, "ring"),
    "songTitle": (50, 68, 76, "scroll"),
    "songArtist": (50, 76, 52, "scroll"),
    "spectrum": (50, 89, 58, "mirror"),
    "songTime": (50, 98, 42, "time"),
}


def alternate(with_lyrics):
    positions = {}
    for name in DISC_PAGE:
        x, y, size, look = (DISC_PAGE if with_lyrics else LAYERS)[name]
        positions[name] = dict(x=x, y=y, size=size)
        if name == "songProgress":
            positions[name]["look"] = look
    return positions


LOOKS = {
    "lyrics": ("single", "three", "five"),
    "aura": ("flow", "still"),
    "disc": ("vinyl", "circle", "square", "rounded"),
    "songProgress": ("ring", "bar", "vertical"),
    "songTitle": ("scroll", "clip"),
    "songArtist": ("scroll", "clip"),
    "spectrum": ("mirror", "bars", "wave"),
    "songTime": ("time", "remaining"),
}


@lru_cache(4)
def art(raw):
    if raw:
        return Image.frombytes("RGB", (320, 320), raw)
    pic = Image.new("RGB", (320, 320), "#302558")
    d = ImageDraw.Draw(pic)
    for i in range(320):
        d.line((0, i, 320, i), fill=(47 + i // 3, 42 + i // 7, 95 + i // 3))
    d.polygon([(112, 106), (219, 82), (219, 111), (112, 135)], fill="white")
    for x, y in ((112, 217), (219, 193)):
        d.rectangle((x - 12, 106, x, y), fill="white")
        d.ellipse((x - 52, y - 20, x, y + 20), fill="white")
    return pic


@lru_cache(4)
def palette(raw):
    if not raw:
        return ((107, 88, 230), (38, 168, 180), (205, 199, 255))
    colors = sorted(
        art(raw).resize((48, 48)).quantize(8).convert("RGB").getcolors(), reverse=True
    )
    ranked = sorted(
        (
            (n**0.5 * (s + 0.15) * (0.2 + v), h, s)
            for n, rgb in colors
            for h, s, v in [colorsys.rgb_to_hsv(*(n / 255 for n in rgb))]
        ),
        reverse=True,
    )
    _, h, s = ranked[0]
    h2 = next(
        (k for _, k, sat in ranked[1:] if abs(k - h) > 0.1 and sat > 0.22), h + 0.14
    )

    def color(hue, sat, v):
        return tuple(round(k * 255) for k in colorsys.hsv_to_rgb(hue % 1, sat, v))

    return color(h, max(0.35, s), 0.86), color(h2, 0.63, 0.8), color(h, min(0.43, s), 1)


@lru_cache(8)
def field(a, b, phase):
    pixels = []
    x1 = 0.24 + 0.22 * math.cos(phase)
    y1 = 0.19 + 0.15 * math.sin(phase)
    x2 = 0.77 + 0.18 * math.sin(phase)
    y2 = 0.55 + 0.13 * math.cos(phase)
    for j in range(26):
        y = j / 25
        for i in range(26):
            x = i / 25
            u = 0.67 * math.exp(-5 * ((x - x1) ** 2 + (y - y1) ** 2))
            v = 0.56 * math.exp(-6 * ((x - x2) ** 2 + (y - y2) ** 2))
            pixels.append(
                tuple(
                    round(z + (u * c + v * d) * (1 - 0.82 * y * y))
                    for z, c, d in zip((7, 10, 21), a, b)
                )
            )
    pic = Image.frombytes("RGB", (26, 26), bytes(c for rgb in pixels for c in rgb))
    return pic


@lru_cache(12)
def record(raw, style, w):
    source = art(raw)
    if style != "vinyl":
        pic = source.resize((w, w), Image.Resampling.LANCZOS).convert("RGBA")
        radius = {"circle": w // 2, "square": 0, "rounded": w // 6}[style]
        mask = Image.new("L", (w * 2, w * 2))
        ImageDraw.Draw(mask).rounded_rectangle(
            (0, 0, w * 2 - 1, w * 2 - 1), radius=radius * 2, fill=255
        )
        pic.putalpha(mask.resize(pic.size, Image.Resampling.LANCZOS))
        return pic
    n = 640
    pic = Image.new("RGBA", (n, n))
    d = ImageDraw.Draw(pic)
    d.ellipse((0, 0, n - 1, n - 1), fill="#101116", outline="#737479", width=3)
    for r in range(8, 114, 4):
        box = (r, r, n - 1 - r, n - 1 - r)
        c = 32 + int(5 * math.sin(r * 0.17))
        d.ellipse(box, outline=(c, c + 1, c + 5), width=2)
        for a in (114, 294):
            d.arc(box, a, a + 33, fill=(c + 40, c + 40, c + 45), width=2)
            d.arc(box, a - 18, a, fill=(c + 16, c + 16, c + 21), width=2)
    mask = Image.new("L", (416, 416))
    ImageDraw.Draw(mask).ellipse((0, 0, 415, 415), fill=255)
    pic.paste(source.resize(mask.size), (112, 112), mask)
    d.ellipse((310, 310, 330, 330), fill="#10121e", outline="#c8bfbc", width=2)
    return pic.resize((w, w), Image.Resampling.LANCZOS)


@lru_cache(24)
def face(n, bold):
    try:
        return ImageFont.truetype("msyhbd.ttc" if bold else "msyh.ttc", n)
    except OSError:
        return ImageFont.truetype("arialbd.ttf" if bold else "arial.ttf", n)


@lru_cache(24)
def lettering(text, color, h, bold):
    f = face(max(9, round(h * 0.73)), bold)
    text = " ".join(text.split())
    while len(text) > 1 and f.getlength(text) > 5000:
        text = text[: int(len(text) * 0.85)]
    x, y, r, b = f.getbbox(text)
    out = Image.new("RGBA", (max(1, r - x + 6), h))
    ImageDraw.Draw(out).text(
        (3 - x, (h - b - y) / 2),
        text,
        font=f,
        fill=color,
        stroke_width=1,
        stroke_fill=(0, 0, 0, 90),
    )
    return out


def caption(text, w, h, bold, ink, delta):
    label = lettering(text, ink, h, bold)
    out = Image.new("RGBA", (w, h))
    if label.width <= w:
        out.alpha_composite(label, ((w - label.width) // 2, 0))
    else:
        gap = h * 2
        offset = int(max(0, delta - 1) * h * 0.78) % (label.width + gap)
        out.alpha_composite(label, (-offset, 0))
        if offset > label.width + gap - w:
            out.alpha_composite(label, (label.width + gap - offset, 0))
    return out


def clock(seconds):
    m, s = divmod(int(max(0, seconds)), 60)
    return f"{m}:{s:02}"


@lru_cache(48)
def time_badge(text, w, ink):
    # Draw into a padded surface, center the actual ink (including stroke)
    # and downsample once. Avoid fractional baseline clipping on small displays.
    h = max(18, round(w * 0.16))
    scale = 3
    f = face(round(h * 0.69 * scale), True)
    left, top, right, bottom = f.getbbox(text, stroke_width=scale)
    tile = Image.new("RGBA", (right - left + 12, bottom - top + 12))
    ImageDraw.Draw(tile).text(
        (6 - left, 6 - top),
        text,
        fill=ink,
        font=f,
        stroke_width=scale,
        stroke_fill=(0, 0, 0, 135),
    )
    tile = tile.crop(tile.getbbox())
    tile.thumbnail(((w - 6) * scale, (h - 6) * scale), Image.Resampling.LANCZOS)
    out = Image.new("RGBA", (w, h))
    reduced = tile.resize(
        (max(1, round(tile.width / scale)), max(1, round(tile.height / scale))),
        Image.Resampling.LANCZOS,
    )
    out.alpha_composite(reduced, ((w - reduced.width) // 2, (h - reduced.height) // 2))
    return out


def timed_text(item, track, now, w, ink, options):
    lines, _ = lyrics.library.get(track, *options)
    count = {"single": 1, "three": 3, "five": 5}[item["look"]]
    step = max(12, round(w * 0.078 * item["scale"] / 100))
    h = step * count
    out = Image.new("RGBA", (w, h))
    if not lines.times:
        return out
    if item["shade"]:
        ImageDraw.Draw(out).rounded_rectangle(
            (0, 0, w - 1, h - 1),
            radius=min(h // 3, 15),
            fill=(5, 8, 16, round(item["shade"] * 2.55)),
        )
    at = track.progress(now) + item["offset"] / 1000
    active = lines.locate(at)
    if active < 0 and count == 1:
        return out
    # Compute the scroll fraction from playback time, including after a seek.
    age = at - lines.times[active] if active >= 0 else 0
    span = (
        lines.times[active + 1] if active + 1 < len(lines.times) else track.duration
    ) - (lines.times[active] if active >= 0 else 0)
    phase = (
        min(1, max(0, age / min(0.32, max(0.05, span * 0.4))))
        if active > 0 and count > 1
        else 1
    )
    lift = (1 - phase) ** 3
    half = count // 2
    for idx in range(
        max(0, active - half - 1), min(len(lines.text), active + half + 1)
    ):
        value = lines.text[idx]
        if not value:
            continue
        dist = idx - active + lift
        y = round((half + dist) * step)
        if y >= h or y + step <= 0:
            continue
        current = idx == active
        label = lettering(
            value,
            ink if current else (239, 242, 255, 165 if abs(idx - active) == 1 else 95),
            step if current else round(step * 0.86),
            current,
        )
        # A long line travels the available width exactly once before the next cue.
        extra = max(0, label.width - w + 12)
        fraction = (
            min(1, max(0, (age - 0.35) / max(0.3, span - 0.8)))
            if current
            else (1 if idx < active else 0)
        )
        x = 6 - round(extra * fraction) if extra else (w - label.width) // 2
        out.alpha_composite(label, (x, y + (step - label.height) // 2))
    return out


@lru_cache(12)
def outline_path(w, style):
    """Clockwise perimeter from twelve o'clock, parameterized by distance."""
    n = 2 * w
    stroke = max(4, n // 68)
    edge = stroke + 2
    half = (n - 1) / 2
    side = half - edge
    radius = side / 3 if style == "rounded" else stroke
    flat = side - radius
    arc = math.pi * radius / 2
    # Rotate one quadrant four times. Uniform samples keep the marker at a
    # constant speed on the straights and around corners.
    quarter = 2 * flat + arc
    count = max(16, math.ceil(quarter / 2))
    points = []
    for q in range(4):
        for i in range(count):
            t = quarter * i / count
            if t < flat:
                x, y = t, -side
            elif t < flat + arc:
                a = (t - flat) / radius
                x, y = flat + radius * math.sin(a), -flat - radius * math.cos(a)
            else:
                x, y = side, t - quarter
            for _ in range(q):
                x, y = -y, x
            points.append((round(half + x), round(half + y)))
    points.append(points[0])
    return tuple(points), stroke


def cover_progress(w, style, fraction, ink):
    points, _ = outline_path(w, style)
    index = round(min(1, fraction) * (len(points) - 1)) if fraction > 0 else -1
    return outline_frame(w, style, index, ink)


@lru_cache(4)
def outline_frame(w, style, index, ink):
    points, stroke = outline_path(w, style)
    out = Image.new("RGBA", (w * 2, w * 2))
    pen = ImageDraw.Draw(out)
    pen.line(points, fill=(255, 255, 255, 78), width=stroke, joint="curve")
    if index >= 0:
        pen.line(points[: index + 1], fill=ink, width=stroke, joint="curve")
        x, y = points[index]
        r = stroke
        pen.ellipse((x - r, y - r, x + r, y + r), fill="white")
    return out.resize((w, w), Image.Resampling.LANCZOS)


def release():
    for fn in (
        art,
        palette,
        field,
        record,
        face,
        lettering,
        time_badge,
        outline_path,
        outline_frame,
    ):
        fn.cache_clear()
    lyrics.library.release()


def draw(key, item, track, now, width, size, options=(False, 0), *, cover_style=None):
    w = width
    style = item["look"]
    a, b, accent = palette(track.art)
    ink = INK.get(item.get("ink"), accent)
    elapsed = track.progress(now)
    if key == "aura":
        phase = (int(now * 6) % 240) * math.pi / 120 if style == "flow" else 0.5
        return field(a, b, phase).resize(
            size if item["size"] == 100 else (w, w), Image.Resampling.BILINEAR
        )
    if key == "disc":
        disc = record(track.art, style, w)
        if style != "vinyl":
            return disc
        return disc.rotate(-track.rotation(now), resample=Image.Resampling.BILINEAR)
    if key == "songProgress":
        p = elapsed / track.duration if track.duration else 0
        if style == "ring":
            if cover_style in ("square", "rounded"):
                return cover_progress(w, cover_style, p, ink)
            n = w * 2
            out = Image.new("RGBA", (n, n))
            d = ImageDraw.Draw(out)
            line = max(4, n // 55)
            box = (line, line, n - line - 1, n - line - 1)
            d.ellipse(box, outline=(255, 255, 255, 60), width=line)
            if p > 0:
                d.arc(box, -90, p * 360 - 90, fill=ink, width=line)
                t = 2 * math.pi * p
                x = n / 2 + (n / 2 - 1.5 * line) * math.sin(t)
                y = n / 2 - (n / 2 - 1.5 * line) * math.cos(t)
                d.ellipse((x - line, y - line, x + line, y + line), fill="white")
            return out.resize((w, w), Image.Resampling.LANCZOS)
        h = max(4, round(w * 0.045))
        out = Image.new("RGBA", (w, h))
        d = ImageDraw.Draw(out)
        d.rounded_rectangle(
            (0, 0, w - 1, h - 1), radius=h // 2, fill=(255, 255, 255, 60)
        )
        if p > 0:
            d.rounded_rectangle(
                (0, 0, max(1, int(w * p) - 1), h - 1), radius=h // 2, fill=ink
            )
        return out.transpose(Image.Transpose.ROTATE_90) if style == "vertical" else out
    if key == "spectrum":
        h = round(0.18 * w)
        out = Image.new("RGBA", (w, h))
        d = ImageDraw.Draw(out)
        step = w / len(track.bands)
        for i, v in enumerate(track.bands):
            x = int((i + 0.5) * step)
            height = max(2, round((h - 3) * v / 100))
            y = (h - height) // 2 if style == "mirror" else h - height - 1
            r = max(1, int(step * 0.28))
            if style == "wave":
                y = h - height
                d.ellipse((x - r, y - r, x + r, y + r), fill=ink)
            else:
                d.rounded_rectangle((x - r, y, x + r, y + height), radius=r, fill=ink)
        return out
    if key == "lyrics":
        return timed_text(item, track, now, w, ink, options)
    if key == "songTime":
        if not track.duration:
            text = "LIVE" if track.playing else "—  :  —"
        elif style == "remaining":
            text = "−" + clock(track.duration - elapsed)
        else:
            text = clock(elapsed) + "   /   " + clock(track.duration)
        if not track.playing and track.title:
            text = "Ⅱ   " + text
        return time_badge(text, w, ink)
    elif key == "songTitle":
        text = track.title or ("媒体服务未连接" if track.error else "等待播放")
    else:
        text = track.artist or ("未知歌手" if track.title else "打开音乐播放器")
    return caption(
        text,
        w,
        round(w * 0.12),
        key == "songTitle",
        ink,
        now - track.epoch if style == "scroll" else 0,
    )
