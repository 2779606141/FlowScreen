"""Child of the Windows tray launcher. Its anonymous input pipe controls lifetime."""

import os
import sys
import threading
from pathlib import Path

from .config import DATA


def main():
    embedded = (
        sys.argv[1:] == ["device"] and os.environ.get("FLOWSCREEN_EMBEDDED") == "1"
    )
    if embedded:
        # Reserve stdout for binary frames, including during prepare() and logging.
        wire = sys.stdout.buffer
        sys.stdout = sys.stderr
    from . import panel
    from .__main__ import preview

    # Only the tray launcher listens on this pipe. It owns the normal shutdown.
    panel.request_exit = lambda: print("EXIT", flush=True)
    DATA.mkdir(parents=True, exist_ok=True)
    closed = threading.Event()

    def watch():
        try:
            if embedded:
                from .renderer import pipe

                pipe(
                    sys.stdin.buffer,
                    wire,
                    status=lambda msg: setattr(panel, "sender_error", msg),
                )
            else:
                os.read(0, 1)
        finally:
            closed.set()

    threading.Thread(target=watch, daemon=True).start()

    def ready(port):
        print(f"READY {port}", flush=True)

    if sys.argv[1:] == ["preview"]:
        preview(0, standalone=True, ready=ready, stopped=closed.is_set)
        return
    if sys.argv[1:] != ["device"]:
        raise ValueError("Unknown launch mode")

    from . import controller
    from .prepare import prepare

    if controller.running():
        raise SystemExit(2)
    # An old ticket after a crash must never be used to stop an unrelated PID.
    if controller.ticket.exists():
        import ctypes

        lock = controller.kernel.OpenMutexW(
            0x100000, False, r"Local\FlowScreen.Controller"
        )
        if lock:
            controller.kernel.CloseHandle(lock)
            raise SystemExit(2)
        if ctypes.get_last_error() != 2:
            raise SystemExit(2)
        controller.ticket.unlink(missing_ok=True)
    try:
        prepare(
            None
            if os.environ["FLOWSCREEN_SDK"] == "auto"
            else Path(os.environ["FLOWSCREEN_SDK"]),
            binaries=Path(sys.executable).parent / "native",
        )
    except ValueError:
        raise SystemExit(3)
    if not closed.is_set():
        sys.argv.append("--device")
        controller.start(ready=ready, stopped=closed.is_set, embedded=embedded)


if __name__ == "__main__":
    main()
