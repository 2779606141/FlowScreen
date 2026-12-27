"""The renderer works in viewer coordinates. Rotation happens once on output."""

import json
import math
import re
import time
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Protocol

from PIL import Image, ImageDraw

PROFILES = Path(__file__).with_name("profiles")


@dataclass(frozen=True)
class Profile:
    width: int
    height: int
    shape: str = "rect"
    rotation: int = 0
    driver: str = "preview"
    fps: int = 1
    inset: int = 0

    def __post_init__(self):
        for key in ("width", "height", "rotation", "fps", "inset"):
            if type(getattr(self, key)) is not int:
                raise ValueError(f"{key} must be an integer")
        if not (
            160 <= min(self.size) <= max(self.size) <= 2048
            and max(self.size) <= 3 * min(self.size)
        ):
            raise ValueError(
                "Supported dimensions: 160–2048 px, aspect ratio up to 3:1"
            )
        if self.shape not in ("rect", "round") or (
            self.shape == "round" and self.width != self.height
        ):
            raise ValueError("Round panels must be square")
        if self.rotation not in (0, 90, 180, 270) or not 1 <= self.fps <= 15:
            raise ValueError("Use clockwise quarter turns and 1–15 FPS")
        if not 0 <= self.inset <= 15 or self.driver not in ("preview", "png", "tx480"):
            raise ValueError("Invalid inset (%) or output driver")

    @property
    def size(self):
        return self.width, self.height

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
        try:
            return cls(**data)
        except TypeError as exc:
            raise ValueError("Invalid profile fields") from exc


def profiles():
    return {p.stem: Profile.load(p) for p in sorted(PROFILES.glob("*.json"))}


@dataclass(frozen=True)
class Snapshot:
    values: dict
    history: tuple
    stamp: str
    seconds: float


class Provider(Protocol):
    def sample(self) -> dict: ...
    def close(self) -> None: ...


class Output(Protocol):
    def send(self, frame: Image.Image) -> None: ...
    def close(self) -> None: ...


Theme = Callable[[Profile, Snapshot, str, str], Image.Image]


@dataclass
class Sampler:
    sources: list[Provider]
    interval: float = 0.99
    history: deque = field(default_factory=lambda: deque(maxlen=61))
    last: float | None = None
    values: dict = field(default_factory=dict)
    errors: set = field(default_factory=set)

    def poll(self, now=None):
        now = time.monotonic() if now is None else now
        if self.last is None or now - self.last >= self.interval:
            if self.last is not None:
                gaps = min(61, round(now - self.last) - 1)
                self.history.extend([(None, None)] * gaps)
            self.last = now
            self.values = {}
            self.errors.clear()
            for source in self.sources:
                try:
                    self.values.update(source.sample())
                except Exception:
                    self.errors.add(type(source).__name__)
            self.history.append((self.values.get("cpu"), self.values.get("gpu")))
        return Snapshot(
            self.values.copy(), tuple(self.history), time.strftime("%H:%M"), now
        )


def render(profile, snapshot, theme, accent="#68e6cf", dial="ring"):
    if not isinstance(accent, str) or not re.fullmatch("#[a-fA-F0-9]{6}", accent):
        raise ValueError("Use #RRGGBB colors")
    if dial not in ("ring", "ticks", "bar"):
        raise ValueError("Invalid dial")
    picture = theme(profile, snapshot, accent, dial)
    if picture.size != profile.size or picture.mode != "RGB":
        raise ValueError("Theme returned wrong frame format")
    if profile.shape == "round":
        mask = Image.new("L", profile.size)
        ImageDraw.Draw(mask).ellipse(
            (0, 0, profile.width - 1, profile.height - 1), fill=255
        )
        picture = Image.composite(picture, Image.new("RGB", profile.size), mask)
    return picture


def orient(frame, degrees):
    if degrees == 0:
        return frame
    return frame.transpose(
        {
            90: Image.Transpose.ROTATE_270,
            180: Image.Transpose.ROTATE_180,
            270: Image.Transpose.ROTATE_90,
        }[degrees]
    )


def number(value, low=0, high=100):
    if type(value) in (int, float) and low <= value <= high and math.isfinite(value):
        return value
    return None
