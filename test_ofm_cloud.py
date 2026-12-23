import json
import os
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import httpx
from ofm_cloud import upload
from ofm_pilot import measure
from test_ofm_quality import encode, pattern


@patch.dict(os.environ, OFM_FIREBASE_URL="https://demo.firebaseio.com", OFM_OAUTH_TOKEN="test")
class CloudTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name)/"test.db"

    def fixture(self, source):
        return measure(self.db, "private-scene", "clear",
                       lambda: encode(pattern()), source)["trial_id"]

    def test_put_get(self):
        # Temporary mock of the live code path. No external network.
        key = self.fixture("live")
        data = {}
        def handler(req):
            self.assertEqual(req.headers["Authorization"], "Bearer test")
            self.assertEqual(req.url.path, f"/ofm/v1/{key}.json")
            if req.method == "PUT":
                data.update(json.loads(req.content))
            return httpx.Response(200, json=data)
        self.assertEqual(upload(self.db, key, transport=httpx.MockTransport(handler)), key)
        self.assertEqual(set(data), {"action","fetch_ms","response_ms","brightness","contrast","focus"})

    def test_exclude_simulation(self):
        for source in ("synthetic", "replay"):
            with self.assertRaises(ValueError):
                upload(self.db, self.fixture(source), transport=httpx.MockTransport(self.fail))

    def test_invalid_host(self):
        with patch.dict(os.environ, OFM_FIREBASE_URL="https://demo.firebaseio.com.example.org"):
            with self.assertRaises(ValueError):
                upload(self.db, "a"*32, transport=httpx.MockTransport(self.fail))

    def test_mismatch(self):
        bad = httpx.MockTransport(lambda request: httpx.Response(200, json={}))
        with self.assertRaises(RuntimeError):
            upload(self.db, self.fixture("live"), transport=bad)
