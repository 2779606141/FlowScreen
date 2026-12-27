"""Adaptive 480px AI page. Short progress excerpts and usage for each turn."""

import math
import mmap
import os
import struct
import time
from dataclasses import dataclass, replace
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont

from . import answers, scenes
from .appearance import CLOCKS, INK, font
from .liveface import preset

S = 2
white = "#F5F8FF"
blue = "#9CB1C8"
gray = "#B6C5D4"
mint = "#65E5CE"
gold = "#FFC37B"
red = "#FF918F"
rule = "#202D3B"
labels = {
    "answer": "等你回答",
    "approval": "待审批",
    "confirm": "等你确认",
    "done": "本轮完成",
    "failed": "任务失败",
    "stopped": "已中断",
}
colors = {"run": mint, "done": mint, "failed": red, "stopped": gray}


@dataclass(frozen=True)
class Row:
    title: str
    state: str
    phase: str
    at: float
    tokens: int | None = None
    notes: tuple = ()
    answer: str = ""

    @property
    def color(self):
        return colors.get(self.state, gold)

    @property
    def label(self):
        return labels.get(self.state, self.phase) or "处理中"


def tokens(n):
    if n is None:
        return "—"
    if n < 1000:
        return str(n)
    if n < 999950:
        return f"{n / 1000:.1f}K"
    return f"{n / 1000000:.2f}M"


def collect(state, now):
    waiting = []
    running = []
    recent = []
    inbox = getattr(state, "unread_answers", {})
    for tid, t in state.cache.items():
        title = state.names[tid]
        usage = t.stats.tokens
        notes = tuple(reversed(t.stats.notes))
        # Keep a task in exactly one section, even with several open requests.
        requests = [
            (at, kind)
            for kind, at in t.alerts.waiting.values()
            if 0 <= now - at < 86400
        ]
        if requests:
            at, kind = min(requests)
            waiting.append(Row(title, kind, "", at, usage, notes))
        elif t.on and t.began is not None and now - t.last < 1200:
            phase = t.phase if now - t.last <= 150 else "等待更新"
            running.append(Row(title, "run", phase, t.began, usage, notes))
        elif t.alerts.done:
            kind, at = t.alerts.done
            if 0 <= now - at < 86400:
                seen = bool(
                    t.finished_turn and state.read_turns.get(tid) == t.finished_turn
                )
                if kind == "done":
                    # A publication may lag the local completion. Do not count it twice.
                    if seen or (tid, t.finished_turn) in inbox or at < answers.SINCE:
                        continue
                    recent.append(
                        (Row(title, kind, "", at, usage, notes, t.answer), False)
                    )
                else:
                    recent.append((Row(title, kind, "", at, usage, notes), seen))
    for rows in (waiting, running):
        rows.sort(key=lambda r: (r.at, r.title))
    recent.sort(key=lambda pair: pair[0].at, reverse=True)
    # Only transient notices use the recent slots. Published replies paginate separately.
    if not (waiting or running):
        recent = recent[:3]
    recent = [row for row, seen in recent if not seen]
    recent.extend(
        Row(title, "done", "", at, usage, answer=answer)
        for title, at, usage, answer in inbox.values()
    )
    recent.sort(key=lambda r: r.at, reverse=True)
    pct = stamp = None
    if state.quota and state.quota[2] > now:
        at, pct, _ = state.quota
        stamp = time.strftime(
            "%H:%M" if now - at < 86400 else "%m/%d", time.localtime(at)
        )
    return waiting, running, recent, pct, stamp


def paginate(waiting, running, turn):
    if len(waiting) + len(running) <= 6:
        return waiting + running, 1, 1
    # Maintain space for running jobs even when six or more need attention.
    slots = min(len(waiting), 5 if running else 6)
    nw = math.ceil(len(waiting) / max(1, slots))
    nr = math.ceil(len(running) / max(1, 6 - slots))
    n = max(nw, nr)
    i = turn % n
    w = (i % max(1, nw)) * slots
    r = (i % max(1, nr)) * (6 - slots)
    return waiting[w : w + slots] + running[r : r + 6 - slots], i + 1, n


def elapsed(seconds):
    n = max(0, int(seconds))
    if n >= 3600:
        return f"{n // 3600}h{n // 60 % 60:02d}"
    return f"{n // 60:02d}:{n % 60:02d}"


def pt(*args):
    return tuple(round(a * S) for a in args)


@lru_cache(24)
def typeface(kind, sz, w):
    if kind == "c":
        try:
            face = ImageFont.truetype("NotoSansSC-VF.ttf", sz * S)
            face.set_variation_by_axes([w])
            return face
        except (OSError, ValueError):
            return ImageFont.truetype(
                "msyh" + ("bd" if w > 550 else "") + ".ttc", sz * S
            )
    if kind == "n":
        return ImageFont.truetype("bahnschrift.ttf", sz * S)
    return font(CLOCKS[kind], sz * S)


class Canvas:
    def __init__(self, style, now):
        self.image = Image.new("RGB", pt(480, 480), "#020508")
        self.draw = ImageDraw.Draw(self.image)
        self.style = {**scenes.defaults(style), **style}
        self.attention = {"amber": gold, "rose": "#FF8CA6", "sky": "#89CFFF"}[
            self.style["accent"]
        ]
        self.now = now

    def text(self, x, y, s, sz, col=white, weight=500, align="l", kind="c", limit=450):
        a = typeface(kind, sz, weight)
        x_min, t, r, b = a.getbbox(s)
        if r - x_min > limit * S:
            tail = s[-2:] if limit >= 135 and len(s) > 5 else ""
            if tail:
                s = s[:-2]
            while s and a.getlength(s + "…" + tail) > limit * S:
                s = s[:-1]
            s += "…" + tail
            x_min, t, r, b = a.getbbox(s)
        left = round(x * S - {"l": x_min, "m": (x_min + r) / 2, "r": r}[align])
        top = round(y * S - (t + b) / 2)
        self.draw.text((left, top), s, font=a, fill=col)

    def num(self, x, y, s, sz, col=white):
        self.text(x, y, s, sz, col, align="r", kind="n", limit=86)

    def box(self, x, y, w, h, col, rad=0):
        self.draw.rounded_rectangle(
            pt(x, y, x + w, y + h), radius=round(rad * S), fill=col
        )

    def line(self, x, y, x1, y1, col=rule, w=1):
        self.draw.line(pt(x, y, x1, y1), fill=col, width=round(w * S))

    def circle(self, x, y, r, col, w=0):
        self.draw.ellipse(
            pt(x - r, y - r, x + r, y + r),
            fill=col if not w else None,
            outline=col if w else None,
            width=round(w * S),
        )

    def clock(self, x, y, size):
        if not self.style.get("native", True):
            return
        size = round(size * self.style["size"] / 100)
        col = INK[self.style["ink"]]
        hh, mm = time.strftime("%H %M", time.localtime(self.now)).split()
        for s, dx in [(hh, -0.18), (mm, 0.18)]:
            self.text(
                x + dx * size,
                y,
                s,
                size,
                col,
                align="r" if dx < 0 else "l",
                kind=self.style["clock"],
            )
        for v in (-1, 1):
            self.circle(
                x,
                y + v * 0.17 * size,
                0.051 * size,
                "#BAEBFF" if col == "#FFFFFF" else col,
            )

    def flag(self, x, y, k, col):
        if k == "done":
            self.circle(x, y, 10, col, 1.8)
            self.draw.line(
                pt(x - 5, y, x - 1, y + 4, x + 5, y - 4),
                fill=col,
                width=4,
                joint="curve",
            )
        elif k == "run":
            for i, h in enumerate([7, 17, 12, 6]):
                self.box(x - 8 + i * 4.5, y - h / 2, 2.7, h, col, 1.3)
        elif k == "stopped":
            self.box(x - 7, y - 7, 14, 14, col, 2)
        else:
            self.circle(x, y, 11, col)
            self.box(x - 1.4, y - 6, 2.8, 8, "#2D1D0B", 1.3)
            self.circle(x, y + 5, 1.6, "#2D1D0B")

    def quota(self, pct, compact=False, answer=False):
        label = "—" if pct is None else str(pct) + "%"
        low = pct is not None and pct < 20
        col = gold if low else white
        if compact:
            y = 31 if answer else 46
            self.text(316, y, "本周剩余", 16, gray)
            self.num(448, y, label, 22, col)
            x, y, width, h = 316, y + 20, 132, 6
        else:
            self.line(30, 405, 450, 405)
            self.text(31, 436, "本周剩余", 18, gray)
            self.num(448, 436, label, 26, col)
            x, y, width, h = 124, 431, 240, 10
        self.box(x, y, width, h, "#263544", h / 2)
        if pct:
            fill = width * pct / 100
            self.box(x, y, fill, h, gold if low else mint, min(h, fill) / 2)

    def legend(self, y, w, r, page, total):
        if total > 1:
            self.text(30, y, f"{page} / {total}", 19, white, kind="n")
        else:
            for i, ch in enumerate("CODEX"):
                self.text(30 + 14 * i, y, ch, 16, mint, kind="n")
        self.line(111, y - 7, 111, y + 7, "#394756")
        self.text(129, y, f"{r} 项运行" if r + w else "当前空闲", 17, gray)
        if w:
            self.text(225, y, f"{w} 项待处理", 17, self.attention)
        if w + r and self.style["tokens"]:
            self.text(449, y, "本轮 Token", 16, blue, align="r")
        if 1 < w + r and self.style["duration"] and not w:
            self.text(
                342 if self.style["tokens"] else 449, y, "时长", 16, blue, align="r"
            )

    def excerpt(self, s, x, y, width, sz, color, lines=1, weight=500):
        a = typeface("c", sz, weight)
        s = s.strip()
        for i in range(lines):
            if not s:
                break
            cut = len(s)
            if a.getlength(s) > width * S:
                lo, hi = 1, len(s)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if a.getlength(s[:mid] + "…") <= width * S:
                        lo = mid
                    else:
                        hi = mid - 1
                cut = lo
                stop = max(s.rfind(ch, 0, cut) for ch in "。！？；")
                if stop >= cut * 0.55:
                    cut = stop + 1
                elif i < lines - 1:
                    preferred = max(s.rfind(ch, 0, cut) for ch in "，、： ")
                    if preferred >= cut * 0.55:
                        cut = preferred + 1
                    while cut > 1 and s[cut : cut + 1] in (
                        "，",
                        "。",
                        "！",
                        "？",
                        "、",
                        "；",
                        "：",
                    ):
                        cut -= 1
                    if cut < len(s) and s[cut].isascii() and s[cut].isalnum():
                        split = cut
                        while (
                            split > 0
                            and s[split - 1].isascii()
                            and s[split - 1].isalnum()
                        ):
                            split -= 1
                        if split > 0:
                            cut = split
            segment = s[:cut].strip()
            if cut < len(s) and i == lines - 1 and segment[-1:] not in "。！？；":
                segment += "…"
            self.text(x, y + i * (sz + 7), segment, sz, color, weight)
            s = s[cut:].lstrip()

    def compact_row(self, row, y, dense):
        run = row.state == "run"
        y -= 10
        if run:
            self.circle(40, y, 3.7, mint)
        else:
            self.flag(40, y, "wait", self.attention)
        self.text(61, y, row.title, 19 if dense else 21, white, 600, limit=194)
        if self.style["duration"]:
            self.num(
                337 if self.style["tokens"] else 449,
                y,
                elapsed(self.now - row.at),
                16,
                blue,
            )
        if self.style["tokens"]:
            self.num(449, y, tokens(row.tokens), 20, white)
        if run and row.notes:
            self.excerpt(row.notes[0][1], 61, y + 23, 383, 16 if dense else 17, gray)
        else:
            self.text(
                61,
                y + 23,
                row.label if run else row.label + " · 请回 Codex 处理",
                16,
                (row.color if run else self.attention),
            )

    def single(self, row, notice):
        run = row.state == "run"
        y = 148 if notice else 133
        if run:
            self.circle(39, y, 4, mint)
        else:
            self.flag(41, y, "wait", self.attention)
        self.text(62, y, row.title, 23, white, 630, limit=282)
        if self.style["duration"]:
            self.num(448, y, elapsed(self.now - row.at), 22, gray)
        self.text(
            32,
            y + 36,
            ("运行中" if row.label == "汇报进展" else row.label)
            if run
            else row.label + " · 请回 Codex 处理",
            17,
            (row.color if run else self.attention),
            limit=196,
        )
        if self.style["tokens"]:
            self.text(335, y + 36, "本轮 Token", 16, blue, align="r")
            self.num(448, y + 36, tokens(row.tokens), 23, white)
        self.line(30, y + 57, 450, y + 57)
        if not row.notes:
            if run and not self.style["notes"]:
                self.text(240, 281, "当前状态", 16, blue, align="m")
                self.text(240, 328, row.label, 28, mint, align="m")
            else:
                self.text(
                    240,
                    295,
                    "等待首条进展" if run else "请回 Codex 处理",
                    22,
                    blue,
                    align="m",
                )
            return
        count = len(row.notes)
        y0 = y + 88
        stride = 61 if count == 3 else 87
        if count > 1:
            self.line(110, y0, 110, y0 + stride * (count - 1), "#364755", 1.5)
        for j, (at, txt) in enumerate(row.notes):
            yy = y0 + j * stride
            self.circle(110, yy, 8, "#020508")
            self.circle(110, yy, 4.5 if j == 0 else 3.5, mint if j == 0 else blue)
            if j == 0 and 0 <= self.now - at < 60:
                self.text(
                    93, yy, str(int(self.now - at)) + " 秒前", 16, mint, align="r"
                )
            else:
                self.num(
                    92,
                    yy,
                    time.strftime("%H:%M", time.localtime(at)),
                    18,
                    mint if j == 0 else blue,
                )
            lines = 4 if count == 1 else (3 if count == 2 else 2)
            self.excerpt(
                txt,
                130,
                yy,
                316,
                21 if j == 0 else 18,
                white if j == 0 else gray,
                lines,
                560 if j == 0 else 480,
            )

    def detail(self, row, y, wide=False):
        run = row.state == "run"
        if run:
            self.circle(39, y, 4, mint)
        else:
            self.flag(41, y, "wait", self.attention)
        self.text(62, y, row.title, 22, white, 630, limit=215)
        if self.style["tokens"]:
            self.num(448, y, tokens(row.tokens), 22, white)
        if self.style["duration"]:
            self.num(
                344 if self.style["tokens"] else 448,
                y,
                elapsed(self.now - row.at),
                18,
                blue,
            )
        if not run:
            self.text(33, y + 35, row.label + " · 请回 Codex 处理", 19, self.attention)
        elif row.notes:
            self.excerpt(row.notes[0][1], 33, y + 32, 413, 19, gray, 2 if wide else 1)
        else:
            self.text(33, y + 34, row.label, 18, mint)

    def idle(self, recent, turn):
        if not recent:
            self.text(240, 268, "等待下一项任务", 24, gray, align="m")
            return
        slots = self.style["recent"]
        pages = math.ceil(len(recent) / slots)
        page = turn % pages
        items = recent[page * slots : (page + 1) * slots]
        count = len(items)
        heading = f"未读结果  {len(recent)}"
        if pages > 1:
            heading += f"     {page + 1} / {pages}"
        self.text(31, 166, heading, 16, blue)
        self.text(
            449,
            166,
            "本轮 Token" if self.style["tokens"] else "结束时间",
            16,
            blue,
            align="r",
        )
        stride = 106 if count == 2 else 70
        for j, row in enumerate(items):
            y = (217 if count == 1 else 203) + stride * j
            self.flag(42, y, row.state, row.color)
            self.text(65, y, row.title, 23 if count == 1 else 20, white, 610, limit=277)
            self.num(
                448,
                y,
                tokens(row.tokens)
                if self.style["tokens"]
                else time.strftime("%H:%M", time.localtime(row.at)),
                20,
                gray,
            )
            if row.state == "done":
                size, lines = {1: (21, 5), 2: (18, 2), 3: (17, 1)}[count]
                self.excerpt(
                    row.answer or "请在 Codex 查看完整回答",
                    32,
                    y + (42 if count == 1 else 30),
                    415,
                    size,
                    gray,
                    lines,
                )
            else:
                self.text(32, y + 30, row.label, 18, row.color)
            if j + 1 < count:
                self.line(31, y + stride - 21, 449, y + stride - 21)

    def render(self, waiting, running, recent, pct, stamp, turn=0, offline=False):
        rows, page, total = paginate(waiting, running, turn)
        n = len(waiting) + len(running)
        dense = n >= 5
        rows = [replace(r, notes=r.notes[: self.style["notes"]]) for r in rows]
        recent = [r for r in recent if self.style.get(r.state, True)]
        if not n and not self.style["recent"]:
            recent = []
        notice = (
            [
                r
                for r in recent
                if r.state == "done" or self.now - r.at < self.style["banner"]
            ]
            if n
            else []
        )
        index = int(self.now // self.style["period"]) % len(notice) if notice else 0
        item = notice[index] if notice else None
        answer = item and item.state == "done"
        if dense and self.style["quota"]:
            self.clock(
                147, 40 if answer else (54 if notice else 63), 55 if answer else 59
            )
            self.line(
                296, 20 if answer else 29, 296, 61 if answer else 83, "#26333E", 1.5
            )
        elif answer:
            self.clock(240, 40, 65)
        else:
            self.clock(240, 53 if notice else 62, 76 if notice else 88)
        if self.style["quota"]:
            self.quota(pct, dense, answer)
        if answer:
            self.flag(42, 85, "done", mint)
            self.text(64, 85, "未读回答", 17, mint)
            self.text(
                147,
                85,
                item.title,
                18,
                white,
                600,
                limit=234 if len(notice) > 1 else 300,
            )
            if len(notice) > 1:
                self.num(448, 85, f"{index + 1}/{len(notice)}", 17, blue)
            self.excerpt(
                item.answer or "请在 Codex 查看完整回答", 31, 112, 417, 18, gray
            )
        elif notice:
            self.flag(43, 107, item.state, item.color)
            self.text(66, 107, item.label, 17, item.color)
            self.text(155, 107, item.title, 17, white, limit=293)
        if offline:
            self.text(240, 249, "暂时读不到任务状态", 23, gray, align="m")
            self.text(240, 294, "正在重试", 18, blue, align="m")
        else:
            if n != 1:
                self.legend(
                    141 if notice else 129, len(waiting), len(running), page, total
                )
            if n == 0:
                self.idle(recent, turn)
            elif n == 1:
                self.single(rows[0], bool(notice))
            elif n <= 3:
                for i, row in enumerate(rows):
                    y = 188 + i * 120 if n == 2 else 180 + i * 83
                    self.detail(row, y, n == 2)
                    if i + 1 < len(rows):
                        self.line(
                            30,
                            y + (74 if n == 2 else 56),
                            450,
                            y + (74 if n == 2 else 56),
                        )
            else:
                for i, row in enumerate(rows):
                    y = 181 + i * 50 if dense else 197 + i * 59
                    self.compact_row(row, y, dense)
                    if i + 1 < len(rows):
                        self.line(
                            30,
                            y + (25 if dense else 29),
                            450,
                            y + (25 if dense else 29),
                        )
        return self.image.resize((480, 480), Image.Resampling.LANCZOS)


class Dashboard:
    def __init__(self):
        self.window = None
        self.start = 0
        self.error = None

    def frame(self, state, style, profiles=None, native=True):
        self.count = -1
        now = time.time()
        try:
            state.sample()
            data = collect(state, time.time())
            self.count = len(data[0]) + len(data[1])
            layout = scenes.resolve(style, profiles, self.count)
            canvas = Canvas(dict(layout, native=native), now)
            key = tuple((r.at, r.state) for r in (data[0] + data[1] or data[2]))
            if self.window != key:
                self.start = time.monotonic()
                self.window = key
            pic = canvas.render(
                *data, turn=int((time.monotonic() - self.start) // layout["period"])
            )
            self.error = None
            return pic
        except Exception as e:
            self.count = -1
            self.error = type(e).__name__
            return Canvas(dict(style, native=native), now).render(
                [], [], [], None, None, offline=True
            )


class Preview:
    # Keep pixels in memory only. Match the middle band to the existing USB receipt.
    tag = r"Local\Flow480.MultiPreview.v2" + os.environ.get("FLOWSCREEN_MAP_SUFFIX", "")
    size = 20 + 480 * 480 * 3

    def __init__(self):
        self.mem = None

    def publish(self, im, gen, count=-1):
        try:
            if self.mem is None:
                self.mem = mmap.mmap(-1, self.size, tagname=self.tag)
            self.mem[:16] = bytes(16)
            self.mem[20:] = im.tobytes()
            self.mem[16:20] = struct.pack("<i", count)
            self.mem[:16] = struct.pack("<qq", gen, time.time_ns())
        except (ValueError, OSError):
            pass

    def close(self):
        if self.mem is not None:
            self.mem.close()
            self.mem = None

    @classmethod
    def count(cls, ack):
        try:
            with mmap.mmap(-1, cls.size, tagname=cls.tag) as mem:
                gen, stamp, count = struct.unpack_from("<qqi", mem)
                if (
                    gen == ack
                    and 0 <= time.time_ns() - stamp < 4_000_000_000
                    and 0 <= count <= 16
                ):
                    return count
        except (ValueError, OSError):
            pass
        return None

    @classmethod
    def fetch(cls, ack, band):
        try:
            with mmap.mmap(-1, cls.size, tagname=cls.tag) as mem:
                header = mem[:16]
                gen, stamp = struct.unpack("<qq", header)
                if gen != ack or not 0 <= time.time_ns() - stamp < 4_000_000_000:
                    return None
                im = Image.frombytes("RGB", (480, 480), mem[20:])
                if mem[:16] != header:
                    return None
                if band is not None and Image.frombytes(
                    "RGB", (480, 192), band, "raw", "BGRX"
                ) != im.crop((0, 144, 480, 336)):
                    return None
                return im
        except (ValueError, OSError):
            return None


def example(style=None, n=3, turn=0, event="normal", profiles=None, native=True):
    # Synthetic rows only for the web preview. Never written to the live state.
    now = time.time()
    layout = scenes.resolve(style or preset("multi"), profiles, n)
    names = [
        "水冷屏控制台",
        "行业数据比对",
        "训练计划同步",
        "报告排版",
        "历史行情回放",
        "数据归档",
        "显示参数验证",
        "周报整理",
    ]
    texts = [
        "四页切换正常，预览校验通过。",
        "已核对三家公司的数据来源。",
        "训练计划已更新。",
        "报告格式已检查。",
        "已完成第一轮历史回放。",
        "正在整理本月数据。",
        "正在检查屏幕方向。",
        "已收集本周任务记录。",
    ]
    phases = ["更新文件", "检索资料", "执行命令", "处理中"]
    run = []
    for i in range(n):
        notes = (
            (now - 20, texts[i]),
            (now - 76, "已接入每轮独立的 Token 统计。"),
            (now - 170, "保留原有的页面与快捷键。"),
        )
        if event == "start":
            notes = ()
        if event == "stale":
            notes = ((now - 260, texts[i]),)
        run.append(
            Row(
                names[i],
                "run",
                "等待更新" if event == "stale" else phases[i % 4],
                now - (1360 - i * 132),
                None
                if event == "start"
                else (1247380, 89540, 4140, 231190, 75911, 11840, 34700, 92000)[i],
                notes,
            )
        )
    waiting = []
    if event in ("answer", "confirm", "approval") and run:
        waiting.append(replace(run.pop(0), state=event, at=now - 67))
    recent = []
    if event in ("mixed", "done", "failed", "stopped"):
        samples = [
            (
                "报告复核",
                "已核对全部 12 张表格，修正了两处重复统计。报告和图表已同步更新，去年同期的数据保持不变。",
            ),
            ("目录整理", "已归档 28 份文件，保留了原始目录。"),
            ("数据检查", "有两行缺少日期，已标出并暂不计入。"),
        ]
        for i, (title, answer) in enumerate(
            samples if event == "mixed" else samples[:1]
        ):
            kind = "done" if event == "mixed" else event
            recent.append(
                Row(
                    title,
                    kind,
                    "",
                    now - 6 - i * 115,
                    (138432, 7824, 31700)[i],
                    answer=answer if kind == "done" else "",
                )
            )
    return Canvas(dict(layout, native=native), now).render(
        waiting,
        run,
        recent,
        None if event == "noquota" else 72,
        None
        if event == "noquota"
        else time.strftime("%H:%M", time.localtime(now - 134)),
        turn,
        event == "offline",
    )
