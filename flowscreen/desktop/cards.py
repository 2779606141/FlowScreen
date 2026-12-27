"""Built-in card drawing for both real frames and dashboard thumbnails."""

import datetime
import math

from PIL import Image, ImageDraw, ImageFont

from .appearance import WEB
from .performance import display
from .screen import card


def memory(vals, vram_limit):
    import ctypes as ct

    total = (ct.c_ulonglong * 8)()
    total[0] = 64
    limit = (
        total[1] / 2**30
        if ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(total))
        else 0
    )
    im = Image.new("RGB", (480, 480), "black")
    d = ImageDraw.Draw(im)

    def f(sz):
        return ImageFont.truetype("bahnschrift.ttf", sz)

    for y, label, v, mx, col in [
        (177, "RAM", vals[3], round(limit), "#66E9BE"),
        (268, "VRAM", vals[5], vram_limit, "#87AEFF"),
    ]:
        d.text((28, y), label, font=f(22), fill=col, anchor="lm")
        d.text(
            (451, y),
            ("--" if v is None else f"{v:.1f}") + (f" / {mx} GB" if mx else " GB"),
            font=f(24),
            fill="white",
            anchor="rm",
        )
        for i in range(42):
            x = 30 + 10 * i
            d.rounded_rectangle(
                (x, y + 26, x + 6, y + 45),
                1,
                fill=col if mx and i < round((v or 0) * 42 / mx) else "#292D39",
            )
    return im


def week():
    today = datetime.date.today()
    start = today - datetime.timedelta(days=today.weekday())
    im = Image.new("RGB", (480, 480), "black")
    q = ImageDraw.Draw(im)

    def f(sz):
        return ImageFont.truetype("bahnschrift.ttf", sz)

    q.text(
        (240, 170),
        today.strftime("%Y    /    %m    /    %d"),
        font=f(27),
        fill="#D6E1EE",
        anchor="mm",
    )
    for i, k in enumerate(("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")):
        day = start + datetime.timedelta(days=i)
        x = 54 + i * 62
        on = day == today
        if on:
            q.rounded_rectangle((x - 27, 210, x + 27, 311), 12, fill="#ADEDD8")
        q.text(
            (x, 236), k, font=f(17), fill="#192530" if on else "#9BAAB8", anchor="mm"
        )
        q.text(
            (x, 277),
            str(day.day).zfill(2),
            font=f(29),
            fill="#111820" if on else "white",
            anchor="mm",
        )
    return im


def render(key, values=None, history=None, ai=None, *, vram_limit=None):
    if key == "ai":
        return card(ai or (2, "模型训练与验证", "执行命令", 38, 12, 78, "10:24"))
    if key == "multi":
        from .multitask import example

        return example()
    if key == "week":
        return week()
    if key == "memory":
        return memory(values or (0, 0, 0, 12.4, 0, 6.8), vram_limit)
    if key == "perf":
        if values is None:
            history = [
                (
                    round(
                        26
                        + 10 * math.sin(i * 0.4)
                        + 7 * math.cos(i * 0.8)
                        + 24 * (i in (9, 11, 27))
                    ),
                    round(
                        17
                        + 65 / (1 + math.exp(-0.75 * (i - 29)))
                        + 7 * math.sin(i * 0.5)
                        + 4 * math.cos(i * 2)
                    ),
                )
                for i in range(61)
            ]
            values = (*history[-1], 5.2, 12.4, 246, 9.6)
        return display(history or [(None, None)], values)
    if key == "glass":
        return Image.open(WEB / "still.png").convert("RGB")
    raise ValueError("未知卡片")
