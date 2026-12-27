"""Read only published, unread replies. Never write to Codex or persist excerpts."""

import json
import re
import sqlite3
from contextlib import closing

# Migration boundary (UTC seconds). Do not surface the pre-upgrade backlog.
from .config import SINCE
from .turn_stats import safe_text


def summary(text):
    if not isinstance(text, str):
        return ""
    text = text[:12000].split("<oai-mem-citation", 1)[0]
    text = re.sub(r"(?ms)^\s*(?:\x60{3}|~~~).*?(?:^\s*(?:\x60{3}|~~~)|\Z)", "\n", text)
    parts = []
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(("::", "<", "{", "![", "|", "---")):
            continue
        line = re.sub(r"^([#>*+-]+\s*|\d+[.、)]\s+)+", "", line)
        line = re.sub(r"!\[[^]]*\]\([^)]*\)", "", line)
        line = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", line)
        line = re.sub(r"[*\x60#]", "", line).strip()
        if re.fullmatch(
            r"(?:好的?|可以|收到|没问题|已完成|完成了?|搞定了?|已处理|任务完成|结论|结果|摘要|总结|最终回答|简短结论|一句话总结)[。！：:，,. ]*",
            line,
        ):
            continue
        # Apply the same privacy guard as progress notes before picking sentences.
        clean = safe_text(line)
        if not clean:
            continue
        for sentence in re.split(r"(?<=[。！？])|(?<=\.)\s+", clean):
            sentence = sentence.strip()
            if not sentence or sentence in ("已完成。", "好的。", "搞定了。", "可以。"):
                continue
            parts.append(sentence)
            if len(parts) >= 3 or sum(map(len, parts)) >= 120:
                break
        if len(parts) >= 3 or sum(map(len, parts)) >= 120:
            break
    result = " ".join(parts).strip()
    return result[:159] + "…" if len(result) > 160 else result


def published(db, home):
    return {
        (tid, turn): name
        for tid, turn, name in db.execute(
            """
        SELECT t.id,r.last_published_turn,t.name
        FROM thread_read_receipts r JOIN threads t ON t.id=r.thread_id
        WHERE r.first_unread_turn IS NOT NULL AND r.last_published_turn IS NOT NULL
        AND t.archived=0 AND t.source IN ('vscode','cli') AND t.updated_at>=?
        AND t.creator_account_id=(SELECT creator_account_id FROM threads WHERE id=?)""",
            (SINCE, home),
        )
    }


def refresh(root, unread, previous, threads, taskname):
    """Retain the latest answer per chat independently of the 16 live task slots."""
    if unread is None:
        return previous
    result = {k: previous[k] for k in unread if k in previous}
    missing = []
    for key, name in unread.items():
        tid, turn = key
        task = threads.get(tid)
        if (
            task
            and task.finished_turn == turn
            and task.alerts.done
            and task.alerts.done[0] == "done"
            and task.answer
        ):
            at = task.alerts.done[1]
            if at >= SINCE:
                result[key] = (taskname(tid, name), at, task.stats.tokens, task.answer)
        elif key not in result:
            missing.append(key)
    if missing:
        try:
            with closing(
                sqlite3.connect(
                    (root / "thread_history_1.sqlite").as_uri() + "?mode=ro",
                    uri=True,
                    timeout=0.06,
                )
            ) as db:
                for key in missing:
                    row = db.execute(
                        """SELECT t.completed_at,i.item_json FROM thread_turns t
                       JOIN thread_items i ON i.thread_id=t.thread_id AND i.turn_id=t.turn_id
                           AND i.item_id=t.final_agent_item_id
                       WHERE t.thread_id=? AND t.turn_id=? AND t.status='completed' AND t.completed_at>=?""",
                        (*key, SINCE),
                    ).fetchone()
                    if not row:
                        continue
                    try:
                        item = json.loads(row[1])
                    except (ValueError, TypeError):
                        continue
                    if (
                        not isinstance(item, dict)
                        or item.get("type") != "agentMessage"
                        or item.get("phase") != "final_answer"
                        or item.get("questions")
                    ):
                        continue
                    task = threads.get(key[0])
                    usage = (
                        task.stats.tokens
                        if task and task.finished_turn == key[1]
                        else None
                    )
                    result[key] = (
                        taskname(key[0], unread[key]),
                        row[0],
                        usage,
                        summary(item.get("text")),
                    )
        except sqlite3.Error:
            pass
    return result
