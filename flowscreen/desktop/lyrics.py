"""Timed text for the current media session. No audio decoding or recording."""

import bisect
import hashlib
import json
import re
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from functools import lru_cache

from . import lyric_sources as sources
from .appearance import atomic, store
from .config import DATA

ROOT = DATA / "lyrics"
LIMIT = 512 * 1024
STAMP = re.compile(r"\[(\d{1,3}):([0-5]\d)(?:[.:](\d{1,3}))?\]")
OFFSET = re.compile(r"\[offset:\s*([+-]?\d{1,7})\s*\]", re.I)
WORD = re.compile(r"<\d{1,3}:\d\d(?:\.\d{1,3})?>")


@dataclass(frozen=True)
class Lines:
    times: tuple = ()
    text: tuple = ()

    def locate(self, seconds):
        return bisect.bisect_right(self.times, seconds) - 1


def parse(text):
    if not isinstance(text, str) or len(text) > LIMIT:
        raise ValueError("LRC 文件太大或格式错误")
    if "\n" not in text and r"\n[" in text:
        text = text.replace(r"\n[", "\n[")
    tag = OFFSET.search(text)
    shift = int(tag[1]) / 1000 if tag else 0
    items = {}
    for line in text.splitlines():
        stamps = list(STAMP.finditer(line))
        if not stamps:
            continue
        value = " ".join(WORD.sub("", line[stamps[-1].end() :]).split())[:400]
        for m in stamps:
            stamp = (
                int(m[1]) * 60
                + int(m[2])
                + int((m[3] or "").ljust(3, "0")) / 1000
                - shift
            )
            if stamp not in items or not items[stamp]:
                items[stamp] = value
            if len(items) > 5000:
                raise ValueError("LRC 时间戳过多")
    if not any(items.values()):
        raise ValueError("需要带有 [分:秒.毫秒] 时间戳的 LRC 歌词")
    times = tuple(sorted(items))
    return Lines(times, tuple(items[t] for t in times))


def song_key(track):
    return identity(track.title, track.artist, round(track.duration))


@lru_cache(12)
def identity(title, artist, duration):
    if not title:
        return ""
    name = "\0".join(
        (title.strip().casefold(), artist.strip().casefold(), str(duration))
    )
    return hashlib.sha256(name.encode("utf-8", errors="replace")).hexdigest()[:32]


def upload(track, key, raw):
    if not key or key != song_key(track):
        raise ValueError("已切歌，请为当前歌曲重新导入")
    if track.duration <= 0:
        raise ValueError("播放器未提供有效时间轴")
    if len(raw) > LIMIT:
        raise ValueError("LRC 不能超过 512 KB")
    try:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16")
        else:
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeError:
                text = raw.decode("gb18030")
    except UnicodeError as e:
        raise ValueError("无法解码，请保存为 UTF-8 格式的 LRC") from e
    parse(text)
    ROOT.mkdir(parents=True, exist_ok=True)
    atomic(ROOT / (key + ".lrc"), text.encode("utf8"))


PRIORITIES = ("auto", "qq", "netease")


def provider_order(track, netease, priority):
    player = track.player if priority == "auto" else priority
    if player == "netease" and netease:
        return (sources.NET, sources.LRC)
    order = (sources.QQ, sources.LRC) if player == "qq" else (sources.LRC,)
    return order + ((sources.NET,) if netease else ())


@lru_cache(64)
def cache_key(key, album, first):
    # Keep existing QQ and LRCLIB caches, isolate NetEase-first results.
    return identity(key, album, {sources.QQ: 1, sources.NET: 2}.get(first, 0))


def cached(key):
    file = ROOT / "matched" / (key + ".json")
    try:
        stat = file.stat()
        if stat.st_size > 2 * LIMIT or time.time() - stat.st_mtime > 30 * 86400:
            return None
        row = json.loads(file.read_bytes())
        label = row["source"]
        if label not in (sources.QQ, sources.LRC, sources.NET) or row["id"] != key:
            return None
        lines = parse(row["lrc"])
        return lines, label + " · 缓存"
    except (ValueError, OSError, TypeError, KeyError, RecursionError):
        return None


def remember(key, lines, source):
    root = ROOT / "matched"
    try:
        root.mkdir(parents=True, exist_ok=True)
        timed = []
        for timestamp, value in zip(lines.times, lines.text):
            minute, rest = divmod(max(0, round(timestamp * 1000)), 60000)
            second, ms = divmod(rest, 1000)
            timed.append(f"[{minute:02d}:{second:02d}.{ms:03d}]{value}")
        text = "\n".join(timed)
        if len(text.encode("utf-8")) > LIMIT:
            return
        store(root / (key + ".json"), dict(id=key, source=source, lrc=text))
        entries = sorted(
            (f.stat().st_mtime, f)
            for f in root.glob("*.json")
            if re.fullmatch(r"[a-f0-9]{32}\.json", f.name)
        )
        for stamp, f in entries[:-256]:
            f.unlink(missing_ok=True)
    except OSError:
        pass  # A full or locked cache must not suppress valid live lyrics.


def fetch(song, providers, active):
    found, status = sources.lookup(song, providers, parse, active)
    return found or Lines(), status


class Library:
    """Read at most once per stable track and discard superseded requests."""

    def __init__(self):
        self.lock = threading.Lock()
        self.cache = OrderedDict()
        self.active = None
        self.rev = 0
        self.started = 0
        self.worker = None
        self.bypass = None
        self.result = (Lines(), "等待播放")

    def release(self):
        with self.lock:
            self.rev += 1
            self.active = None
            self.cache.clear()
            self.result = (Lines(), "等待播放")
            identity.cache_clear()
            cache_key.cache_clear()

    def invalidate(self):
        with self.lock:
            self.rev += 1
            self.bypass = self.active[1] if self.active else None
            self.cache.clear()

    def get(self, track, online, revision=0, netease=False, priority="auto"):
        key = song_key(track)
        if not key or track.duration <= 0:
            with self.lock:
                self.active = None
                self.result = (Lines(), "等待播放" if not key else "播放器未提供时间轴")
                return self.result
        order = provider_order(track, netease, priority)
        providers = ()
        if online and track.music and track.artist and 1 <= track.duration <= 3600:
            providers = order
        now = time.monotonic()
        with self.lock:
            disk = cache_key(key, track.album, order[0])
            token = (key, disk, providers, self.rev, revision)
            if self.active != token:
                if self.active and self.active[4] != revision:
                    self.bypass = disk
                self.active = token
                self.started = now
                self.result = (Lines(), "正在匹配…")
            if token in self.cache:
                until, result = self.cache[token]
                if until > now:
                    self.result = result
                    self.cache.move_to_end(token)
                    return result
                del self.cache[token]
            if (not self.worker or not self.worker.is_alive()) and (
                not providers or now - self.started > 0.45
            ):
                song = sources.Song(
                    track.title, track.artist, track.duration, track.album
                )
                self.worker = threading.Thread(
                    target=self.lookup,
                    args=(token, song, self.bypass == disk),
                    daemon=True,
                )
                self.bypass = None
                self.worker.start()
            return self.result

    def lookup(self, token, song, bypass):
        key, disk, providers, rev, _ = token

        def active():
            with self.lock:
                return self.rev == rev and self.active == token

        local = ROOT / (key + ".lrc")
        try:
            if local.is_file():
                result = parse(local.read_text(encoding="utf-8-sig")), "本地 LRC"
            else:
                result = None if bypass and providers else cached(disk)
                if not result:
                    if providers:
                        result = fetch(song, providers, active)
                        if result[0].times and active():
                            remember(disk, *result)
                        elif bypass and active() and result[1] == "版本不确定，已隐藏":
                            # An explicit recheck supersedes the previous auto-match.
                            try:
                                (ROOT / "matched" / (disk + ".json")).unlink(
                                    missing_ok=True
                                )
                            except OSError:
                                pass
                    else:
                        result = Lines(), "未导入本地歌词"
        except sources.Cancelled:
            return
        except (OSError, ValueError):
            result = Lines(), "本地歌词读取失败"
        with self.lock:
            if self.rev != rev or self.active != token:
                return
            ttl = (
                3600 if result[0].times else 60 if result[1] == "联网查询失败" else 300
            )
            self.cache[token] = (time.monotonic() + ttl, result)
            self.result = result
            while len(self.cache) > 12:
                self.cache.popitem(last=False)


library = Library()
