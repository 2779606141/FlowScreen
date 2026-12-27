import datetime
import json
import re
import sqlite3
import time
from pathlib import Path

from ..alerts import RECENT, Alerts
from . import answers
from .config import ALIAS, ANCHOR
from .config import CODEX as codex
from .turn_stats import TurnStats, previous_total

phases = {
    "CommandExecution": "执行命令",
    "FileChange": "更新文件",
    "McpToolCall": "调用工具",
    "ImageView": "检查画面",
    "WebSearch": "检索资料",
    "AgentMessage": "汇报进展",
    "UserMessage": "接收任务",
    "ContextCompaction": "整理上下文",
    "Reasoning": "处理中",
    "Plan": "更新计划",
}


def taskname(id, name):
    if id == ANCHOR and ALIAS:
        return ALIAS
    name = re.sub(r"[\s]+", " ", name or "").strip()
    if not name or re.search(r"@|[/\\]|https?:|\d{6}|sk-|token|密码|密钥", name, re.I):
        return "Codex 任务 " + id[5:8]
    return name[:18]


class Thread:
    def __init__(self, path):
        self.path = path
        self.alerts = Alerts()
        self.size = 0
        self.last = 0
        self.on = None
        self.turn = None
        self.finished_turn = None
        self.answer = ""
        self.phase = ""
        self.steps = 0
        self.stats = TurnStats()
        self.began = None
        self.quota = None

    def read(self, offset=None):
        stat = self.path.stat()
        if stat.st_size < self.size:
            self.__init__(self.path)
        if stat.st_size == self.size:
            return
        with self.path.open("rb") as f:
            if (
                not self.size
                and offset is not None
                and 0 <= offset < stat.st_size
                and stat.st_size - offset < 16 * 1024 * 1024
            ):
                pos = offset
                f.seek(pos)
                buf = f.read(stat.st_size - pos)
            elif not self.size:
                # Fall back to the latest turn when history offsets are unavailable.
                pos = stat.st_size
                blocks = []
                while pos > 0 and stat.st_size - pos < 12 * 1024 * 1024:
                    n = min(192 * 1024, pos)
                    pos -= n
                    f.seek(pos)
                    block = f.read(n)
                    blocks.append(block)
                    if re.search(
                        rb'"type":"event_msg","payload":\{"type":"(?:task_started|task_complete|turn_aborted|task_failed)"',
                        block,
                    ):
                        break
                buf = b"".join(reversed(blocks))
            else:
                pos = self.size
                f.seek(pos)
                buf = f.read(stat.st_size - pos)
            if not self.size and pos:
                self.stats.total = previous_total(f, pos)
            end = buf.rfind(b"\n") + 1
            self.size = pos + end
            for line in buf[:end].splitlines():
                if len(line) > 1500000:
                    continue
                if b'"type":"event_msg"' not in line[:125]:
                    if (
                        b'"type":"response_item"' in line[:125]
                        and b'"type":"function_call' in line[:190]
                        and (
                            any(k.startswith("tool:") for k in self.alerts.waiting)
                            or b'"type":"function_call"' in line[:190]
                        )
                    ):
                        try:
                            v = json.loads(line)
                            self.alerts.tool(
                                v["payload"],
                                datetime.datetime.fromisoformat(
                                    v["timestamp"].replace("Z", "+00:00")
                                ).timestamp(),
                            )
                        except (KeyError, ValueError, TypeError):
                            pass
                    continue
                try:
                    v = json.loads(line)
                    if v["type"] != "event_msg":
                        continue
                    p = v["payload"]
                    t = p["type"]
                    self.last = datetime.datetime.fromisoformat(
                        v["timestamp"].replace("Z", "+00:00")
                    ).timestamp()
                    self.alerts.see(p, self.last)
                    self.stats.update(p, self.last)
                    if t == "task_started":
                        self.finished_turn = None
                        self.answer = ""
                        self.on = True
                        self.turn = p["turn_id"]
                        self.phase = "启动任务"
                        self.began = p.get("started_at") or self.last
                        self.steps = 0
                    elif t in ("task_complete", "turn_aborted", "task_failed"):
                        self.finished_turn = p.get("turn_id") or self.turn
                        self.answer = (
                            answers.summary(p.get("last_agent_message"))
                            if t == "task_complete"
                            else ""
                        )
                        self.on = False
                    elif t == "item_completed":
                        it = p.get("item") or {}
                        kind = it.get("type")
                        if kind in phases:
                            self.phase = phases[kind]
                        if kind in (
                            "CommandExecution",
                            "FileChange",
                            "McpToolCall",
                            "ImageView",
                            "WebSearch",
                        ):
                            self.steps += 1
                    elif t == "token_count":
                        q = p.get("rate_limits") or {}
                        if q.get("limit_id") == "codex":
                            for slot in ("primary", "secondary"):
                                w = q.get(slot) or {}
                                if (
                                    w.get("window_minutes") == 10080
                                    and w.get("used_percent") is not None
                                ):
                                    self.quota = (
                                        self.last,
                                        max(
                                            0, min(100, 100 - round(w["used_percent"]))
                                        ),
                                        w.get("resets_at") or 0,
                                    )
                except (KeyError, ValueError, TypeError):
                    continue


class State:
    def __init__(self):
        self.cache = {}
        self.names = {}
        self.read_turns = {}
        self.unread_answers = {}
        self.quota = None

    def sample(self):
        if not codex:
            raise RuntimeError("Codex text access disabled")
        now = time.time()
        db = sqlite3.connect(
            (codex / "state_5.sqlite").as_uri() + "?mode=ro", timeout=0.12, uri=True
        )
        try:
            db.execute("BEGIN")
            home_id = ANCHOR
            if not home_id:
                row = db.execute(
                    "SELECT id FROM threads WHERE archived=0 AND source IN ('cli','vscode') ORDER BY updated_at DESC LIMIT 1"
                ).fetchone()
                home_id = row[0] if row else ""
            rows = db.execute(
                """select id,rollout_path,name from threads where archived=0 and source in ('vscode','cli') and creator_account_id=(select creator_account_id from threads where id=?) and (updated_at>? or id=?) order by updated_at desc limit 16""",
                (home_id, int(now) - 86400, home_id),
            ).fetchall()
            # A receipt for an older turn must never dismiss a newly completed answer.
            # Recheck on every sample even when no session file changed.
            try:
                read_turns = (
                    dict(
                        db.execute(
                            "SELECT thread_id,last_published_turn FROM thread_read_receipts WHERE first_unread_turn IS NULL AND last_published_turn IS NOT NULL AND thread_id IN ("
                            + ",".join("?" for _ in rows)
                            + ")",
                            [r[0] for r in rows],
                        )
                    )
                    if rows
                    else {}
                )
            except sqlite3.Error:
                read_turns = self.read_turns
            try:
                unread = answers.published(db, home_id)
            except sqlite3.Error:
                unread = None
        finally:
            db.close()
        names = {}
        active = []
        keep = {}
        waiting = []
        finished = []
        offsets = {}
        missing = [id for id, _, _ in rows if id not in self.cache]
        if missing:
            try:
                history = sqlite3.connect(
                    (codex / "thread_history_1.sqlite").as_uri() + "?mode=ro",
                    timeout=0.08,
                    uri=True,
                )
                try:
                    for tid in missing:
                        row = history.execute(
                            "SELECT status,rollout_byte_offset,completed_at FROM thread_turns WHERE thread_id=? ORDER BY rollout_ordinal DESC LIMIT 1",
                            (tid,),
                        ).fetchone()
                        if row and (
                            row[0] == "inProgress"
                            or (row[2] and 0 <= now - row[2] < 90)
                        ):
                            offsets[tid] = row[1]
                finally:
                    history.close()
            except sqlite3.Error:
                pass
        for id, path, name in rows:
            f = Path(path.removeprefix("\\\\?\\"))
            f = f.resolve()
            if not f.is_relative_to(codex / "sessions") or f.suffix != ".jsonl":
                continue
            obj = self.cache.get(id) or Thread(f)
            try:
                obj.read(offsets.get(id))
            except OSError:
                continue
            keep[id] = obj
            if obj.quota and (not self.quota or self.quota[0] < obj.quota[0]):
                self.quota = obj.quota
            name = taskname(id, name)
            names[id] = name
            if obj.alerts.done:
                kind, at = obj.alerts.done
                if 0 <= now - at < RECENT:
                    finished.append((at, id, name, kind))
            for kind, at in obj.alerts.waiting.values():
                if 0 <= now - at < 86400:
                    waiting.append((at, id, name, kind))
            if obj.on and (now - obj.last < 1200 or obj.alerts.waiting):
                status = obj.phase
                if now - obj.last > 150:
                    status = "等待更新"
                active.append(
                    (
                        id,
                        name,
                        status,
                        obj.steps,
                        int(max(0, now - obj.began) // 60),
                        obj.turn,
                    )
                )
        self.unread_answers = answers.refresh(
            codex, unread, self.unread_answers, keep, taskname
        )
        self.cache = keep
        self.names = names
        self.read_turns = read_turns
        pct = None
        stamp = None
        if self.quota and self.quota[2] > now:
            stamp = time.strftime(
                "%H:%M" if now - self.quota[0] < 86400 else "%m/%d",
                time.localtime(self.quota[0]),
            )
            pct = self.quota[1]
        alert = notice(waiting, finished, len(active), now)
        if alert:
            return (len(active), alert["name"], "", 0, 0, pct, stamp, alert)
        if not active:
            return (0, "当前空闲", "", 0, 0, pct, stamp)
        active.sort()
        idx = int(now // 12) % len(active)
        id, name, phase, steps, mins, turn = active[idx]
        return (len(active), name, phase, steps, mins, pct, stamp)


def notice(waiting, finished, active, now):
    # Pending actions always outrank completions. Cycle concurrent requests.
    if waiting:
        items = sorted(waiting)
        interval = 6
    elif finished:
        items = sorted(finished, reverse=True)
        interval = 6
        if active and now - items[0][0] > 10 and int(now // interval) % 2:
            return
    else:
        return
    index = int(now // interval) % len(items)
    if not waiting and active:
        index = int(now // (interval * 2)) % len(items)
    at, _, name, kind = items[index]
    return dict(
        kind=kind,
        name=name,
        when=time.strftime("%H:%M", time.localtime(at)),
        index=index + 1,
        total=len(items),
        active=active,
    )
