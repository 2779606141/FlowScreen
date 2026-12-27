"""Built-in media presets must work for each source and each temperature style."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


@unittest.skipUnless(sys.platform == "win32", "Windows desktop")
class PresetTests(unittest.TestCase):
    def test_catalog_matches_layout_and_styles(self):
        from flowscreen.desktop import catalog, layout, liveface, music_art

        self.assertEqual(set(catalog.MUSIC), set(music_art.LAYERS))
        self.assertEqual(
            set(catalog.LABELS),
            set(layout.preset("glass", liveface.preset("glass"))["layers"]),
        )
        self.assertTrue({"band", "full", "plain"} <= catalog.PRESETS.keys())
        for key in ("u" + "1" * 32, "v123", "vs123"):
            for name, entry in catalog.PRESETS.items():
                for dial in liveface.FIELDS["dial"]:
                    with self.subTest(page=key, preset=name, dial=dial):
                        spec = layout.preset(
                            key, dict(liveface.preset(key), dial=dial), name
                        )
                        layout.validate(key, spec, {key})
                        self.assertEqual(
                            {k for k, item in spec["layers"].items() if item["on"]},
                            set(entry["layers"]),
                        )
                        self.assertEqual(spec["height"], entry["height"])

    def test_new_template_works_through_editor(self):
        from flowscreen.desktop import catalog, panel

        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            folder = home / "templates"
            folder.mkdir()
            path = folder / "top-date.json"
            definition = dict(
                name="顶部日期",
                description="日期在右上角",
                rank=80,
                base="compact",
                height=90,
                cover=False,
                layers={"media": {}, "date": {"x": 88, "y": 8}},
            )
            path.write_text(json.dumps(definition))
            with (
                patch.dict(catalog.PRESETS, catalog.load_presets(folder)),
                patch.multiple(
                    panel,
                    RES=home,
                    CONF=home / "settings.json",
                    MEDIA=home / "media",
                    receipt=lambda *args: (None, None, None, None),
                    sleeping=lambda: False,
                ),
            ):
                ctrl = panel.Controller()
                ctrl.add_movie("v123", "Example")
                ctrl.apply(dict(action="beginLayout", id="v123", editor="ui"))
                state = ctrl.apply(
                    dict(action="layout", id="v123", editor="ui", preset="top-date")
                )
                self.assertIn("top-date", state["layoutPresets"])
                spec = state["layouts"]["v123"]
                self.assertEqual(spec["height"], 90)
                self.assertTrue(spec["layers"]["date"]["on"])
                self.assertEqual(spec["layers"]["date"]["x"], 88)
                self.assertFalse(spec["layers"]["clock"]["on"])
                ctrl.apply(dict(action="cancelLayout", id="v123", editor="ui"))
                self.assertEqual(ctrl.layouts["v123"]["height"], 100)
            definition["layers"]["unknown"] = {}
            path.write_text(json.dumps(definition))
            with self.assertRaisesRegex(ValueError, "top-date"):
                catalog.load_presets(folder)
