"""Display settings for AI layouts. No sample task state is persisted."""

from .liveface import FIELDS

OPTIONS = {k: FIELDS[k] for k in ("clock", "ink", "size")}
OPTIONS.update(
    tokens=(True, False),
    duration=(True, False),
    quota=(True, False),
    notes=(0, 1, 2, 3),
    recent=(0, 1, 2, 3),
    period=(5, 8, 12, 20),
    banner=(0, 15, 30, 60, 90),
    accent=("amber", "rose", "sky"),
    done=(True, False),
    failed=(True, False),
    stopped=(True, False),
)


def defaults(style):
    return dict(
        clock=style["clock"],
        ink=style["ink"],
        size=style["size"],
        tokens=True,
        duration=True,
        quota=True,
        notes=3,
        recent=3,
        period=8,
        banner=90,
        accent="amber",
        done=True,
        failed=True,
        stopped=True,
    )


def checked(value):
    if (
        not isinstance(value, dict)
        or value.keys() != OPTIONS.keys()
        or any(
            type(value[k]) is not type(values[0]) or value[k] not in values
            for k, values in OPTIONS.items()
        )
    ):
        raise ValueError("场景设置无效")
    return dict(value)


def resolve(style, profiles, n):
    base = defaults(style)
    if not isinstance(profiles, dict):
        return base
    try:
        return checked({**base, **profiles.get(str(min(7, n)), {})})
    except (ValueError, TypeError):
        return base


def all_scenes(style, profiles):
    return {str(i): resolve(style, profiles, i) for i in range(8)}
