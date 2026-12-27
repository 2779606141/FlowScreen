"""All coordinates below use a logical 480-unit short edge."""

from functools import lru_cache
from math import cos, pi, sin

from PIL import Image, ImageDraw, ImageFont

WHITE = "#f0f5fc"
MUTED = "#98acc4"
TRACK = "#263448"
ICE = "#8eacff"
BG = "#050a12"


@lru_cache(64)
def font(size, bold):
    for name in (
        ("bahnschrift.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf")
        if bold
        else ("segoeui.ttf", "DejaVuSans.ttf", "Arial.ttf")
    ):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size=size)


def shown(v, suffix=""):
    return "--" if v is None else f"{v:.0f}{suffix}"


class Face:
    def __init__(self, profile, accent):
        self.profile = profile
        self.accent = accent
        scale = 2 if max(profile.size) <= 800 else 1
        self.image = Image.new("RGB", tuple(n * scale for n in profile.size), BG)
        self.draw = ImageDraw.Draw(self.image)
        self.unit = min(self.image.size) / 480 * (1 - profile.inset / 50)
        self.w, self.h = [n * 480 / min(profile.size) for n in profile.size]
        self.mx, self.my = self.w / 2, self.h / 2
        self.round = profile.shape == "round"
        self.wide = self.w >= 635
        self.tall = self.h >= 635

    def finish(self):
        if self.image.size == self.profile.size:
            return self.image
        return self.image.resize(self.profile.size, Image.Resampling.LANCZOS)

    def pt(self, x, y):
        return (
            round((x - self.mx) * self.unit + self.image.width / 2),
            round((y - self.my) * self.unit + self.image.height / 2),
        )

    def label(self, x, y, text, size, color=WHITE, bold=False, width=None):
        f = font(round(self.unit * size), bold)
        if width and f.getlength(text) > width * self.unit:
            f = font(
                max(1, int(self.unit * size * width * self.unit / f.getlength(text))),
                bold,
            )
        left, t, r, b = f.getbbox(text)
        px, py = self.pt(x, y)
        self.draw.text(
            (round(px - (left + r) / 2), round(py - (t + b) / 2)),
            text,
            font=f,
            fill=color,
        )

    def path(self, points, color, width=2):
        self.draw.line(
            [self.pt(x, y) for x, y in points],
            fill=color,
            width=max(1, round(self.unit * width)),
            joint="curve",
        )

    def bar(self, x, y, w, value, color):
        for fraction, col in ((1, TRACK), ((value or 0) / 100, color)):
            if fraction <= 0:
                continue
            self.draw.rounded_rectangle(
                [self.pt(x, y - 4), self.pt(x + w * min(1, fraction), y + 4)],
                radius=self.unit * 4,
                fill=col,
            )

    def gauge(self, x, y, name, value, dial, r=65):
        ink = (
            MUTED
            if value is None
            else (
                "#ff817e" if value >= 80 else "#ffc274" if value >= 65 else self.accent
            )
        )
        fill = min(100, max(0, value or 0))
        if dial == "bar":
            self.bar(x - r, y + r * 0.71, 2 * r, fill, ink)
        else:
            rect = [self.pt(x - r, y - r), self.pt(x + r, y + r)]
            if dial == "ticks":
                for i in range(60):
                    self.draw.arc(
                        rect,
                        i * 6 - 90,
                        i * 6 - 86,
                        ink if i < round(fill * 0.6) else TRACK,
                        max(1, round(9 * self.unit)),
                    )
            else:
                stroke = max(1, round(5 * self.unit))
                self.draw.ellipse(rect, outline=TRACK, width=stroke)
                if fill:
                    self.draw.arc(rect, -90, fill * 3.6 - 90, ink, stroke)
        self.label(x, y - r * 0.32, name, 16, MUTED, True)
        self.label(x, y + r * 0.22, shown(value), r * 0.68, bold=True, width=r * 1.43)

    def wave(self, x, y, w, h, t):
        for i in range(15):
            points = []
            for j in range(141):
                a = j / 140
                dy = (
                    sin(a * pi * 2 + t * 0.8 + i * 0.07) * 0.31
                    + cos(6 * a - t * 0.51) * 0.12
                )
                dy += 0.012 * i * sin(a * pi * 3 + t * 0.4)
                points.append((x + a * w, y + dy * h))
            shade = (25 + i * 4, 55 + i * 9, 103 + i * 10)
            self.path(points, self.accent if i == 14 else shade, 1.8 if i == 14 else 1)

    def graph(self, x, y, w, h, snap):
        for i in range(4):
            self.path([(x, y + i * h / 3), (x + w, y + i * h / 3)], "#182538", 1)
        for idx, color in ((1, ICE), (0, self.accent)):
            points = []
            for i, pair in enumerate(snap.history):
                val = pair[idx]
                if val is None:
                    if len(points) > 1:
                        self.path(points, color, 2.6)
                    points = []
                else:
                    points.append(
                        (
                            x + w * (61 - len(snap.history) + i) / 60,
                            y + (100 - val) * h / 100,
                        )
                    )
            if len(points) > 1:
                self.path(points, color, 2.6)
            if points:
                u, v = points[-1]
                self.draw.ellipse(
                    [self.pt(u - 4, v - 4), self.pt(u + 4, v + 4)], fill=color
                )


def dashboard(p, s, accent, dial, performance=False):
    f = Face(p, accent)
    v = s.values
    x = f.w * 0.24 if f.wide else f.mx
    y = 135 if f.wide else 100 if f.round else f.h * 0.177
    f.label(x, y, s.stamp, 86 if f.round else 110, bold=True, width=min(395, x * 1.72))
    if f.wide:
        gx, gy, gw, gh = f.w * 0.48, 215, f.w * 0.46, 175
        cy = 321
        dx = min(110, x * 0.44)
    else:
        gw = 412 if not f.round else 364
        gh = min(210, f.h * (0.118 if f.round else 0.17))
        gx = f.mx - gw / 2
        gy = f.h * 0.48 - gh * 0.5
        cy = f.h * 0.78 if not f.round else 350
        dx = 97 if f.round else 106
    if performance:
        f.graph(gx, gy, gw, gh, s)
        for j, key in enumerate(("cpu", "gpu")):
            f.label(
                gx + gw * (0.25 + 0.5 * j),
                gy - 29,
                key.upper() + "   " + shown(v.get(key), "%"),
                22,
                ICE if j else accent,
                True,
            )
        if f.wide or f.tall:
            ram = v.get("ram")
            f.label(
                gx + gw / 2,
                gy + gh + 44,
                "RAM  "
                + ("--" if ram is None else f"{ram:.1f} GB")
                + "     GPU  "
                + shown(v.get("watts"), " W"),
                20,
                MUTED,
            )
    else:
        f.wave(gx, gy + gh / 2, gw, gh * 1.27, s.seconds)
    for j, key in enumerate(("cpu", "gpu")):
        f.gauge(
            x + dx * (2 * j - 1),
            cy,
            key.upper(),
            v.get(key + "_temp"),
            dial,
            56 if f.round else min(73, dx * 0.79),
        )
    return f.finish()


def performance(p, s, accent, dial):
    return dashboard(p, s, accent, dial, True)


def activity(p, s, accent, dial):
    f = Face(p, accent)
    x = f.w * 0.25 if f.wide else f.mx
    f.label(
        x, 209 if f.wide else f.h * 0.205, s.stamp, 95, WHITE, True, min(x * 1.66, 372)
    )
    f.label(x, 286 if f.wide else f.h * 0.352, "C O D E X", 17, accent, True)
    x = f.w * 0.73 if f.wide else f.mx
    y = 165 if f.wide else f.h * 0.528
    for i, key in enumerate(("active", "waiting")):
        center = x + (-85 if not i else 85)
        f.label(center, y, shown(s.values.get(key)), 62, WHITE, True, 130)
        f.label(center, y + 58, "RUNNING" if not i else "WAITING", 17, MUTED, True)
    y = 301 if f.wide else f.h * 0.77
    pct = s.values.get("weekly")
    f.label(x - 46, y, "WEEK LEFT", 18, MUTED, True)
    f.label(x + 70, y, shown(pct, "%"), 24, WHITE, True)
    f.bar(x - 115, y + 31, 230, pct, accent if pct is None or pct >= 20 else "#ffbb78")
    return f.finish()


THEMES = {"glass": dashboard, "performance": performance, "activity": activity}
