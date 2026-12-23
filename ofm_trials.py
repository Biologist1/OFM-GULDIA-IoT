"""Record OFM–GÜLDİA trials locally. No audio, images or student identifiers."""
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from math import isfinite
from time import perf_counter_ns
from uuid import uuid4

REFERENCE = {"clear": "interpret", "blur": "refocus", "dark": "adjust_light"}
ACTIONS = {*REFERENCE.values(), "abstain"}


def connect(path):
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    db.execute("""
        CREATE TABLE IF NOT EXISTS ofm_trials_v1 (
            trial_id TEXT PRIMARY KEY, started_utc TEXT NOT NULL,
            source TEXT NOT NULL, scene_id TEXT NOT NULL,
            condition TEXT NOT NULL, expected TEXT NOT NULL,
            action TEXT, fetch_ms REAL, response_ms REAL,
            cpu_pct REAL, ram_mib REAL, vram_mib REAL,
            error_type TEXT, feedback_ok INTEGER CHECK(feedback_ok IN (0,1))
        )
    """)
    return db


def run_trial(path, scene_id, condition, fetch, respond, *, source,
              resources=None, clock=perf_counter_ns):
    """fetch() returns a frame. respond(frame) returns the chosen action
    when the first feedback is ready. Never pass reference labels to respond.
    Optional resources() returns process CPU %, RAM MiB, GPU MiB at response.
    fetch_ms includes camera acquisition and transport, not network alone.
    """
    if source not in {"live", "replay", "synthetic"} or not scene_id:
        raise ValueError("Specify source and anonymous scene ID")
    expected = REFERENCE[condition]
    trial_id = uuid4().hex
    started = datetime.now(timezone.utc).isoformat()
    action = fetch_ms = response_ms = error = None
    usage = (None, None, None)
    with closing(connect(path)) as db:
        start = clock()
        try:
            frame = fetch()
            if frame is None or (isinstance(frame, bytes) and not frame):
                raise ValueError("Empty frame")
            fetch_ms = (clock() - start) / 1e6
            choice = respond(frame)
            elapsed = (clock() - start) / 1e6
            if choice not in ACTIONS:
                raise ValueError("Unknown action")
            action, response_ms = choice, elapsed
            if resources is not None:
                values = tuple(resources())
                if len(values) != 3 or any(
                    v is not None and (not isfinite(v) or v < 0) for v in values
                ):
                    raise ValueError("Invalid resource sample")
                usage = values
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            with db:
                db.execute(
                    "INSERT INTO ofm_trials_v1 VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
                    (trial_id, started, source, scene_id, condition, expected,
                     action, fetch_ms, response_ms, *usage, error),
                )
    return trial_id


def review(path, trial_id, appropriate):
    """Record independent feedback review. Unreviewed outputs remain NULL."""
    if not isinstance(appropriate, bool):
        raise TypeError("Expected a boolean rating")
    with closing(connect(path)) as db, db:
        result = db.execute("""
            UPDATE ofm_trials_v1 SET feedback_ok=?
            WHERE trial_id=? AND action IS NOT NULL AND feedback_ok IS NULL
        """, (appropriate, trial_id))
        if result.rowcount != 1:
            raise ValueError("Missing trial, no response or already rated")
