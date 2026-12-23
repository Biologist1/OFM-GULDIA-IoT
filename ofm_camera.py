"""Single-frame HTTP client for a configured microscope snapshot endpoint.

Requires Pillow. Set OFM_SNAPSHOT_URL on the server to a trusted JPEG or PNG
endpoint. Run python ofm_camera.py to check one frame without saving images.
Use fetch_frame as the fetch callback to ofm_trials.run_trial.
"""
import os
from io import BytesIO
from time import perf_counter_ns
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from PIL import Image

MAX_BYTES = 16 * 1024 * 1024
MAX_PIXELS = 24_000_000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Configure the final snapshot URL directly")


def decode_frame(data):
    with Image.open(BytesIO(data), formats=("JPEG", "PNG")) as frame:
        if frame.width * frame.height > MAX_PIXELS or getattr(frame, "is_animated", False):
            raise ValueError("Expected one still frame within pixel limit")
        frame.load()
        return frame.format, frame.size


def fetch_frame(*, timeout=5):
    """Return verified image bytes. The URL never comes from a browser request."""
    url = os.environ.get("OFM_SNAPSHOT_URL", "").strip()
    parts = urlsplit(url)
    if (parts.scheme not in ("http", "https") or not parts.hostname
            or parts.username is not None or parts.fragment):
        raise ValueError("Set OFM_SNAPSHOT_URL to a trusted camera HTTP(S) endpoint")
    request = Request(url, headers={"Accept": "image/jpeg, image/png",
                                    "Cache-Control": "no-cache"})
    client = build_opener(ProxyHandler({}), NoRedirect())
    with client.open(request, timeout=timeout) as response:
        if response.status != 200 or response.headers.get_content_type() not in (
            "image/jpeg", "image/png", "application/octet-stream"
        ):
            raise ValueError("Expected a single JPEG or PNG, not a stream or page")
        data = response.read(MAX_BYTES + 1)
    if not data or len(data) > MAX_BYTES:
        raise ValueError("Empty or oversized camera response")
    decode_frame(data)
    return data


if __name__ == "__main__":
    started = perf_counter_ns()
    data = fetch_frame()
    ms = (perf_counter_ns() - started) / 1e6
    fmt, (width, height) = decode_frame(data)
    print(f"{fmt} {width}x{height} {len(data)} bytes fetch_and_validate_ms={ms:.2f}")
