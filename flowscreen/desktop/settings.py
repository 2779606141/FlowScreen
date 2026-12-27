"""Snapshot the committed layouts plus the current transient frame for the renderer."""

import time

from .appearance import store


def saved_layouts(ctrl):
    saved = ctrl.layouts.copy()
    for key, (_, original) in ctrl.layout_edits.items():
        if original is None:
            saved.pop(key, None)
        else:
            saved[key] = original
    return saved


def save(ctrl, path):
    generation = max(time.time_ns() // 1000000, ctrl.generation + 1)
    cfg = dict(
        first=ctrl.first,
        order=ctrl.order,
        last=ctrl.mode,
        musicAuto=ctrl.music_auto,
        musicReturn=ctrl.music_switch.back,
        lyricOnline=ctrl.lyric_online,
        lyricNetease=ctrl.lyric_netease,
        lyricPriority=ctrl.lyric_priority,
        lyricRevision=ctrl.lyric_revision,
        custom=ctrl.custom,
        videos=ctrl.videos,
        styles=ctrl.styles,
        scenes=ctrl.scenes,
        generation=generation,
    )
    if ctrl.media_links:
        cfg["mediaLinks"] = ctrl.media_links
    saved = saved_layouts(ctrl)
    if saved:
        cfg["layouts"] = saved
    if ctrl.mode in ctrl.layout_edits:
        cfg["layoutPreview"] = {ctrl.mode: ctrl.layouts[ctrl.mode]}
    for attempt in range(4):
        try:
            store(path, cfg)
            break
        except PermissionError:
            if attempt == 3:
                raise
            time.sleep(0.015)
    ctrl.generation = generation
