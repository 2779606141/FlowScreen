"""Read an existing Core Temp snapshot for legacy desktops without a sensor service."""

import ctypes as c
import struct

U = c.c_uint32
P = c.c_void_p


def core_temp():
    # Open existing mapping read-only. Opening a named mmap by name can create a fake source.
    k = c.WinDLL("kernel32", use_last_error=True)
    k.OpenFileMappingW.argtypes = (U, c.c_int, c.c_wchar_p)
    k.OpenFileMappingW.restype = P
    k.MapViewOfFile.argtypes = (P, U, U, U, c.c_size_t)
    k.MapViewOfFile.restype = P
    k.UnmapViewOfFile.argtypes = (P,)
    k.CloseHandle.argtypes = (P,)
    mapping = k.OpenFileMappingW(4, 0, "CoreTempMappingObjectEx")
    if not mapping:
        return None
    try:
        view = k.MapViewOfFile(mapping, 4, 0, 0, 2686)
        if not view:
            return None
        try:
            data = c.string_at(view, 2686)
        finally:
            k.UnmapViewOfFile(view)
    finally:
        k.CloseHandle(mapping)
    n, count = struct.unpack_from("<II", data, 1536)
    if not 1 <= n <= 256 or count != 1:
        return None
    maximum = struct.unpack_from("<I", data, 1024)[0]
    readings = []
    for t in struct.unpack_from(f"<{n}f", data, 1544):
        if data[2684]:
            t = (t - 32) * 5 / 9
        if data[2685]:
            t = maximum - t
        if 5 <= t <= 120:
            readings.append(round(t))
    return max(readings, default=None)
