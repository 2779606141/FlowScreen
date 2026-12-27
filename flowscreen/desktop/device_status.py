"""Read the native sender status and frame acknowledgments without opening USB."""

import mmap
import os
import struct
import time


def connected_panel():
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
