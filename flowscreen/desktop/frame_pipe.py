"""Native Flow480 protocol. Only this module deals with commands and BGRX bytes."""

import struct
import sys

from . import layout, multitask, panel

HEADER = struct.Struct("<q32sii")


def send_frames(reader, writer, *, status, renderer, fit_screen):
    """Sender asks for a frame, then receives its matching temperatures and pixels.

    The portable WinUSB build runs this on a controller thread. The standalone
    sender uses the same protocol with a dedicated child for older SDKs.
    """
    reader = reader or sys.stdin.buffer
    writer = writer or sys.stdout.buffer
    engine = None
    preview = multitask.Preview()
    try:
        while command := reader.read(1):
            if command == b"D":
                if engine:
                    engine.close()
                    engine = None
                preview.close()
                continue
            if command in (b"B", b"X", b"F"):
                if status:
                    status(
                        {
                            b"B": "屏幕正由其他程序使用。",
                            b"X": "屏幕识别未通过，请核对型号和驱动。",
                            b"F": "屏幕重连失败，请在托盘断开并重新连接。",
                        }[command]
                    )
                continue
            if command not in (b"R", b"T", b"P"):
                raise ValueError("Unknown frame command")
            target = (360, 960) if command == b"T" else None
            try:
                if engine is None:
                    engine = renderer()
                cfg = panel.read(panel.CONF)
                if not cfg:
                    raise OSError("Settings unavailable")
                pic = engine.compose(cfg, (39, 41) if command == b"P" else None, target)
                key = cfg["last"]
                generation = cfg["generation"]
                spec = layout.active(cfg, key)
                if spec or key == "multi" or key in cfg.get("videos", {}):
                    preview.publish(pic, generation, engine.count)
                else:
                    preview.close()
                if spec:
                    key = "vlayout" if layout.animated(spec) else "layout"
                header = HEADER.pack(generation, key.encode("ascii"), *engine.temps)
                pixels = pic.tobytes("raw", "BGRX")
                extra = (
                    (engine.adapted or fit_screen(pic, cfg["last"], target)).tobytes(
                        "raw", "BGRX"
                    )
                    if target
                    else None
                )
                if len(pixels) != 480 * 480 * 4 or (
                    target and len(extra) != 360 * 960 * 4
                ):
                    raise ValueError("Unexpected frame dimensions")
            except Exception as exc:
                # A failed frame must not desynchronise the next one or stop hotkeys.
                print("Frame failed:", type(exc).__name__, file=sys.stderr, flush=True)
                if engine:
                    engine.close()
                    engine = None
                preview.close()
                writer.write(HEADER.pack(-1, b"error", -1, -1))
                writer.flush()
                continue
            for block in (header, pixels, extra):
                if block:
                    data = memoryview(block)
                    while data:
                        n = writer.write(data)
                        if not n:
                            raise BrokenPipeError
                        data = data[n:]
            del pixels, extra, pic, block, data
            writer.flush()
    finally:
        preview.close()
        if engine:
            engine.close()
