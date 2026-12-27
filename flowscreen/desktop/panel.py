import base64
import datetime
import io
import json
import math
import mmap
import os
import secrets
import struct
import threading
import time
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image, ImageDraw, ImageFont

from .. import sensors
from . import (
    layout,
    liveface,
    lyrics,
    materials,
    music,
    music_art,
    scenes,
    videocache,
    wallpaper,
)
from .appearance import RES, WEB, atomic, png, read, store
from .config import CODEX
from .conversion import Conversion, discard
from .multitask import Preview
from .performance import display
from .screen import card

simulator = None
request_exit = None
sender_error = ""


def connected_panel():
    if simulator is not None:
        return None
    try:
        with mmap.mmap(
            -1,
            64 + 480 * 192 * 4,
            tagname=r"Local\Flow480Studio_v2"
            + os.environ.get("FLOWSCREEN_MAP_SUFFIX", ""),
        ) as mem:
            driver, w, h, angle = struct.unpack_from("<4i", mem, 28)
        if driver not in (1, 2) or (w, h) not in ((480, 480), (360, 960)):
            return None
        model = "VK03" if w == 360 else "TX-360" if angle == 90 else "B360-GT"
        return dict(
            driver="WinUSB" if driver == 2 else "MSDisplay",
            model=model,
            width=w,
            height=h,
            rotation=angle,
        )
    except (OSError, ValueError):
        return None


def sleeping():
    if simulator is not None:
        return False
    try:
        with mmap.mmap(
            -1,
            64 + 480 * 192 * 4,
            tagname=r"Local\Flow480Studio_v2"
            + os.environ.get("FLOWSCREEN_MAP_SUFFIX", ""),
            access=mmap.ACCESS_DEFAULT,
        ) as mem:
            return struct.unpack_from("<i", mem, 24)[0] == 1
    except (OSError, ValueError):
        return False


def receipt(with_strip=False):
    if simulator is not None:
        return simulator.receipt(with_strip)
    # Heartbeat is written last by Flow480 after a successful SDK send.
    try:
        with mmap.mmap(
            -1,
            64 + 480 * 192 * 4,
            tagname=r"Local\Flow480Studio_v2"
            + os.environ.get("FLOWSCREEN_MAP_SUFFIX", ""),
            access=mmap.ACCESS_DEFAULT,
        ) as mem:
            for attempt in range(3):
                tick, gen, cpu, gpu = struct.unpack_from("<qqii", mem)
                if tick and 0 <= time.time() + 62135596800 - tick / 10000000 < 4:
                    buf = mem[64:] if with_strip else None
                    if tick == struct.unpack_from("<q", mem)[0]:
                        return (gen, [cpu, gpu], tick // 10000, buf)
                if tick:
                    break
                time.sleep(0.001)
    except (OSError, ValueError):
        pass
    return (None, None, None, None)


BUILTINS = {
    "glass": "玻璃光带",
    "music": "音乐律动",
    "ai": "AI 监控",
    "multi": "AI 多任务",
    "perf": "性能曲线",
    "memory": "内存空间",
    "week": "一周日历",
}
PORT = 17863
WEB_FILES = (
    "index.html",
    "style.css",
    "app.js",
    "wall.js",
    "wall.css",
    "layout.js",
    "sensors.js",
    "layout.css",
    "display.js",
    "display.html",
)


def web_version():
    return str(max((WEB / name).stat().st_mtime_ns for name in WEB_FILES))


CONF = RES / "settings.json"
MEDIA = RES / "media"
vram_limit = None


def memory(vals):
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


def media_path(key):
    if (
        len(key) != 33
        or key[0] != "u"
        or any(x not in "0123456789abcdef" for x in key[1:])
    ):
        raise ValueError("素材无效")
    return MEDIA / (key + ".png")


def render(key, values=None, history=None, ai=None):
    if key == "ai":
        return card(ai or (2, "模型训练与验证", "执行命令", 38, 12, 78, "10:24"))
    if key == "multi":
        from .multitask import example

        return example()
    if key == "week":
        return week()
    if key == "memory":
        return memory(values or (0, 0, 0, 12.4, 0, 6.8))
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
    with Image.open(media_path(key)) as im:
        return im.convert("RGB")


def upload(obj, raw=None):
    if raw is None:
        raw = base64.b64decode(obj["data"], validate=True)
    from PIL import ImageOps

    with Image.open(io.BytesIO(raw)) as im:
        if im.format not in ("PNG", "JPEG", "WEBP") or im.width * im.height > 24000000:
            raise ValueError("请选择 2400 万像素以内的 JPG、PNG 或 WebP")
        layer = ImageOps.exif_transpose(im).convert("RGBA")
        box = (480, 176)
        if obj.get("fit") == "cover":
            layer = ImageOps.fit(layer, box, Image.Resampling.LANCZOS)
        else:
            layer.thumbnail(box, Image.Resampling.LANCZOS)
        canvas = Image.new("RGB", (480, 480), "black")
        canvas.paste(layer, ((480 - layer.width) // 2, 232 - layer.height // 2), layer)
    key = "u" + uuid.uuid4().hex
    MEDIA.mkdir(exist_ok=True)
    atomic(media_path(key).with_suffix(".source"), raw)
    atomic(media_path(key), png(canvas))
    return key


class Controller:
    def __init__(self, initial=None):
        RES.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.conversion = Conversion(self)
        self.picking = threading.Lock()
        self.library = materials.Library(RES)
        self.template_file = RES / "media-templates.json"
        saved = read(self.template_file, {})
        self.templates = (
            {
                k: v
                for k, v in saved.items()
                if isinstance(v, dict)
                and isinstance(v.get("name"), str)
                and isinstance(v.get("style"), dict)
            }
            if isinstance(saved, dict)
            else {}
        )
        self.online = ""
        self.error = ""
        self.revision = 0
        self.live = (None, None)
        self.cfg = read(CONF, {})
        self.custom = {
            k: v
            for k, v in self.cfg.get("custom", {}).items()
            if media_path(k).is_file()
        }
        self.videos = {}
        for key, item in self.cfg.get("videos", {}).items():
            if wallpaper.KEY.fullmatch(key):
                try:
                    self.videos[key] = {
                        "title": str(item["title"])[:32],
                        "options": wallpaper.checked(item["options"]),
                    }
                    if wallpaper.SCENE.fullmatch(key) and item.get("clip"):
                        self.videos[key].update(
                            clip=item["clip"],
                            seconds=wallpaper.duration(item["seconds"]),
                        )
                except (KeyError, TypeError, ValueError):
                    continue
        self.names = {
            **BUILTINS,
            **self.custom,
            **{k: v["title"] for k, v in self.videos.items()},
        }
        self.media_links = {
            a: k
            for a, k in self.cfg.get("mediaLinks", {}).items()
            if k in self.custom or k in self.videos
        }
        # While editing, layouts is the live view. A new controller always
        # starts from the committed settings, never a renderer preview.
        self.layout_edits = {}
        self.layouts = {}
        for key, spec in self.cfg.get("layouts", {}).items():
            if key in self.names:
                try:
                    self.layouts[key] = layout.validate(
                        key, spec, self.videos.keys() | self.custom.keys()
                    )
                except (TypeError, ValueError):
                    pass
        self.layouts.setdefault(
            "music", layout.preset("music", liveface.preset("music"))
        )
        self.lyric_online = self.cfg.get("lyricOnline") is True
        self.lyric_revision = 0
        self.lyric_netease = self.cfg.get("lyricNetease") is True
        self.lyric_priority = self.cfg.get("lyricPriority", "auto")
        if self.lyric_priority not in lyrics.PRIORITIES:
            self.lyric_priority = "auto"
        self.music_auto = self.cfg.get("musicAuto") is True
        self.music_switch = music.Switch()
        if self.cfg.get("musicReturn") in self.names:
            self.cfg["last"] = self.cfg["musicReturn"]
        self.order = list(
            dict.fromkeys(
                k
                for k in self.cfg.get("order", ["glass", "ai", "perf"])
                if k in self.names
            )
        ) or ["glass"]
        self.first = self.cfg.get("first", "glass")
        if self.first not in self.order + ["last"]:
            self.first = self.order[0]
        self.mode = initial or (
            self.cfg.get("last") if self.first == "last" else self.first
        )
        if self.mode not in self.names:
            self.mode = self.order[0]
        self.styles = {k: liveface.resolve(self.cfg, k) for k in self.names}
        self.scenes = scenes.all_scenes(self.styles["multi"], self.cfg.get("scenes"))
        self.generation = self.cfg.get("generation", 0)
        self.token = secrets.token_urlsafe(24)

    def save(self):
        generation = max(time.time_ns() // 1000000, self.generation + 1)
        cfg = dict(
            first=self.first,
            order=self.order,
            last=self.mode,
            musicAuto=self.music_auto,
            musicReturn=self.music_switch.back,
            lyricOnline=self.lyric_online,
            lyricNetease=self.lyric_netease,
            lyricPriority=self.lyric_priority,
            lyricRevision=self.lyric_revision,
            custom=self.custom,
            videos=self.videos,
            styles=self.styles,
            scenes=self.scenes,
            generation=generation,
        )
        if self.media_links:
            cfg["mediaLinks"] = self.media_links
        saved = self.saved_layouts()
        if saved:
            cfg["layouts"] = saved
        if self.mode in self.layout_edits:
            cfg["layoutPreview"] = {self.mode: self.layouts[self.mode]}
        for attempt in range(4):
            try:
                store(CONF, cfg)
                break
            except PermissionError:
                if attempt == 3:
                    raise
                time.sleep(0.015)
        self.generation = generation

    def change(self, new, *, automatic=False):
        if new not in self.names:
            raise ValueError("找不到该页面")
        old = self.mode
        if (
            self.music_auto
            and not automatic
            and (self.music_switch.back or music.reader.track.playing)
        ):
            self.music_switch.manual()
        self.mode = new
        try:
            self.save()
        except Exception:
            self.mode = old
            raise
        self.revision += 1

    def watch_music(self, closed):
        watcher=music.Playback()
        while not closed.wait(0.45):
            with self.lock:
                if not self.music_auto:
                    watcher.close()
                    continue
                try:
                    playing=watcher.playing()
                except (OSError,ValueError):
                    watcher.close()
                    continue
                if playing is None:
                    continue
                dest = self.music_switch.step(
                    self.mode, playing, time.monotonic()
                )
                if dest:
                    try:
                        self.change(
                            dest if dest in self.names else self.order[0],
                            automatic=True,
                        )
                    except OSError:
                        self.error = "音乐切页失败，请检查本机设置目录"

    def step(self, d):
        with self.lock:
            if self.mode in self.order:
                i = (self.order.index(self.mode) + d) % len(self.order)
            else:
                i = 0 if d > 0 else -1
            self.change(self.order[i])

    def state(self):
        with self.lock:
            ack, temps, stamp, _ = receipt()
            spec = layout.active({"layouts": self.layouts}, self.mode)
            if (
                spec
                and any(spec["layers"][k]["on"] for k in music_art.LAYERS)
                and not simulator
                and os.environ.get("FLOWSCREEN_EMBEDDED") != "1"
                and ack is not None
            ):
                # A vendor-SDK renderer runs in another process. The local editor
                # still needs a song identity for safe LRC imports.
                music.reader.get()
            count = (
                (simulator.count if simulator else Preview.count(ack))
                if self.mode == "multi" and ack is not None
                else None
            )
            return dict(
                scenes=self.scenes.copy(),
                sceneDefault=scenes.defaults(self.styles["multi"]),
                taskCount=count,
                uiRev=web_version(),
                musicAuto=self.music_auto,
                musicActive=self.music_switch.back is not None,
                lyricOnline=self.lyric_online,
                lyricNetease=self.lyric_netease,
                lyricPriority=self.lyric_priority,
                lyricOrder=lyrics.provider_order(
                    music.reader.track, self.lyric_netease, self.lyric_priority
                ),
                musicPlayer=music.reader.track.player,
                musicPlaying=music.reader.track.playing,
                lyricStatus=lyrics.library.result[1]
                if music.reader.track.title
                else "等待播放",
                lyricKey=lyrics.song_key(music.reader.track),
                audioUnavailable=music.reader.track.unavailable,
                pages=dict(self.names),
                layouts=self.layouts.copy(),
                layoutEditors={k: v[0] for k, v in self.layout_edits.items()},
                priorLayouts=[
                    k
                    for k, (_, prior) in self.layout_edits.items()
                    if prior and not prior["enabled"]
                ],
                mediaTemplates={key: v["name"] for key, v in self.templates.items()},
                layoutDefaults=layout.editor_defaults(
                    self.mode, self.styles[self.mode], spec
                ),
                aspect={k: layout.aspect(media_path(k)) for k in self.custom},
                videoAspects={
                    k: wallpaper.video_aspects[k]
                    for k in self.videos
                    if k in wallpaper.video_aspects
                },
                legacy=[
                    k
                    for k in self.custom
                    if not media_path(k).with_suffix(".source").is_file()
                ],
                videoCache=videocache.usage()
                if self.layouts.get(self.mode, {}).get("source", self.mode)
                in self.videos
                else None,
                videos={k: v["options"] for k, v in self.videos.items()},
                loops={
                    k: dict(seconds=v.get("seconds", 5), revision=v.get("clip", ""))
                    for k, v in self.videos.items()
                    if wallpaper.SCENE.fullmatch(k)
                },
                conversion=self.conversion.status.copy(),
                order=list(self.order),
                first=self.first,
                mode=self.mode,
                demo=not CODEX and simulator is not None,
                edition="FlowScreen Desktop",
                panel=connected_panel() if ack is not None else None,
                standalone=request_exit is not None,
                online=("simulator" if simulator else "Flow480")
                if ack is not None
                else self.online,
                styles=self.styles.copy(),
                presets={k: liveface.preset(k) for k in self.names},
                generation=self.generation,
                ack=ack,
                temps=temps,
                stamp=stamp,
                sleeping=ack is None and sleeping(),
                error=self.error,
                rev=self.revision,
            )

    def add_image(self, data, raw=None, asset=None):
        title = str(data["title"]).strip()[:16]
        if not title:
            raise ValueError("请填写素材名称")
        if len(self.custom) >= 40:
            raise ValueError("最多保存 40 个自定义素材")
        result = upload(data, raw)
        self.names[result] = self.custom[result] = title
        self.styles[result] = liveface.preset(result)
        # Explicit layouts remain supported for clients with the older import dialog.
        kind = data.get("layout", "plain")
        self.layouts[result] = layout.preset(
            result,
            self.styles[result],
            kind if kind in ("band", "full") else "plain",
            fit="contain" if data.get("fit") == "contain" else "cover",
        )
        if asset:
            self.media_links[asset] = result
        try:
            self.save()
        except Exception:
            for mapping in (self.custom, self.names, self.styles, self.layouts):
                mapping.pop(result, None)
            self.media_links.pop(asset, None)
            file = media_path(result)
            file.unlink(missing_ok=True)
            file.with_suffix(".source").unlink(missing_ok=True)
            raise
        return result

    def add_movie(self, key, title, *, asset=None, **meta):
        if key in self.videos:
            return
        self.videos[key] = {
            "title": title,
            "options": dict(wallpaper.DEFAULT, clock=-1, cpu=-1, gpu=-1),
            **meta,
        }
        self.names[key] = title
        self.styles[key] = liveface.preset(key)
        self.layouts[key] = layout.preset(key, self.styles[key], "plain")
        if asset:
            self.media_links[asset] = key
        try:
            self.save()
        except Exception:
            self.media_links.pop(asset, None)
            self.videos.pop(key)
            self.layouts.pop(key, None)
            self.names.pop(key)
            self.styles.pop(key)
            raise

    def saved_layouts(self):
        saved = self.layouts.copy()
        for key, (_, original) in self.layout_edits.items():
            if original is None:
                saved.pop(key, None)
            else:
                saved[key] = original
        return saved

    def edit_layout(self, data):
        action = data["action"]
        owner = data.get("editor")
        if not isinstance(owner, str) or not 1 <= len(owner) <= 64:
            raise ValueError("请重新打开布局编辑器")
        drafts = self.layout_edits.copy()
        layouts = self.layouts.copy()
        if action == "closeEditor":
            keys = [k for k, (tab, _) in drafts.items() if tab == owner]
            if not keys:
                return
        else:
            keys = [data["id"]]
        for key in keys:
            if key not in self.names:
                raise ValueError("页面不存在")
            if action == "beginLayout":
                if key in drafts:
                    other, original = drafts[key]
                    if data.get("takeOver") != other:
                        raise ValueError("此页正在其他窗口编辑")
                else:
                    original = layouts.get(key)
                    if not original or not original["enabled"]:
                        # Match the currently displayed classic page on first edit.
                        spec = layout.preset(
                            key,
                            self.styles[key],
                            "current",
                            self.videos.get(key, {}).get("options"),
                        )
                        layouts[key] = layout.validate(
                            key, spec, self.videos.keys() | self.custom.keys()
                        )
                drafts[key] = (owner, original)
            else:
                if key not in drafts or drafts[key][0] != owner:
                    raise ValueError("编辑状态已改变，请重新打开布局编辑器")
                _, original = drafts.pop(key)
                if action != "saveLayout":
                    if original is None:
                        del layouts[key]
                    else:
                        layouts[key] = original
        previous = self.layouts, self.layout_edits
        self.layouts, self.layout_edits = layouts, drafts
        try:
            self.save()
        except Exception:
            self.layouts, self.layout_edits = previous
            raise

    def manage_template(self, data):
        templates = self.templates.copy()
        if data["action"] == "deleteTemplate":
            key = data["template"]
            if key not in templates:
                raise ValueError("模板已被移除")
            del templates[key]
        else:
            spec = self.layouts.get(data["id"])
            if (
                not spec
                or not spec["enabled"]
                or not spec["source"]
                or not spec["layers"]["media"]["on"]
            ):
                raise ValueError("请先显示素材图层")
            name = data.get("name")
            if (
                not isinstance(name, str)
                or not name.isprintable()
                or not 1 <= len(name.strip()) <= 24
            ):
                raise ValueError("模板名称需为 1 至 24 个可显示字符")
            name = name.strip()
            if name in ("纯画面", "简约时钟", "双温仪表") or any(
                t["name"].casefold() == name.casefold() for t in templates.values()
            ):
                raise ValueError("此名称已使用，请换一个名称")
            key = uuid.uuid4().hex
            # A reusable style contains no source identifier, path or crop.
            templates[key] = dict(
                name=name,
                style={f: spec[f] for f in ("height", "layers", "order", "background")},
            )
        store(self.template_file, templates)
        self.templates = templates
        return key

    def apply(self, data):
        if data.get("action") == "removeFolder":
            self.library.disconnect(data["id"])
            return dict(**self.state(), result="")
        if data.get("action") in ("pickFolder", "pickVideo", "addMaterial"):
            from .localvideo import choose, pick

            if not self.picking.acquire(blocking=False):
                raise ValueError("请先完成当前的素材选择")
            try:
                if data["action"] == "pickFolder":
                    key = self.library.connect(choose(folder=True))
                elif data["action"] == "addMaterial":
                    key = self.library.add(self, data)
                else:
                    key = pick(self)
                return dict(**self.state(), result=key)
            finally:
                self.picking.release()
        with self.lock:
            action = data["action"]
            result = ""
            if action == "show":
                self.change(data["id"])
            elif action in ("lyricOnline", "lyricNetease", "lyricPriority"):
                if action == "lyricPriority":
                    field, value = "lyric_priority", data.get("priority")
                    if value not in lyrics.PRIORITIES or (
                        value == "netease" and not self.lyric_netease
                    ):
                        raise ValueError("请先允许使用网易云音乐")
                else:
                    field = (
                        "lyric_online" if action == "lyricOnline" else "lyric_netease"
                    )
                    value = data.get("enabled")
                    if type(value) is not bool:
                        raise ValueError("联网选项无效")
                old, previous_priority = getattr(self, field), self.lyric_priority
                setattr(self, field, value)
                if not self.lyric_netease and self.lyric_priority == "netease":
                    self.lyric_priority = "auto"
                try:
                    self.save()
                except OSError:
                    self.lyric_priority = previous_priority
                    setattr(self, field, old)
                    raise
            elif action in ("lyricFile", "lyricRetry"):
                if action == "lyricFile":
                    payload = data.get("content")
                    if not isinstance(payload, str) or len(payload) > 710000:
                        raise ValueError("LRC 不能超过 512 KB")
                    lyrics.upload(
                        music.reader.track,
                        data.get("key"),
                        base64.b64decode(payload, validate=True),
                    )
                lyrics.library.invalidate()
                self.lyric_revision += 1
                self.save()
            elif action == "musicAuto":
                if type(data.get("enabled")) is not bool:
                    raise ValueError("自动切换选项无效")
                back = self.music_switch.back
                self.music_auto = data["enabled"]
                self.music_switch = music.Switch()
                if not self.music_auto and self.mode == "music" and back:
                    self.change(
                        back if back in self.names else self.order[0], automatic=True
                    )
                else:
                    self.save()
            elif action == "playlist":
                items = data["order"]
                first = data["first"]
                if (
                    not items
                    or type(items) is not list
                    or len(set(items)) != len(items)
                    or any(x not in self.names for x in items)
                ):
                    raise ValueError("轮换列表至少保留一页")
                if first not in items + ["last"]:
                    first = items[0]
                self.order = items
                self.first = first
                self.save()
            elif action == "scene":
                key = data["scene"]
                if type(key) is not str or key not in self.scenes:
                    raise ValueError("找不到该场景")
                old = self.scenes[key]
                self.scenes[key] = scenes.checked(data["value"])
                try:
                    self.save()
                except Exception:
                    self.scenes[key] = old
                    raise
            elif action == "appearance":
                k = data["id"]
                if k not in self.names:
                    raise ValueError("找不到该页面")
                old = self.styles[k]
                self.styles[k] = liveface.validate(data["style"])
                try:
                    self.save()
                except Exception:
                    self.styles[k] = old
                    raise
            elif action == "addVideo":
                result = data["id"]
                if result not in self.videos:
                    if wallpaper.SCENE.fullmatch(result):
                        self.conversion.start(result, data.get("seconds", 5))
                    else:
                        if wallpaper.LOCAL.fullmatch(result):
                            raise ValueError("请通过导入按钮选择本地文件")
                        self.add_movie(result, wallpaper.resolve(result)[2][:32])
            elif action == "recordScene":
                result = data["id"]
                if result not in self.videos or not wallpaper.SCENE.fullmatch(result):
                    raise ValueError("找不到已添加的场景")
                self.conversion.start(result, data["seconds"])
            elif action == "cancelConversion":
                if (
                    self.conversion.status.get("busy")
                    and self.conversion.status["id"] == data["id"]
                ):
                    self.conversion.cancel()
            elif action == "video":
                key = data["id"]
                if key not in self.videos:
                    raise ValueError("找不到此视频")
                options = wallpaper.checked(data["options"])
                title = str(data.get("title", self.names[key])).strip()[:32]
                if not title:
                    raise ValueError("请填写名称")
                self.videos[key] = dict(self.videos[key], title=title, options=options)
                self.names[key] = title
                self.save()
            elif action in ("beginLayout", "saveLayout", "cancelLayout", "closeEditor"):
                self.edit_layout(data)
            elif action in ("saveTemplate", "deleteTemplate"):
                if (
                    action == "saveTemplate"
                    and data.get("editor")
                    != self.layout_edits.get(data["id"], (None,))[0]
                ):
                    raise ValueError("编辑状态已改变，请重新打开布局编辑器")
                result = self.manage_template(data)
            elif action == "layout":
                k = data["id"]
                if k not in self.names:
                    raise ValueError("页面不存在")
                if data.get("editor") != self.layout_edits.get(k, (None,))[0]:
                    raise ValueError("编辑状态已改变，请重新打开布局编辑器")
                if data.get("preset") == "prior":
                    prior = self.layout_edits.get(k, (None, None))[1]
                    if not prior or prior["enabled"]:
                        raise ValueError("没有可导入的历史布局")
                    spec = dict(prior, enabled=True)
                elif data.get("preset") == "default":
                    kind = (
                        "plain" if k in self.videos or k in self.custom else "current"
                    )
                    spec = layout.preset(k, liveface.preset(k), kind)
                elif "template" in data:
                    entry = self.templates.get(data["template"])
                    current = self.layouts.get(k)
                    if not entry or not current or not current["source"]:
                        raise ValueError("请选择可用的素材和模板")
                    # Keep the target page's own image/video and framing.
                    spec = dict(current, enabled=True)
                    if "background" in entry["style"]:
                        spec["background"] = entry["style"]["background"]
                    else:
                        spec.pop("background", None)
                    for field in ("height", "order", "layers"):
                        spec[field] = entry["style"][field]
                elif data.get("preset") == "music" and k == "music":
                    spec = layout.preset(k, self.styles[k])
                elif "preset" in data:
                    kind = data["preset"]
                    if kind not in ("current", "band", "full", "plain"):
                        raise ValueError("模板无效")
                    spec = layout.preset(
                        self.layouts.get(k, {}).get("source") or k,
                        self.styles[k],
                        kind,
                        self.videos.get(k, {}).get("options"),
                    )
                    if k in self.layouts:
                        for field in ("fit", "panX", "panY", "zoom", "background"):
                            spec[field] = self.layouts[k][field]
                        for layer in (
                            self.layouts[k]["order"] if kind == "current" else ()
                        ):
                            if layer in music_art.LAYERS:
                                spec["layers"][layer] = self.layouts[k]["layers"][layer]
                            if layer.startswith("sensor_"):
                                spec["order"].append(layer)
                                spec["layers"][layer] = self.layouts[k]["layers"][layer]
                    if kind == "band":
                        spec.update(fit="cover", zoom=max(100, spec["zoom"]))
                else:
                    spec = data["spec"]
                spec = layout.validate(k, spec, self.videos.keys() | self.custom.keys())
                previous = self.layouts
                self.layouts = {**previous, k: spec}
                try:
                    self.save()
                except OSError:
                    self.layouts = previous
                    raise
            elif action == "upload":
                result = self.add_image(data)
            elif action == "remove":
                k = data["id"]
                if (
                    self.conversion.status.get("busy")
                    and self.conversion.status["id"] == k
                ):
                    raise ValueError("请先取消正在进行的转换")
                if (
                    (k not in self.custom and k not in self.videos)
                    or k in self.order
                    or k == self.mode
                ):
                    raise ValueError("请先将素材移出轮换并切换到其他页面")
                if k in self.layout_edits or any(
                    original and original["source"] == k
                    for _, original in self.layout_edits.values()
                ):
                    raise ValueError("请先保存或取消相关页面的布局编辑")
                for page, spec in self.layouts.items():
                    if (
                        page != k
                        and spec["source"] == k
                        and spec["layers"]["media"]["on"]
                    ):
                        raise ValueError(
                            f"请先在「{self.names[page]}」的布局中隐藏或更换此素材"
                        )
                for page, spec in list(self.layouts.items()):
                    if page != k and spec["source"] == k:
                        self.layouts[page] = dict(spec, source="")
                self.names.pop(k)
                self.media_links = {a: v for a, v in self.media_links.items() if v != k}
                self.custom.pop(k, None)
                removed = self.videos.pop(k, None)
                self.layouts.pop(k, None)
                self.styles.pop(k)
                self.save()
                if removed:
                    wallpaper.video_aspects.pop(k, None)
                    videocache.remove(k)
                if wallpaper.SCENE.fullmatch(k):
                    discard(wallpaper.loop_path(k, removed.get("clip", "")))
                    if self.conversion.status.get("id") == k:
                        self.conversion.status = {}
                if wallpaper.LOCAL.fullmatch(k):
                    from .localvideo import forget

                    forget(k)
                if k.startswith("u"):
                    file = media_path(k)
                    if file.exists():
                        file.rename(file.with_suffix(".bak"))
                    source = file.with_suffix(".source")
                    if source.exists():
                        source.rename(file.with_suffix(".source.bak"))
            else:
                raise ValueError("操作无效")
            return dict(**self.state(), result=result)


def serve(ctrl, port=PORT):
    host = "127.0.0.1:" + str(port)
    samples = threading.BoundedSemaphore(2)
    displays = threading.BoundedSemaphore(2)

    class API(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(8)

        def send(self, body, typ="application/json", status=200):
            if typ == "application/json":
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", typ)
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Length", str(len(body)))
            try:
                self.end_headers()
                self.wfile.write(body)
            except (ConnectionError, TimeoutError):
                pass

        def valid(self):
            return (
                self.headers.get("Host") == host
                and self.headers.get("Origin", "http://" + host) == "http://" + host
                and self.headers.get("Sec-Fetch-Site", "none")
                in ("same-origin", "none")
            )

        def external_screen(self, size):
            from .renderer import Renderer, fit_screen

            if self.headers.get("Sec-Fetch-Site") != "same-origin":
                return self.send({}, status=403)
            if min(size) < 120 or max(size) > 2048 or max(size) > 6 * min(size):
                return self.send({}, status=400)
            if not displays.acquire(timeout=1):
                return self.send({}, status=429)
            engine = None
            try:
                engine = Renderer(demo=simulator is not None)
                self.send_response(200)
                self.send_header(
                    "Content-Type", "multipart/x-mixed-replace; boundary=frame"
                )
                self.send_header("Cache-Control", "no-store")
                self.send_header("Cross-Origin-Resource-Policy", "same-origin")
                self.end_headers()
                while not http.closing.is_set():
                    start = time.monotonic()
                    with ctrl.lock:
                        cfg = read(CONF)
                    if not cfg:
                        break
                    key = cfg["last"]
                    spec = layout.active(cfg, key)
                    moving = (
                        layout.animated(spec)
                        if spec
                        else key == "glass" or key in cfg.get("videos", {})
                    )
                    square = engine.compose(cfg, target=size)
                    pic = engine.adapted or fit_screen(square, key, size)
                    data = wallpaper.jpeg(pic)
                    self.wfile.write(
                        b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(data)).encode()
                        + b"\r\n\r\n"
                        + data
                        + b"\r\n"
                    )
                    delay = 1 / 15 if moving else 0.95
                    while (
                        time.monotonic() - start < delay
                        and cfg["generation"] == ctrl.generation
                    ):
                        if http.closing.wait(
                            min(0.08, max(0, start + delay - time.monotonic()))
                        ):
                            return
            except (OSError, ValueError):
                return
            finally:
                displays.release()
                if engine:
                    engine.close()

        def movie(self, key, sample):
            # A gallery preview has its own short-lived decoder. The main view
            # mirrors the active renderer, including widgets, without reopening MP4.
            if (sample and not wallpaper.KEY.fullmatch(key)) or (
                not sample and key not in ctrl.videos and key not in ctrl.layouts
            ):
                return self.send({}, status=404)
            if sample and not samples.acquire(timeout=1):
                return self.send({}, status=429)
            player = None
            try:
                self.send_response(200)
                self.send_header(
                    "Content-Type", "multipart/x-mixed-replace; boundary=frame"
                )
                self.send_header("Cache-Control", "no-store")
                self.send_header("Cross-Origin-Resource-Policy", "same-origin")
                self.end_headers()
                if sample:
                    player = wallpaper.Player(key)
                start = time.monotonic()
                while not http.closing.is_set():
                    if sample:
                        pic = player.image
                        if player.error:
                            pic = wallpaper.message(player.error)
                        elif pic is not None:
                            pic = pic.copy()
                            pic.thumbnail((640, 640))
                    else:
                        if ctrl.mode != key:
                            break
                        gen = ctrl.generation
                        pic = (
                            simulator.fetch(gen)
                            if simulator
                            else Preview.fetch(gen, None)
                        )
                    if pic is None:
                        if time.monotonic() - start < 1:
                            time.sleep(0.05)
                            continue
                        pic = wallpaper.message("等待画面…")
                    else:
                        start = time.monotonic()
                    data = wallpaper.jpeg(pic)
                    self.wfile.write(
                        b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(data)).encode()
                        + b"\r\n\r\n"
                        + data
                        + b"\r\n"
                    )
                    time.sleep(0.085)
            except OSError:
                pass
            finally:
                if sample:
                    if player:
                        player.close()
                    samples.release()

        def do_GET(self):
            if not self.valid() and not (
                self.path == "/"
                and self.headers.get("Host") == host
                and self.headers.get("Sec-Fetch-Mode") == "navigate"
            ):
                return self.send({}, status=403)
            u = urllib.parse.urlparse(self.path)
            p = u.path
            try:
                if p == "/screen.mjpg":
                    q = dict(urllib.parse.parse_qsl(u.query, max_num_fields=3))
                    return self.external_screen((int(q["w"]), int(q["h"])))
                if p == "/api/state":
                    return self.send(dict(**ctrl.state(), token=ctrl.token))
                if p == "/api/sensors":
                    if self.headers.get("X-Flow") != ctrl.token:
                        return self.send({}, status=403)
                    sensors.demand("Picker")
                    snapshot = sensors.snapshot()
                    if u.query == "essential":
                        return self.send(
                            {
                                "rows": sensors.essentials(snapshot.values()),
                                "connected": bool(snapshot),
                            }
                        )
                    return self.send({"rows": list(snapshot.values())})
                if p == "/api/materials":
                    if self.headers.get("X-Flow") != ctrl.token:
                        return self.send({}, status=403)
                    result = ctrl.library.scan()
                    with ctrl.lock:
                        result["links"] = ctrl.media_links.copy()
                    if u.query != "folders":
                        result["installed"] = materials.installed()
                        result["videos"] = (
                            wallpaper.catalog() if result["installed"] else []
                        )
                    return self.send(result)
                if p in ("/material/thumb", "/material/sample"):
                    if self.headers.get("Sec-Fetch-Site") != "same-origin":
                        return self.send({}, status=403)
                    key = dict(urllib.parse.parse_qsl(u.query))["id"]
                    large = p == "/material/sample"
                    if key in ctrl.custom:
                        path = media_path(key)
                        if path.with_suffix(".source").is_file():
                            path = path.with_suffix(".source")
                    else:
                        path = ctrl.library.resolve(key)
                    if large and path.suffix.lower() in wallpaper.FORMATS:
                        with materials.preview_video(path) as temp:
                            return self.movie(temp, True)
                    return self.send(materials.thumbnail(path, large), "image/jpeg")
                if p == "/api/wallpapers":
                    if self.headers.get("X-Flow") != ctrl.token:
                        return self.send({}, status=403)
                    return self.send({"videos": wallpaper.catalog()})
                if p in ("/wall/thumb", "/wall/live", "/wall/sample"):
                    if self.headers.get("Sec-Fetch-Site") != "same-origin":
                        return self.send({}, status=403)
                    key = dict(urllib.parse.parse_qsl(u.query))["id"]
                    if p == "/wall/thumb":
                        return self.send(wallpaper.thumb(key), "image/jpeg")
                    return self.movie(key, p == "/wall/sample")
                if p == "/face":
                    opts = dict(urllib.parse.parse_qsl(u.query))
                    opts["size"] = int(opts["size"])
                    opts["scale"] = int(opts.get("scale", 100))
                    opts.setdefault("digits", "white")
                    opts.pop("v", None)
                    temps = receipt()[1]
                    return self.send(
                        png(
                            liveface.compose(
                                liveface.validate(opts),
                                time.strftime("%H:%M"),
                                temps or (48, 68),
                            )
                        ),
                        "image/png",
                    )
                if p == "/multi.png":
                    from .multitask import Preview, example

                    opts = dict(urllib.parse.parse_qsl(u.query))
                    if "generation" in opts:
                        ack, _, _, band = receipt(True)
                        if (
                            ctrl.mode != "multi"
                            or ack is None
                            or str(ack) != opts["generation"]
                        ):
                            return self.send(b"", "image/png", 204)
                        im = (
                            simulator.fetch(ack)
                            if simulator
                            else Preview.fetch(ack, band)
                        )
                        if im is None:
                            return self.send(b"", "image/png", 204)
                    else:
                        n = int(opts.get("n", "3"))
                        page = int(opts.get("page", "0"))
                        mode = opts.get("event", "normal")
                        if (
                            n not in range(9)
                            or page not in (0, 1)
                            or mode
                            not in (
                                "normal",
                                "answer",
                                "confirm",
                                "approval",
                                "done",
                                "failed",
                                "stopped",
                                "empty",
                                "start",
                                "mixed",
                                "offline",
                                "noquota",
                                "stale",
                            )
                        ):
                            raise ValueError()
                        im = example(ctrl.styles["multi"], n, page, mode, ctrl.scenes)
                    return self.send(png(im), "image/png")
                if p == "/strip":
                    opts = dict(urllib.parse.parse_qsl(u.query))
                    k = opts["id"]
                    if k == "music":
                        return self.send(
                            png(music_art.record(b"", "vinyl", 180)), "image/png"
                        )
                    if k not in ctrl.names:
                        raise ValueError()
                    if "generation" in opts:
                        ack, _, _, buf = receipt(True)
                        if (
                            ack is not None
                            and str(ack) == opts["generation"]
                            and k == ctrl.mode
                            and k != "glass"
                        ):
                            return self.send(
                                png(
                                    Image.frombytes(
                                        "RGB", (480, 192), buf, "raw", "BGRX"
                                    )
                                ),
                                "image/png",
                            )
                        return self.send(b"", "image/png", 204)
                    live = ctrl.live if opts.get("live") == "1" else (None, None)
                    return self.send(
                        png(render(k, *live).crop((0, 144, 480, 336))), "image/png"
                    )
                path = {
                    "/": "index.html",
                    "/display": "display.html",
                    "/display.js": "display.js",
                    "/app.js": "app.js",
                    "/wall.js": "wall.js",
                    "/sensors.js": "sensors.js",
                    "/layout.js": "layout.js",
                    "/layout.css": "layout.css",
                    "/wall.css": "wall.css",
                    "/style.css": "style.css",
                    "/glass.mp4": "glass.mp4",
                    "/logo.svg": "logo.svg",
                }.get(p)
                if path:
                    typ = {
                        "html": "text/html; charset=utf-8",
                        "css": "text/css",
                        "js": "application/javascript",
                        "mp4": "video/mp4",
                        "svg": "image/svg+xml",
                    }[path.split(".")[-1]]
                    body = (WEB / path).read_bytes()
                    if path == "index.html":
                        body = body.replace(
                            b"__FLOW_BUILD__", web_version().encode("ascii")
                        )
                    return self.send(body, typ)
                return self.send({}, status=404)
            except (ValueError, KeyError, TypeError, OSError):
                return self.send({}, status=400)

        def do_POST(self):
            if (
                self.path != "/api/control"
                or not self.valid()
                or self.headers.get("X-Flow") != ctrl.token
            ):
                return self.send({}, status=403)
            try:
                n = int(self.headers.get("Content-Length", 0))
                if n < 1 or n > 11500000:
                    raise ValueError("图片不能超过 8 MB")
                command = json.loads(self.rfile.read(n))
                if command == {"action": "exit"}:
                    if (
                        request_exit is None
                        or self.headers.get("Origin") != "http://" + host
                    ):
                        return self.send({}, status=403)
                    self.send({"exiting": True})
                    request_exit()
                    return
                self.send(ctrl.apply(command))
            except ValueError as e:
                self.send({"error": str(e)}, status=400)
            except Exception as e:
                self.send(
                    {"error": "操作失败，请检查文件或设备连接。" + type(e).__name__},
                    status=400,
                )

    http = ThreadingHTTPServer(("127.0.0.1", port), API)
    http.closing = threading.Event()
    threading.Thread(target=ctrl.watch_music, args=(http.closing,), daemon=True).start()
    host = "127.0.0.1:" + str(http.server_port)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    return http
