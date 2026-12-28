"""Cliproom HTTP server for local use or an HTTPS reverse proxy."""
from base64 import b64encode
from collections import OrderedDict
import json
import os
from secrets import compare_digest
from time import monotonic
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import tempfile
from threading import Lock
from urllib.parse import urlsplit, parse_qs

from media import MAX_BYTES, PRESETS, Problem, convert, fetch_youtube, status

# Angular CLI writes these files when you run npm run build.
WEB = Path(__file__).parent.resolve() / "dist" / "browser"
ASSETS = {"/": ("index.html", "text/html"), "/styles.css": ("styles.css", "text/css"),
          "/main.js": ("main.js", "text/javascript")}
ONE_JOB = Lock()


def bind_address():
    port = os.getenv("PORT")
    return ("0.0.0.0", int(port)) if port else ("127.0.0.1", 8765)


class CliproomServer(ThreadingHTTPServer):
    def __init__(self, address, password=None):
        super().__init__(address, Handler)
        # Decide this from the actual listener and configuration, never the request headers.
        self.local_only = (self.server_address[0] == "127.0.0.1"
                           and not os.getenv("PORT") and not os.getenv("RAILWAY_PUBLIC_DOMAIN"))
        self.token = None
        if password and password.strip():
            self.token = b64encode(("cliproom:" + password).encode("utf-8"))
        self.auth_ready = self.local_only or self.token is not None
        self.failures = OrderedDict()
        self.login_lock = Lock()

    def login_status(self, authorization, client):
        if self.token is None:
            return 200 if self.local_only else 503
        if not authorization:
            return 401  # A browser's initial request is not a failed login.
        scheme, _, value = authorization.partition(" ")
        now = monotonic()
        with self.login_lock:
            start, count = self.failures.get(client, (now, 0))
            if now - start >= 60:
                start, count = now, 0
            if count >= 5:
                return 429
            if scheme.lower() == "basic" and compare_digest(value.encode("utf-8"), self.token):
                self.failures.pop(client, None)
                return 200
            self.failures[client] = start, count + 1
            self.failures.move_to_end(client)
            if len(self.failures) > 1024:
                self.failures.popitem(last=False)
            return 401


class Handler(BaseHTTPRequestHandler):
    timeout = 45

    def headers_for(self, code, mime, size):
        self.send_response(code)
        if code == 401:
            self.send_header("WWW-Authenticate", 'Basic realm="ClipRoom", charset="UTF-8"')
        elif code == 429:
            self.send_header("Retry-After", "60")
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; media-src blob:; frame-ancestors 'none'; base-uri 'none'")
        self.send_header("Referrer-Policy", "no-referrer")

    def reply(self, body, mime="application/json", code=200):
        if isinstance(body, dict):
            body = json.dumps(body).encode()
        self.headers_for(code, mime, len(body))
        self.end_headers()
        self.wfile.write(body)

    def expected_origin(self):
        host = self.headers.get("Host", "").lower()
        domain = os.getenv("RAILWAY_PUBLIC_DOMAIN", "").strip().lower()
        if domain:
            # Railway terminates TLS. Only accept the configured public hostname.
            public_host = self.headers.get("X-Forwarded-Host", host).lower()
            if public_host in (domain, domain + ":443"):
                return "https://" + domain
        elif host in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"):
            return "http://" + host
        return None

    def authenticated(self):
        client = self.client_address[0]
        if os.getenv("RAILWAY_ENVIRONMENT_ID"):
            client = self.headers.get("X-Real-IP", client)[:64]
        code = self.server.login_status(self.headers.get("Authorization"), client)
        if code == 200:
            return True
        self.reply({"error": self.responses[code][0]}, code=code)
        return False

    def do_GET(self):
        # The platform probes this path before a public domain has been assigned.
        if self.path == "/healthz":
            ready = (self.server.auth_ready and all((WEB / name).is_file() for name, _ in ASSETS.values())
                     and all(status().values()))
            return self.reply({"ready": ready}, code=200 if ready else 503)
        if not self.expected_origin():
            return self.send_error(403)
        if not self.authenticated():
            return
        if self.path == "/api/status":
            return self.reply(status())
        if self.path not in ASSETS:
            return self.send_error(404)
        name, mime = ASSETS[self.path]
        if not (WEB / name).is_file():
            return self.send_error(503, "Run npm run build or open the Angular dev server.")
        self.reply((WEB / name).read_bytes(), mime + "; charset=utf-8")

    def do_POST(self):
        origin = self.expected_origin()
        if not origin or self.headers.get("Origin") != origin or self.headers.get("X-Cliproom") != "1":
            return self.send_error(403)
        if not self.authenticated():
            return
        request = urlsplit(self.path)
        if request.path != "/api/convert":
            return self.send_error(404)
        params = parse_qs(request.query)
        # Keep the legacy upload and sample endpoints local to the desktop app.
        if os.getenv("PORT") and params.get("source") != ["youtube"]:
            return self.send_error(403)
        if not ONE_JOB.acquire(blocking=False):
            return self.reply({"error": "A conversion is already running."}, code=409)
        try:
            with tempfile.TemporaryDirectory(prefix="cliproom-") as work:
                self.process(params, Path(work))
        except Problem as error:
            self.reply({"error": str(error)}, code=400)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass
        except Exception as error:
            print("Conversion error:", repr(error))
            self.reply({"error": "Server error. Check the terminal for details."}, code=500)
        finally:
            ONE_JOB.release()

    def process(self, parameters, folder):
        mode, fmt, quality = (parameters.get(k, [""])[0] for k in ("source", "format", "quality"))
        if quality not in PRESETS.get(fmt, ()):
            raise Problem("Choose a supported format and quality.")
        if not status()["ffmpeg"]:
            raise Problem("Install FFmpeg and ffprobe first. See README.md.")
        length = self.headers.get("Content-Length", "")
        if not length.isdecimal() or len(length) > 10 or int(length) > MAX_BYTES:
            raise Problem("Send a file of at most 100 MiB.")
        remaining = int(length)
        source = None
        if mode == "file" and remaining:
            source = folder / "upload.bin"
            with source.open("wb") as target:
                while remaining:
                    chunk = self.rfile.read(min(remaining, 65536))
                    if not chunk:
                        raise Problem("Incomplete upload.")
                    target.write(chunk)
                    remaining -= len(chunk)
        elif mode == "youtube" and 0 < remaining <= 2048:
            url = self.rfile.read(remaining).decode("utf-8", "replace")
            source = fetch_youtube(url, folder, fmt, quality)
        elif mode != "demo" or remaining:
            raise Problem("Check the conversion source and request body.")

        path, action = convert(folder, fmt, quality, source)
        self.headers_for(200, "video/mp4" if fmt == "mp4" else "audio/mpeg", path.stat().st_size)
        self.send_header("Content-Disposition", f'attachment; filename="{path.name}"')
        self.send_header("X-Processing", action)
        self.end_headers()
        with path.open("rb") as stream:
            shutil.copyfileobj(stream, self.wfile)


if __name__ == "__main__":
    # Do not pass the application password to yt-dlp or FFmpeg subprocesses.
    with CliproomServer(bind_address(), os.environ.pop("CLIPROOM_PASSWORD", None)) as server:
        if not server.auth_ready:
            print("Set CLIPROOM_PASSWORD to enable access. The service is locked.")
        print(f"Listening on {server.server_address[0]}:{server.server_port}")
        if domain := os.getenv("RAILWAY_PUBLIC_DOMAIN"):
            print(f"Open https://{domain} in a browser.")
        elif not os.getenv("PORT"):
            print("Open http://127.0.0.1:8765 in a browser. Press Ctrl+C to stop.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
