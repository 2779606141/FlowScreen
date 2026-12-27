"""Track explicit Codex lifecycle events without retaining message or command text."""

import json
import re

RECENT = 90
REQUESTS = {
    "request_user_input": "answer",
    "request_user_input_async": "answer",
    "item/tool/requestUserInput": "answer",
    "user_input_requested": "answer",
    "exec_approval_request": "approval",
    "apply_patch_approval_request": "approval",
    "request_permissions": "approval",
    "request_permissions_request": "approval",
    "item/commandExecution/requestApproval": "approval",
    "item/fileChange/requestApproval": "approval",
    "item/permissions/requestApproval": "approval",
    "approval_request": "approval",
    "approval_requested": "approval",
}
RESOLVED = {
    "approval_response",
    "approval_resolved",
    "exec_approval_response",
    "apply_patch_approval_response",
    "request_permissions_response",
    "user_input_response",
    "request_user_input_response",
    "serverRequest/resolved",
    "server_request_resolved",
    "request_cancelled",
    "exec_command_begin",
    "exec_command_end",
    "patch_apply_begin",
    "patch_apply_end",
}
END = {"task_complete": "done", "turn_aborted": "stopped", "task_failed": "failed"}
CONFIRM = re.compile(
    r"是否允许|是否授权|是否同意|需要你批准|请批准|请授权|是否批准|是否批准执行|允许我|批准此|是否继续执行|是否确认|允许执行|\bapprove\b",
    re.I,
)


def identity(p):
    for field in ("request_id", "requestId", "approval_id", "call_id", "callId", "id"):
        if p.get(field) is not None:
            return str(p[field])
    return None


def question_kind(questions):
    for q in questions or ():
        if isinstance(q, dict) and CONFIRM.search(
            str(q.get("title") or q.get("question") or "")
        ):
            return "confirm"
    return "answer"


class Alerts:
    def __init__(self):
        self.waiting = {}
        self.done = None
        self.turn = None

    def see(self, p, at):
        t = p.get("type")
        if t == "task_started":
            self.waiting.clear()
            self.done = None
            self.turn = p.get("turn_id")
            return
        if self.turn and p.get("turn_id") and p["turn_id"] != self.turn:
            return
        if t in END:
            self.waiting.clear()
            self.done = (END[t], at)
            return
        if self.done:
            return
        if t == "item_completed":
            item = p.get("item") or {}
            kind = item.get("type")
            if kind == "AgentMessage" and item.get("questions") and item.get("id"):
                self.waiting[str(item["id"])] = (question_kind(item["questions"]), at)
            elif kind == "UserMessage":
                for part in item.get("content") or []:
                    if not isinstance(part, dict):
                        continue
                    text = part.get("text", "").strip()
                    if not text.startswith("<send_user_message_question_reply>"):
                        continue
                    try:
                        answers = json.loads(
                            text.split(">", 1)[1].split(
                                "</send_user_message_question_reply>", 1
                            )[0]
                        )
                        for a in answers:
                            key = json.loads(a["questionItemId"])
                            if key[0] == "request_user_input_async":
                                self.waiting.pop(str(key[1]), None)
                    except (TypeError, ValueError, KeyError, IndexError):
                        pass
            return
        rid = identity(p)
        if t in REQUESTS and rid:
            self.waiting[rid] = (REQUESTS[t], at)
        elif t in RESOLVED and rid:
            self.waiting.pop(rid, None)

    def tool(self, p, at):
        # Async questions are acknowledged immediately. Only a real UserMessage answers them.
        if self.done:
            return
        rid = p.get("call_id")
        if not rid:
            return
        key = "tool:" + rid
        if (
            p["type"] == "function_call"
            and p.get("name") in REQUESTS
            and p["name"] != "request_user_input_async"
        ):
            self.waiting[key] = (REQUESTS[p["name"]], at)
        elif p["type"] == "function_call_output":
            self.waiting.pop(key, None)
