import unittest
from contextlib import closing
from tempfile import TemporaryDirectory
from pathlib import Path

from PIL import ImageFilter

from ofm_pilot import measure
from ofm_trials import connect
from ofm_report import summarize
from test_ofm_quality import encode, pattern


class PilotTests(unittest.TestCase):
    def test_reference_does_not_control_output(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "pilot.db"
            frame = encode(pattern())
            for label in ("clear", "dark", "blur"):
                result = measure(path, "A", label, lambda: frame, "synthetic")
                self.assertEqual(result["action"], "interpret")
            rows = summarize(path, "synthetic")
            self.assertEqual(sum(r["correct"] for r in rows), 1)
            self.assertEqual(sum(r["reviewed"] for r in rows), 0)

    def test_feedback_join(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "pilot.db"
            frame = encode(pattern().filter(ImageFilter.GaussianBlur(4)), "JPEG")
            result = measure(path, "A", "blur", lambda: frame, "synthetic")
            with closing(connect(path)) as db:
                row = db.execute("""SELECT * FROM ofm_trials_v1
                    JOIN ofm_quality_v1 USING(trial_id)""").fetchone()
            self.assertEqual(row["trial_id"], result["trial_id"])
            self.assertEqual(row["feedback"], result["feedback"])
            self.assertEqual(row["action"], "refocus")
            self.assertIsNone(row["feedback_ok"])
            self.assertLessEqual(row["fetch_ms"], row["response_ms"])
