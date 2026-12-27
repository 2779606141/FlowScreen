"""No controller, USB device, keyboard hook or real Codex directory is opened."""

import base64
import io
import json
import os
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

    def cache_fixture(self):
        from flowscreen.desktop import videocache, wallpaper

        root = self.p.RES / "cache"
        mapping = patch.object(videocache, "ROOT", root)
        mapping.start()
        self.addCleanup(mapping.stop)
        src = self.p.RES / "video.mp4"
        src.write_bytes(b"clip")

        def create(key="v123", **opts):
            view = wallpaper.Player.framing({**wallpaper.DEFAULT, **opts})
            obj = videocache.Loop(key, src, videocache.stamp(src), view, wallpaper.FPS)
            self.addCleanup(obj.close)
            return obj

        return create, src, Image.new("RGB", (480, 480), "navy")

    def test_persistent_video_loop(self):
        from flowscreen.desktop import wallpaper

        create, src, frame = self.cache_fixture()
        first = create()
        self.assertFalse(first.open())
        self.assertTrue(first.add(0, frame, 180))
        self.assertTrue(first.add(1900, frame, 180))
        self.assertTrue(first.finish(1901))
        first.close()
        hit = create(shade=15)
        self.assertTrue(hit.open())
        self.assertEqual(
            [(i, pic.size) for i, pic in hit.frames()],
            [(0, frame.size), (1900, frame.size)],
        )
        hit.close()
        with (
            patch.object(wallpaper, "resolve", return_value=(src, None, "")),
            patch.object(wallpaper.Player, "read", return_value=None) as decode,
        ):
            player = wallpaper.Player("v123", options=wallpaper.DEFAULT)
            try:
                for _ in range(100):
                    if player.image is not None:
                        break
                    time.sleep(0.01)
                self.assertTrue(player.replaying)
                self.assertEqual(player.image.size, frame.size)
                decode.assert_not_called()
                player.view = wallpaper.Player.framing(
                    dict(wallpaper.DEFAULT, zoom=155)
                )
                player.thread.join(timeout=1)
                decode.assert_called_once()
            finally:
                player.close()
        self.assertNotEqual(create(zoom=125).path, hit.path)
        self.assertNotEqual(create(fit="contain", frameHeight=200).path, hit.path)
        src.write_bytes(b"replacement")
        self.assertNotEqual(create().path, hit.path)

    def test_video_cache_quota(self):
        from flowscreen.desktop import videocache

        create, _, frame = self.cache_fixture()
        mapping = patch.multiple(videocache, LIMIT=16384, BLOCK=8192)
        mapping.start()
        self.addCleanup(mapping.stop)

        def complete(key):
            a = create(key)
            self.assertFalse(a.open())
            self.assertTrue(a.add(0, frame, 2))
            self.assertTrue(a.finish(1))
            a.close()
            return a.path

        old = complete("v12")
        newer = complete("v13")
        os.utime(old, (1, 1))
        current = create("v14")
        self.assertFalse(current.open())
        for i in range(5):
            ok = current.add(i, frame, 2)
            self.assertLessEqual(
                sum(s.st_size for _, s in videocache.files()), videocache.LIMIT
            )
            if i == 0:
                self.assertFalse(old.exists())
                self.assertTrue(newer.exists())
        self.assertFalse(ok)
        self.assertFalse(current.temp.exists())
        self.assertFalse(current.path.exists())
        with patch.object(videocache, "RESERVE", 2**60):
            tiny = create("v15")
            self.assertFalse(tiny.open())
            self.assertFalse(tiny.add(0, frame, 2))
            self.assertFalse(tiny.temp.exists())

    def test_active_partial_files_share_quota(self):
        from flowscreen.desktop import videocache

        create, _, frame = self.cache_fixture()
        with patch.multiple(videocache, LIMIT=8192, BLOCK=8192):
            a = create()
            b = create("v124")
            self.assertFalse(a.open())
            self.assertTrue(a.add(0, frame, 1))
            self.assertFalse(b.open())
            self.assertFalse(b.add(0, frame, 1))
            self.assertTrue(a.temp.exists())
            self.assertEqual(videocache.usage(), {"used": 8192, "limit": 8192})
            self.assertTrue(a.finish(1))
            self.assertFalse(a.temp.exists())

    def test_interrupted_and_damaged_video_cache(self):
        from flowscreen.desktop import videocache

        create, _, frame = self.cache_fixture()
        a = create()
        self.assertFalse(a.open())
        a.add(0, frame, 3)
        a.close()
        self.assertFalse(a.temp.exists())
        a.temp.write_bytes(b"abandoned")
        a.path.write_bytes(b"bad header")
        b = create()
        self.assertFalse(b.open())
        self.assertTrue(b.add(0, frame, 3))
        self.assertTrue(b.finish(1))
        b.close()
        data = b.path.read_bytes()
        b.path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        c = create()
        self.assertTrue(c.open())
        with self.assertRaises(ValueError):
            list(c.frames())
        self.assertTrue(c.invalidate())
        other = videocache.ROOT / "unrelated.loop"
        other.touch()
        d = create()
        self.assertFalse(d.open())
        self.assertTrue(d.add(0, frame, 1))
        self.assertTrue(d.finish(1))
        d.close()
        videocache.remove("v123")
        self.assertFalse(d.path.exists())
        self.assertTrue(other.exists())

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
        from flowscreen.desktop import localvideo
        from flowscreen.desktop import wallpaper as w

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

    def test_legacy_temp_only_without_service(self):
        from flowscreen import sensors, windows

        with (
            patch.object(sensors, "snapshot", return_value={}),
            patch.object(sensors, "service_online", side_effect=[True, False]),
            patch.object(windows, "core_temp", return_value=46) as legacy,
            windows.Monitor() as monitor,
        ):
            self.assertIsNone(monitor.sample()["cpu_temp"])
            legacy.assert_not_called()
            self.assertEqual(monitor.sample()["cpu_temp"], 46)
            legacy.assert_called_once()

    def test_frame_input_is_lazy_and_shared(self):
        from flowscreen.desktop import frame_inputs, layout, liveface

        spec = layout.preset("glass",liveface.preset("glass"))
        with (
            patch.object(frame_inputs.music.reader,"get") as track,
            patch.object(frame_inputs.sensors,"snapshot", return_value={}) as readings,
            patch.object(frame_inputs.sensors,"widget",return_value=None),
        ):
            inputs = frame_inputs.FrameInputs(spec)
            layout.compose(spec,None,None,"12:34",(41,42),inputs=inputs)
            track.assert_not_called()
            readings.assert_not_called()
            inputs.sensor("one")
            inputs.sensor("two")
            readings.assert_called_once()
            self.assertIs(inputs.track,inputs.track)
            track.assert_called_once_with(1)

    def test_sensor_single_gpu_source(self):
        from flowscreen import sensors, windows

        raw = []

        def add(device, kind, name, value):
            raw.append(
                dict(
                    device=device,
                    group="Gpu" + device,
                    kind=kind,
                    name=name,
                    id=str(len(raw)),
                    value=value,
                )
            )

        add("Amd", "Data", "GPU Memory Total", 512 * 2**20)
        add("Amd", "Temperature", "GPU Core", 89)
        add("Amd", "Load", "GPU Core", 96)
        add("Nvidia", "Data", "GPU Memory Total", 16 * 2**30)
        add("Nvidia", "Data", "GPU Memory Used", 512 * 2**20)
        add("Nvidia", "Temperature", "GPU Core", 43.3)
        add("Nvidia", "Load", "GPU Core", 0)
        add("Nvidia", "Power", "GPU Package", 25.8)
        with (
            patch.object(sensors, "snapshot", return_value=sensors.normalize(raw)),
            patch.object(windows.c, "CDLL") as nv,
        ):
            with windows.Monitor() as monitor:
                for _ in range(2):
                    values = monitor.sample()
                    self.assertEqual(
                        [values[k] for k in ("gpu", "watts", "vram", "gpu_temp")],
                        [0, 26, 0.5, 43],
                    )
                    self.assertEqual(monitor.vram_total, 16)
            nv.assert_not_called()

    def test_sensor_demand(self):
        from flowscreen import sensors

        with (
            patch.object(sensors, "_signal") as call,
            patch.dict(sensors._requested, clear=True),
        ):
            uid = next(iter(sensors._NET_IDS.values()))
            for _ in range(3):
                sensors.widget(uid, {})
            call.assert_called_once_with(".Network")
            sensors.widget(
                "cpu", {"cpu": dict(group="Cpu", kind="Load", name="CPU Total")}
            )
            self.assertEqual(call.call_count, 1)
            sensors.widget(
                "disk", {"disk": dict(group="Storage", kind="Data", name="Free Space")}
            )
            call.assert_called_with(".Storage")
            sensors.widget(
                "old", {"old": dict(group="Cpu", kind="Load", name="CPU Core #1")}
            )
            call.assert_called_with(".Legacy")

    def test_music_tray_watch(self):
        import struct
        from flowscreen.desktop import music, music_art

        view = bytearray(16)
        with (
            patch.dict(os.environ, FLOWSCREEN_PLAYBACK="local-test"),
            patch.object(music.reader, "get") as start,
        ):
            w = music.Playback()
            w.view = view
            self.assertIsNone(w.playing())
            stamp = struct.unpack_from("<q", view)[0]
            for timecode, expected in [
                (stamp, True),
                (-stamp, False),
                (stamp - 8000, None),
            ]:
                struct.pack_into("<q", view, 8, timecode)
                self.assertIs(w.playing(), expected)
            start.assert_not_called()
        music_art.record(b"", "square", 160)
        music_art.release()
        self.assertEqual(music_art.record.cache_info().currsize, 0)

    def test_sensor_picker_essentials(self):
        from flowscreen import sensors

        def entry(device, group, kind, name, value):
            return dict(
                device=device,
                group=group,
                kind=kind,
                name=name,
                value=value,
                id=device + kind + name,
            )

        data = sensors.normalize(
            [
                entry("Ryzen", "Cpu", "Temperature", "Core #1", 48),
                entry("Ryzen", "Cpu", "Temperature", "Core (Tctl/Tdie)", 50),
                entry("Ryzen", "Cpu", "Temperature", "CPU Package", 51),
                entry("Ryzen", "Cpu", "Load", "CPU Total", 0),
                entry("RAM", "Memory", "Timing", "tRC", 8),
                entry("Virtual Memory", "Memory", "Load", "Memory", 90),
                entry("Total Memory", "Memory", "Load", "Memory", 33),
                entry("board", "SuperIO", "Fan", "Fan #1", 0),
                entry("GeForce", "GpuNvidia", "Fan", "GPU Fan 1", 0),
                entry("GeForce", "GpuNvidia", "Fan", "GPU Fan 2", 0),
                entry("GeForce", "GpuNvidia", "Data", "GPU Memory Total", 2**34),
                entry("Integrated", "GpuAmd", "Data", "GPU Memory Total", 2**29),
                entry("Integrated", "GpuAmd", "Temperature", "GPU Core", 42),
                entry("Ethernet", "Network", "Data", "Data Downloaded", 1024),
                entry("Ethernet", "Network", "Throughput", "Download Speed", 0),
                entry("WLAN", "Network", "Throughput", "Download Speed", 0),
            ]
        )
        auto = sensors._rate_rows("以太网", 0, 0)
        selected = sensors.essentials([*data.values(), *auto.values()])
        self.assertEqual(
            [(r["label"], r["value"]) for r in selected],
            [
                ("CPU 温度", 50),
                ("CPU 占用率", 0),
                ("显卡风扇", 0),
                ("内存占用率", 33),
                ("下载速度", 0),
                ("上传速度", 0),
            ],
        )
        self.assertTrue(all(r["id"] in data for r in selected[:-2]))
        self.assertTrue(all(r["id"] not in data for r in selected[-2:]))
        self.assertEqual(len(data), 16)

    def test_sensor_auto_network(self):
        from flowscreen import sensors

        def card(name, rx, tx):
            return [
                dict(
                    group="Network",
                    device=name,
                    name=direction,
                    kind="Throughput",
                    value=value,
                    id=f"/nic/{name}/throughput/{i}",
                )
                for i, (direction, value) in enumerate(
                    zip(("Download Speed", "Upload Speed"), (rx, tx))
                )
            ]

        traffic = sensors.Traffic()
        down, up = sensors._NET_IDS.values()
        fixed = card("Ethernet", 1024, 100)
        old = next(iter(sensors.normalize(fixed)))

        def sample(t, eth, wifi, expected):
            data = (
                eth + wifi + card("VPN", 10**8, 10**8) + card("Bluetooth", 10**7, 10**7)
            )
            rows = traffic.update(data, t)
            self.assertEqual(list(rows), [down, up])
            self.assertEqual([r["device"] for r in rows.values()], [expected] * 2)
            return {**sensors.normalize(data), **rows}

        with (
            patch.object(
                sensors,
                "_hardware_nic",
                side_effect=lambda name: name in ("Ethernet", "WLAN"),
            ),
            patch.dict(sensors._legacy_links, {}, clear=True),
        ):
            weak = card("WLAN", 500, 500)
            strong = card("WLAN", 800, 2048)
            rows = sample(0, fixed, weak, "Ethernet")
            self.assertEqual(rows[down]["unit"], "KiB/s")
            self.assertEqual(sensors.widget(old, rows), rows[down])
            for stamp in (1, 1, 1.5):
                sample(stamp, fixed, strong, "Ethernet")
            sample(2, fixed, weak, "Ethernet")
            for stamp in (3, 4, 4.99):
                sample(stamp, fixed, strong, "Ethernet")
            rows = sample(5, fixed, strong, "WLAN")
            self.assertEqual((rows[down]["value"], rows[up]["value"]), (800, 2))
            self.assertEqual(sensors.widget(old, rows), rows[down])
            sample(6, fixed, card("WLAN", 1120, 4), "WLAN")
            idle = sample(7, card("Ethernet", 0, 0), card("WLAN", 0, 0), "WLAN")
            self.assertEqual(idle[down]["value"], 0)
            sample(8, fixed, weak, "WLAN")
            sample(20, fixed, weak, "WLAN")
            sample(21, fixed, [], "Ethernet")
            self.assertIsNone(sample(22, [], [], "暂无读数")[up]["value"])

    def test_sensor_repeated_publication(self):
        from flowscreen import sensors

        with (
            patch.object(
                sensors,
                "_read",
                return_value=(
                    10**9,
                    [
                        dict(
                            id="test",
                            group="Cpu",
                            name="CPU Total",
                            device="CPU",
                            value=20,
                            kind="Load",
                        )
                    ],
                ),
            ),
            patch.object(sensors, "_traffic") as traffic,
            patch.object(sensors, "_sample_stamp", 0),
            patch.object(sensors, "_last", 0),
            patch.object(sensors, "_rows", {}),
        ):
            traffic.update.return_value = {}
            for _ in range(5):
                sensors._last = 0
                sensors.snapshot()
            self.assertEqual(traffic.update.call_count, 1)

    def test_sensor_layout_persistence_and_fallback(self):
        from flowscreen import sensors
        from flowscreen.desktop import layout

        raw = dict(
            device="CPU",
            group="Cpu",
            name="Core (Tctl/Tdie)",
            kind="Temperature",
            value=62.25,
            id="/cpu/0/temperature/0",
        )
        rows = sensors.normalize(
            [raw, dict(raw, id="gpu", group="GpuNvidia", name="GPU Core", value=44)]
        )
        key = "sensor_" + "a" * 16
        spec = layout.preset("perf", self.ctrl.styles["perf"], "plain")
        for layer in spec["layers"].values():
            layer["on"] = False
        spec["layers"][key] = dict(
            on=True,
            x=100,
            y=100,
            size=35,
            opacity=95,
            label="CPU 温度",
            id=next(iter(rows)),
            ink="mint",
            shade=45,
            look="stack",
            digits="2",
        )
        spec["order"].append(key)
        self.ctrl.apply(dict(action="layout", id="perf", spec=spec))
        self.assertEqual(self.p.Controller().layouts["perf"], spec)
        with patch.object(sensors, "snapshot", return_value=rows):
            self.assertEqual(sensors.temperatures(), (62, 44))
            pic = layout.compose(spec, None, None, "", (-1, -1))
            self.assertEqual(pic.getbbox()[2:], (480, 480))
        with patch.object(sensors, "snapshot", return_value={}):
            empty = layout.compose(spec, None, None, "", (-1, -1))
            self.assertNotEqual(pic.tobytes(), empty.tobytes())
            self.assertEqual(layout.sensor_text(None, "auto"), "--")
        self.ctrl.apply(dict(action="layout", id="perf", preset="current"))
        self.assertIn(key, self.ctrl.layouts["perf"]["layers"])
        for bad in (dict(id="../x"), dict(x=101), dict(label=""), dict(digits="42")):
            invalid = {**spec["layers"], key: {**spec["layers"][key], **bad}}
            with self.assertRaises(ValueError):
                layout.validate("perf", dict(spec, layers=invalid), set())
        self.assertIsNone(
            next(iter(sensors.normalize([dict(raw, value=0)]).values()))["value"]
        )
        memory = next(
            iter(sensors.normalize([dict(raw, kind="Data", value=2**31)]).values())
        )
        self.assertEqual(layout.sensor_text(memory, "auto"), "2 GiB")

    def test_music_switch_and_layout(self):
        from flowscreen.desktop import layout, music, music_art

        self.assertFalse(self.ctrl.state()["musicAuto"])
        self.ctrl.apply(dict(action="musicAuto", enabled=True))
        self.assertTrue(self.p.Controller().music_auto)
        switch = self.ctrl.music_switch
        self.assertEqual(switch.step("glass", True, 0), "music")
        self.ctrl.change("music", automatic=True)
        self.assertIsNone(switch.step("music", False, 1))
        self.assertIsNone(switch.step("music", True, 4))
        self.assertIsNone(switch.step("music", False, 5))
        self.assertEqual(switch.step("music", False, 9), "glass")
        self.ctrl.change("glass", automatic=True)
        self.ctrl.change(switch.step("glass", True, 12), automatic=True)
        self.ctrl.change("multi")
        self.assertIsNone(switch.step("multi", True, 60))
        self.assertIsNone(switch.step("multi", False, 61))
        self.assertIsNone(switch.step("multi", False, 66))
        self.ctrl.change(switch.step("multi", True, 70), automatic=True)
        self.ctrl.apply(dict(action="musicAuto", enabled=False))
        self.assertEqual(self.ctrl.mode, "multi")
        self.assertFalse(self.p.Controller().music_auto)
        self.assertFalse(
            music.is_music(dict(type="Video", title="clip", source="spotify"))
        )
        self.assertFalse(music.is_music(dict(type="", title="clip", source="browser")))
        self.assertTrue(music.is_music(dict(type="Music", title="track")))
        track = music.Track(
            title="Track",
            artist="Artist",
            duration=120,
            playing=True,
            position=11,
            stamp=10,
        )
        self.assertEqual(track.progress(11), 12)
        paused = music.Track(
            playing=False, position=11, stamp=10, duration=120, angle=85
        )
        self.assertEqual(paused.rotation(20), 85)
        self.assertEqual(paused.progress(20), 11)
        spec = self.ctrl.layouts["music"]
        for k in music_art.LAYERS:
            for look in music_art.LOOKS[k]:
                pic = music_art.draw(
                    k, dict(spec["layers"][k], look=look), track, 30, 180, (480, 480)
                )
                if k == "lyrics":
                    self.assertIsNone(pic.getbbox())
                else:
                    self.assertTrue(pic.getbbox())
        old = layout.preset("glass", self.ctrl.styles["glass"])
        for k in music_art.LAYERS:
            del old["layers"][k]
            old["order"].remove(k)
        migrated = layout.validate("glass", old, set())
        self.assertFalse(any(migrated["layers"][k]["on"] for k in music_art.LAYERS))

    def test_music_layout_cover_outline(self):
        from PIL import Image, ImageChops
        from flowscreen.desktop import layout, music_art, liveface

        style = liveface.preset("music")
        spec = layout.preset("music", style)
        for lyrics_on in (True, False):
            spec["layers"]["lyrics"]["on"] = lyrics_on
            defaults = layout.editor_defaults("music", style, spec)["layers"]
            disc, ring = defaults["disc"], defaults["songProgress"]
            self.assertEqual(disc["size"], 38 if lyrics_on else 52)

            def mask(layer, pic):
                result = Image.new("L", (480, 480))
                pos = tuple(
                    round((480 - pic.width) * layer[k] / 100) for k in ("x", "y")
                )
                result.paste(pic.getchannel("A"), pos)
                return result.point(lambda v: 255 if v > 40 else 0)

            for shape in ("square", "rounded"):
                w = round(4.8 * ring["size"])
                cover = mask(
                    disc, music_art.record(b"", shape, round(4.8 * disc["size"]))
                )
                path, _ = music_art.outline_path(w, shape)
                self.assertEqual(path[0], path[-1])
                for i in range(9):
                    frame = music_art.cover_progress(w, shape, i / 8, "white")
                    border = mask(ring, frame)
                    self.assertTrue(border.getbbox())
                    self.assertIsNone(
                        ImageChops.multiply(cover, border).getbbox(),
                        (lyrics_on, shape, i),
                    )

    def test_music_layout_modes_and_source_priority(self):
        from flowscreen.desktop import layout, music, lyrics, lyric_sources as src

        spec = self.ctrl.layouts["music"].copy()
        del spec["musicAlt"]
        loaded = layout.validate("music", spec, set())
        self.assertEqual(loaded["layers"], spec["layers"])
        self.assertEqual(loaded["musicAlt"]["disc"]["size"], 52)
        loaded["musicAlt"]["disc"]["size"] = 125
        with self.assertRaises(ValueError):
            layout.validate("music", loaded, set())
        tr = music.update(
            music.Track(),
            dict(
                title="Demo",
                artist="A",
                duration=190,
                position=10,
                rate=1,
                cover=None,
                replace=True,
                playing=True,
                player="netease",
            ),
            10,
        )
        self.assertTrue(tr.music)
        self.assertEqual(lyrics.provider_order(tr, True, "auto"), (src.NET, src.LRC))
        self.assertEqual(lyrics.provider_order(tr, False, "auto"), (src.LRC,))
        self.assertEqual(
            lyrics.provider_order(tr, True, "qq"), (src.QQ, src.LRC, src.NET)
        )
        self.assertNotEqual(
            lyrics.cache_key("a", "b", src.NET), lyrics.cache_key("a", "b", src.QQ)
        )
        with self.assertRaises(ValueError):
            self.ctrl.apply(dict(action="lyricPriority", priority="netease"))
        self.ctrl.apply(dict(action="lyricNetease", enabled=True))
        self.ctrl.apply(dict(action="lyricPriority", priority="netease"))
        self.assertEqual(self.p.Controller().state()["lyricPriority"], "netease")
        self.ctrl.apply(dict(action="lyricNetease", enabled=False))
        self.assertEqual(self.ctrl.state()["lyricPriority"], "auto")

    def test_lyrics_layout_timing_import_and_clock(self):
        from flowscreen.desktop import layout, lyrics, music, music_art

        text = "[offset:+100]\n[00:02.50][00:06.100]first\n[00:04.00]second\n[00:07.00]"
        lines = lyrics.parse(text)
        self.assertEqual(lines.text, ("first", "second", "first", ""))
        self.assertEqual(
            [lines.locate(t) for t in [0, 2.45, 4, 6.2, 3]], [-1, 0, 1, 2, 0]
        )
        with self.assertRaises(ValueError):
            lyrics.parse("untimed")
        track = music.Track(
            title="Demo", artist="Tester", duration=200, playing=True, music=True
        )
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(lyrics, "ROOT", Path(folder)),
            patch.object(lyrics, "fetch") as fetch,
        ):
            lib = lyrics.Library()
            key = lyrics.song_key(track)
            with self.assertRaises(ValueError):
                lyrics.upload(track, "old_song", text.encode())
            lyrics.upload(track, key, text.encode())
            lib.get(track, False)
            lib.worker.join(2)
            self.assertEqual(lib.get(track, False)[0], lines)
            # Local data wins even when online lookup is enabled.
            lib.get(track, True)
            lib.started -= 1
            lib.get(track, True)
            lib.worker.join(2)
            self.assertEqual(lib.get(track, True)[1], "本地 LRC")
            other = music.Track(
                title="Other", artist="Tester", duration=200, music=True
            )
            self.assertFalse(lib.get(other, True)[0].times)
            fetch.assert_not_called()
        from flowscreen.desktop import lyric_sources as src

        metadata = dict(
            id=11,
            trackName="test",
            artistName="sample",
            albumName="album",
            duration=200,
        )
        with patch.object(
            src, "request", side_effect=[[metadata], dict(metadata, syncedLyrics=text)]
        ):
            result = lyrics.fetch(
                src.Song("test", "sample", 200), [src.LRC], lambda: True
            )
            self.assertEqual(result, (lines, src.LRC))
        for w in (96, 115, 163, 202, 336, 480):
            for s in ("0:00   /   8:38", "Ⅱ   19:59   /   120:00", "−8:08"):
                pic = music_art.time_badge(s, w, "#FFFFFF")
                x, y, r, b = pic.getbbox()
                self.assertGreaterEqual(min(x, y, w - r, pic.height - b), 2)
        spec = layout.preset("music", self.ctrl.styles["music"])
        spec["order"].remove("lyrics")
        del spec["layers"]["lyrics"]
        for k, (x, y, w, look) in music_art.ORIGINAL.items():
            spec["layers"][k].update(x=x, y=y, size=w, look=look)
        self.assertTrue(layout.validate("music", spec, set())["layers"]["lyrics"]["on"])
        spec["layers"]["disc"]["x"] = 8
        custom = layout.validate("music", spec, set())
        self.assertFalse(custom["layers"]["lyrics"]["on"])
        self.assertEqual(custom["layers"]["disc"]["x"], 8)
        custom["layers"]["lyrics"]["offset"] = 20000
        with self.assertRaises(ValueError):
            layout.validate("music", custom, set())

    def test_lyrics_layout_confidence_cache_and_stale(self):
        from flowscreen.desktop import lyrics, music, music_art, lyric_sources as src
        from dataclasses import replace

        song = src.Song("後來 (HQ)", "李明/张三", 213.6, "专辑一")
        match = src.Song("后来", "張三、李明", 213, "專輯一", 71)
        other = replace(match, album="另一张专辑", id=72)
        self.assertEqual(src.select(song, [match, other]), match)
        for wrong in (
            replace(match, title="后来 (Live)"),
            replace(match, artist="李明"),
            replace(match, duration=218),
            replace(match, title="后来 (伴奏)"),
        ):
            self.assertIsNone(src.select(song, [wrong]))
        with self.assertRaises(src.Ambiguous):
            src.select(song, [match, replace(match, id=73)])
        with (
            patch.object(src, "search", return_value=[match, replace(match, id=73)]),
            patch.object(src, "read_text") as read,
        ):
            found, status = src.lookup(
                song, [src.QQ, src.LRC], lyrics.parse, lambda: True
            )
            self.assertIsNone(found)
            self.assertIn("不确定", status)
            read.assert_not_called()
        text = "[00:01.50]test one\n[00:02.75]test two"
        response = {
            "req_1": {
                "data": {
                    "songID": 71,
                    "crypt": 0,
                    "lyric": base64.b64encode(text.encode()).decode(),
                }
            }
        }
        with patch.object(src, "request", return_value=response):
            self.assertEqual(src.read_text(src.QQ, match), text)
            self.assertEqual(src.read_text(src.QQ, other), "")
        with (
            patch.object(
                src,
                "search",
                side_effect=lambda provider, *_: [match] if provider == src.NET else [],
            ),
            patch.object(src, "read_text", return_value=text),
        ):
            self.assertEqual(
                src.lookup(
                    song, (src.QQ, src.LRC, src.NET), lyrics.parse, lambda: True
                ),
                (lyrics.parse(text), src.NET),
            )
            self.assertIsNone(
                src.lookup(song, (src.QQ, src.LRC), lyrics.parse, lambda: True)[0]
            )
        self.assertFalse(self.ctrl.state()["lyricNetease"])
        self.ctrl.apply(dict(action="lyricNetease", enabled=True))
        self.assertTrue(self.p.Controller().state()["lyricNetease"])
        tr = music.Track(
            title=song.title,
            artist=song.artist,
            duration=song.duration,
            album=song.album,
            music=True,
            player="qq",
        )
        lines = lyrics.parse(text)
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(lyrics, "ROOT", Path(folder)),
            patch.object(lyrics, "fetch", return_value=(lines, src.QQ)) as query,
        ):
            lib = lyrics.Library()
            lib.get(tr, True)
            lib.started -= 1
            lib.get(tr, True)
            lib.worker.join(2)
            self.assertEqual(query.call_args.args[1], (src.QQ, src.LRC))
            self.assertEqual(lib.get(tr, True), (lines, src.QQ))
            disk = lyrics.Library()
            disk.get(tr, False)
            disk.worker.join(2)
            self.assertEqual(disk.get(tr, False), (lines, src.QQ + " · 缓存"))
            self.assertEqual(query.call_count, 1)
            self.assertFalse(disk.get(replace(tr, album="其他版本"), False)[0].times)
            disk.worker.join(2)
            self.assertFalse(disk.get(replace(tr, album="其他版本"), False)[0].times)
            self.assertFalse(lib.get(replace(tr, title="换歌"), True)[0].times)
            self.assertFalse(query.call_args.args[2]())
        item = dict(self.ctrl.layouts["music"]["layers"]["lyrics"], shade=100)
        with patch.object(
            lyrics.library, "get", return_value=(lyrics.Lines(), "版本不确定")
        ):
            self.assertIsNone(
                music_art.timed_text(item, tr, 0, 400, "white", (True, 0)).getbbox()
            )

    def test_free_layout_cards(self):
        from flowscreen.desktop import layout, liveface, wallpaper
        from flowscreen.desktop.renderer import Renderer
        from flowscreen.sources import Demo

        r = Renderer(Demo(), demo=True)
        self.addCleanup(r.close)
        for k in self.p.BUILTINS:
            state = self.ctrl.apply(dict(action="layout", id=k, preset="current"))
            spec = state["layouts"][k]
            if k in layout.CARDS:
                spec["layers"][k]["clear"] = True
            else:
                self.assertEqual(k, "music")
                self.assertTrue(layout.animated(spec))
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
            patch("flowscreen.desktop.frame_inputs.Monitor", side_effect=Demo) as monitor,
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

        with patch("flowscreen.desktop.frame_inputs.Monitor") as monitor:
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
