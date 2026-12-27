import os
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

MINT = (102, 236, 183)
ICE = (124, 174, 255)


@lru_cache(12)
def font(size):
    return ImageFont.truetype(
        os.path.join(os.environ["SystemRoot"], "Fonts", "bahnschrift.ttf"), size * 2
    )


def display(history, values):
    im = Image.new("RGB", (960, 960), "black")
    q = ImageDraw.Draw(im)

    def label(x, y, t, size, color, anchor="lm"):
        q.text((2 * x, 2 * y), t, font=font(size), anchor=anchor, fill=color)

    top, base = 300, 488
    for y in [top, top + 47, top + 94, top + 141, base]:
        q.line(
            (54, y, 906, y),
            fill=(29, 34, 43) if y in (top, base, top + 94) else (15, 19, 26),
            width=2,
        )
    traces = []
    for index, col in ((1, ICE), (0, MINT)):
        lines = []
        line = []
        for i, row in enumerate(history):
            v = row[index]
            if v is None:
                if line:
                    lines.append(line)
                    line = []
            else:
                line.append(
                    (
                        900 - round((len(history) - 1 - i) * 14.1),
                        base - round((base - top) * v / 100),
                    )
                )
        if line:
            lines.append(line)
        mask = Image.new("L", (960, base - top + 1))
        mq = ImageDraw.Draw(mask)
        for ln in lines:
            if len(ln) > 1:
                mq.polygon(
                    [(ln[0][0], base - top)]
                    + [(x, y - top) for x, y in ln]
                    + [(ln[-1][0], base - top)],
                    fill=255,
                )
        from PIL import ImageChops

        fade = Image.new("L", (1, base - top + 1))
        fade.putdata(
            [int(12 + 63 * (1 - y / (base - top))) for y in range(base - top + 1)]
        )
        shade = ImageChops.multiply(mask, fade.resize(mask.size))
        im.paste(col, (0, top, 960, base + 1), shade)
        traces.append((lines, col, history[-1][index]))
    for lines, col, v in traces:
        for ln in lines:
            if len(ln) > 1:
                q.line(ln, fill=col, width=5, joint="curve")
        if lines and v is not None:
            x, y = lines[-1][-1]
            if history[-1][0] == history[-1][1] and col == ICE:
                x += 8
            q.ellipse((x - 8, y - 8, x + 8, y + 8), fill=col)
    cpu, gpu, ghz, ram, power, vram = values

    def num(v, fmt):
        return "--" if v is None else format(v, fmt)

    for y, key, col, pct, val, unit, mem, kind in [
        (274, "CPU", MINT, cpu, num(ghz, ".1f"), "GHz", ram, "RAM"),
        (311, "GPU", ICE, gpu, num(power, ".0f"), "W", vram, "VRAM"),
    ]:
        label(28, y, key, 22, col)
        label(160, y, num(pct, ".0f") + "%", 27, col, "rm")
        label(232, y, val, 22, (241, 245, 251), "rm")
        label(239, y + 1, unit, 16, (173, 188, 203))
        label(345, y + 1, kind, 16, (173, 188, 203), "rm")
        label(421, y, num(mem, ".1f"), 22, (241, 245, 251), "rm")
        label(428, y + 1, "GB", 16, (173, 188, 203))
    q.line((56, 586, 904, 586), fill=(30, 36, 46), width=2)
    return im.resize((480, 480), Image.Resampling.LANCZOS)
