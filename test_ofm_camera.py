"""Exercise HTTP acquisition on loopback only, without physical hardware."""
import os
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from tempfile import TemporaryDirectory
from threading import Thread
from unittest.mock import patch
from urllib.error import HTTPError

from PIL import Image, UnidentifiedImageError

from ofm_camera import fetch_frame, decode_frame
from ofm_report import summarize
from ofm_trials import run_trial


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/offline":
            self.send_error(503)
            return
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/jpeg")
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html" if self.path == "/page"
                         else "image/png" if self.path == "/png" else "image/jpeg")
        self.end_headers()
        if self.path in ("/jpeg", "/png"):
            buf = BytesIO()
            Image.new("RGB", (24, 16)).save(buf, format=self.path[1:].upper())
            self.wfile.write(buf.getvalue())
        else:
            self.wfile.write(b"not an image")


class CameraTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.url = f"http://127.0.0.1:{server.server_port}"
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        cls.addClassCleanup(server.server_close)
        cls.addClassCleanup(worker.join)
        cls.addClassCleanup(server.shutdown)

    def test_frame_types(self):
        for fmt in ("jpeg", "png"):
            with patch.dict(os.environ, OFM_SNAPSHOT_URL=self.url + "/" + fmt):
                self.assertEqual(decode_frame(fetch_frame()), (fmt.upper(), (24, 16)))

    def test_invalid_endpoints(self):
        for path, error in (("/offline", HTTPError), ("/redirect", ValueError),
                            ("/page", ValueError), ("/invalid", UnidentifiedImageError)):
            with patch.dict(os.environ, OFM_SNAPSHOT_URL=self.url + path):
                with self.assertRaises(error):
                    fetch_frame()

    def test_http_to_sqlite(self):
        with TemporaryDirectory() as tmp, patch.dict(
                os.environ, OFM_SNAPSHOT_URL=self.url + "/jpeg"):
            db = tmp + "/test.db"
            run_trial(db, "test", "clear", fetch_frame,
                      lambda data: "abstain", source="synthetic")
            row = summarize(db, "synthetic")[0]
            self.assertEqual(row["fetch_ms_n"], 1)
            self.assertEqual(row["correct"], 0)


if __name__ == "__main__":
    unittest.main()
