import json
import unittest
from unittest.mock import AsyncMock, patch
from ofm_bridge import start_turn, build
from test_ofm_quality import pattern, encode


@patch.dict("os.environ", {"OFM_TRIAL_DB": ""})
class BridgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_local_only_frame(self):
        browser, voice = AsyncMock(), AsyncMock()
        with patch("ofm_bridge.fetch_frame", return_value=encode(pattern())):
            await start_turn(browser, voice)
        display = browser.send_json.await_args.args[0]["ofm"]
        self.assertEqual(display["action"], "interpret")
        self.assertTrue(display["image"].startswith("data:image/png;base64,"))
        packet = json.loads(voice.send.await_args.args[0])["clientContent"]
        self.assertTrue(packet["turnComplete"])
        parts = packet["turns"][0]["parts"]
        self.assertEqual(list(parts[0]), ["text"])
        self.assertIn(display["feedback"], parts[0]["text"])

    async def test_camera_failure(self):
        browser, voice = AsyncMock(), AsyncMock()
        with patch("ofm_bridge.fetch_frame", side_effect=TimeoutError):
            await start_turn(browser, voice)
        display = browser.send_json.await_args.args[0]["ofm"]
        self.assertIsNone(display["image"])
        self.assertEqual(display["action"], "abstain")
        voice.send.assert_awaited_once()

    def test_first_packet_only(self):
        from ofm_bridge import record_first_audio
        import sqlite3
        import time
        from tempfile import TemporaryDirectory
        from contextlib import closing
        with TemporaryDirectory() as d:
            ticket = (d+"/timing.db", "test", time.perf_counter_ns())
            self.assertEqual(record_first_audio(ticket, {}), ticket)
            stop = {"serverContent": {"turnComplete": True}}
            self.assertIsNone(record_first_audio(ticket, stop))
            part = {"inlineData": {"mimeType": "audio/pcm", "data": "AAAA"}}
            audio = {"serverContent": {"modelTurn": {"parts": [part]}}}
            self.assertIsNone(record_first_audio(ticket, audio))
            with closing(sqlite3.connect(ticket[0])) as db:
                ms = db.execute("SELECT first_packet_ms FROM ofm_audio_v1").fetchone()[0]
                self.assertGreaterEqual(ms, 0)

    def test_incompatible_source(self):
        with self.assertRaises(ValueError):
            build("unknown", "")
