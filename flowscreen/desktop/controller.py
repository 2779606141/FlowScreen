"""Flow480 user-session helper. No vendor app or vendor media access."""

import ctypes as ct
import ctypes.wintypes as wt
import json
import mmap
import os
import struct
import subprocess
import sys
import time
from pathlib import Path

from . import panel
from .config import DATA as root
from .config import HOST as direct
from .config import private

kernel = ct.WinDLL("kernel32", use_last_error=True)
user = ct.WinDLL("user32", use_last_error=True)

kernel.OpenProcess.restype = wt.HANDLE
kernel.CloseHandle.argtypes = [wt.HANDLE]
kernel.QueryFullProcessImageNameW.argtypes = [
    wt.HANDLE,
    wt.DWORD,
    wt.LPWSTR,
    ct.POINTER(wt.DWORD),
]


def pname(pid):
    h = kernel.OpenProcess(0x1000, 0, pid)
    if not h:
        return ""
    try:
        buf = ct.create_unicode_buffer(1024)
        sz = wt.DWORD(1024)
        if kernel.QueryFullProcessImageNameW(h, 0, buf, ct.byref(sz)):
            return Path(buf.value).name.lower()
        return ""
    finally:
        kernel.CloseHandle(h)


ticket = root / "active.json"
logpath = root / "service.log"


def log(s):
    with logpath.open("a", encoding="utf8") as f:
        print(time.strftime("%m-%d %H:%M:%S"), os.getpid(), s, file=f)


PREVIOUS, NEXT, READY = 0x8051, 0x8052, 0x8053
RAW_PREVIOUS, RAW_NEXT, RAW_READY = 0x8054, 0x8055, 0x8056
NAV = {
    PREVIOUS: (-1, "hook"),
    NEXT: (1, "hook"),
    RAW_PREVIOUS: (-1, "raw"),
    RAW_NEXT: (1, "raw"),
}


class Navigation:
    def __init__(self):
        self.recent = {}

    def accept(self, message, tick):
        direction, source = NAV[message]
        previous = self.recent.get(direction)
        # Only coalesce two paths for the same direction, independent of arrival order.
        # MSG.time is a wrapping 32-bit Windows tick, not the processing time.
        if (
            previous
            and previous[0] != source
            and ((tick - previous[1]) & 0xFFFFFFFF) < 80
        ):
            self.recent.pop(direction, None)
            return 0
        self.recent[direction] = (source, tick)
        return direction


def launch_arrows():
    import subprocess

    return subprocess.Popen(
        [
            str(root / "FlowArrowsV2.exe"),
            str(os.getpid()),
            str(kernel.GetCurrentThreadId()),
        ],
        cwd=root,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )


def start(*, ready=None, stopped=None, embedded=False):
    root.mkdir(exist_ok=True, parents=True)
    kernel.CreateMutexW.restype = wt.HANDLE
    mutex = kernel.CreateMutexW(None, False, r"Local\FlowScreen.Controller")
    if not mutex:
        return
    if ct.get_last_error() == 183:
        kernel.CloseHandle(mutex)
        return
    try:
        work(ready=ready, stopped=stopped, embedded=embedded)
    finally:
        ticket.unlink(missing_ok=True)
        kernel.CloseHandle(mutex)


kernel.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
kernel.OpenMutexW.restype = wt.HANDLE


def running():
    h = kernel.OpenMutexW(
        0x100000, False, private.get("mutex", r"Local\FlowScreen.TX480")
    )
    if not h:
        return False
    kernel.CloseHandle(h)
    return True


class Display:
    def __init__(self, login):
        self.watch = login or running()
        self.launcher = None
        self.retry = 0
        self.error = ""
        self.at = 0
        self.healthy = 0
        self.stop = direct / "stop.flag"
        if login and not running():
            self.stop.unlink(missing_ok=True)

    def check(self, t):
        if self.stop.exists():
            self.watch = False
            return
        if running():
            self.watch = True
            if panel.receipt()[0] is not None or panel.sleeping():
                self.error = ""
                self.healthy += 1
                if self.healthy > 5:
                    self.retry = 0
            return
        if self.healthy > 0:
            self.at = t + 1
        self.healthy = 0
        if not self.watch or t < self.at:
            return
        if self.launcher is not None:
            rc = self.launcher.poll()
            if rc is None:
                return
            if rc in (2, 3, 9):
                self.error = {
                    2: "屏幕正由其他程序使用。退出其他控制器后，在托盘重新连接。",
                    3: "原厂驱动需要匹配的 MSDisplay DLL，请在托盘断开并重新选择。",
                    9: "屏幕识别未通过，请核对型号、尺寸和两个 USB 接口的驱动，或只连接一块屏。",
                }[rc]
                self.watch = False
                log("USB busy or unsupported identity; manual restart required")
                return
        if self.retry >= 6:
            self.watch = False
            self.error = "未连接到屏幕。请检查设备后在托盘重新连接。"
            log("USB retry limit reached; use direct start shortcut")
            return
        self.at = t + (2, 4, 8, 16, 30, 60)[self.retry]
        self.retry += 1
        self.launcher = subprocess.Popen(
            [str(direct / "Flow480.exe"), "recover"],
            cwd=direct,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        log("Flow480 launch pid " + str(self.launcher.pid))


class GameKeys:
    # A fixed, protected program started by Windows handles only navigation.
    # If it is missing or unavailable, retire the announcement before starting V2.
    def __init__(self):
        self.link = None
        self.ready = False
        self.last = time.monotonic()
        self.deadline = self.last + 15
        if not (
            Path(os.environ["ProgramFiles"])
            / "Flow480 Navigation"
            / "Flow480Navigation.exe"
        ).is_file():
            return
        try:
            self.link = mmap.mmap(-1, 8, tagname=r"Local\Flow480.NavOwner.1")
            self.link[:] = struct.pack("<II", os.getpid(), kernel.GetCurrentThreadId())
        except (OSError, ValueError) as e:
            log("navigation link unavailable " + str(e))
            self.close()

    def alive(self, t):
        if self.link is None:
            return
        if not self.ready:
            log("Flow480 elevated navigation connected")
        self.ready = True
        self.deadline = t + 12

    def close(self):
        if self.link is not None:
            self.link[:] = bytes(8)
            self.link.close()
            self.link = None

    def owns_keys(self, t):
        if self.link is None:
            return False
        if t - self.last > 5:
            self.deadline = t + 12
        self.last = t
        if t < self.deadline:
            return True
        self.close()
        log("navigation timeout: desktop V2 fallback")
        return False


def work(*, ready=None, stopped=None, embedded=False):
    ctrl = panel.Controller(
        "perf"
        if "--performance" in sys.argv
        else ("ai" if "--ai" in sys.argv else None)
    )
    if "--resume" in sys.argv or panel.receipt()[0] is not None:
        saved = ctrl.cfg.get("last")
        if saved in ctrl.names:
            ctrl.mode = saved
    # Fail before claiming navigation or hardware if another controller owns the port.
    server = panel.serve(ctrl)
    ctrl.save()
    display = (
        None if embedded else Display("--login" in sys.argv or "--device" in sys.argv)
    )
    navigation = Navigation()
    nextpoll = 0
    arrows = None
    retry_arrows = 0
    msg = wt.MSG()
    user.PeekMessageW(ct.byref(msg), None, 0, 0, 0)
    ticket.write_text(
        json.dumps({"pid": os.getpid(), "tid": kernel.GetCurrentThreadId()})
    )
    game_keys = GameKeys()
    log("Studio direct " + ctrl.mode)
    try:
        if ready:
            ready(server.server_port)
        while stopped is None or not stopped():
            t = time.monotonic()
            while user.PeekMessageW(ct.byref(msg), None, 0, 0, 1):
                if msg.message == 0x8057:
                    game_keys.alive(t)
                if msg.message == READY:
                    log("FlowArrows V2 hook ready")
                if msg.message == RAW_READY:
                    log("FlowArrows V2 raw input ready")
                if msg.message in NAV:
                    direction = navigation.accept(msg.message, msg.time)
                    if direction:
                        try:
                            ctrl.step(direction)
                        except Exception as e:
                            log("order error " + str(e))
                        else:
                            log("navigation " + NAV[msg.message][1] + " " + ctrl.mode)
                if msg.message == 0x12:
                    return
            if t >= nextpoll:
                nextpoll = t + 1
                try:
                    if display:
                        display.check(t)
                        ctrl.error = display.error
                    else:
                        ctrl.error = panel.sender_error
                except OSError as e:
                    log("display retry " + str(e))
                if (
                    not game_keys.owns_keys(t)
                    and (arrows is None or arrows.poll() is not None)
                    and t >= retry_arrows
                ):
                    try:
                        arrows = launch_arrows()
                    except OSError as e:
                        log("arrow retry " + str(e))
                    retry_arrows = t + 8
            user.MsgWaitForMultipleObjects(
                0,
                None,
                False,
                max(10, min(1000, int((nextpoll - time.monotonic()) * 1000))),
                0x04FF,
            )
    finally:
        if display and stopped is not None and display.launcher is not None:
            display.stop.write_bytes(b"1")
            try:
                display.launcher.wait(timeout=5)
            except subprocess.TimeoutExpired:
                log("Sender still closing")
        game_keys.close()
        if server:
            server.closing.set()
            server.shutdown()
            server.server_close()
            ctrl.conversion.shutdown()
        log("stopped")


def stop():
    if not ticket.exists():
        return
    data = json.loads(ticket.read_text())
    h = kernel.OpenThread
    h.restype = wt.HANDLE
    th = h(0x0800, False, data["tid"])
    if not th:
        return
    try:
        if kernel.GetProcessIdOfThread(wt.HANDLE(th)) == data["pid"] and pname(
            data["pid"]
        ) in ("pythonw.exe", "python.exe"):
            user.PostThreadMessageW(data["tid"], 0x12, 0, 0)
    finally:
        kernel.CloseHandle(th)


def main():
    if "--stop" in sys.argv:
        stop()
    else:
        start()


if __name__ == "__main__":
    main()
