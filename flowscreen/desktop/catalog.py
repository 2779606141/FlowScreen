"""Names shared by the dashboard and renderer. Media presets are data only."""

import json
import re
from pathlib import Path

PAGES = {
    "glass": "玻璃光带",
    "music": "音乐律动",
    "ai": "AI 监控",
    "multi": "AI 多任务",
    "perf": "性能曲线",
    "memory": "内存空间",
    "week": "一周日历",
}
CARDS = ("glass", "perf", "memory", "week", "ai", "multi")
MUSIC = {
    "lyrics": "同步歌词",
    "aura": "流光背景",
    "disc": "唱片封面",
    "songProgress": "播放进度",
    "songTitle": "歌名",
    "songArtist": "歌手",
    "songTime": "播放时间",
    "spectrum": "实时频谱",
}
LABELS = {
    **{key: PAGES[key] for key in CARDS},
    "media": "素材",
    "clock": "时间",
    "date": "日期",
    "cpu": "CPU",
    "gpu": "GPU",
    **MUSIC,
}
RESERVED = {"current", "default", "music", "prior"}


def load_presets(folder):
    found = {}
    names = set()
    fields = {"name", "description", "rank", "base", "height", "cover", "layers"}
    for path in sorted(folder.glob("*.json")):
        key = path.stem
        item = json.loads(path.read_text(encoding="utf-8-sig"))
        if (
            not re.fullmatch(r"[a-z][a-z0-9_-]{0,39}", key)
            or key in RESERVED
            or not isinstance(item, dict)
            or item.keys() != fields
            or not isinstance(item["name"], str)
            or not item["name"].strip()
            or item["name"].casefold() in names
            or not isinstance(item["description"], str)
            or type(item["rank"]) is not int
            or type(item["height"]) is not int
            or not 2 <= item["height"] <= 100
            or type(item["cover"]) is not bool
            or item["base"] not in ("compact", "standard")
            or not isinstance(item["layers"], dict)
            or "media" not in item["layers"]
            or any(
                k not in LABELS or not isinstance(v, dict) or "on" in v
                for k, v in item["layers"].items()
            )
        ):
            raise ValueError(f"Invalid media preset: {path.name}")
        names.add(item["name"].casefold())
        found[key] = item
    return dict(sorted(found.items(), key=lambda pair: pair[1]["rank"]))


PRESETS = load_presets(Path(__file__).with_name("templates"))
PRESET_NAMES = frozenset(item["name"].casefold() for item in PRESETS.values())


def apply_preset(spec, definition):
    """Merge visible widget options into a fresh layout. Never mutate the catalog."""
    spec["height"] = definition["height"]
    overrides = definition["layers"]
    for key, layer in spec["layers"].items():
        layer["on"] = key in overrides
        if layer["on"]:
            layer.update(overrides[key])
    return spec
