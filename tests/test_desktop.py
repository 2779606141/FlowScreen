"""No controller, USB device, keyboard hook or real Codex directory is opened."""

import base64
import io
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image


@unittest.skipUnless(sys.platform == "win32", "Windows desktop")
class Desktop(unittest.TestCase):
    def setUp(self):
        from flowscreen.desktop import panel

        self.p = panel
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        mapping = patch.multiple(
            panel,
            RES=root,
            CONF=root / "settings.json",
            MEDIA=root / "media",
            receipt=lambda *a: (None, None, None, None),
            sleeping=lambda: False,
        )
        mapping.start()
        self.addCleanup(mapping.stop)
        self.ctrl = panel.Controller()
        self.ctrl.save()

    def test_library_playlist_and_resume(self):
        c = self.ctrl
        data = io.BytesIO()
        Image.new("RGB", (64, 64), "teal").save(data, format="PNG")
        key = c.apply(
            dict(
                action="upload",
                title="Small",
                data=base64.b64encode(data.getvalue()).decode(),
            )
        )["result"]
        c.apply(dict(action="playlist", order=["perf", key], first="last"))
        c.change("perf")
        c.step(1)
        self.assertEqual(self.p.Controller().mode, key)
        with self.assertRaises(ValueError):
            c.apply(dict(action="remove", id=key))
        c.step(-1)
        c.apply(dict(action="playlist", order=["perf"], first="perf"))
        c.apply(dict(action="remove", id=key))
        self.assertNotIn(key, self.p.Controller().names)

    def test_bounded_video_loop(self):
        from flowscreen.desktop import wallpaper

        loop = wallpaper.Loop()
        self.addCleanup(loop.close)
        loop.LIMIT = loop.BLOCK
        frame = Image.new("RGB", (480, 480), "navy")
        self.assertTrue(loop.add(0, frame))
        index, block, start, end = loop.frames[0]
        self.assertEqual(index, 0)
        self.assertEqual(loop.decode(block, start, end).size, frame.size)
        self.assertFalse(loop.add(wallpaper.FPS * loop.MAX_SECONDS, frame))
        loop.used = loop.BLOCK
        self.assertFalse(loop.add(1, frame))
        self.assertEqual(len(loop.frames), 1)
        loop.close()
        self.assertTrue(block.closed)
        self.assertFalse(loop.frames)
        self.assertTrue(loop.add(0, frame))

    def test_workshop_reference_and_layout(self):
        from flowscreen.desktop import wallpaper

        root = self.p.RES / "steam"
        folder = root / "123"
        folder.mkdir(parents=True)
        src = folder / "source.mp4"
        src.write_bytes(b"fixture")
        project = folder / "project.json"
        project.write_text(
            json.dumps({"type": "video", "file": src.name, "title": "Loop"})
        )
        with patch.object(wallpaper, "libraries", return_value=[root]):
            self.assertEqual(wallpaper.catalog(), [{"id": "v123", "name": "Loop"}])
            self.assertIsNone(wallpaper.project(root, "../123"))
            self.assertIsNone(wallpaper.local_file(folder, "../escape.mp4", {".mp4"}))
            c = self.ctrl
            c.apply({"action": "addVideo", "id": "v123"})
            self.assertEqual(c.mode, "glass")
            self.assertNotIn("v123", c.order)
            custom = dict(wallpaper.DEFAULT, clock=-1, cpu=-1, gpu=-1, x=100)
            c.apply({"action": "video", "id": "v123", "options": custom})
            self.assertEqual(self.p.Controller().videos["v123"]["options"], custom)
            with self.assertRaises(ValueError):
                wallpaper.checked(dict(custom, zoom=0))
            with self.assertRaises(ValueError):
                wallpaper.checked(dict(custom, cpu=1, gpu=1))
            sample = Image.new("RGB", (960, 480), "red")
            sample.paste("navy", (480, 0, 960, 480))
            pure = wallpaper.compose(sample, custom, (44, 48), "12:34")
            self.assertEqual(pure.size, (480, 480))
            self.assertEqual(pure.getcolors(), [(480 * 480, (0, 0, 128))])
            c.apply({"action": "remove", "id": "v123"})
            self.assertEqual(src.read_bytes(), b"fixture")
            self.assertFalse(self.p.MEDIA.exists())

    def test_scene_package_and_generated_loop(self):
        from flowscreen.desktop import wallpaper as w

        root = self.p.RES / "steam"
        folder = root / "123"
        folder.mkdir(parents=True)
        pkg = folder / "gifscene.pkg"
        pkg.write_bytes(b"original")
        manifest = folder / "project.json"
        manifest.write_text(
            json.dumps(dict(type="Scene", file="gifscene.json", title="Lake"))
        )
        with (
            patch.object(w, "libraries", return_value=[root]),
            patch.object(w, "LOOPS", self.p.RES),
        ):
            self.assertEqual(w.catalog(), [dict(id="vs123", name="Lake")])
            with self.assertRaises(ValueError):
                w.resolve("vs123")
            with self.assertRaises(ValueError):
                w.subscription("v123")
            with self.assertRaises(ValueError):
                w.loop_path("vs123/../abc")
            c = self.ctrl
            with patch.object(c.conversion, "start") as start:
                c.apply(dict(action="addVideo", id="vs123"))
                start.assert_called_once_with("vs123", 5)
            self.assertNotIn("vs123", c.videos)
            clip = w.loop_path("vs123")
            clip.write_bytes(b"loop")
            cover = clip.with_suffix(".jpg")
            cover.write_bytes(b"preview")
            c.add_movie("vs123", "Lake")
            opts = dict(w.DEFAULT, x=75, zoom=150)
            c.apply(dict(action="video", id="vs123", options=opts))
            self.assertEqual(c.mode, "glass")
            manifest.unlink()
            self.assertEqual(w.resolve("vs123")[0], clip)
            self.assertEqual(self.p.Controller().videos["vs123"]["options"], opts)
            c.apply(dict(action="remove", id="vs123"))
            self.assertFalse(clip.exists() or cover.exists())
            self.assertEqual(pkg.read_bytes(), b"original")

    def test_re_record_preserves_previous_loop_on_save_error(self):
        from flowscreen.desktop import wallpaper as w

        c = self.ctrl
        key = "vs123"
        c.add_movie(key, "Lake")
        self.assertEqual(c.state()["loops"][key]["seconds"], 5)
        for bad in (4, 121, 5.1, True, "60"):
            with self.assertRaises(ValueError):
                c.apply(dict(action="recordScene", id=key, seconds=bad))
        with patch.object(w, "LOOPS", self.p.RES):
            old = w.loop_path(key, "")
            old.write_bytes(b"original")
            tmp = self.p.RES / "staged"
            tmp.mkdir()
            (tmp / "loop.mp4").write_bytes(b"longer")
            (tmp / "cover.jpg").write_bytes(b"cover")
            with (
                patch.object(c, "save", side_effect=OSError("disk full")),
                self.assertRaises(OSError),
            ):
                c.conversion.publish(key, "Lake", 120, tmp)
            self.assertEqual(old.read_bytes(), b"original")
            self.assertEqual(c.state()["loops"][key]["seconds"], 5)
            self.assertEqual(list(self.p.RES.glob("*.mp4")), [old])

    def test_local_video_reference(self):
        from flowscreen.desktop import localvideo, wallpaper as w

        c = self.ctrl
        movie = self.p.RES / "选中的视频.mp4"
        movie.write_bytes(b"original")
        with (
            patch.object(w, "REFERENCES", self.p.RES / "local-videos"),
            patch.object(localvideo, "choose") as choose,
        ):
            choose.return_value = None
            self.assertEqual(c.apply(dict(action="pickVideo"))["result"], "")
            choose.return_value = str(movie)
            with patch.object(w, "Player") as player:
                player.return_value.error = "invalid"
                with self.assertRaises(ValueError):
                    c.apply(dict(action="pickVideo"))
                self.assertFalse(list(w.REFERENCES.iterdir()))
                player.return_value.error = ""
                player.return_value.image = Image.new("RGB", (854, 480))
                result = c.apply(dict(action="pickVideo"))
            key = result["result"]
            self.assertTrue(w.LOCAL.fullmatch(key))
            self.assertNotIn(str(movie.parent), str(result))
            self.assertEqual(w.resolve(key)[0], movie)
            self.assertIn(key, self.p.Controller().videos)
            c.apply(dict(action="remove", id=key))
            self.assertFalse(list(w.REFERENCES.iterdir()))
            self.assertEqual(movie.read_bytes(), b"original")

    def test_presets_and_scenes(self):
        from flowscreen.desktop import multitask

        c = self.ctrl
        c.apply(
            dict(
                action="appearance",
                id="perf",
                style=dict(c.styles["perf"], dial="steps"),
            )
        )
        self.assertEqual(self.p.Controller().styles["glass"]["dial"], "ring")
        self.assertEqual(self.p.Controller().styles["perf"]["dial"], "steps")
        c.apply(
            dict(action="scene", scene="1", value=dict(c.scenes["1"], tokens=False))
        )
        self.assertTrue(c.scenes["2"]["tokens"])
        self.assertFalse(self.p.Controller().scenes["1"]["tokens"])
        for n in range(9):
            for e in ("mixed", "done", "answer", "approval", "noquota", "failed"):
                self.assertEqual(
                    multitask.example(n=n, event=e, profiles=c.scenes).size, (480, 480)
                )

    def test_read_receipt_and_tokens(self):
        import datetime
        import sqlite3

        from flowscreen.desktop import answers, multitask, status

        root = self.p.RES
        sessions = root / "sessions"
        sessions.mkdir()
        path = sessions / "demo.jsonl"
        db = sqlite3.connect(root / "state_5.sqlite")
        self.addCleanup(db.close)
        db.executescript("""CREATE TABLE threads(id,rollout_path,name,archived,source,creator_account_id,updated_at);
        CREATE TABLE thread_read_receipts(thread_id,first_unread_turn,last_published_turn);""")
        now = time.time()
        db.execute(
            "INSERT INTO threads VALUES('t',?,'demo',0,'cli',1,?)",
            (str(path), int(now)),
        )
        db.execute("INSERT INTO thread_read_receipts VALUES('t','two','two')")
        db.commit()

        def append(kind, **extra):
            with path.open("a", encoding="utf8") as f:
                print(
                    json.dumps(
                        dict(
                            type="event_msg",
                            timestamp=datetime.datetime.fromtimestamp(
                                now - 180, datetime.timezone.utc
                            ).isoformat(),
                            payload=dict(type=kind, turn_id="two", **extra),
                        ),
                        separators=(",", ":"),
                    ),
                    file=f,
                )

        append("task_started")
        append(
            "token_count",
            info=dict(
                total_token_usage=dict(total_tokens=520),
                last_token_usage=dict(total_tokens=31),
            ),
        )
        append("task_complete", last_agent_message="**Final result.**")
        with (
            patch.multiple(status, codex=root, ANCHOR=""),
            patch.object(answers, "SINCE", now - 3600),
        ):
            state = status.State()
            state.sample()
            row = multitask.collect(state, now)[2][0]
            self.assertEqual((row.tokens, row.answer), (31, "Final result."))
            db.execute("UPDATE thread_read_receipts SET first_unread_turn=NULL")
            db.commit()
            state.sample()
            self.assertFalse(multitask.collect(state, now)[2])

    def test_navigation_no_double_switch(self):
        from flowscreen.desktop.controller import (
            NEXT,
            PREVIOUS,
            RAW_PREVIOUS,
            Navigation,
        )

        n = Navigation()
        self.assertEqual(n.accept(PREVIOUS, 4294967280), -1)
        self.assertEqual(n.accept(RAW_PREVIOUS, 15), 0)
        self.assertEqual(n.accept(NEXT, 30), 1)

    def test_layout_sources_and_originals(self):
        from flowscreen.desktop import layout
        from flowscreen.desktop.renderer import Renderer
        from flowscreen.sources import Demo

        r = Renderer(Demo(), demo=True)
        self.addCleanup(r.close)
        c = self.ctrl
        data = io.BytesIO()
        image = Image.new("RGB", (900, 300), "red")
        image.paste("blue", (600, 0, 900, 300))
        image.save(data, format="PNG")
        key = c.apply(
            dict(
                action="upload",
                title="Full",
                layout="full",
                fit="cover",
                data=base64.b64encode(data.getvalue()).decode(),
            )
        )["result"]
        self.assertEqual(layout.picture(self.p.media_path(key)).size, image.size)
        self.assertEqual(c.layouts[key]["height"], 100)
        self.assertTrue(c.layouts[key]["layers"]["date"]["on"])
        spec = c.apply(dict(action="layout", id="perf", preset="current"))["layouts"][
            "perf"
        ]
        import copy

        spec = copy.deepcopy(spec)
        spec.update(source=key, height=100, panX=100)
        spec["layers"]["media"]["on"] = True
        c.apply(dict(action="layout", id="perf", spec=spec))
        c.change("perf")
        output = r.compose(self.p.read(self.p.CONF))
        self.assertEqual(output.getpixel((5, 5)), (0, 0, 255))
        self.assertEqual(self.p.Controller().layouts["perf"], spec)
        with self.assertRaises(ValueError):
            c.apply(dict(action="remove", id=key))
        for bad in (dict(zoom=0), dict(order=["media"]), dict(source="../image")):
            with self.assertRaises(ValueError):
                c.apply(dict(action="layout", id="perf", spec=dict(spec, **bad)))
        c.apply(dict(action="layout", id="perf", spec=dict(spec, enabled=False)))
        self.assertEqual(
            r.compose(self.p.read(self.p.CONF)).getpixel((5, 5)), (0, 0, 0)
        )
        self.assertTrue(c.layouts[key]["enabled"])
        spec.update(height=40, fit="contain")
        band = layout.frame(image, layout.framing(spec))
        self.assertEqual(band.size, (480, 192))
        self.assertEqual(band.getpixel((5, 1)), (0, 0, 0))

    def test_free_layout_cards(self):
        from flowscreen.desktop import layout, wallpaper, liveface
        from flowscreen.desktop.renderer import Renderer
        from flowscreen.sources import Demo

        r = Renderer(Demo(), demo=True)
        self.addCleanup(r.close)
        for k in self.p.BUILTINS:
            state = self.ctrl.apply(dict(action="layout", id=k, preset="current"))
            spec = state["layouts"][k]
            spec["layers"][k]["clear"] = True
            self.assertEqual(
                r.compose(dict(last=k, layouts=state["layouts"])).size, (480, 480)
            )
        video = "v123"
        spec = layout.preset(
            video, liveface.preset(video), video=dict(wallpaper.DEFAULT, size=80)
        )
        self.assertTrue(layout.animated(layout.validate(video, spec, {video})))
        spec["height"] = 40
        options = wallpaper.Player.framing(layout.framing(spec))
        self.assertEqual(
            wallpaper.crop(Image.new("RGB", (1280, 720)), options).size, (480, 192)
        )

    def test_frame_pipe_and_idle_release(self):
        from flowscreen.desktop import renderer
        from flowscreen.sources import Demo

        out = io.BytesIO()
        status = []
        with (
            patch.object(renderer, "Monitor", side_effect=Demo) as monitor,
            patch.object(renderer.multitask, "Preview"),
        ):
            renderer.pipe(io.BytesIO(b"RDTBP"), out, status=status.append)
        self.assertEqual(monitor.call_count, 2)
        self.assertEqual(len(status), 1)
        out.seek(0)
        for i in range(3):
            gen, mode, cpu, gpu = renderer.HEADER.unpack(out.read(48))
            self.assertEqual(gen, self.ctrl.generation)
            self.assertEqual(mode.rstrip(b"\0"), b"glass")
            length = 480 * 480 * 4 + (360 * 960 * 4 if i == 1 else 0)
            self.assertEqual(len(out.read(length)), length)
        self.assertEqual((cpu, gpu), (39, 41))
        self.assertEqual(out.read(), b"")

    def test_shared_monitor_lifetime(self):
        from flowscreen.desktop import renderer

        with patch.object(renderer, "Monitor") as monitor:
            sensor = monitor.return_value
            sensor.sample.return_value = {"cpu_temp": 45}
            a, b = renderer.Renderer(), renderer.Renderer()
            try:
                a.compose(dict(last="glass"))
                b.compose(dict(last="perf"))
                self.assertEqual(a.temps, b.temps)
                monitor.assert_called_once()
                sensor.sample.assert_called_once()
                a.close()
                sensor.close.assert_not_called()
            finally:
                a.close()
                b.close()
            sensor.close.assert_called_once()

    def test_photo_reuse_and_release(self):
        from flowscreen.desktop import layout, renderer
        from flowscreen.sources import Demo

        r = renderer.Renderer(Demo())
        self.addCleanup(r.close)
        key = "u" + "0" * 32
        spec = layout.preset(key, self.ctrl.styles["glass"], "full")
        cfg = dict(last=key, layouts={key: spec})
        with patch.object(
            layout, "picture", return_value=Image.new("RGB", (960, 540))
        ) as load:
            r.compose(cfg)
            r.compose(cfg)
            self.assertEqual(load.call_count, 1)
            self.assertIsNone(r.original)
            for pan in (40, 30, 20):
                spec["panX"] = pan
                r.compose(cfg)
            self.assertEqual(load.call_count, 2)
            self.assertIsNotNone(r.original)
            r.last_crop -= 2
            r.compose(cfg)
            self.assertIsNone(r.original)
            self.assertEqual(load.call_count, 2)
            r.compose(dict(last="glass"))
            self.assertIsNone(r.crop)

    def test_frame_history(self):
        from flowscreen.desktop.renderer import Renderer
        from flowscreen.sources import Demo

        r = Renderer(Demo())
        self.addCleanup(r.close)
        for k in ("perf", "memory", "glass", "week", "perf"):
            self.assertEqual(r.compose(dict(last=k)).size, (480, 480))
        self.assertEqual(len(r.sampler.history), 1)
