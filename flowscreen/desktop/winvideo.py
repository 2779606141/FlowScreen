"""Read only a local file's first video stream with Windows Media Foundation.

Runs in a disposable worker. No audio stream, player window or vendor dependency.
"""

import ctypes as c
import uuid
from contextlib import contextmanager

from PIL import Image

P, U, I64 = c.c_void_p, c.c_uint32, c.c_int64
VIDEO = 0xFFFFFFFC
ALL = 0xFFFFFFFE


def guid(value):
    return (c.c_byte * 16).from_buffer_copy(uuid.UUID(value).bytes_le)


MAJOR = guid("48eba18e-f8c9-4687-bf11-0a74c9f96a8f")
SUBTYPE = guid("f7e34c9a-42e8-4714-b74b-cb29d72c35e5")
VIDEO_TYPE = guid("73646976-0000-0010-8000-00aa00389b71")
NV12 = guid("3231564e-0000-0010-8000-00aa00389b71")
FRAME_SIZE = guid("1652c33d-d6b2-4012-b834-72030849a37d")
STRIDE = guid("644b4e48-1e02-4516-b0eb-c01ca9d49ac6")
LOW_LATENCY = guid("9c27891a-ed7a-40e1-88e8-b22727a024ee")
DURATION = guid("6c990d33-bb8e-477a-8598-0d5d96fcd88a")


def check(hr):
    if hr < 0:
        raise OSError(f"Media Foundation {hr & 0xFFFFFFFF:08x}")


def call(obj, slot, types, *args):
    table = c.cast(obj, c.POINTER(c.POINTER(P))).contents
    fn = c.WINFUNCTYPE(c.c_long, P, *types)(table[slot])
    check(fn(obj, *args))


@contextmanager
def interface():
    obj = P()
    try:
        yield obj
    finally:
        if obj:
            call(obj, 2, ())  # IUnknown::Release


def dimensions(reader):
    with interface() as fmt:
        call(reader, 6, (U, P), VIDEO, c.byref(fmt))
        size = c.c_uint64()
        call(fmt, 8, (P, P), FRAME_SIZE, c.byref(size))
        w, h = size.value >> 32, size.value & 0xFFFFFFFF
        stride = U(w)
        try:
            call(fmt, 7, (P, P), STRIDE, c.byref(stride))
        except OSError:
            stride.value = w
        if not (
            16 <= w <= stride.value <= 16384 and 16 <= h <= 8192 and w * h <= 36000000
        ):
            raise ValueError("Unsupported frame size")
        return w, h, stride.value


def picture(buf, shape, edge):
    w, h, pitch = shape
    ptr, length = P(), U()
    call(buf, 3, (P, P, P), c.byref(ptr), None, c.byref(length))
    try:
        if not ptr or not pitch * h * 3 // 2 <= length.value <= 128 * 1024 * 1024:
            raise ValueError("Invalid frame")
        # NV12 is a Y plane followed by interleaved Cb/Cr. Scale before RGB conversion.
        planes = c.string_at(ptr, length.value)
    finally:
        call(buf, 4, ())
    scale = min(1, edge / min(w, h), 1440 / max(w, h))
    size = tuple(round(v * scale) for v in (w, h))
    y = Image.frombuffer("L", (w, h), planes, "raw", "L", pitch, 1).resize(
        size, Image.Resampling.BILINEAR
    )
    uv = planes[pitch * h :]
    channels = [y.point(lambda x: (x - 16) * 255 / 219)]
    for channel in Image.frombytes(
        "LA", (w // 2, h // 2), uv, "raw", "LA", pitch, 1
    ).split():
        channels.append(
            channel.resize(size, Image.Resampling.BILINEAR).point(
                lambda x: (x - 128) * 255 / 224 + 128
            )
        )
    return Image.merge("YCbCr", channels).convert("RGB")


@contextmanager
def attributes(mf, accelerated, low_latency=True):
    if not accelerated:
        yield None
        return
    with (
        interface() as attrs,
        interface() as device,
        interface() as manager,
        interface() as multi,
    ):
        token = U()
        check(
            c.WinDLL("d3d11.dll").D3D11CreateDevice(
                None, 1, None, 0x820, None, 0, 7, c.byref(device), None, None
            )
        )
        call(
            device,
            0,
            (P, P),
            guid("9b7e4e00-342c-4106-a19f-4f2704f689f0"),
            c.byref(multi),
        )
        call(multi, 5, (U,), 1)
        check(mf.MFCreateDXGIDeviceManager(c.byref(token), c.byref(manager)))
        call(manager, 7, (P, U), device, token)
        check(mf.MFCreateAttributes(c.byref(attrs), 3))
        if low_latency:
            call(attrs, 21, (P, U), LOW_LATENCY, 1)
        call(attrs, 27, (P, P), guid("ec822da2-e1e9-4b29-a0d8-563c719f5269"), manager)
        call(attrs, 21, (P, U), guid("0f81da2c-b537-4672-a8b2-a681b17307a3"), 1)
        yield attrs


def duration(reader, ole):
    prop = (c.c_uint64 * 3)()
    try:
        call(reader, 12, (U, P, P), 0xFFFFFFFF, DURATION, prop)
        if prop[0] & 0xFFFF in (20, 21):
            return prop[1] / 10_000_000
    except OSError:
        pass
    finally:
        ole.PropVariantClear(prop)
    return 0


def frames(
    path, fps, accelerated=True, *, low_latency=True, repeat=None, info=None, edge=480
):
    """Yield (frame index, RGB image), skipping unneeded frames before transfer."""
    ole = c.WinDLL("ole32")
    mf = c.WinDLL("mfplat.dll")
    rw = c.WinDLL("mfreadwrite.dll")
    check(ole.CoInitializeEx(None, 0))
    try:
        check(mf.MFStartup(0x20070, 0))
        try:
            with (
                attributes(mf, accelerated, low_latency) as attrs,
                interface() as reader,
                interface() as fmt,
            ):
                check(rw.MFCreateSourceReaderFromURL(str(path), attrs, c.byref(reader)))
                call(reader, 4, (U, U), ALL, 0)
                call(reader, 4, (U, U), VIDEO, 1)
                check(mf.MFCreateMediaType(c.byref(fmt)))
                call(fmt, 24, (P, P), MAJOR, VIDEO_TYPE)
                call(fmt, 24, (P, P), SUBTYPE, NV12)
                if accelerated:
                    w, h, _ = dimensions(reader)
                    scale = min(1, edge / min(w, h), 1440 / max(w, h))
                    sw, sh = (2 * round(x * scale / 2) for x in (w, h))
                    call(fmt, 22, (P, c.c_uint64), FRAME_SIZE, (sw << 32) + sh)
                call(reader, 7, (U, P, P), VIDEO, None, fmt)
                shape = dimensions(reader)
                if info is not None:
                    info["seconds"] = duration(reader, ole)
                start = None
                last = -1
                offset = 0
                while True:
                    with interface() as sample:
                        flags, t = U(), I64()
                        call(
                            reader,
                            9,
                            (U, U, P, P, P, P),
                            VIDEO,
                            0,
                            None,
                            c.byref(flags),
                            c.byref(t),
                            c.byref(sample),
                        )
                        if flags.value & 1:
                            raise OSError("Video read error")
                        if flags.value & 2:
                            if last < 0:
                                raise ValueError("Empty video")
                            if repeat is None or not repeat(offset + last + 1):
                                break
                            # Reuse the decoder and seek in the same source file.
                            zero = (c.c_uint64 * 3)(20, 0, 0)  # PROPVARIANT VT_I8
                            call(
                                reader,
                                8,
                                (P, P),
                                guid("00000000-0000-0000-0000-000000000000"),
                                zero,
                            )
                            offset += last + 1
                            last = -1
                            start = None
                            continue
                        if flags.value & 0x20:
                            shape = dimensions(reader)
                        if not sample:
                            continue
                        if start is None:
                            start = t.value
                        index = round((t.value - start) * fps / 10000000)
                        if index <= last:
                            continue
                        with interface() as buf:
                            call(sample, 41, (P,), c.byref(buf))
                            pic = picture(buf, shape, edge)
                        yield offset + index, pic
                        last = index
        finally:
            mf.MFShutdown()
    finally:
        ole.CoUninitialize()
