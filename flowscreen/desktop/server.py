"""Loopback HTTP transport, static assets, preview streams and request validation."""

import json
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image

from .. import sensors
from . import cards, layout, liveface, materials, music_art, wallpaper
from .appearance import WEB, png, read
from .multitask import Preview

WEB_FILES = (
    "index.html",
    "style.css",
    "app.js",
    "wall.js",
    "wall.css",
    "layout.js",
    "sensors.js",
    "layout.css",
    "display.js",
    "display.html",
)


def web_version():
    return str(max((WEB / name).stat().st_mtime_ns for name in WEB_FILES))


def serve(ctrl, port):
    from . import panel

    host = "127.0.0.1:" + str(port)
    samples = threading.BoundedSemaphore(2)
    displays = threading.BoundedSemaphore(2)

    class API(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def setup(self):
            super().setup()
            self.connection.settimeout(8)

        def send(self, body, typ="application/json", status=200):
            if typ == "application/json":
                body = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", typ)
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
            )
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Length", str(len(body)))
            try:
                self.end_headers()
                self.wfile.write(body)
            except (ConnectionError, TimeoutError):
                pass

        def valid(self):
            return (
                self.headers.get("Host") == host
                and self.headers.get("Origin", "http://" + host) == "http://" + host
                and self.headers.get("Sec-Fetch-Site", "none")
                in ("same-origin", "none")
            )

        def external_screen(self, size):
            from .renderer import Renderer, fit_screen

            if self.headers.get("Sec-Fetch-Site") != "same-origin":
                return self.send({}, status=403)
            if min(size) < 120 or max(size) > 2048 or max(size) > 6 * min(size):
                return self.send({}, status=400)
            if not displays.acquire(timeout=1):
                return self.send({}, status=429)
            engine = None
            try:
                engine = Renderer(demo=panel.simulator is not None)
                self.send_response(200)
                self.send_header(
                    "Content-Type", "multipart/x-mixed-replace; boundary=frame"
                )
                self.send_header("Cache-Control", "no-store")
                self.send_header("Cross-Origin-Resource-Policy", "same-origin")
                self.end_headers()
                while not http.closing.is_set():
                    start = time.monotonic()
                    with ctrl.lock:
                        cfg = read(panel.CONF)
                    if not cfg:
                        break
                    key = cfg["last"]
                    spec = layout.active(cfg, key)
                    moving = (
                        layout.animated(spec)
                        if spec
                        else key == "glass" or key in cfg.get("videos", {})
                    )
                    square = engine.compose(cfg, target=size)
                    pic = engine.adapted or fit_screen(square, key, size)
                    data = wallpaper.jpeg(pic)
                    self.wfile.write(
                        b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(data)).encode()
                        + b"\r\n\r\n"
                        + data
                        + b"\r\n"
                    )
                    delay = 1 / 15 if moving else 0.95
                    while (
                        time.monotonic() - start < delay
                        and cfg["generation"] == ctrl.generation
                    ):
                        if http.closing.wait(
                            min(0.08, max(0, start + delay - time.monotonic()))
                        ):
                            return
            except (OSError, ValueError):
                return
            finally:
                displays.release()
                if engine:
                    engine.close()

        def movie(self, key, sample):
            # A gallery preview has its own short-lived decoder. The main view
            # mirrors the active renderer, including widgets, without reopening MP4.
            if (sample and not wallpaper.KEY.fullmatch(key)) or (
                not sample and key not in ctrl.videos and key not in ctrl.layouts
            ):
                return self.send({}, status=404)
            if sample and not samples.acquire(timeout=1):
                return self.send({}, status=429)
            player = None
            try:
                self.send_response(200)
                self.send_header(
                    "Content-Type", "multipart/x-mixed-replace; boundary=frame"
                )
                self.send_header("Cache-Control", "no-store")
                self.send_header("Cross-Origin-Resource-Policy", "same-origin")
                self.end_headers()
                if sample:
                    player = wallpaper.Player(key)
                start = time.monotonic()
                while not http.closing.is_set():
                    if sample:
                        pic = player.image
                        if player.error:
                            pic = wallpaper.message(player.error)
                        elif pic is not None:
                            pic = pic.copy()
                            pic.thumbnail((640, 640))
                    else:
                        if ctrl.mode != key:
                            break
                        gen = ctrl.generation
                        pic = (
                            panel.simulator.fetch(gen)
                            if panel.simulator
                            else Preview.fetch(gen, None)
                        )
                    if pic is None:
                        if time.monotonic() - start < 1:
                            time.sleep(0.05)
                            continue
                        pic = wallpaper.message("等待画面…")
                    else:
                        start = time.monotonic()
                    data = wallpaper.jpeg(pic)
                    self.wfile.write(
                        b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                        + str(len(data)).encode()
                        + b"\r\n\r\n"
                        + data
                        + b"\r\n"
                    )
                    time.sleep(0.085)
            except OSError:
                pass
            finally:
                if sample:
                    if player:
                        player.close()
                    samples.release()

        def strip(self, key, live):
            if key in ctrl.custom:
                with Image.open(panel.media_path(key)) as image:
                    return image.convert("RGB").crop((0, 144, 480, 336))
            return cards.render(key, *live).crop((0, 144, 480, 336))

        def face(self, u):
            opts = dict(urllib.parse.parse_qsl(u.query))
            opts["size"] = int(opts["size"])
            opts["scale"] = int(opts.get("scale", 100))
            opts.setdefault("digits", "white")
            opts.pop("v", None)
            temps = panel.receipt()[1]
            return self.send(
                png(
                    liveface.compose(
                        liveface.validate(opts),
                        time.strftime("%H:%M"),
                        temps or (48, 68),
                    )
                ),
                "image/png",
            )

        def multi(self, u):
            from .multitask import Preview, example

            opts = dict(urllib.parse.parse_qsl(u.query))
            if "generation" in opts:
                ack, _, _, band = panel.receipt(True)
                if (
                    ctrl.mode != "multi"
                    or ack is None
                    or str(ack) != opts["generation"]
                ):
                    return self.send(b"", "image/png", 204)
                im = (
                    panel.simulator.fetch(ack)
                    if panel.simulator
                    else Preview.fetch(ack, band)
                )
                if im is None:
                    return self.send(b"", "image/png", 204)
            else:
                n = int(opts.get("n", "3"))
                page = int(opts.get("page", "0"))
                mode = opts.get("event", "normal")
                if (
                    n not in range(9)
                    or page not in (0, 1)
                    or mode
                    not in (
                        "normal",
                        "answer",
                        "confirm",
                        "approval",
                        "done",
                        "failed",
                        "stopped",
                        "empty",
                        "start",
                        "mixed",
                        "offline",
                        "noquota",
                        "stale",
                    )
                ):
                    raise ValueError()
                im = example(ctrl.styles["multi"], n, page, mode, ctrl.scenes)
            return self.send(png(im), "image/png")

        def do_GET(self):
            if not self.valid() and not (
                self.path == "/"
                and self.headers.get("Host") == host
                and self.headers.get("Sec-Fetch-Mode") == "navigate"
            ):
                return self.send({}, status=403)
            u = urllib.parse.urlparse(self.path)
            p = u.path
            try:
                if p == "/screen.mjpg":
                    q = dict(urllib.parse.parse_qsl(u.query, max_num_fields=3))
                    return self.external_screen((int(q["w"]), int(q["h"])))
                if p == "/api/state":
                    return self.send(dict(**ctrl.state(), token=ctrl.token))
                if p == "/api/sensors":
                    if self.headers.get("X-Flow") != ctrl.token:
                        return self.send({}, status=403)
                    sensors.demand("Picker")
                    snapshot = sensors.snapshot()
                    if u.query == "essential":
                        return self.send(
                            {
                                "rows": sensors.essentials(snapshot.values()),
                                "connected": bool(snapshot),
                            }
                        )
                    return self.send({"rows": list(snapshot.values())})
                if p == "/api/materials":
                    if self.headers.get("X-Flow") != ctrl.token:
                        return self.send({}, status=403)
                    result = ctrl.library.scan()
                    with ctrl.lock:
                        result["links"] = ctrl.media_links.copy()
                    if u.query != "folders":
                        result["installed"] = materials.installed()
                        result["videos"] = (
                            wallpaper.catalog() if result["installed"] else []
                        )
                    return self.send(result)
                if p in ("/material/thumb", "/material/sample"):
                    if self.headers.get("Sec-Fetch-Site") != "same-origin":
                        return self.send({}, status=403)
                    key = dict(urllib.parse.parse_qsl(u.query))["id"]
                    large = p == "/material/sample"
                    if key in ctrl.custom:
                        path = panel.media_path(key)
                        if path.with_suffix(".source").is_file():
                            path = path.with_suffix(".source")
                    else:
                        path = ctrl.library.resolve(key)
                    if large and path.suffix.lower() in wallpaper.FORMATS:
                        with materials.preview_video(path) as temp:
                            return self.movie(temp, True)
                    return self.send(materials.thumbnail(path, large), "image/jpeg")
                if p == "/api/wallpapers":
                    if self.headers.get("X-Flow") != ctrl.token:
                        return self.send({}, status=403)
                    return self.send({"videos": wallpaper.catalog()})
                if p in ("/wall/thumb", "/wall/live", "/wall/sample"):
                    if self.headers.get("Sec-Fetch-Site") != "same-origin":
                        return self.send({}, status=403)
                    key = dict(urllib.parse.parse_qsl(u.query))["id"]
                    if p == "/wall/thumb":
                        return self.send(wallpaper.thumb(key), "image/jpeg")
                    return self.movie(key, p == "/wall/sample")
                if p == "/face":
                    return self.face(u)
                if p == "/multi.png":
                    return self.multi(u)
                if p == "/strip":
                    opts = dict(urllib.parse.parse_qsl(u.query))
                    k = opts["id"]
                    if k == "music":
                        return self.send(
                            png(music_art.record(b"", "vinyl", 180)), "image/png"
                        )
                    if k not in ctrl.names:
                        raise ValueError()
                    if "generation" in opts:
                        ack, _, _, buf = panel.receipt(True)
                        if (
                            ack is not None
                            and str(ack) == opts["generation"]
                            and k == ctrl.mode
                            and k != "glass"
                        ):
                            return self.send(
                                png(
                                    Image.frombytes(
                                        "RGB", (480, 192), buf, "raw", "BGRX"
                                    )
                                ),
                                "image/png",
                            )
                        return self.send(b"", "image/png", 204)
                    live = ctrl.live if opts.get("live") == "1" else (None, None)
                    return self.send(png(self.strip(k, live)), "image/png")
                path = {
                    "/": "index.html",
                    "/display": "display.html",
                    "/display.js": "display.js",
                    "/app.js": "app.js",
                    "/wall.js": "wall.js",
                    "/sensors.js": "sensors.js",
                    "/layout.js": "layout.js",
                    "/layout.css": "layout.css",
                    "/wall.css": "wall.css",
                    "/style.css": "style.css",
                    "/glass.mp4": "glass.mp4",
                    "/logo.svg": "logo.svg",
                }.get(p)
                if path:
                    typ = {
                        "html": "text/html; charset=utf-8",
                        "css": "text/css",
                        "js": "application/javascript",
                        "mp4": "video/mp4",
                        "svg": "image/svg+xml",
                    }[path.split(".")[-1]]
                    body = (WEB / path).read_bytes()
                    if path == "index.html":
                        body = body.replace(
                            b"__FLOW_BUILD__", web_version().encode("ascii")
                        )
                    return self.send(body, typ)
                return self.send({}, status=404)
            except (ValueError, KeyError, TypeError, OSError):
                return self.send({}, status=400)

        def do_POST(self):
            if (
                self.path != "/api/control"
                or not self.valid()
                or self.headers.get("X-Flow") != ctrl.token
            ):
                return self.send({}, status=403)
            try:
                n = int(self.headers.get("Content-Length", 0))
                if n < 1 or n > 11500000:
                    raise ValueError("图片不能超过 8 MB")
                command = json.loads(self.rfile.read(n))
                if command == {"action": "exit"}:
                    if (
                        panel.request_exit is None
                        or self.headers.get("Origin") != "http://" + host
                    ):
                        return self.send({}, status=403)
                    self.send({"exiting": True})
                    panel.request_exit()
                    return
                self.send(ctrl.apply(command))
            except ValueError as e:
                self.send({"error": str(e)}, status=400)
            except Exception as e:
                self.send(
                    {"error": "操作失败，请检查文件或设备连接。" + type(e).__name__},
                    status=400,
                )

    http = ThreadingHTTPServer(("127.0.0.1", port), API)
    http.closing = threading.Event()
    threading.Thread(target=ctrl.watch_music, args=(http.closing,), daemon=True).start()
    host = "127.0.0.1:" + str(http.server_port)
    threading.Thread(target=http.serve_forever, daemon=True).start()
    return http
