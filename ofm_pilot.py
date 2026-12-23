"""Single quality trial, with no automatic scoring of instructional feedback.

python ofm_pilot.py --image field.png --scene F01 --condition clear
python ofm_pilot.py --live --scene F01 --condition blur

Set OFM_SNAPSHOT_URL before --live. The condition is the reference label,
never a model input. Response time ends when local text is ready, before speech.
"""
import argparse
import json
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from ofm_camera import fetch_frame, MAX_BYTES
from ofm_quality import assess
from ofm_trials import connect, run_trial, REFERENCE


def measure(path, scene, condition, fetch, source):
    result = {}

    def respond(frame):
        decision = assess(frame)
        result.update(asdict(decision))
        return decision.action

    key = run_trial(path, scene, condition, fetch, respond, source=source)
    with closing(connect(path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS ofm_quality_v1 (
            trial_id TEXT PRIMARY KEY REFERENCES ofm_trials_v1(trial_id),
            brightness REAL, contrast REAL, focus REAL, feedback TEXT
        )""")
        db.execute("""INSERT INTO ofm_quality_v1 VALUES
            (:trial_id, :brightness, :contrast, :focus, :feedback)""",
            dict(result, trial_id=key))
        timings = db.execute(
            "SELECT fetch_ms, response_ms FROM ofm_trials_v1 WHERE trial_id=?",
            (key,)).fetchone()
    return dict(result, trial_id=key, source=source, **dict(timings))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true")
    mode.add_argument("--image", type=Path)
    parser.add_argument("--db", default="quality_pilot.db")
    parser.add_argument("--condition", choices=REFERENCE, required=True)
    parser.add_argument("--scene", required=True, help="Anonymous field ID")
    args = parser.parse_args()

    def read_local():
        with args.image.open("rb") as f:
            return f.read(MAX_BYTES + 1)

    data = measure(args.db, args.scene, args.condition,
                   fetch_frame if args.live else read_local,
                   "live" if args.live else "replay")
    print(json.dumps(data, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
