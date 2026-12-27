"""Media pickers, conversion and safe removal of page assets."""

from . import videocache, wallpaper
from .conversion import discard


def pick_media(ctrl, data):
    if data.get("action") == "removeFolder":
        ctrl.library.disconnect(data["id"])
        return ""
    if data.get("action") in ("pickFolder", "pickVideo", "addMaterial"):
        from .localvideo import choose, pick

        if not ctrl.picking.acquire(blocking=False):
            raise ValueError("请先完成当前的素材选择")
        try:
            if data["action"] == "pickFolder":
                key = ctrl.library.connect(choose(folder=True))
            elif data["action"] == "addMaterial":
                key = ctrl.library.add(ctrl, data)
            else:
                key = pick(ctrl)
            return key
        finally:
            ctrl.picking.release()


def add_video(ctrl, data):
    result = data["id"]
    if result not in ctrl.videos:
        if wallpaper.SCENE.fullmatch(result):
            ctrl.conversion.start(result, data.get("seconds", 5))
        else:
            if wallpaper.LOCAL.fullmatch(result):
                raise ValueError("请通过导入按钮选择本地文件")
            ctrl.add_movie(result, wallpaper.resolve(result)[2][:32])
    return result


def record_scene(ctrl, data):
    result = data["id"]
    if result not in ctrl.videos or not wallpaper.SCENE.fullmatch(result):
        raise ValueError("找不到已添加的场景")
    ctrl.conversion.start(result, data["seconds"])
    return result


def cancel_conversion(ctrl, data):
    if (
        ctrl.conversion.status.get("busy")
        and ctrl.conversion.status["id"] == data["id"]
    ):
        ctrl.conversion.cancel()


def video(ctrl, data):
    key = data["id"]
    if key not in ctrl.videos:
        raise ValueError("找不到此视频")
    options = wallpaper.checked(data["options"])
    title = str(data.get("title", ctrl.names[key])).strip()[:32]
    if not title:
        raise ValueError("请填写名称")
    ctrl.videos[key] = dict(ctrl.videos[key], title=title, options=options)
    ctrl.names[key] = title
    ctrl.save()


def upload(ctrl, data):
    result = ctrl.add_image(data)
    return result


def remove(ctrl, data):
    k = data["id"]
    if ctrl.conversion.status.get("busy") and ctrl.conversion.status["id"] == k:
        raise ValueError("请先取消正在进行的转换")
    if (
        (k not in ctrl.custom and k not in ctrl.videos)
        or k in ctrl.order
        or k == ctrl.mode
    ):
        raise ValueError("请先将素材移出轮换并切换到其他页面")
    if k in ctrl.layout_edits or any(
        original and original["source"] == k
        for _, original in ctrl.layout_edits.values()
    ):
        raise ValueError("请先保存或取消相关页面的布局编辑")
    for page, spec in ctrl.layouts.items():
        if page != k and spec["source"] == k and spec["layers"]["media"]["on"]:
            raise ValueError(f"请先在「{ctrl.names[page]}」的布局中隐藏或更换此素材")
    for page, spec in list(ctrl.layouts.items()):
        if page != k and spec["source"] == k:
            ctrl.layouts[page] = dict(spec, source="")
    ctrl.names.pop(k)
    ctrl.media_links = {a: v for a, v in ctrl.media_links.items() if v != k}
    ctrl.custom.pop(k, None)
    removed = ctrl.videos.pop(k, None)
    ctrl.layouts.pop(k, None)
    ctrl.styles.pop(k)
    ctrl.save()
    if removed:
        wallpaper.video_aspects.pop(k, None)
        videocache.remove(k)
    if wallpaper.SCENE.fullmatch(k):
        discard(wallpaper.loop_path(k, removed.get("clip", "")))
        if ctrl.conversion.status.get("id") == k:
            ctrl.conversion.status = {}
    if wallpaper.LOCAL.fullmatch(k):
        from .localvideo import forget

        forget(k)
    if k.startswith("u"):
        file = ctrl.media_path(k)
        if file.exists():
            file.rename(file.with_suffix(".bak"))
        source = file.with_suffix(".source")
        if source.exists():
            source.rename(file.with_suffix(".source.bak"))
