"""Loopback-only preview. Requests cannot open devices, files or plugins."""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

from .core import Profile, render


def server(sampler, profiles, themes, initial, port):
    page = Path(__file__).with_name("studio.html").read_bytes()
    config = json.dumps(
        dict(
            initial,
            profiles={key: [*p.size, p.shape] for key, p in profiles.items()},
            themes=list(themes),
        )
    ).encode()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, kind, data):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                return self.send_error(403)
            try:
                url = urlsplit(self.path)
                if url.path == "/":
                    return self.reply("text/html; charset=utf-8", page)
                if url.path == "/config":
                    return self.reply("application/json", config)
                if url.path != "/frame.png":
                    return self.send_error(404)
                q = dict(parse_qsl(url.query, max_num_fields=6))
                key = q["profile"]
                if key.startswith("display-"):
                    w, h = map(int, key[8:].split("x"))
                    profile = Profile(w, h)
                else:
                    profile = profiles[key]
                snap = sampler.poll()
                img = render(
                    profile,
                    snap,
                    themes[q["theme"]],
                    q["accent"],
                    q["dial"],
                )
                buf = BytesIO()
                img.save(buf, "PNG", compress_level=2)
                self.reply("image/png", buf.getvalue())
            except (ValueError, KeyError):
                self.send_error(400)
            except (ConnectionError, TimeoutError):
                pass

    class Local(HTTPServer):
        def get_request(self):
            conn, addr = super().get_request()
            conn.settimeout(3)
            return conn, addr

    return Local(("127.0.0.1", port), Handler)
