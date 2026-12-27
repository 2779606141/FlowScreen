"""Layout defaults, migration of older pages and validation of editor input."""

import re

from . import liveface, music_art
from .appearance import OPTIONS
from .catalog import CARDS, PRESETS, apply_preset

RANGES = {"x": (0, 100), "y": (0, 100), "size": (20, 100), "opacity": (5, 100)}
FRAME = {"height": (2, 100), "zoom": (1, 400), "panX": (0, 100), "panY": (0, 100)}


def preset(page, style, kind="current", video=None, fit="cover"):
    media = page.startswith(("u", "v"))
    primary = "media" if media else page
    definition = PRESETS.get(kind) if media else None
    full = (
        definition["base"] == "compact"
        if definition
        else kind == "full" or (kind == "current" and video is not None)
    )
    plain = kind == "plain"
    multi = page == "multi"
    layers = {}

    def add(key, on, x, y, size, **extra):
        layers[key] = dict(on=on, x=x, y=y, size=size, opacity=100, **extra)

    add("media", media, 50, 50, 100)
    for key in CARDS:
        add(
            key,
            key == primary,
            50,
            50,
            100,
            clear=False,
            **({"native": True} if key == "multi" else {}),
        )
    show = not plain and not multi and page != "music"
    add(
        "clock",
        show,
        50,
        5 if full else 0,
        27 if full else style["size"],
        look="badge" if full else style["clock"],
        ink=style["ink"],
        shade=55 if full else 0,
    )
    add("date", show and full, 50, 19, 27, look="short", ink="white", shade=45)
    for key, x in (("cpu", 21), ("gpu", 79)):
        add(
            key,
            show and not full,
            x,
            96,
            23 if full else 27,
            look="badge" if full else style["dial"],
            font=style["temp"],
            palette=style["palette"],
            ink=style["digits"] if not full else "white",
            shade=60 if full else 0,
        )
        if not full and style["dial"] in ("bar", "steps"):
            layers[key].update(size=39, x=15 if key == "cpu" else 85)
    options = video if video and kind == "current" else {}
    if options:
        for key in ("clock", "cpu", "gpu"):
            slot = options[key]
            obj = layers[key]
            obj.update(
                on=slot >= 0,
                x=(6, 50, 94)[slot % 3],
                y=(5, 50, 95)[slot // 3],
                shade=options["shade"],
                ink=options["ink"],
                size=max(20, round(obj["size"] * options["size"] / 100)),
            )
        layers["date"]["on"] = False
    for name, (x, y, width, look) in music_art.LAYERS.items():
        extra = (
            {}
            if name in ("disc", "aura")
            else {
                "ink": "auto"
                if name in ("spectrum", "songProgress", "songTime")
                else "white"
            }
        )
        if name == "lyrics":
            extra.update(scale=100, offset=0, shade=0)
        add(name, page == "music", x, y, width, look=look, **extra)
    spec = dict(
        enabled=True,
        source=page if media else "",
        fit=fit,
        height=100 if full or plain else 40,
        background="#000000",
        panX=options.get("x", 50),
        panY=options.get("y", 50),
        zoom=options.get("zoom", 100),
        layers=layers,
        order=list(layers),
        **({"musicAlt": music_art.alternate(True)} if page == "music" else {}),
    )
    return apply_preset(spec, definition) if definition else spec


def editor_defaults(page, style, spec):
    """Use the same geometry as the renderer, including the no-lyrics page."""
    if not spec:
        return None
    full = bool(spec["source"] and spec["height"] == 100)
    defaults = preset(page, style, "full" if full else "current")
    if page == "music" and not spec["layers"]["lyrics"]["on"]:
        for name, pos in defaults["musicAlt"].items():
            defaults["layers"][name].update(pos)
    return {k: defaults[k] for k in (*FRAME, "fit", "layers")}


def validate(page, spec, sources):
    template = preset(page, liveface.preset(page))

    def check(value, expected, limits, choices):
        if not isinstance(value, dict) or value.keys() != expected.keys():
            raise ValueError("布局字段不完整")
        for k, default in expected.items():
            v = value[k]
            if (
                type(v) is not type(default)
                or (k in limits and not limits[k][0] <= v <= limits[k][1])
                or (k in choices and v not in choices[k])
            ):
                raise ValueError("布局参数无效")

    if page == "music" and isinstance(spec, dict) and "musicAlt" not in spec:
        spec = dict(spec, musicAlt={})
    if isinstance(spec, dict) and "background" not in spec:
        # Old height was a percentage of frame width, not screen height.
        try:
            width = spec["layers"]["media"]["size"]
            ratio = spec["height"]
            if (
                type(width) is not int
                or type(ratio) is not int
                or not 10 <= ratio <= 100
            ):
                raise ValueError("旧版画框尺寸无效")
            spec = dict(spec, background="#000000", height=round(width * ratio / 100))
        except (KeyError, TypeError):
            raise ValueError("旧版画框尺寸无效") from None
    check(spec, template, FRAME, {"fit": ("cover", "contain")})
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", spec["background"]):
        raise ValueError("背景颜色无效")
    # Upgrade older saved pages without changing layer positions or visibility.
    if page != "music" and not music_art.LAYERS.keys() & spec["layers"].keys():
        spec = dict(
            spec,
            layers={
                **spec["layers"],
                **{k: template["layers"][k] for k in music_art.LAYERS},
            },
            order=[*spec["order"], *music_art.LAYERS],
        )
    if "lyrics" not in spec["layers"]:
        # Only reflow the stock music page. Never cover a hand-positioned component.
        stock = page == "music" and spec["order"] == template["order"][:-1]
        if stock:
            for name, layer in template["layers"].items():
                if name == "lyrics":
                    continue
                expected = layer.copy()
                if name in music_art.ORIGINAL:
                    x, y, width, look = music_art.ORIGINAL[name]
                    expected.update(x=x, y=y, size=width, look=look)
                if spec["layers"].get(name) != expected:
                    stock = False
                    break
        if stock:
            spec = dict(spec, layers=template["layers"], order=template["order"])
        else:
            spec = dict(
                spec,
                layers={
                    **spec["layers"],
                    "lyrics": dict(template["layers"]["lyrics"], on=False),
                },
                order=[*spec["order"], "lyrics"],
            )
    if page == "music" and not spec["enabled"]:
        raise ValueError("音乐页需要启用布局")
    for key, item in spec["layers"].items():
        if key in template["layers"]:
            continue
        if (
            len(template["order"]) >= len(CARDS) + 5 + len(music_art.LAYERS) + 32
            or not isinstance(key, str)
            or not re.fullmatch(r"sensor_[0-9a-f]{16}", key)
            or not isinstance(item, dict)
        ):
            raise ValueError("传感器图层无效，每页最多 32 个")
        template["layers"][key] = dict(
            on=True,
            x=50,
            y=50,
            size=38,
            opacity=100,
            id="",
            label="",
            ink="white",
            shade=60,
            look="stack",
            digits="auto",
        )
        template["order"].append(key)
    if not all(isinstance(k, str) for k in spec["order"]) or sorted(
        spec["order"]
    ) != sorted(template["order"]):
        raise ValueError("图层顺序无效")
    check(spec["layers"], template["layers"], {}, {})
    for key, item in spec["layers"].items():
        choices = {
            "ink": OPTIONS["ink"],
            "palette": OPTIONS["palette"],
            "font": OPTIONS["temp"],
        }
        if key == "date":
            choices["look"] = ("short", "long", "weekday")
        elif key == "clock":
            choices["look"] = ("badge", *OPTIONS["clock"])
        elif key in ("cpu", "gpu"):
            choices.update(
                look=("badge", *OPTIONS["dial"]), ink=liveface.FIELDS["digits"]
            )
        if key in music_art.LAYERS:
            choices.update(look=music_art.LOOKS[key], ink=(*OPTIONS["ink"], "auto"))
        if key.startswith("sensor_"):
            choices.update(
                look=("stack", "line", "value"), digits=("auto", "0", "1", "2", "3")
            )
        check(
            item,
            template["layers"][key],
            dict(
                RANGES,
                size=(2, 100) if key == "media" else RANGES["size"],
                shade=(0, 100),
                scale=(70, 145),
                offset=(-10000, 10000),
            ),
            choices,
        )
        if key.startswith("sensor_") and (
            not re.fullmatch(r"[0-9a-f]{24}", item["id"])
            or not 1 <= len(item["label"]) <= 32
            or not item["label"].isprintable()
            or not item["label"].strip()
        ):
            raise ValueError("请填写 1 到 32 个可打印字符作为名称")
    if (spec["source"] or spec["layers"]["media"]["on"]) and spec[
        "source"
    ] not in sources:
        raise ValueError("请从页面库选择可用的图片、视频或场景")
    if page == "music":
        if not spec["musicAlt"]:
            spec = dict(
                spec, musicAlt=music_art.alternate(spec["layers"]["lyrics"]["on"])
            )
        expected = template["musicAlt"]
        check(spec["musicAlt"], expected, {}, {})
        for key, position in spec["musicAlt"].items():
            check(position, expected[key], RANGES, {"look": music_art.LOOKS[key]})
    return spec
