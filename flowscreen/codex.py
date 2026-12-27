"""Optional local Codex adapter. Only numeric aggregates leave the reader."""

import datetime
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

from .alerts import Alerts
from .core import number


class Tail:
    def __init__(self):
        self.offset = 0
        self.alerts = Alerts()
        self.running = None
        self.updated = 0
        self.quota = None

    def read(self, path):
        # Bound cold-start work even on long conversations.
        size = path.stat().st_size
        if size < self.offset:
            self.__init__()
        if size == self.offset:
            return
        with path.open("rb") as f:
            start = max(self.offset, size - 512 * 1024)
            f.seek(start)
            if start > self.offset:
                f.readline(512 * 1024)
            for line in f:
                if not line.endswith(b"\n"):
                    break
                self.offset = f.tell()
                if (
                    b'"event_msg"' not in line[:140]
                    and b'"response_item"' not in line[:140]
                ):
                    continue
                try:
                    obj = json.loads(line)
                    p = obj["payload"]
                    at = datetime.datetime.fromisoformat(
                        obj["timestamp"].replace("Z", "+00:00")
                    ).timestamp()
                    if obj["type"] == "response_item":
                        if p["type"] in ("function_call", "function_call_output"):
                            self.alerts.tool(p, at)
                        continue
                    if obj["type"] != "event_msg":
                        continue
                    self.updated = at
                    self.alerts.see(p, at)
                    if p["type"] in ("task_complete", "turn_aborted", "task_failed"):
                        self.running = False
                    elif p["type"] == "task_started":
                        self.running = True
                    elif self.running is None and p["type"] == "item_completed":
                        self.running = True
                    if p["type"] != "token_count":
                        continue
                    limits = p.get("rate_limits") or {}
                    if limits.get("limit_id") != "codex":
                        continue
                    for key in ("primary", "secondary"):
                        slot = limits.get(key) or {}
                        used = number(slot.get("used_percent"))
                        if slot.get("window_minutes") == 10080 and used is not None:
                            self.quota = (
                                at,
                                100 - round(used),
                                number(slot.get("resets_at"), 0, 1e11) or 0,
                            )
                except (ValueError, AttributeError, TypeError, KeyError, OverflowError):
                    continue


class Codex:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.cache = {}

    def sample(self):
        uri = (self.root / "state_5.sqlite").as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.08)) as db:
            rows = db.execute("""SELECT rollout_path,creator_account_id FROM threads
                WHERE archived=0 AND source IN ('vscode','cli')
                ORDER BY updated_at DESC LIMIT 16""").fetchall()
        now = time.time()
        cache = {}
        active = waiting = 0
        quota = None
        for raw, account in rows:
            if account != rows[0][1] or not raw:
                continue
            path = Path(raw.removeprefix("\\\\?\\")).resolve()
            if (
                not path.is_relative_to(self.root / "sessions")
                or path.suffix != ".jsonl"
            ):
                continue
            tail = self.cache.get(path) or Tail()
            try:
                tail.read(path)
            except OSError:
                continue
            cache[path] = tail
            if (
                tail.quota
                and tail.quota[2] > now
                and (not quota or tail.quota[0] > quota[0])
            ):
                quota = tail.quota
            if any(0 <= now - at < 86400 for _, at in tail.alerts.waiting.values()):
                waiting += 1
            elif tail.running and now - tail.updated < 1200:
                active += 1
        self.cache = cache
        if not cache:
            return {}
        return dict(active=active, waiting=waiting, weekly=quota[1] if quota else None)

    def close(self):
        self.cache.clear()
