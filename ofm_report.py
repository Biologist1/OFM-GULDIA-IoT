"""Export paired AS1/AS2 descriptive results to standard CSV on stdout.

Example: python ofm_report.py trials.db --source live > live.csv
One row per condition. Unit of analysis: trial, not independent field of view.
"""
import argparse
import csv
import sqlite3
import sys
from contextlib import closing
from pathlib import Path
from statistics import median

from ofm_trials import REFERENCE

SOURCES = ("live", "replay", "synthetic")
METRICS = ("fetch_ms", "response_ms", "cpu_pct", "ram_mib", "vram_mib")


def percent(n, total):
    return round(100 * n / total, 2) if total else None


def summarize(path, source):
    """Read one source only. Missing measures and undefined rates stay blank."""
    if source not in SOURCES:
        raise ValueError("Unknown trial source")
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute(
            "SELECT * FROM ofm_trials_v1 WHERE source = ?", (source,)
        ).fetchall()
    if not rows:
        raise ValueError(f"No {source} trials available")
    for row in rows:
        if REFERENCE.get(row["condition"]) != row["expected"]:
            raise ValueError("Reference labels do not match this protocol")
    result = []
    for condition in REFERENCE:
        group = [r for r in rows if r["condition"] == condition]
        answered = [r for r in group if r["action"] is not None]
        reviewed = [r for r in answered if r["feedback_ok"] is not None]
        correct = sum(r["action"] == r["expected"] for r in answered)
        appropriate = sum(r["feedback_ok"] == 1 for r in reviewed)
        row = dict(source=source, condition=condition, trials=len(group),
                   scenes=len({r["scene_id"] for r in group}),
                   errors=sum(r["error_type"] is not None for r in group),
                   no_response=len(group) - len(answered))
        for metric in METRICS:
            values = [r[metric] for r in group if r[metric] is not None]
            row[metric + "_n"] = len(values)
            row[metric + "_median"] = round(median(values), 3) if values else None
        row.update(
            answered=len(answered), correct=correct,
            correct_all_pct=percent(correct, len(group)),
            correct_answered_pct=percent(correct, len(answered)),
            reviewed=len(reviewed), appropriate=appropriate,
            review_coverage_pct=percent(len(reviewed), len(answered)),
            appropriate_reviewed_pct=percent(appropriate, len(reviewed)),
        )
        result.append(row)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database")
    parser.add_argument("--source", required=True, choices=SOURCES)
    args = parser.parse_args()
    try:
        rows = summarize(args.database, args.source)
    except (sqlite3.Error, ValueError) as exc:
        parser.error(str(exc))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
