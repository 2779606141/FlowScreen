"""Dashboard action names and their handlers. Native picker dialogs run outside the state lock."""

from . import layout_editor, liveface, media_actions, music_actions, scenes


def show(ctrl, data):
    ctrl.change(data["id"])


def playlist(ctrl, data):
    items = data["order"]
    first = data["first"]
    if (
        not items
        or type(items) is not list
        or len(set(items)) != len(items)
        or any(x not in ctrl.names for x in items)
    ):
        raise ValueError("轮换列表至少保留一页")
    if first not in items + ["last"]:
        first = items[0]
    ctrl.order = items
    ctrl.first = first
    ctrl.save()


def scene(ctrl, data):
    key = data["scene"]
    if type(key) is not str or key not in ctrl.scenes:
        raise ValueError("找不到该场景")
    old = ctrl.scenes[key]
    ctrl.scenes[key] = scenes.checked(data["value"])
    try:
        ctrl.save()
    except Exception:
        ctrl.scenes[key] = old
        raise


def appearance(ctrl, data):
    k = data["id"]
    if k not in ctrl.names:
        raise ValueError("找不到该页面")
    old = ctrl.styles[k]
    ctrl.styles[k] = liveface.validate(data["style"])
    try:
        ctrl.save()
    except Exception:
        ctrl.styles[k] = old
        raise


PICKERS = {"removeFolder", "pickFolder", "pickVideo", "addMaterial"}
HANDLERS = {
    "show": show,
    "playlist": playlist,
    "scene": scene,
    "appearance": appearance,
    "lyricOnline": music_actions.provider,
    "lyricNetease": music_actions.provider,
    "lyricPriority": music_actions.provider,
    "lyricFile": music_actions.lyrics_file,
    "lyricRetry": music_actions.lyrics_file,
    "musicAuto": music_actions.automatic,
    "addVideo": media_actions.add_video,
    "recordScene": media_actions.record_scene,
    "cancelConversion": media_actions.cancel_conversion,
    "video": media_actions.video,
    "upload": media_actions.upload,
    "remove": media_actions.remove,
    "beginLayout": layout_editor.session,
    "saveLayout": layout_editor.session,
    "cancelLayout": layout_editor.session,
    "closeEditor": layout_editor.session,
    "saveTemplate": layout_editor.template,
    "deleteTemplate": layout_editor.template,
    "layout": layout_editor.preview,
}


def dispatch(ctrl, data):
    action = data["action"]
    if action in PICKERS:
        result = media_actions.pick_media(ctrl, data)
        return dict(**ctrl.state(), result=result)
    handler = HANDLERS.get(action)
    if handler is None:
        raise ValueError("操作无效")
    with ctrl.lock:
        result = handler(ctrl, data)
        return dict(**ctrl.state(), result=result if result is not None else "")
