"""Exercise host, origin and port handling without contacting external services."""
from base64 import b64encode
from http.client import HTTPConnection
import os
from secrets import token_urlsafe
from threading import Thread
import unittest
from unittest.mock import patch

import app


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, PORT="", RAILWAY_PUBLIC_DOMAIN="",
                                     RAILWAY_ENVIRONMENT_ID=""))
        self.password = token_urlsafe(24)
        self.auth = "Basic " + b64encode(("cliproom:" + self.password).encode()).decode()

    def start(self, password=None):
        self.server = self.enterContext(app.CliproomServer(("127.0.0.1", 0), password))
        thread = Thread(target=self.server.serve_forever, args=(0.02,), daemon=True)
        thread.start()
        self.addCleanup(self.server.shutdown)
        self.local = f"127.0.0.1:{self.server.server_port}"

    def request(self, path, host, origin=None, **extra):
        headers = {"Host": host, **extra}
        method = "GET"
        if origin is not None:
            method = "POST"
            headers.update({"Origin": origin, "X-Cliproom": "1"})
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            connection.request(method, path, headers=headers)
            with connection.getresponse() as response:
                self.headers = response.headers
                response.read()
                return response.status
        finally:
            connection.close()

    def test_local(self):
        self.start()
        self.assertEqual(app.bind_address(), ("127.0.0.1", 8765))
        self.assertEqual(self.request("/api/status", self.local), 200)
        self.assertEqual(self.request("/api/status", "other.example"), 403)
        self.assertEqual(self.request("/api/convert", self.local, "https://other.example"), 403)
        # A same-origin request with missing parameters should reach input validation.
        self.assertEqual(self.request("/api/convert", self.local, "http://" + self.local), 400)

    @patch.dict(os.environ, PORT="8123", RAILWAY_PUBLIC_DOMAIN="clip.example")
    def test_https_proxy(self):
        self.start(self.password)
        self.assertEqual(app.bind_address(), ("0.0.0.0", 8123))
        self.assertEqual(self.request("/api/status", "clip.example", Authorization=self.auth), 200)
        self.assertEqual(self.request("/api/status", self.local), 403)
        self.assertEqual(self.request("/api/status", "clip.example.invalid"), 403)
        url = "/api/convert?source=youtube"
        forwarded = {"X-Forwarded-Host": "clip.example", "Authorization": self.auth}
        self.assertEqual(self.request(url, self.local, "https://clip.example", **forwarded), 400)
        for origin in ("http://clip.example", "https://other.example"):
            self.assertEqual(self.request(url, "clip.example", origin, Authorization=self.auth), 403)
        for source in ("demo", "file"):
            self.assertEqual(self.request("/api/convert?source=" + source, "clip.example",
                                          "https://clip.example", Authorization=self.auth), 403)

    @patch.dict(os.environ, PORT="8123")
    def test_health_before_domain_assignment(self):
        self.start(self.password)
        with patch.object(app, "ASSETS", {"/": ("index.html", "text/html")}), \
             patch.object(app.Path, "is_file", return_value=True), \
             patch.object(app, "status", return_value={"ffmpeg": True}):
            self.assertEqual(self.request("/healthz", "healthcheck.railway.app"), 200)
            self.assertEqual(self.request("/api/status", "healthcheck.railway.app"), 403)
        with patch.object(app, "status", return_value={"ffmpeg": False}):
            self.assertEqual(self.request("/healthz", "healthcheck.railway.app"), 503)

    @patch.dict(os.environ, PORT="8123", RAILWAY_PUBLIC_DOMAIN="clip.example")
    def test_private_site_and_api(self):
        self.start(self.password)
        for path in ("/", "/styles.css", "/main.js", "/api/status"):
            self.assertEqual(self.request(path, "clip.example"), 401)
            self.assertIn('Basic realm="ClipRoom"', self.headers["WWW-Authenticate"])
            self.assertEqual(self.headers["Cache-Control"], "no-store")
        with patch.object(app.Handler, "process") as process:
            url = "/api/convert?source=youtube&format=mp4&quality=720"
            self.assertEqual(self.request(url, "clip.example", "https://clip.example"), 401)
            for auth in ("Basic !!!", "Bearer invalid", "Basic Y2xpcHJvb206YmFk"):
                self.assertEqual(self.request(url, "clip.example", "https://clip.example",
                                              Authorization=auth), 401)
            process.assert_not_called()
        self.assertEqual(self.request("/api/status", "clip.example", Authorization=self.auth), 200)

    @patch.dict(os.environ, PORT="8123")
    def test_missing_password_locks_public_listener(self):
        self.start()
        self.assertEqual(self.request("/", self.local), 503)
        self.assertEqual(self.request("/healthz", self.local), 503)
        self.assertEqual(self.request("/api/status", self.local, Authorization=self.auth), 503)
        self.assertEqual(self.request("/api/convert", self.local, "http://" + self.local), 503)

    @patch.dict(os.environ, RAILWAY_PUBLIC_DOMAIN="clip.example")
    def test_blank_password_with_proxy(self):
        self.start("   ")
        self.assertEqual(self.request("/", "clip.example"), 503)

    def test_local_opt_in_and_throttling(self):
        self.start(self.password)
        self.assertEqual(self.request("/", self.local), 401)
        with patch.object(app, "monotonic", return_value=100):
            for _ in range(5):
                self.assertEqual(self.request("/", self.local, Authorization="Basic invalid"), 401)
            self.assertEqual(self.request("/", self.local, Authorization=self.auth), 429)
            self.assertIn("Retry-After", self.headers)
        with patch.object(app, "monotonic", return_value=161):
            self.assertEqual(self.request("/api/status", self.local, Authorization=self.auth), 200)
