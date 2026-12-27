"""Dashboard state, page lifecycle and integration with the native sender."""

import base64
import io
import os
import secrets
import threading
import time
import uuid

from PIL import Image

from . import (
    commands,
    device_status,
    layout,
    liveface,
    lyrics,
    materials,
    music,
    music_art,
    scenes,
    server,
    settings,
    videocache,
    wallpaper,
)
from .appearance import RES, atomic, png, read
from .catalog import LABELS, MUSIC, PRESETS
from .catalog import PAGES as BUILTINS
from .config import CODEX
from .conversion import Conversion
from .multitask import Preview

simulator = None
request_exit = None
sender_error = ""


def connected_panel():
    return None if simulator is not None else device_status.connected_panel()


def sleeping():
    return False if simulator is not None else device_status.sleeping()


def receipt(with_strip=False):
    if simulator is not None:
        return simulator.receipt(with_strip)
    return device_status.receipt(with_strip)


PORT = 17863
CONF = RES / "settings.json"
MEDIA = RES / "media"


def media_path(key):
    if (
        len(key) != 33
        or key[0] != "u"
        or any(x not in "0123456789abcdef" for x in key[1:])
    ):
        raise ValueError("素材无效")
    return MEDIA / (key + ".png")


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
        settings.save(self, CONF)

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
        watcher = music.Playback()
        while not closed.wait(0.45):
            with self.lock:
                if not self.music_auto:
                    watcher.close()
                    continue
                try:
                    playing = watcher.playing()
                except (OSError, ValueError):
                    watcher.close()
                    continue
                if playing is None:
                    continue
                dest = self.music_switch.step(self.mode, playing, time.monotonic())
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
                uiRev=server.web_version(),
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
                layoutPresets=PRESETS,
                layerLabels=LABELS,
                musicLayers=list(MUSIC),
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
            kind if kind in PRESETS else "plain",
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

    media_path = staticmethod(media_path)

    def apply(self, data):
        return commands.dispatch(self, data)


def serve(ctrl, port=PORT):
    return server.serve(ctrl, port)
