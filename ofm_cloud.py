"""Explicit upload of one live measurement. Never send frames or speech.
Set OFM_FIREBASE_URL (database origin) and OFM_OAUTH_TOKEN (short-lived
Google OAuth2 token with Firebase database access). Run:
python ofm_cloud.py path/to/pilot.db TRIAL_ID
"""
import os
import re
import sqlite3
import argparse
from pathlib import Path
from contextlib import closing
from urllib.parse import urlsplit
import httpx
from ofm_trials import ACTIONS


def upload(path, trial_id, *, transport=None):
    if not re.fullmatch("[0-9a-f]{32}", trial_id):
        raise ValueError("Invalid trial id")
    origin = urlsplit(os.environ["OFM_FIREBASE_URL"])
    host = origin.hostname or ""
    if (origin.scheme != "https" or origin.netloc != host
            or origin.path not in ("", "/") or origin.query or origin.fragment
            or not re.fullmatch(r"[a-z0-9-]+(?:\.firebaseio\.com|\.[a-z0-9-]+\.firebasedatabase\.app)", host)):
        raise ValueError("Expected a Firebase Realtime Database HTTPS origin")
    token = os.environ["OFM_OAUTH_TOKEN"].strip()
    if not token:
        raise ValueError("OAuth token required")
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("""SELECT action, fetch_ms, response_ms, brightness, contrast, focus
            FROM ofm_trials_v1 JOIN ofm_quality_v1 USING(trial_id)
            WHERE trial_id=? AND source='live' AND error_type IS NULL""", (trial_id,)).fetchone()
    if not row or row["action"] not in ACTIONS:
        raise ValueError("Only completed live measurements are eligible")
    payload = dict(row)
    if any(type(v) not in (float, int) for k, v in payload.items() if k != "action"):
        raise ValueError("Invalid measurement")
    url = f"https://{host}/ofm/v1/{trial_id}.json"
    with httpx.Client(timeout=10, trust_env=False, transport=transport,
                      headers={"Authorization": "Bearer "+token}) as client:
        response = client.put(url, json=payload)
        response.raise_for_status()
        check = client.get(url)
        check.raise_for_status()
        if check.json() != payload:
            raise RuntimeError("Remote record does not match")
    return trial_id


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("database")
    cli.add_argument("trial_id")
    args = cli.parse_args()
    print("Verified:", upload(args.database, args.trial_id))
