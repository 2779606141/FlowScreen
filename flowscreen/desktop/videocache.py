"""Bounded, persistent JPEG loops for the desktop player. No audio or overlays."""

import hashlib
import io
import json
import os
import re
import shutil
import struct
import threading
import time
import zlib
from contextlib import contextmanager
from functools import lru_cache

from PIL import Image

from .config import DATA

ROOT = DATA / "video-cache"
LIMIT = 1024**3
BLOCK = 1024**2
RESERVE = 128 * BLOCK
MAGIC = b"FSCVID01"
HEADER = struct.Struct("<8s32sQQ")
RECORD = struct.Struct("<QII")
OWNED = re.compile(r"(?:vs?[0-9]{1,20}|vl[0-9a-f]{24})-[0-9a-f]{64}\.(?:loop|part)")
_lock = threading.Lock()


def stamp(path):
    info = path.stat()
    return info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino


@contextmanager
def locked():
    """Serialize reservations and renames, never playback or JPEG encoding."""
    with _lock:
        ROOT.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            yield
            return
        import msvcrt

        with (ROOT / "quota.lock").open("a+b") as f:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def files():
    for p in ROOT.iterdir():
        if OWNED.fullmatch(p.name) and not p.is_symlink() and p.is_file():
            try:
                yield p, p.stat()
            except FileNotFoundError:
                pass


def usage():
    return _usage(ROOT, int(time.monotonic() // 3))


@lru_cache(maxsize=1)
def _usage(root, tick):
    try:
        used = sum(info.st_size for _, info in files()) if root.exists() else 0
        return {"used": used, "limit": LIMIT}
    except OSError:
        return None


def discard(path):
    try:
        path.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def remove(key):
    try:
        if ROOT.exists():
            with locked():
                for p, _ in files():
                    if p.name.startswith(key + "-") and p.suffix == ".loop":
                        discard(p)
    except OSError:
        pass


def reserve(extra):
    """Every open writer pre-sizes its .part in small increments while locked."""
    if extra > LIMIT or shutil.disk_usage(ROOT).free < RESERVE + extra:
        return False
    entries = list(files())
    remaining = sum(info.st_size for _, info in entries) + extra - LIMIT
    if remaining <= 0:
        return True
    for path, info in sorted(entries, key=lambda x: x[1].st_mtime_ns):
        # Windows denies deletion of an open file, including active readers.
        if path.suffix == ".loop" and discard(path):
            remaining -= info.st_size
            if remaining <= 0:
                return True
    return False


class Loop:
    """Only complete loops become visible. Stream one compressed frame at a time."""

    def __init__(self, key, source, signature, view, fps):
        raw = json.dumps(
            [key, os.path.normcase(str(source)), signature, view, fps], sort_keys=True
        ).encode()
        self.digest = hashlib.sha256(MAGIC + raw).digest()
        self.path = ROOT / (key + "-" + self.digest.hex() + ".loop")
        if not OWNED.fullmatch(key + "-" + self.digest.hex() + ".loop"):
            raise ValueError("Invalid video key")
        self.temp = self.path.with_suffix(".part")
        self.size = (view.get("frameWidth", 480), view.get("frameHeight", 480))
        self.reader = self.writer = None
        self.count = self.capacity = 0
        self.last = -1

    def open(self):
        try:
            with locked():
                # On Windows, only orphaned partial files can be deleted.
                if os.name == "nt":
                    for p, _ in files():
                        if p.suffix == ".part":
                            discard(p)
                if self.path.exists():
                    try:
                        self.reader = self.path.open("rb")
                        magic, digest, count, length = HEADER.unpack(
                            self.reader.read(HEADER.size)
                        )
                        if (
                            magic != MAGIC
                            or digest != self.digest
                            or not 0 < count <= 2**48
                            or length != os.fstat(self.reader.fileno()).st_size
                            or not HEADER.size < length <= LIMIT
                        ):
                            raise ValueError("Invalid loop header")
                        self.count = count
                        os.utime(self.path, None)
                        return True
                    except (OSError, ValueError, struct.error):
                        self.close()
                        discard(self.path)
                self.writer = self.temp.open("xb+")
                self.writer.seek(HEADER.size)
        except OSError:
            self.close()
        return False

    def add(self, index, image, seconds):
        if not self.writer:
            return False
        try:
            if image.size != self.size or index <= self.last:
                raise ValueError("Unexpected video frame")
            with io.BytesIO() as b:
                image.save(b, "JPEG", quality=87 if seconds > 60 else 91)
                data = b.getvalue()
            end = self.writer.tell() + RECORD.size + len(data)
            if end > LIMIT or len(data) > BLOCK:
                raise ValueError("Cache full")
            if end > self.capacity:
                capacity = min(LIMIT, ((end + BLOCK - 1) // BLOCK) * BLOCK)
                with locked():
                    if not reserve(capacity - self.capacity):
                        raise OSError("Cache unavailable")
                    self.writer.truncate(capacity)
                    self.capacity = capacity
            self.writer.write(RECORD.pack(index, len(data), zlib.crc32(data)))
            self.writer.write(data)
            self.last = index
            return True
        except (OSError, ValueError, MemoryError):
            self.close()
            return False

    def finish(self, count):
        if not self.writer or self.last < 0 or count != self.last + 1:
            self.close()
            return False
        try:
            end = self.writer.tell()
            self.writer.truncate(end)
            self.writer.seek(0)
            self.writer.write(HEADER.pack(MAGIC, self.digest, count, end))
            self.writer.flush()
            with locked():
                self.writer.close()
                os.replace(self.temp, self.path)
                self.writer = None
                self.reader = self.path.open("rb")
                self.count = count
            return True
        except OSError:
            self.close()
            return False

    def frames(self):
        self.reader.seek(HEADER.size)
        last = -1
        while last + 1 < self.count:
            index, size, crc = RECORD.unpack(self.reader.read(RECORD.size))
            if not last < index < self.count or not 0 < size <= BLOCK:
                raise ValueError("Invalid frame record")
            payload = self.reader.read(size)
            if len(payload) != size or zlib.crc32(payload) != crc:
                raise ValueError("Damaged video cache")
            with Image.open(io.BytesIO(payload), formats=("JPEG",)) as im:
                if im.size != self.size:
                    raise ValueError("Wrong cache dimensions")
                yield index, im.convert("RGB")
            last = index
        if self.reader.read(1):
            raise ValueError("Invalid loop length")

    def invalidate(self):
        self.close()
        return discard(self.path)

    def close(self):
        if self.reader:
            self.reader.close()
            self.reader = None
        if self.writer:
            try:
                self.writer.close()
            except OSError:
                pass
            self.writer = None
            discard(self.temp)
