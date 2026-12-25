"""Exercise host, origin and port handling without contacting external services."""
from http.client import HTTPConnection
import os
from threading import Thread
import unittest
from unittest.mock import patch

import app


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, PORT="", RAILWAY_PUBLIC_DOMAIN=""))
        self.server = self.enterContext(app.ThreadingHTTPServer(("127.0.0.1", 0), app.Handler))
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
                return response.status
        finally:
            connection.close()

    def test_local(self):
        self.assertEqual(app.bind_address(), ("127.0.0.1", 8765))
        self.assertEqual(self.request("/api/status", self.local), 200)
        self.assertEqual(self.request("/api/status", "other.example"), 403)
        self.assertEqual(self.request("/api/convert", self.local, "https://other.example"), 403)
        # A same-origin request with missing parameters should reach input validation.
        self.assertEqual(self.request("/api/convert", self.local, "http://" + self.local), 400)

    @patch.dict(os.environ, PORT="8123", RAILWAY_PUBLIC_DOMAIN="clip.example")
    def test_https_proxy(self):
        self.assertEqual(app.bind_address(), ("0.0.0.0", 8123))
        self.assertEqual(self.request("/api/status", "clip.example"), 200)
        self.assertEqual(self.request("/api/status", self.local), 403)
        self.assertEqual(self.request("/api/status", "clip.example.invalid"), 403)
        url = "/api/convert?source=youtube"
        forwarded = {"X-Forwarded-Host": "clip.example"}
        self.assertEqual(self.request(url, self.local, "https://clip.example", **forwarded), 400)
        for origin in ("http://clip.example", "https://other.example"):
            self.assertEqual(self.request(url, "clip.example", origin), 403)
        for source in ("demo", "file"):
            self.assertEqual(self.request("/api/convert?source=" + source, "clip.example",
                                          "https://clip.example"), 403)

    @patch.dict(os.environ, PORT="8123")
    def test_health_before_domain_assignment(self):
        with patch.object(app, "ASSETS", {"/": ("index.html", "text/html")}), \
             patch.object(app.Path, "is_file", return_value=True), \
             patch.object(app, "status", return_value={"ffmpeg": True}):
            self.assertEqual(self.request("/healthz", "healthcheck.railway.app"), 200)
            self.assertEqual(self.request("/api/status", "healthcheck.railway.app"), 403)
        with patch.object(app, "status", return_value={"ffmpeg": False}):
            self.assertEqual(self.request("/healthz", "healthcheck.railway.app"), 503)
