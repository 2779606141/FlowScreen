import ctypes as c
import hashlib
import json
import sqlite3
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from flowscreen import tx480
from flowscreen.codex import Codex
from flowscreen.core import Profile, Sampler, orient, profiles, render
from flowscreen.output import FileOutput, stream
from flowscreen.sources import Demo, JsonSource
from flowscreen.themes import THEMES


class FlowTests(unittest.TestCase):
    def test_layouts(self):
        sample = Sampler([Demo()]).poll()
        for profile in profiles().values():
            for fn in THEMES.values():
                for dial in ("ring", "bar", "ticks"):
                    pic = render(profile, sample, fn, dial=dial)
                    self.assertEqual(pic.size, profile.size)
                    if profile.shape == "round":
                        self.assertEqual(pic.getpixel((0, 0)), (0, 0, 0))

    def test_invalid_profile(self):
        for change in [
            dict(width=0),
            dict(height=2**30),
            dict(rotation=45),
            dict(driver="other"),
            dict(shape="round", height=320),
            dict(fps=True),
            dict(inset=25),
        ]:
            with self.assertRaises(ValueError):
                Profile(**{"width": 480, "height": 480, **change})

    def test_graph_survives_switches(self):
        s = Sampler([Demo()])
        for i in range(67):
            s.poll(i)
        snap = s.poll(66.25)
        self.assertEqual(len(snap.history), 61)
        render(Profile(320, 320), snap, THEMES["activity"])
        self.assertEqual(snap.history, s.poll(66.4).history)
        self.assertIsNone(s.poll(70).history[-2][0])

    def test_json_filter_and_outage(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "data"
            path.write_text('{"cpu":21,"gpu":101,"unexpected":"ignored"}')
            s = Sampler([JsonSource(path)])
            self.assertEqual(s.poll(0).values, {"cpu": 21})
            path.write_text('{"cpu":31,"expires":1}')
            self.assertEqual(s.poll(1).values, {})
            path.write_text("{")
            self.assertEqual(s.poll(2).values, {})
            self.assertIn("JsonSource", s.errors)
            path.write_text('{"cpu":0}')
            self.assertEqual(s.poll(3).values, {"cpu": 0})
            self.assertFalse(s.errors)

    def test_no_clipping_or_stretch_on_rotation(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "frame.png"
            p = Profile(640, 360, rotation=90)
            stream(Sampler([]), p, THEMES["performance"], FileOutput(path), frames=1)
            with Image.open(path) as img:
                self.assertEqual(img.size, (360, 640))
            self.assertEqual(len(list(path.parent.iterdir())), 1)

    def test_usb_bytes(self):
        self.assertEqual(
            hashlib.sha256(tx480.timings()).hexdigest(),
            "8a5f7e9334bd50a409bc8ed2bef176cf06103da74041403b4bac6e1328d98f0f",
        )
        raw = Image.new("RGB", (480, 480))
        raw.putpixel((2, 3), (1, 2, 3))
        packed = tx480.pixels(orient(raw, 90))
        self.assertEqual(len(packed), 480 * 480 * 4)
        pos = (480 * 2 + 476) * 4
        self.assertEqual(packed[pos : pos + 4], bytes([3, 2, 1, 255]))

    @patch("flowscreen.tx480.time.sleep")
    def test_mock_sender(self, _):
        driver = tx480.TX480.__new__(tx480.TX480)
        driver.handle = None
        events = []

        def start(flag, addr):
            driver.attach(12, (tx480.Mode * 1)(tx480.Mode(480, 480, 60)), 1)
            return 0

        def write(device, pic, flag):
            self.assertEqual(device, 12)
            frame = c.cast(pic, c.POINTER(tx480.Picture)).contents
            self.assertEqual(c.string_at(frame.data, 4), b"\x03\x02\x01\xff")
            events.append("sent")
            return 0

        def api(name, *args):
            return {
                "Start": start,
                "SendPicture": write,
                "Stop": lambda: events.append("stop"),
            }.get(name, lambda *a: 0)

        driver.api = api
        driver.open()
        driver.send(Image.new("RGB", (480, 480), (1, 2, 3)))
        driver.detach(12)
        with self.assertRaises(RuntimeError):
            driver.send(Image.new("RGB", (480, 480)))
        driver.close()
        self.assertEqual(events, ["sent", "stop"])

    def test_codex_aggregates_only(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "sessions").mkdir()
            log = root / "sessions" / "session.jsonl"
            db = sqlite3.connect(root / "state_5.sqlite")
            db.execute(
                "CREATE TABLE threads(rollout_path,creator_account_id,archived,source,updated_at)"
            )
            db.execute("INSERT INTO threads VALUES(?,1,0,'cli',1)", (str(log),))
            db.commit()
            db.close()

            def emit(kind, **fields):
                with log.open("a", encoding="utf-8") as f:
                    print(
                        json.dumps(
                            dict(
                                timestamp=datetime.now(timezone.utc).isoformat(),
                                type="event_msg",
                                payload=dict(type=kind, turn_id="A", **fields),
                            )
                        ),
                        file=f,
                    )

            source = Codex(root)
            emit("task_started")
            emit(
                "token_count",
                rate_limits=dict(
                    limit_id="codex",
                    primary=dict(
                        window_minutes=10080,
                        used_percent=27,
                        resets_at=time.time() + 500,
                    ),
                ),
            )
            self.assertEqual(source.sample(), dict(active=1, waiting=0, weekly=73))
            emit("request_user_input", request_id="one")
            self.assertEqual(source.sample()["waiting"], 1)
            emit("task_complete", last_agent_message="ignored")
            self.assertEqual(source.sample(), dict(active=0, waiting=0, weekly=73))
