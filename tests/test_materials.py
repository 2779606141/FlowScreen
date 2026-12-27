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
