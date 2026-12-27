"""Shared face for the browser preview and the direct USB renderer."""

import math
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from .appearance import CLOCKS, DEFAULT, INK, OPTIONS, PALETTES, TEMPS, font

FIELDS = dict(OPTIONS, scale=(90, 100, 110), digits=("white", "ice", "mint", "auto"))


def preset(k):
    return dict(
        DEFAULT,
        dial={"ai": "bar", "perf": "tick"}.get(k, "ring"),
        scale=100,
        digits="white",
    )


def validate(data):
    if (
        not isinstance(data, dict)
        or data.keys() != FIELDS.keys()
        or any(
            type(data[k]) is not type(opts[0]) or data[k] not in opts
            for k, opts in FIELDS.items()
        )
    ):
        raise ValueError("外观参数无效")
    return dict(data)


def resolve(config, k):
    try:
        return validate({**preset(k), **config.get("styles", {}).get(k, {})})
    except (TypeError, ValueError, AttributeError):
        return preset(k)


N = 3


def box(*coords):
    return tuple(round(c * N) for c in coords)


@lru_cache(6)
def clock(name, size, ink, stamp):
    im = Image.new("RGB", (480 * N, 144 * N))
    q = ImageDraw.Draw(im)
    f = font(CLOCKS[name], size * N)
    q.text(box(240 - 2.08 * size, 92 - 0.46 * size), stamp, font=f, fill=INK[ink])
    for dy in (-17, 17):
        y = 92 + dy * size / 100
        r = 5.25 * size / 100
        q.ellipse(
            box(240 - r, y - r, 240 + r, y + r),
            fill="#C8ECFF" if ink == "white" else INK[ink],
        )
    return im.resize((480, 144), Image.Resampling.LANCZOS)


LABEL = ImageFont.truetype("bahnschrift.ttf", 16 * N)


@lru_cache(72)
def gauge(idx, t, name, dial, palette, scale, digits):
    im = Image.new("RGB", (240 * N, 144 * N))
    q = ImageDraw.Draw(im)
    cx = 138 if idx == 0 else 102
    colors = PALETTES[palette]
    c = (
        colors[sum(t > k for k in (50, 59, 66, 74, 81, 89))]
        if len(colors) == 7
        else colors[idx]
    )
    grey = "#30343D"
    fill = max(0, min(100, t))
    linear = dial in ("bar", "steps")
    if linear:
        x = cx - 83
        if dial == "bar":
            q.rounded_rectangle(box(x, 99, x + 166, 107), 4 * N, fill=grey)
            if fill:
                q.rounded_rectangle(box(x, 99, x + 1.66 * fill, 107), 4 * N, fill=c)
        else:
            for i in range(25):
                q.rectangle(
                    box(x + 6.64 * i, 95, x + 6.64 * i + 4.98, 108),
                    fill=c if i < round(fill / 4) else grey,
                )
    else:
        arc = box(cx - 59, 5, cx + 59, 123)
        if dial == "ring":
            q.ellipse(arc, outline=grey, width=5 * N)
            if fill:
                q.arc(arc, -90, fill * 3.6 - 90, fill=c, width=5 * N)
                for deg in (-90, fill * 3.6 - 90):
                    a = math.radians(deg)
                    x, y = cx + 56.5 * math.cos(a), 64 + 56.5 * math.sin(a)
                    q.ellipse(box(x - 2.5, y - 2.5, x + 2.5, y + 2.5), fill=c)
        else:
            for i in range(60):
                a = i * 6 - 90
                q.arc(
                    arc,
                    a,
                    a + 3.78,
                    fill=c if i < round(fill * 0.6) else grey,
                    width=N * 10,
                )
    for j, ch in enumerate(("CPU", "GPU")[idx]):
        q.text(
            box(cx + 17 * (j - 1), 27 if linear else 42),
            ch,
            fill="#CCD2DB",
            anchor="mm",
            font=LABEL,
        )
    y = 65 if linear else 74
    if t < 0:
        for x in (cx - 10, cx + 10):
            q.rounded_rectangle(box(x - 7, y - 2, x + 7, y + 2), N, fill="#B3BDCA")
    else:
        sz = (55 if linear else 43) * scale / 100
        if t >= 100 and not linear:
            sz = min(sz, 36)
        f = font(TEMPS[name], round(sz * N))
        mask = f.getmask(str(t))
        x_min, u, r, b = mask.getbbox() or (0, 0, *mask.size)
        glyph = Image.frombytes("L", mask.size, bytes(mask)).crop((x_min, u, r, b))
        pos = (round(cx * N - glyph.width / 2), round(y * N - glyph.height / 2))
        im.paste(
            c if digits == "auto" else INK[digits],
            (pos[0], pos[1], pos[0] + glyph.width, pos[1] + glyph.height),
            glyph,
        )
    return im.resize((240, 144), Image.Resampling.LANCZOS)


def compose(s, stamp, temps, strip=None):
    im = Image.new("RGB" if strip is not None else "RGBA", (480, 480))
    im.paste(clock(s["clock"], s["size"], s["ink"], stamp), (0, 0))
    if strip is not None:
        im.paste(strip, (0, 144))
    for idx, t in enumerate(temps):
        im.paste(
            gauge(idx, t, s["temp"], s["dial"], s["palette"], s["scale"], s["digits"]),
            (240 * idx, 336),
        )
    return im
