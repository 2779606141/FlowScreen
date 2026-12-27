"""Run after installation: python examples/custom.py"""

import time

from PIL import Image, ImageDraw

from flowscreen.core import Profile, Sampler
from flowscreen.output import FileOutput, stream


class Countdown:
    def sample(self):
        return {"remaining": 60 - int(time.time()) % 60}

    def close(self):
        pass


def timer(panel, snapshot, accent, dial):
    frame = Image.new("RGB", panel.size, "#091622")
    pen = ImageDraw.Draw(frame)
    radius = min(panel.size) * 0.37
    x, y = panel.width / 2, panel.height / 2
    pen.arc(
        (x - radius, y - radius, x + radius, y + radius),
        -90,
        -90 + snapshot.values["remaining"] * 6,
        fill=accent,
        width=9,
    )
    return frame


class InspectOutput:
    """Swap FileOutput for a documented device API in your own adapter."""

    def __init__(self):
        self.file = FileOutput("local/countdown.png")

    def send(self, frame):
        print("Output pixels:", frame.size)
        self.file.send(frame)

    def close(self):
        self.file.close()


if __name__ == "__main__":
    source = Countdown()
    try:
        stream(
            Sampler([source]),
            Profile(360, 360, shape="round"),
            timer,
            InspectOutput(),
            frames=1,
        )
    finally:
        source.close()
