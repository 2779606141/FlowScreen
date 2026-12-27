"""Silent H.264 MP4 using the Windows Media Foundation sink writer."""

import ctypes as c
from contextlib import contextmanager

from .winvideo import (
    P,
    U,
    I64,
    MAJOR,
    SUBTYPE,
    VIDEO_TYPE,
    FRAME_SIZE,
    call,
    check,
    guid,
    interface,
)

H264 = guid("34363248-0000-0010-8000-00aa00389b71")
RGB32 = guid("00000016-0000-0010-8000-00aa00389b71")
BITRATE = guid("20332624-fb0d-4d9e-bd0d-cbf6786c102e")
INTERLACE = guid("e2724bb8-e676-4806-b4b2-a8d6efb44ccd")
RATE = guid("c459a2e8-3d2c-4e44-b132-fee5156c7bb0")
ASPECT = guid("c6376a1e-8d0a-4027-be45-6d9a0ad39bb6")


def media_type(mf, fmt, codec, size, fps):
    check(mf.MFCreateMediaType(c.byref(fmt)))
    call(fmt, 24, (P, P), MAJOR, VIDEO_TYPE)
    call(fmt, 24, (P, P), SUBTYPE, codec)
    call(fmt, 21, (P, U), INTERLACE, 2)
    for key, (a, b) in ((FRAME_SIZE, size), (RATE, (fps, 1)), (ASPECT, (1, 1))):
        call(fmt, 22, (P, c.c_uint64), key, (a << 32) | b)


@contextmanager
def encoder(path, size, fps):
    mf = c.WinDLL("mfplat")
    rw = c.WinDLL("mfreadwrite")
    ole = c.WinDLL("ole32")
    check(ole.CoInitializeEx(None, 0))
    try:
        check(mf.MFStartup(0x20070, 0))
        try:
            with interface() as sink, interface() as target, interface() as source:
                check(
                    rw.MFCreateSinkWriterFromURL(str(path), None, None, c.byref(sink))
                )
                stream = U()
                media_type(mf, target, H264, size, fps)
                call(target, 21, (P, U), BITRATE, 5_000_000)
                call(sink, 3, (P, P), target, c.byref(stream))
                media_type(mf, source, RGB32, size, fps)
                call(sink, 4, (U, P, P), stream, source, None)
                call(sink, 5, ())

                def write(index, image):
                    if image.size != size:
                        raise ValueError("Frame size changed")
                    data = image.tobytes("raw", "BGRX", 0, -1)
                    with interface() as sample, interface() as buffer:
                        check(mf.MFCreateMemoryBuffer(len(data), c.byref(buffer)))
                        pixels = P()
                        call(buffer, 3, (P, P, P), c.byref(pixels), None, None)
                        try:
                            c.memmove(pixels, data, len(data))
                        finally:
                            call(buffer, 4, ())
                        call(buffer, 6, (U,), len(data))
                        check(mf.MFCreateSample(c.byref(sample)))
                        call(sample, 42, (P,), buffer)
                        start = index * 10_000_000 // fps
                        call(sample, 36, (I64,), start)
                        call(
                            sample, 38, (I64,), (index + 1) * 10_000_000 // fps - start
                        )
                        call(sink, 6, (U, P), stream, sample)

                yield write
                call(sink, 11, ())
        finally:
            mf.MFShutdown()
    finally:
        ole.CoUninitialize()
