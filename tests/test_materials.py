import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image


@unittest.skipUnless(sys.platform == "win32", "Windows desktop")
class Materials(unittest.TestCase):
    def setUp(self):
        from flowscreen.desktop import materials, panel

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.folder = self.home / "素材"
        self.folder.mkdir()
        self.m = materials
        self.p = panel
        mode = patch.multiple(
            panel,
            RES=self.home,
            CONF=self.home / "settings.json",
            MEDIA=self.home / "media",
            receipt=lambda *a: (None, None, None, None),
            sleeping=lambda: False,
        )
        mode.start()
        self.addCleanup(mode.stop)

    def test_installed_executable_not_leftover_subscription(self):
        library = self.home / "steamapps"
        workshop = library / "workshop/content/431960"
        workshop.mkdir(parents=True)
        with patch.object(self.m.w, "libraries", return_value=[workshop]):
            self.assertFalse(self.m.installed())
            engine = library / "common/wallpaper_engine/wallpaper64.exe"
            engine.parent.mkdir(parents=True)
            engine.touch()
            self.assertTrue(self.m.installed())

    def test_folder_lifetime_and_selection(self):
        folder = self.folder
        sub = folder / "子目录"
        sub.mkdir()
        photo = sub / "夜景.PNG"
        Image.new("RGB", (20, 30), "navy").save(photo)
        (folder / "文件.txt").touch()
        ctrl = self.p.Controller()
        original = ctrl.mode
        with patch("flowscreen.desktop.localvideo.choose", return_value=str(folder)):
            key = ctrl.apply({"action": "pickFolder"})["result"]
            self.assertEqual(ctrl.apply({"action": "pickFolder"})["result"], key)
        library = ctrl.library
        rows = library.scan()
        self.assertEqual(len(rows["folders"]), 1)
        self.assertEqual(len(rows["items"]), 1)
        self.assertNotIn(self.home.name, json.dumps(rows))
        item = rows["items"][0]["id"]
        with self.assertRaises(ValueError):
            library.resolve(str(photo))
        cmd = dict(action="addMaterial", id=item, layout="band")
        page = ctrl.apply(cmd)["result"]
        self.assertEqual(ctrl.mode, original)
        self.assertEqual(ctrl.apply(cmd)["result"], page)
        other = self.p.Controller()
        film = folder / "新增.MP4"
        film.touch()
        rows = other.library.scan()
        self.assertEqual({r["kind"] for r in rows["items"]}, {"image", "video"})
        self.assertEqual(other.media_links[item], page)
        other.apply({"action": "removeFolder", "id": key})
        self.assertNotIn(key, self.p.Controller().library.roots)
        self.assertIn(page, other.custom)
        self.assertTrue(photo.exists())
        with self.assertRaises(ValueError):
            other.library.resolve(item)

    def test_deleted_or_unavailable(self):
        lib = self.m.Library(self.home)
        lib.connect(self.folder)
        (self.folder / "a.mkv").touch()
        key = lib.scan()["items"][0]["id"]
        (self.folder / "a.mkv").unlink()
        with self.assertRaises((ValueError, OSError)):
            lib.resolve(key)
        self.folder.rmdir()
        result = lib.scan()
        self.assertEqual(result["items"], [])
        self.assertTrue(result["folders"][0]["warning"])
        self.assertEqual(lib.connect(None), "")

    def test_plain_framing_and_independent_saved_style(self):
        import copy

        from flowscreen.desktop import layout

        ctrl = self.p.Controller()
        image = Image.new("RGB", (900, 300), "red")
        image.paste("blue", (300, 0, 600, 300))
        image.save(self.folder / "a.png")
        ctrl.library.connect(self.folder)
        asset = ctrl.library.scan()["items"][0]["id"]
        key = ctrl.apply({"action": "addMaterial", "id": asset})["result"]
        spec = copy.deepcopy(ctrl.layouts[key])
        self.assertEqual([k for k, v in spec["layers"].items() if v["on"]], ["media"])
        view = layout.framing(spec)
        self.assertEqual(layout.frame(image, view).getpixel((4, 240)), (0, 0, 255))
        complete = layout.frame(image, dict(view, zoom=33))
        self.assertEqual(complete.getpixel((4, 240)), (255, 0, 0))
        self.assertEqual(complete.getbbox(), (0, 160, 480, 320))
        self.assertEqual(
            complete.tobytes(), layout.frame(image, dict(view, fit="contain")).tobytes()
        )
        spec.update(panX=75, zoom=120)
        spec["layers"]["date"].update(on=True, size=39)
        ctrl.apply(dict(action="layout", id=key, spec=spec))
        save = dict(action="saveTemplate", id=key, name="日期模板")
        template = ctrl.apply(save)["result"]
        with self.assertRaises(ValueError):
            ctrl.apply(save)
        self.assertNotIn(key, ctrl.template_file.read_text("utf8"))
        ctrl.apply(dict(action="remove", id=key))
        ctrl = self.p.Controller()
        ctrl.add_movie("v123", "Demo")
        movie = ctrl.layouts["v123"]
        self.assertEqual([k for k, v in movie["layers"].items() if v["on"]], ["media"])
        ctrl.apply(dict(action="layout", id="v123", template=template))
        updated = ctrl.layouts["v123"]
        self.assertEqual(
            (updated["source"], updated["panX"], updated["zoom"]), ("v123", 50, 100)
        )
        self.assertTrue(updated["layers"]["date"]["on"])
        self.assertEqual(updated["layers"]["date"]["size"], 39)
        ctrl.apply(dict(action="deleteTemplate", template=template))
        self.assertEqual(self.p.Controller().layouts["v123"], updated)
        self.assertEqual(self.p.Controller().templates, {})

    def test_layout_session(self):
        from flowscreen.desktop import layout

        c = self.p.Controller()
        key = "v123"
        c.add_movie(key, "Test")
        c.change(key)
        original = c.layouts[key]

        def edit(action, **kw):
            return c.apply(dict(action=action, editor="tab", id=key, **kw))

        edit("beginLayout")
        edit("layout", preset="band")
        preview = c.layouts[key]
        self.assertNotEqual(original, preview)
        self.assertEqual(layout.active(self.p.read(self.p.CONF), key), preview)
        self.assertEqual(self.p.Controller().layouts[key], original)
        with self.assertRaises(ValueError):
            c.apply(dict(action="saveLayout", editor="other", id=key))
        c.change("glass")
        c.change(key)
        self.assertEqual(c.layouts[key], preview)
        edit("cancelLayout")
        self.assertEqual(c.layouts[key], original)
        edit("beginLayout")
        edit("layout", preset="band")
        edit("saveLayout")
        self.assertEqual(self.p.Controller().layouts[key], preview)
        edit("beginLayout")
        edit("layout", preset="default")
        self.assertEqual(c.layouts[key], original)
        c.apply(dict(action="beginLayout", editor="tab", id="glass"))
        edit("closeEditor")
        self.assertNotIn("glass", c.layouts)
        self.assertEqual(c.layouts[key], preview)
        self.assertNotIn("layoutPreview", self.p.read(self.p.CONF))
        c.apply(dict(action="layout", id=key, spec=dict(preview, enabled=False)))
        self.assertIn(key, edit("beginLayout")["priorLayouts"])
        edit("layout", preset="prior")
        self.assertEqual(c.layouts[key], preview)
        edit("cancelLayout")
        self.assertFalse(c.layouts[key]["enabled"])
        with self.assertRaises(ValueError):
            edit("layout", preset="plain")

    def test_full_band_and_custom_frame(self):
        from flowscreen.desktop import layout, wallpaper

        c = self.p.Controller()
        key = "v123"
        c.add_movie(key, "Test")
        spec = c.apply(dict(action="layout", id=key, preset="band"))["layouts"][key]
        self.assertEqual(spec["height"], 100)
        for widget in ("clock", "cpu", "gpu"):
            self.assertTrue(spec["layers"][widget]["on"])
            self.assertEqual(spec["layers"][widget]["shade"], 0)
        src = Image.new("RGB", (640, 360), "#4578ab")
        pic = layout.frame(src, layout.framing(spec))
        composite = layout.compose(spec, pic, None, "12:34", (42, 58))
        for y in [4, 235, 474]:
            self.assertEqual(composite.getpixel((1, y)), (69, 120, 171))
        spec = dict(spec, height=80, background="#123456")
        spec["layers"]["media"]["size"] = 50
        c.apply(dict(action="layout", id=key, spec=spec))
        view = wallpaper.Player.framing(layout.framing(spec))
        vid = wallpaper.crop(src, view)
        self.assertEqual(vid.size, (240, 384))
        result = layout.compose(spec, vid, None, "12:34", (42, 58))
        self.assertEqual(result.getpixel((20, 220)), (18, 52, 86))
        self.assertEqual(result.getpixel((240, 220)), (69, 120, 171))
        fit = layout.frame(src, layout.framing(dict(spec, fit="contain")))
        self.assertEqual(fit.getbbox(), (0, 0, 240, 384))
        self.assertEqual(fit.getpixel((120, 30)), (18, 52, 86))
        with self.assertRaises(ValueError):
            layout.validate(key, dict(spec, background="invalid"), {key})
        tid = c.apply(dict(action="saveTemplate", id=key, name="Extra"))["result"]
        c.apply(dict(action="layout", id=key, preset="plain"))
        c = self.p.Controller()
        restored = c.apply(dict(action="layout", id=key, template=tid))["layouts"][key]
        self.assertEqual(restored["background"], "#123456")
        self.assertEqual(restored["height"], 80)
        self.assertEqual(restored["layers"]["media"]["size"], 50)
        old = dict(spec, height=40)
        old.pop("background")
        migrated = layout.validate(key, old, {key})
        self.assertEqual(migrated["height"], 20)
        self.assertEqual(migrated["background"], "#000000")
        self.assertEqual(layout.validate(key, migrated, {key}), migrated)
