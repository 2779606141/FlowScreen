"""Child process for Windows video. The parent controls looping and owns the clock."""

import struct
import sys
from contextlib import closing

# Frame number, scaled width and height, estimated duration in seconds.
# A zero-size packet marks the loop boundary, where the child waits for a reply.
HEADER = struct.Struct("<qHHd")


def main():
    from .wallpaper import FPS, resolve
    from .winvideo import frames

    reader, writer = sys.stdin.buffer, sys.stdout.buffer
    key = reader.readline(32).decode("ascii").strip()
    source = resolve(key)[0]

    def repeat(count):
        writer.write(HEADER.pack(count, 0, 0, 0))
        writer.flush()
        return reader.read(1) == b"+"

    for hardware, low_latency in ((True, True), (True, False), (False, False)):
        info = {}
        started = False
        try:
            with closing(
                frames(
                    source,
                    FPS,
                    hardware,
                    low_latency=low_latency,
                    repeat=repeat,
                    info=info,
                    edge=720 if key.startswith("vs") else 480,
                )
            ) as stream:
                for index, image in stream:
                    started = True
                    writer.write(HEADER.pack(index, *image.size, info["seconds"]))
                    writer.write(image.tobytes())
                    writer.flush()
            return
        except (BrokenPipeError, ConnectionResetError):
            return
        except (ValueError, OSError, RuntimeError, OverflowError):
            if started:
                raise
    raise ValueError("No compatible decoder")


if __name__ == "__main__":
    main()
