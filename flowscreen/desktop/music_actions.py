"""Music playback preferences and local lyric commands."""

import base64

from . import lyrics, music


def provider(ctrl, data):
    action = data["action"]
    if action == "lyricPriority":
        field, value = "lyric_priority", data.get("priority")
        if value not in lyrics.PRIORITIES or (
            value == "netease" and not ctrl.lyric_netease
        ):
            raise ValueError("请先允许使用网易云音乐")
    else:
        field = "lyric_online" if action == "lyricOnline" else "lyric_netease"
        value = data.get("enabled")
        if type(value) is not bool:
            raise ValueError("联网选项无效")
    old, previous_priority = getattr(ctrl, field), ctrl.lyric_priority
    setattr(ctrl, field, value)
    if not ctrl.lyric_netease and ctrl.lyric_priority == "netease":
        ctrl.lyric_priority = "auto"
    try:
        ctrl.save()
    except OSError:
        ctrl.lyric_priority = previous_priority
        setattr(ctrl, field, old)
        raise


def lyrics_file(ctrl, data):
    action = data["action"]
    if action == "lyricFile":
        payload = data.get("content")
        if not isinstance(payload, str) or len(payload) > 710000:
            raise ValueError("LRC 不能超过 512 KB")
        lyrics.upload(
            music.reader.track,
            data.get("key"),
            base64.b64decode(payload, validate=True),
        )
    lyrics.library.invalidate()
    ctrl.lyric_revision += 1
    ctrl.save()


def automatic(ctrl, data):
    if type(data.get("enabled")) is not bool:
        raise ValueError("自动切换选项无效")
    back = ctrl.music_switch.back
    ctrl.music_auto = data["enabled"]
    ctrl.music_switch = music.Switch()
    if not ctrl.music_auto and ctrl.mode == "music" and back:
        ctrl.change(back if back in ctrl.names else ctrl.order[0], automatic=True)
    else:
        ctrl.save()
