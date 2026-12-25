"""Small loopback-only server. Run with Python 3.11 or newer."""
import json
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


class Handler(BaseHTTPRequestHandler):
    def headers_for(self, code, mime, size):
        self.send_response(code)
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

    def valid_host(self):
        return self.headers.get("Host") in {f"{host}:{self.server.server_port}" for host in ("127.0.0.1", "localhost")}

    def do_GET(self):
        if not self.valid_host():
            return self.send_error(403)
        if self.path == "/api/status":
            return self.reply(status())
        if self.path not in ASSETS:
            return self.send_error(404)
        name, mime = ASSETS[self.path]
        if not (WEB / name).is_file():
            return self.send_error(503, "Run npm run build or open the Angular dev server.")
        self.reply((WEB / name).read_bytes(), mime + "; charset=utf-8")

    def do_POST(self):
        # Only the local web page can submit browser requests. Never enable public CORS here.
        if (not self.valid_host() or self.headers.get("Origin") != "http://" + self.headers["Host"]
                or self.headers.get("X-Cliproom") != "1"):
            return self.send_error(403)
        request = urlsplit(self.path)
        if request.path != "/api/convert":
            return self.send_error(404)
        if not ONE_JOB.acquire(blocking=False):
            return self.reply({"error": "A conversion is already running."}, code=409)
        try:
            self.connection.settimeout(45)
            with tempfile.TemporaryDirectory(prefix="cliproom-") as work:
                self.process(parse_qs(request.query), Path(work))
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
    with ThreadingHTTPServer(("127.0.0.1", 8765), Handler) as server:
        print("Open http://127.0.0.1:8765 in a browser. Press Ctrl+C to stop.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
