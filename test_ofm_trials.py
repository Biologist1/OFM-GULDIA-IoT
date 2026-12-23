import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from ofm_trials import connect, review, run_trial


class Trials(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "test.db"

    def run_case(self, choice="refocus", fetch=lambda: b"sample", **kwargs):
        return run_trial(self.path, "S01", "blur", fetch, lambda image: choice,
                         source="synthetic", **kwargs)

    def row(self):
        with closing(connect(self.path)) as db:
            return db.execute("SELECT * FROM ofm_trials_v1").fetchone()

    def test_timing(self):
        ticks = iter([0, 2_000_000, 11_000_000])
        self.run_case(clock=ticks.__next__, resources=lambda: (5, 200, None))
        row = self.row()
        self.assertEqual((row["fetch_ms"], row["response_ms"]), (2, 11))
        self.assertEqual(row["source"], "synthetic")
        self.assertEqual(row["ram_mib"], 200)
        self.assertIsNone(row["vram_mib"])

    def test_feedback_is_separate(self):
        key = self.run_case()
        self.assertIsNone(self.row()["feedback_ok"])
        review(self.path, key, False)
        row = self.row()
        self.assertEqual(row["expected"], row["action"])
        self.assertEqual(row["feedback_ok"], 0)
        with self.assertRaises(ValueError):
            review(self.path, key, True)

    def test_wrong_action_is_kept(self):
        self.run_case("interpret")
        self.assertNotEqual(self.row()["expected"], self.row()["action"])

    def test_timeout(self):
        def fail():
            raise TimeoutError("test")
        with self.assertRaises(TimeoutError):
            self.run_case(fetch=fail)
        self.assertEqual(self.row()["error_type"], "TimeoutError")
        self.assertIsNone(self.row()["response_ms"])

    def test_invalid_output(self):
        with self.assertRaises(ValueError):
            self.run_case("unknown")
        self.assertIsNone(self.row()["action"])

    def test_no_frame(self):
        with self.assertRaises(ValueError):
            self.run_case(fetch=lambda: b"")
        self.assertIsNone(self.row()["fetch_ms"])


if __name__ == "__main__":
    unittest.main()
