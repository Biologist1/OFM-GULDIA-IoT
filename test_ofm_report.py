import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from ofm_report import summarize
from ofm_trials import run_trial, review


class ReportTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "measurements #1.db"

    def trial(self, choice="interpret", source="synthetic", ms=10, usage=None):
        ticks = iter([0, 1_000_000, ms * 1_000_000])
        return run_trial(self.db, "S01", "clear", lambda: b"frame",
                         lambda frame: choice, source=source,
                         resources=usage, clock=ticks.__next__)

    def test_medians_and_sources(self):
        self.trial(ms=8, usage=lambda: (0, 100, None))
        self.trial(ms=12)
        self.trial(ms=900, source="replay")
        clear, blur, dark = summarize(self.db, "synthetic")
        self.assertEqual(clear["response_ms_median"], 10)
        self.assertEqual(clear["cpu_pct_n"], 1)
        self.assertEqual(clear["cpu_pct_median"], 0)
        self.assertIsNone(clear["vram_mib_median"])
        self.assertEqual(clear["scenes"], 1)
        self.assertEqual(blur["trials"], 0)
        self.assertIsNone(dark["correct_all_pct"])
        with self.assertRaises(ValueError):
            summarize(self.db, "live")

    def test_nonresponse_and_abstention(self):
        self.trial()
        self.trial("abstain")
        with self.assertRaises(ValueError):
            self.trial("invalid")
        row = summarize(self.db, "synthetic")[0]
        self.assertEqual((row["no_response"], row["errors"]), (1, 1))
        self.assertEqual(row["correct_all_pct"], 33.33)
        self.assertEqual(row["correct_answered_pct"], 50)
        self.assertEqual(row["response_ms_n"], 2)
        self.assertEqual(row["fetch_ms_n"], 3)

    def test_review_coverage(self):
        review(self.db, self.trial(), False)
        review(self.db, self.trial(), True)
        self.trial()
        row = summarize(self.db, "synthetic")[0]
        self.assertEqual(row["review_coverage_pct"], 66.67)
        self.assertEqual(row["appropriate_reviewed_pct"], 50)
        self.assertEqual(row["correct_all_pct"], 100)

    def test_resource_failure_retains_response(self):
        with self.assertRaises(ValueError):
            self.trial(usage=lambda: (-1, 20, 20))
        row = summarize(self.db, "synthetic")[0]
        self.assertEqual(row["errors"], 1)
        self.assertEqual(row["no_response"], 0)
        self.assertIsNone(row["appropriate_reviewed_pct"])


if __name__ == "__main__":
    unittest.main()
