"""Keep only current-turn usage and short excerpts of visible progress updates."""

import json
import re
from collections import deque


def counter(record, field):
    value = (record.get(field) or {}).get("total_tokens")
    return value if type(value) is int and value >= 0 else None


def previous_total(f, pos):
    # Recover the boundary on a mid-turn start. Do not parse earlier messages.
    start = max(0, pos - 1024 * 1024)
    f.seek(start)
    for line in reversed(f.read(pos - start).splitlines()):
        if (
            b'"type":"event_msg"' not in line[:125]
            or b'"type":"token_count"' not in line[:210]
        ):
            continue
        try:
            info = json.loads(line)["payload"].get("info") or {}
            val = counter(info, "total_token_usage")
            if val is not None:
                return val
        except (ValueError, AttributeError, KeyError, TypeError):
            pass
    return None


def excerpt(item):
    if (
        item.get("type") != "AgentMessage"
        or item.get("phase") != "commentary"
        or item.get("questions")
    ):
        return ""
    text = " ".join(
        x["text"]
        for x in (item.get("content") or [])
        if isinstance(x, dict)
        and x.get("type") == "Text"
        and isinstance(x.get("text"), str)
    ).strip()
    return safe_text(text)


def safe_text(text):
    if not text or text.startswith(("::", "<", "{")):
        return ""
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text[:500])
    text = re.sub(r"[*\x60#]", "", text)
    text = " ".join(text.split())
    if re.search(
        r"://|[/\\@]|密码|验证码|密钥|令牌|口令|身份证|手机号|sk-|bearer\s|api[_ -]?key|password|secret|token\s*[:=]|\d{7}|[a-z0-9_-]{24}",
        text,
        re.I,
    ):
        return ""
    return text[:160]


class TurnStats:
    def __init__(self):
        self.total = None
        self.turn = None
        self.tokens = None
        self.notes = deque(maxlen=3)

    def update(self, p, at):
        kind = p.get("type")
        if kind == "task_started":
            if self.turn != p.get("turn_id"):
                self.turn = p.get("turn_id")
                self.tokens = None
                self.notes.clear()
            return
        if p.get("turn_id") and self.turn != p["turn_id"]:
            return
        if kind == "token_count":
            info = p.get("info") or {}
            total = counter(info, "total_token_usage")
            if total is None:
                return
            old = self.total
            self.total = total
            if not self.turn or old == total:
                return
            # On a counter reset, use the last call rather than the full thread.
            delta = (
                total - old
                if old is not None and total > old
                else counter(info, "last_token_usage")
            )
            if delta is not None:
                self.tokens = (self.tokens or 0) + delta
        elif kind == "item_completed" and self.turn:
            note = excerpt(p.get("item") or {})
            if note and (not self.notes or note != self.notes[-1][1]):
                self.notes.append((at, note))
        elif kind in ("task_complete", "turn_aborted", "task_failed"):
            self.turn = None
            self.notes.clear()
