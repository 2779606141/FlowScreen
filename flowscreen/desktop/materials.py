"""User-selected local media. Only opaque IDs cross the HTTP boundary."""

import hashlib
import os
import stat
import subprocess
import sys
import threading
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageOps

from . import wallpaper as w
from .appearance import read, store

IMAGES = {".jpg", ".jpeg", ".png", ".webp"}
MAX_FILES = 2000
MAX_BYTES = 8 * 1024 * 1024
_decode = threading.Semaphore(1)


def installed():
    return any(
        (lib.parents[2] / "common" / "wallpaper_engine" / exe).is_file()
        for lib in w.libraries()
        for exe in ("wallpaper32.exe", "wallpaper64.exe")
    )


def identity(path):
    return hashlib.sha256(os.fsencode(os.path.normcase(path))).hexdigest()[:24]


def visible(info):
    return not getattr(info, "st_file_attributes", 0) & (
        stat.FILE_ATTRIBUTE_REPARSE_POINT
        | stat.FILE_ATTRIBUTE_HIDDEN
        | stat.FILE_ATTRIBUTE_SYSTEM
        | stat.FILE_ATTRIBUTE_OFFLINE
    )


class Library:
    def __init__(self, home):
        self.file = home / "folders.json"
        self.lock = threading.Lock()
        self.files = {}
        roots = read(self.file, [])
        self.roots = (
            {
                identity(p): Path(p)
                for p in roots
                if isinstance(p, str)
                and Path(p).is_absolute()
                and len(Path(p).drive) == 2
            }
            if isinstance(roots, list)
            else {}
        )

    def connect(self, selected):
        if not selected:
            return ""
        path = Path(selected).resolve(strict=True)
        if len(path.drive) != 2 or not path.is_dir() or path.parent == path:
            raise ValueError("请选择本机的素材文件夹，不能选择整个磁盘")
        key = identity(path)
        with self.lock:
            for other in self.roots.values():
                if other != path and (
                    path.is_relative_to(other) or other.is_relative_to(path)
                ):
                    raise ValueError(
                        "已经包含上级或下级文件夹，请先从素材库移除重叠的文件夹"
                    )
            if key not in self.roots:
                self.save({**self.roots, key: path})
        return key

    def disconnect(self, key):
        with self.lock:
            if key not in self.roots:
                raise ValueError("找不到这个文件夹")
            self.save({k: p for k, p in self.roots.items() if k != key})
            self.files = {k: v for k, v in self.files.items() if v[0] != key}

    def save(self, roots):
        store(self.file, [str(p) for p in roots.values()])
        self.roots = roots

    def scan(self):
        with self.lock:
            files, folders, rows = {}, [], []
            for key, root in self.roots.items():
                entry = dict(id=key, name=root.name, count=0, warning="")
                folders.append(entry)
                todo = [root]
                visited = 0
                while todo:
                    current = todo.pop()
                    try:
                        if current.resolve(strict=True) != current:
                            raise OSError()
                        with os.scandir(current) as items:
                            for item in items:
                                visited += 1
                                if visited > 25000 or entry["count"] >= MAX_FILES:
                                    entry["warning"] = (
                                        "目录较大，仅显示部分素材，请选择更小的文件夹"
                                    )
                                    todo.clear()
                                    break
                                try:
                                    info = item.stat(follow_symlinks=False)
                                except OSError:
                                    continue
                                if not visible(info):
                                    continue
                                path = Path(item.path)
                                if stat.S_ISDIR(info.st_mode):
                                    todo.append(path)
                                    continue
                                ext = path.suffix.lower()
                                if not stat.S_ISREG(info.st_mode) or (
                                    ext not in IMAGES and ext not in w.FORMATS
                                ):
                                    continue
                                asset = "m" + identity(path)
                                if asset in files:
                                    continue
                                files[asset] = (key, path)
                                entry["count"] += 1
                                rows.append(
                                    dict(
                                        id=asset,
                                        folder=key,
                                        name=path.name,
                                        kind="image" if ext in IMAGES else "video",
                                        rev=f"{info.st_mtime_ns:x}-{info.st_size:x}",
                                    )
                                )
                    except (OSError, RuntimeError):
                        entry["warning"] = (
                            "文件夹不可用，请检查位置或磁盘连接"
                            if current == root
                            else "部分子文件夹不可读取"
                        )
            self.files = files
            rows.sort(key=lambda r: (r["name"].casefold(), r["id"]))
            return dict(folders=folders, items=rows)

    def resolve(self, asset):
        with self.lock:
            if asset not in self.files:
                raise ValueError("素材已移除，请刷新素材库")
            key, path = self.files[asset]
            if (
                path.resolve(strict=True) != path
                or not path.is_relative_to(self.roots[key])
                or not path.is_file()
                or not visible(path.stat(follow_symlinks=False))
            ):
                raise ValueError("素材位置已变化，请刷新素材库")
            return path

    def add(self, ctrl, data):
        from . import localvideo

        asset = data["id"]
        path = self.resolve(asset)
        with ctrl.lock:
            if asset in ctrl.media_links:
                return ctrl.media_links[asset]
        if path.suffix.lower() in IMAGES:
            with path.open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError("图片超过 8 MB，请先缩小图片")
            with ctrl.lock:
                return ctrl.add_image(
                    dict(
                        title=path.stem,
                        layout=data.get("layout", "full"),
                        fit=data.get("fit", "cover"),
                    ),
                    raw=raw,
                    asset=asset,
                )
        return localvideo.add(ctrl, path, asset)


@contextmanager
def preview_video(path):
    """Share the regular player without importing the file or starting a cache."""
    import secrets

    from .localvideo import forget

    key = "vl" + secrets.token_hex(12)
    w.REFERENCES.mkdir(parents=True, exist_ok=True)
    store(w.REFERENCES / (key + ".json"), str(w.local_video(path)))
    try:
        yield key
    finally:
        forget(key)


def thumbnail(path, large=False):
    try:
        info = path.stat()
        with _decode:
            return _thumb(path, info.st_mtime_ns, info.st_size, large)
    except (
        ValueError,
        OSError,
        Image.DecompressionBombError,
        subprocess.TimeoutExpired,
    ):
        return w.jpeg(w.message("暂无预览"))


@lru_cache(maxsize=48)
def _thumb(path, mtime, size, large):
    if path.suffix.lower() in w.FORMATS:
        # Decode one poster at a time, out of process, with a hard timeout.
        child = subprocess.run(
            [
                str(Path(sys.executable).with_name("python.exe")),
                "-B",
                "-m",
                "flowscreen.desktop.materials",
            ],
            input=os.fsencode(path),
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=5,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return (
            child.stdout
            if child.returncode == 0 and child.stdout
            else w.jpeg(w.message("暂无预览"))
        )
    if size > MAX_BYTES:
        return w.jpeg(w.message("图片超过 8 MB"))
    with Image.open(path, formats=("JPEG", "PNG", "WEBP")) as pic:
        if pic.width * pic.height > 24000000:
            return w.jpeg(w.message("图片尺寸过大"))
        pic.thumbnail((640, 640) if large else (320, 320))
        return w.jpeg(ImageOps.exif_transpose(pic).convert("RGB"))


if __name__ == "__main__":
    from contextlib import closing

    from .winvideo import frames

    path = w.local_video(os.fsdecode(sys.stdin.buffer.read()))
    with closing(frames(path, w.FPS, False, low_latency=False, edge=180)) as stream:
        cover = next(stream)[1]
        cover.thumbnail((320, 200))
        sys.stdout.buffer.write(w.jpeg(cover))
