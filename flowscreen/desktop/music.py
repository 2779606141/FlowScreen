"""On-demand, non-elevated media session and output spectrum reader."""

import base64
import io
import json
import mmap
import os
import struct
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, replace
from pathlib import Path

from PIL import Image, ImageOps

from .config import HOST


@dataclass(frozen=True)
class Track:
    title: str = ""
    artist: str = ""
    album: str = ""
    player: str = ""
    playing: bool = False
    music: bool = False
    duration: float = 0
    position: float = 0
    rate: float = 1
    stamp: float = 0
    epoch: float = 0
    angle: float = 0
    art: bytes = b""
    bands: tuple = (0,) * 32
    error: bool = False
    unavailable: bool = False

    def elapsed(self, now):
        return max(0, now - self.stamp) if self.playing else 0

    def progress(self, now):
        return min(self.duration, max(0, self.position + self.elapsed(now) * self.rate))

    def rotation(self, now):
        return (self.angle + self.elapsed(now) * 12) % 360


def is_music(row):
    if not row.get("title") or row.get("type") == "Video":
        return False
    if row.get("type") == "Music" or row.get("player") in ("qq", "netease"):
        return True
    # Some dedicated players never set the optional playback type. A browser
    # with an unspecified type is too ambiguous to take over the hardware.
    source = row.get("source", "").lower()
    return any(
        x in source
        for x in (
            "cloudmusic",
            "qqmusic",
            "spotify",
            "kugou",
            "kuwo",
            "applemusic",
            "foobar2000",
            "musicbee",
            "aimp",
        )
    )


def thumbnail(data):
    if not data:
        return b""
    try:
        with Image.open(io.BytesIO(base64.b64decode(data, validate=True))) as img:
            if img.width * img.height > 16000000:
                return b""
            img.thumbnail((512, 512))
            return ImageOps.fit(img.convert("RGB"), (320, 320)).tobytes()
    except (ValueError, OSError, Image.DecompressionBombError, SyntaxError):
        return b""


def update(old, row, now):
    if "bands" in row:
        return replace(
            old, bands=tuple(row["bands"]), unavailable=row.get("unavailable", False)
        )
    if row.get("idle"):
        return Track(
            stamp=now,
            bands=old.bands,
            unavailable=old.unavailable,
            error=row.get("error", False),
        )
    new = row["replace"] or (old.title, old.artist) != (row["title"], row["artist"])
    art = b"" if new else old.art
    if row["cover"] is not None:
        art = thumbnail(row["cover"])
    return replace(
        old,
        title=row["title"][:400],
        artist=row["artist"][:400],
        album=row.get("album", "")[:400],
        player=row.get("player", ""),
        playing=row["playing"],
        music=is_music(row),
        duration=max(0, row["duration"]),
        position=row["position"],
        rate=row["rate"],
        stamp=now,
        epoch=now if new else old.epoch,
        angle=0 if new else old.rotation(now),
        art=art,
        error=False,
    )


class Reader:
    def __init__(self):
        self.lock = threading.Lock()
        self.worker = None
        self.until = [0.0, 0.0, 0.0]
        self.track = Track()
        self.retry = 0.0

    def get(self, mode=0):
        # 0 only watches playback, 1 also needs artwork, 2 needs the FFT.
        now = time.monotonic()
        with self.lock:
            self.until[mode] = now + 1.6
            if now >= self.retry and (not self.worker or not self.worker.is_alive()):
                self.worker = threading.Thread(target=self.run, daemon=True)
                self.worker.start()
            result = self.track
        return (
            result if not result.stamp or now - result.stamp < 6 else Track(error=True)
        )

    def consume(self, p):
        try:
            for line in p.stdout:
                if len(line) > 12000000:
                    break
                self.track = update(self.track, json.loads(line), time.monotonic())
        except (OSError, ValueError, KeyError, TypeError):
            pass

    def run(self):
        bundled = Path(sys.executable).parent / "native/FlowMusic.exe"
        exe = bundled if bundled.is_file() else HOST / "FlowMusic.exe"
        try:
            if not exe.is_file():
                raise FileNotFoundError()
            with subprocess.Popen(
                [str(exe)],
                cwd=exe.parent,
                creationflags=subprocess.CREATE_NO_WINDOW,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            ) as p:
                thread = threading.Thread(target=self.consume, args=(p,), daemon=True)
                thread.start()
                last = -1
                start = time.monotonic()
                try:
                    while True:
                        now = time.monotonic()
                        with self.lock:
                            mode = max(
                                (i for i, t in enumerate(self.until) if t > now),
                                default=-1,
                            )
                        if mode < 0:
                            break
                        if (
                            not thread.is_alive()
                            or now - max(start, self.track.stamp) > 10
                        ):
                            raise OSError("Media helper stopped responding")
                        if mode != last:
                            p.stdin.write((b"watch\n", b"cover\n", b"bands\n")[mode])
                            p.stdin.flush()
                            last = mode
                        time.sleep(0.15)
                finally:
                    try:
                        p.stdin.close()
                        p.wait(timeout=2)
                    except (OSError, subprocess.TimeoutExpired):
                        p.kill()
                    thread.join(1)
            self.track = Track()
        except OSError:
            self.track = Track(error=True)
            self.retry = time.monotonic() + 5
        finally:
            from . import music_art

            music_art.release()


reader = Reader()


class Playback:
    """Ask the Windows tray to watch SMTC without keeping FlowMusic alive."""

    def __init__(self):
        self.view = None

    def playing(self):
        name = os.environ.get("FLOWSCREEN_PLAYBACK")
        if name and os.name == "nt":
            if self.view is None:
                self.view = mmap.mmap(-1, 16, tagname=name)
            now = time.time_ns() // 1000000 + 11644473600000
            struct.pack_into("<q", self.view, 0, now)
            status = struct.unpack_from("<q", self.view, 8)[0]
            if abs(now - abs(status)) > 4000:
                return None
            return status > 0
        # Source-only and legacy launchers have no tray bridge.
        track = reader.get()
        if not track.stamp and not track.error:
            return None
        return track.playing and track.music

    def close(self):
        if self.view is not None:
            self.view.close()
            self.view = None


class Switch:
    """Own a page only until playback ends or the user chooses another page."""

    def __init__(self):
        self.back = None
        self.blocked = False
        self.paused = None

    def manual(self):
        self.back = None
        self.blocked = True
        self.paused = None

    def step(self, mode, playing, now):
        if playing:
            self.paused = None
            if not self.blocked and self.back is None and mode != "music":
                self.back = mode
                return "music"
        else:
            if self.paused is None:
                self.paused = now
            if now - self.paused >= 4:
                back = self.back
                self.back = None
                self.blocked = False
                if mode == "music":
                    return back
        return None
