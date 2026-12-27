"""Per-tab edit sessions, custom templates and validated layout changes."""

import uuid

from . import layout, liveface, music_art
from .appearance import store
from .catalog import PRESET_NAMES, PRESETS


def session(ctrl, data):
    action = data["action"]
    owner = data.get("editor")
    if not isinstance(owner, str) or not 1 <= len(owner) <= 64:
        raise ValueError("请重新打开布局编辑器")
    drafts = ctrl.layout_edits.copy()
    layouts = ctrl.layouts.copy()
    if action == "closeEditor":
        keys = [k for k, (tab, _) in drafts.items() if tab == owner]
        if not keys:
            return
    else:
        keys = [data["id"]]
    for key in keys:
        if key not in ctrl.names:
            raise ValueError("页面不存在")
        if action == "beginLayout":
            if key in drafts:
                other, original = drafts[key]
                if data.get("takeOver") != other:
                    raise ValueError("此页正在其他窗口编辑")
            else:
                original = layouts.get(key)
                if not original or not original["enabled"]:
                    # Match the currently displayed classic page on first edit.
                    spec = layout.preset(
                        key,
                        ctrl.styles[key],
                        "current",
                        ctrl.videos.get(key, {}).get("options"),
                    )
                    layouts[key] = layout.validate(
                        key, spec, ctrl.videos.keys() | ctrl.custom.keys()
                    )
            drafts[key] = (owner, original)
        else:
            if key not in drafts or drafts[key][0] != owner:
                raise ValueError("编辑状态已改变，请重新打开布局编辑器")
            _, original = drafts.pop(key)
            if action != "saveLayout":
                if original is None:
                    del layouts[key]
                else:
                    layouts[key] = original
    previous = ctrl.layouts, ctrl.layout_edits
    ctrl.layouts, ctrl.layout_edits = layouts, drafts
    try:
        ctrl.save()
    except Exception:
        ctrl.layouts, ctrl.layout_edits = previous
        raise


def _update_template(ctrl, data):
    templates = ctrl.templates.copy()
    if data["action"] == "deleteTemplate":
        key = data["template"]
        if key not in templates:
            raise ValueError("模板已被移除")
        del templates[key]
    else:
        spec = ctrl.layouts.get(data["id"])
        if (
            not spec
            or not spec["enabled"]
            or not spec["source"]
            or not spec["layers"]["media"]["on"]
        ):
            raise ValueError("请先显示素材图层")
        name = data.get("name")
        if (
            not isinstance(name, str)
            or not name.isprintable()
            or not 1 <= len(name.strip()) <= 24
        ):
            raise ValueError("模板名称需为 1 至 24 个可显示字符")
        name = name.strip()
        if name.casefold() in PRESET_NAMES or any(
            t["name"].casefold() == name.casefold() for t in templates.values()
        ):
            raise ValueError("此名称已使用，请换一个名称")
        key = uuid.uuid4().hex
        # A reusable style contains no source identifier, path or crop.
        templates[key] = dict(
            name=name,
            style={f: spec[f] for f in ("height", "layers", "order", "background")},
        )
    store(ctrl.template_file, templates)
    ctrl.templates = templates
    return key


def template(ctrl, data):
    action = data["action"]
    if (
        action == "saveTemplate"
        and data.get("editor") != ctrl.layout_edits.get(data["id"], (None,))[0]
    ):
        raise ValueError("编辑状态已改变，请重新打开布局编辑器")
    result = _update_template(ctrl, data)
    return result


def preview(ctrl, data):
    k = data["id"]
    if k not in ctrl.names:
        raise ValueError("页面不存在")
    if data.get("editor") != ctrl.layout_edits.get(k, (None,))[0]:
        raise ValueError("编辑状态已改变，请重新打开布局编辑器")
    if data.get("preset") == "prior":
        prior = ctrl.layout_edits.get(k, (None, None))[1]
        if not prior or prior["enabled"]:
            raise ValueError("没有可导入的历史布局")
        spec = dict(prior, enabled=True)
    elif data.get("preset") == "default":
        kind = "plain" if k in ctrl.videos or k in ctrl.custom else "current"
        spec = layout.preset(k, liveface.preset(k), kind)
    elif "template" in data:
        entry = ctrl.templates.get(data["template"])
        current = ctrl.layouts.get(k)
        if not entry or not current or not current["source"]:
            raise ValueError("请选择可用的素材和模板")
        # Keep the target page's own image/video and framing.
        spec = dict(current, enabled=True)
        if "background" in entry["style"]:
            spec["background"] = entry["style"]["background"]
        else:
            spec.pop("background", None)
        for field in ("height", "order", "layers"):
            spec[field] = entry["style"][field]
    elif data.get("preset") == "music" and k == "music":
        spec = layout.preset(k, ctrl.styles[k])
    elif "preset" in data:
        kind = data["preset"]
        if kind != "current" and kind not in PRESETS:
            raise ValueError("模板无效")
        spec = layout.preset(
            ctrl.layouts.get(k, {}).get("source") or k,
            ctrl.styles[k],
            kind,
            ctrl.videos.get(k, {}).get("options"),
        )
        if k in ctrl.layouts:
            for field in ("fit", "panX", "panY", "zoom", "background"):
                spec[field] = ctrl.layouts[k][field]
            for layer in ctrl.layouts[k]["order"] if kind == "current" else ():
                if layer in music_art.LAYERS:
                    spec["layers"][layer] = ctrl.layouts[k]["layers"][layer]
                if layer.startswith("sensor_"):
                    spec["order"].append(layer)
                    spec["layers"][layer] = ctrl.layouts[k]["layers"][layer]
        if kind in PRESETS and PRESETS[kind]["cover"]:
            spec.update(fit="cover", zoom=max(100, spec["zoom"]))
    else:
        spec = data["spec"]
    spec = layout.validate(k, spec, ctrl.videos.keys() | ctrl.custom.keys())
    previous = ctrl.layouts
    ctrl.layouts = {**previous, k: spec}
    try:
        ctrl.save()
    except OSError:
        ctrl.layouts = previous
        raise
