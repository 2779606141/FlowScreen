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
