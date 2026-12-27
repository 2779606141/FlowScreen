"""Run one bounded scene conversion outside the controller and USB threads."""

import json
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from tempfile import TemporaryDirectory

from . import wallpaper as w


class Conversion:
    def __init__(self, ctrl):
        self.ctrl = ctrl
        self.status = {}
        self.thread = None
        self.stop = threading.Event()
        self.child = None
        self.folder = None

    def start(self, key, seconds=5):
        seconds = w.duration(seconds)
        if self.status.get("busy"):
            raise ValueError("已有场景正在转换，请稍后再试")
        title = w.subscription(key)[2][:32]
        self.stop.clear()
        self.status = dict(
            id=key, title=title, busy=True, seconds=seconds, stage="准备转换"
        )
        self.thread = threading.Thread(
            target=self.run, args=(key, title, seconds), daemon=True
        )
        self.thread.start()

    def cancel(self):
        self.stop.set()
        if self.folder:
            try:
                (self.folder / "cancel").touch()
            except OSError:
                pass

    def abort(self):
        self.stop.set()
        child = self.child
        if child and child.poll() is None:
            child.kill()

    def shutdown(self):
        if self.thread and self.thread.is_alive():
            self.cancel()
            self.thread.join(1.5)
            if self.thread.is_alive():
                self.abort()
                self.thread.join(1)

    def run(self, key, title, seconds):
        pid = None
        token = uuid.uuid4().hex
        error = "场景转换失败，请检查 Wallpaper Engine 和窗口捕获权限"
        timer = threading.Timer(35 + seconds * 2, self.abort)
        timer.daemon = True
        try:
            w.LOOPS.mkdir(parents=True, exist_ok=True)
            with TemporaryDirectory(dir=w.LOOPS, prefix=token) as tmp:
                folder = Path(tmp)
                self.folder = folder
                token = folder.name
                # Each import has a private staging folder on the destination drive.
                with subprocess.Popen(
                    [
                        str(Path(sys.executable).with_name("python.exe")),
                        "-B",
                        "-m",
                        "flowscreen.desktop.scene_capture",
                    ],
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                ) as child:
                    self.child = child
                    timer.start()
                    if self.stop.is_set():
                        self.abort()
                        return
                    child.stdin.write(f"{key} {token} {seconds}\n".encode("ascii"))
                    child.stdin.close()
                    done = False
                    for line in child.stdout:
                        msg = json.loads(line)
                        if "pid" in msg:
                            pid = msg.pop("pid")
                        if "error" in msg:
                            error = msg["error"]
                        if msg.get("done"):
                            done = True
                        with self.ctrl.lock:
                            self.status.update(
                                {k: msg[k] for k in ("stage", "progress") if k in msg}
                            )
                    if child.wait() or not done or self.stop.is_set():
                        return
                timer.cancel()
                with self.ctrl.lock:
                    if self.stop.is_set():
                        return
                    self.publish(key, title, seconds, folder)
                    error = ""
        except (OSError, ValueError, subprocess.SubprocessError):
            error = "无法保存场景，请检查磁盘空间和目录权限"
        finally:
            timer.cancel()
            self.child = None
            self.folder = None
            if pid and error:
                from .scene_capture import close_window

                close_window("FlowScreen-" + token, pid)
            if self.stop.is_set() and error:
                error = "转换已停止或超时，请重试"
            with self.ctrl.lock:
                self.status = dict(id=key, title=title, busy=False, error=error)

    def publish(self, key, title, seconds, folder):
        # A live decoder may still have the previous file open. Switch the
        # settings pointer atomically, then let the renderer release that file.
        old = self.ctrl.videos.get(key)
        previous = w.loop_path(key, old.get("clip", "")) if old else None
        revision = uuid.uuid4().hex[:16]
        clip = w.loop_path(key, revision)
        try:
            (folder / "cover.jpg").replace(clip.with_suffix(".jpg"))
            (folder / "loop.mp4").replace(clip)
            if old:
                self.ctrl.videos[key] = dict(old, clip=revision, seconds=seconds)
                self.ctrl.save()
            else:
                self.ctrl.add_movie(key, title, clip=revision, seconds=seconds)
        except Exception:
            if old:
                self.ctrl.videos[key] = old
            discard(clip)
            raise
        if previous:
            discard(previous)


def discard(clip):
    def remove():
        try:
            clip.unlink(missing_ok=True)
            clip.with_suffix(".jpg").unlink(missing_ok=True)
            return True
        except OSError:
            return False

    def retry():
        for _ in range(40):
            time.sleep(0.5)
            if remove():
                break

    if not remove():
        threading.Thread(target=retry, daemon=True).start()
