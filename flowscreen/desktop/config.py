"""Private installation data stays outside the installed Python package."""

import json
import os
import time
from pathlib import Path

DATA = Path(
    os.environ.get(
        "FLOWSCREEN_DESKTOP_HOME",
        Path(os.environ.get("LOCALAPPDATA", Path.home())) / "FlowScreen" / "desktop",
    )
).resolve()
HOST = Path(os.environ.get("FLOWSCREEN_HOST", DATA / "tx480")).resolve()
options = DATA / "desktop.local.json"
private = (
    json.loads(options.read_text(encoding="utf-8-sig")) if options.exists() else {}
)
CODEX = Path(private["codex"]).expanduser().resolve() if private.get("codex") else None
ANCHOR = private.get("anchor", "")
ALIAS = private.get("alias", "")
SINCE = int(private.get("since", time.time()))
