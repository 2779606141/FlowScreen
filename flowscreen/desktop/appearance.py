import io
import json
import os
import uuid
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from .config import DATA

ROOT = Path(__file__).resolve().parent

RES = DATA / "studio"
FONTS = ROOT / "fonts"
WEB = ROOT / "web"
DEFAULT = dict(
    clock="wide", temp="electro", dial="ring", palette="heat", size=100, ink="white"
)
OPTIONS = dict(
    clock=("wide", "electro", "segment"),
    temp=("wide", "electro", "segment"),
    dial=("ring", "tick", "bar", "steps"),
    palette=("heat", "mint", "ice", "mono", "coral"),
    size=(84, 92, 100),
    ink=("white", "ice", "mint"),
)
PALETTES = {
    "heat": [
        "#48EDB4",
        "#95E98B",
        "#E0E668",
        "#FFBE52",
        "#FF8950",
        "#FF5C51",
        "#FF384D",
    ],
    "mint": ["#56EDC0", "#56EDC0"],
    "ice": ["#77DAFF", "#958AFF"],
    "mono": ["#FAFCFF", "#FAFCFF"],
    "coral": ["#FFAF72", "#FF7186"],
}
CLOCKS = {"wide": "FlowWide", "electro": "ClockElectro", "segment": "ClockSegment"}
TEMPS = {"wide": "TempWide", "electro": "FlowReadout", "segment": "TempSegment"}
INK = {"white": "#FFFFFF", "ice": "#B7E4FF", "mint": "#ACF4DE"}


def atomic(file, data):
    tmp = file.with_name("." + file.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, file)
    finally:
        tmp.unlink(missing_ok=True)


def store(file, data):
    atomic(file, json.dumps(data, ensure_ascii=False).encode("utf-8"))


def read(file, otherwise=None):
    try:
        return json.loads(file.read_bytes())
    except (OSError, ValueError):
        return otherwise


def png(im):
    b = io.BytesIO()
    im.save(b, format="PNG")
    return b.getvalue()


@lru_cache(maxsize=18)
def font(name, size):
    return ImageFont.truetype(str(FONTS / (name + ".ttf")), size)
