"""Look up timed text by metadata. Never request media streams or player credentials."""

import base64
import ctypes
import html
import json
import math
import os
import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from functools import lru_cache

QQ = "QQ 音乐"
LRC = "LRCLIB"
NET = "网易云音乐"
MAX_REPLY = 1024 * 1024
SEP = re.compile(r"\s*(?:[,，、;/；&＆|]|\b(?:featuring|feat|ft)\b\.?)\s*", re.I)
# Strip only decorative labels. Keep live, remix, language, cover, instrumental
# and other recording-specific qualifiers in the comparison.
DECO = re.compile(
    r"\s*[\[(【]\s*(?:HQ|SQ|Hi-?Res|无损(?:音质)?|高品质|高清音质|Official (?:Audio|Music Video)|(?:电影|电视剧|影视剧|动画|网剧)?《[^》]+》(?:片头曲|片尾曲|主题曲|插曲))\s*[\])】]\s*$",
    re.I,
)
FEATURE = re.compile(
    r"\s*[\[(]\s*(?:feat\.?|ft\.?|featuring)\s+([^\])]+)[\])]\s*$", re.I
)
SPECIAL = re.compile(
    r"\b(?:live|remix|instrumental|acoustic|karaoke|demo|unplugged|cover|remaster(?:ed)?)\b|现场|演唱会|伴奏|纯音乐|翻唱|重制|混音|加速版|降调|升调|慢速版|粤语版|国语版|英语版|中文版|日语版",
    re.I,
)


class Ambiguous(Exception):
    pass


class Cancelled(Exception):
    pass


@dataclass(frozen=True)
class Song:
    title: str
    artist: str
    duration: float
    album: str = ""
    id: int = 0
    mid: str = ""


@lru_cache(512)
def chinese(text, traditional=False):
    if os.name != "nt" or not text:
        return text
    buf = ctypes.create_unicode_buffer(len(text) * 3 + 4)
    flag = 0x04000000 if traditional else 0x02000000
    n = ctypes.windll.kernel32.LCMapStringW(0x0804, flag, text, -1, buf, len(buf))
    mapped = buf.value if n else text
    return (
        mapped
        if traditional
        else mapped.replace("後", "后").replace("裡", "里").replace("於", "于")
    )


def clean(text):
    return unicodedata.normalize("NFKC", html.unescape(text or "")).strip()


def folded(text):
    return "".join(c for c in chinese(clean(text)).casefold() if c.isalnum())


def split_title(name):
    title = DECO.sub("", clean(name)).strip()
    match = FEATURE.search(title)
    return (title[: match.start()].strip(), match[1]) if match else (title, "")


def signature(song):
    title, guest = split_title(song.title)
    artist = clean(song.artist) + "/" + guest
    artists = tuple(sorted(set(filter(None, map(folded, SEP.split(artist))))))
    return folded(title), artists, folded(song.album)


def select(target, records):
    name, artists, album = signature(target)
    if not name or not artists:
        return None
    matches = {}
    for row in records:
        if not row.id or not 0 < row.duration <= 3600:
            continue
        delta = abs(target.duration - row.duration)
        if delta > 3:
            continue
        other, people, release = signature(row)
        if artists != people or name != other:
            continue
        same_album = bool(album and release == album)
        if not same_album:
            if delta > 2:
                continue
            if SPECIAL.search(chinese(target.album)) or SPECIAL.search(
                chinese(row.album)
            ):
                continue
        matches[row.id] = (same_album, row)
    # A specific album can resolve duplicates. A fractional difference in
    # track length cannot reliably distinguish two versions of the same song.
    best = [row for exact, row in matches.values() if exact] or [
        row for _, row in matches.values()
    ]
    if len(best) > 1:
        raise Ambiguous()
    return best[0] if best else None


def request(url, params):
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "FlowScreen/0.19.0 (https://github.com/2779606141/FlowScreen)",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=4) as resp:
        raw = resp.read(MAX_REPLY + 1)
    if len(raw) > MAX_REPLY:
        raise ValueError("response too large")
    return json.loads(raw)


def search(provider, title, artist):
    query = (title + " " + artist).strip()
    if provider == QQ:
        data = request(
            "https://c.y.qq.com/soso/fcgi-bin/client_search_cp",
            dict(w=query, p=1, n=18, format="json"),
        )
        for item in data["data"]["song"]["list"]:
            for row in (item, *(item.get("grp") or [])):
                if not isinstance(row, dict) or not row.get("songid"):
                    continue
                yield Song(
                    row["songname"],
                    "/".join(x["name"] for x in row["singer"]),
                    float(row["interval"]),
                    row.get("albumname") or "",
                    int(row["songid"]),
                    row.get("songmid") or "",
                )
    elif provider == LRC:
        params = {"track_name": title}
        if artist:
            params["artist_name"] = artist
        for row in request("https://lrclib.net/api/v2/search", params):
            if row.get("duration") is None:
                continue
            yield Song(
                row["trackName"],
                row["artistName"],
                float(row["duration"]),
                row.get("albumName") or "",
                int(row["id"]),
            )
    elif provider == NET:
        result = request(
            "https://music.163.com/api/search/get/web", dict(s=query, type=1, limit=18)
        )["result"]
        for row in result.get("songs", []):
            yield Song(
                row["name"],
                "/".join(x["name"] for x in row["artists"]),
                float(row["duration"]) / 1000,
                row["album"].get("name") or "",
                int(row["id"]),
            )


def read_text(provider, record):
    if provider == QQ:
        payload = {
            "req_1": {
                "module": "music.musichallSong.PlayLyricInfo",
                "method": "GetPlayLyricInfo",
                "param": {
                    "songID": record.id,
                    "songMID": record.mid,
                    "crypt": 0,
                    "qrc": 0,
                    "roma": 0,
                    "trans": 0,
                },
            }
        }
        reply = request(
            "https://u.y.qq.com/cgi-bin/musicu.fcg",
            {"data": json.dumps(payload, separators=(",", ":"))},
        )
        row = reply["req_1"]["data"]
        if row.get("crypt") != 0 or int(row.get("songID", 0)) != record.id:
            return ""
        # The API transports plain UTF-8 LRC in Base64. Do not open QRC files.
        return base64.b64decode(row.get("lyric") or "", validate=True).decode(
            "utf-8-sig"
        )
    if provider == LRC:
        row = request("https://lrclib.net/api/get/" + str(record.id), {})
        if row.get("id") != record.id or row.get("instrumental"):
            return ""
        return row.get("syncedLyrics") or ""
    if provider == NET:
        row = request("https://music.163.com/api/song/lyric", dict(id=record.id, lv=1))
        if row.get("nolyric") or row.get("uncollected"):
            return ""
        return (row.get("lrc") or {}).get("lyric") or ""
    return ""


def queries(song):
    title, _ = split_title(song.title)
    lead = SEP.split(clean(song.artist))[0]
    variants = [
        (clean(song.title), clean(song.artist)),
        (chinese(title), chinese(lead)),
    ]
    if chinese(title, True) != chinese(title):
        variants.append((chinese(title, True), chinese(lead, True)))
    if len(folded(title)) >= 3:
        variants.append((title, ""))
    return list(dict.fromkeys(variants))[:3]


def lookup(song, providers, parse, active):
    if not math.isfinite(song.duration) or not 1 <= song.duration <= 3600:
        return None, "无有效时长"
    errors = False
    for provider in providers:
        for title, artist in queries(song):
            if not active():
                raise Cancelled()
            try:
                chosen = select(song, search(provider, title, artist))
                if chosen is None:
                    continue
                if not active():
                    raise Cancelled()
                text = read_text(provider, chosen)
                if not text:
                    break
                lines = parse(text)
                if lines.times[-1] > song.duration + 3 or not any(
                    0 <= t < song.duration and s
                    for t, s in zip(lines.times, lines.text)
                ):
                    break
                return lines, provider
            except Ambiguous:
                return None, "版本不确定，已隐藏"
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    continue
                errors = True
                break
            except (
                ValueError,
                TypeError,
                KeyError,
                AttributeError,
                RecursionError,
                OverflowError,
                OSError,
            ):
                errors = True
                break
    return None, "联网查询失败" if errors else "未找到可靠的同步歌词"
