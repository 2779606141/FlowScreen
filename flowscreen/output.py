"""Frame destinations and the shared output loop."""

import os
import tempfile
import time
from pathlib import Path

from .core import orient, render


class FileOutput:
    def __init__(self, path):
        self.path = Path(path)
        if self.path.suffix.lower() != ".png":
            raise ValueError("Choose a .png destination")
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def send(self, frame):
        with tempfile.NamedTemporaryFile(dir=self.path.parent, delete=False) as f:
            name = Path(f.name)
        try:
            frame.save(name, format="PNG")
            os.replace(name, self.path)
        finally:
            name.unlink(missing_ok=True)

    def close(self):
        pass


def stream(sampler, profile, theme, output, *, accent="#68e6cf", dial="ring", frames=0):
    """Caller owns the sources. This loop always closes its output."""
    count = 0
    try:
        while not frames or count < frames:
            start = time.monotonic()
            frame = render(profile, sampler.poll(start), theme, accent, dial)
            output.send(orient(frame, profile.rotation))
            count += 1
            if frames == count:
                break
            time.sleep(max(0, start + 1 / profile.fps - time.monotonic()))
    finally:
        output.close()
