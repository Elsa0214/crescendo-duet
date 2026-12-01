"""Saves each session: one line in data/sessions.jsonl, and one POST to n8n.

n8n then adds the row to a Google Sheet. Only numbers and words are sent.
"""

import json
import os
import threading
import uuid
from datetime import datetime

import requests

from core.config import CFG, path

# Every session row has the same columns, so the Google Sheet stays tidy.
COLUMNS = ["session_id", "timestamp", "duration_s", "notes_played",
           "favourite_note", "melodies_saved", "melody_title", "melody_mood",
           "melody_chords", "recap"]


def make_row(**values):
    row = {c: "" for c in COLUMNS}
    row.update(session_id=uuid.uuid4().hex[:8],
               timestamp=datetime.now().isoformat(timespec="seconds"))
    row.update({k: v for k, v in values.items() if k in row})
    return row


def save_local(row):
    f = path(CFG["logging"]["local_file"])
    os.makedirs(os.path.dirname(f), exist_ok=True)
    with open(f, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def send_to_n8n(row):
    """POST the row to the n8n webhook. Returns a short status message."""
    url = os.getenv("N8N_WEBHOOK_URL", "").strip()
    if not url:
        return "n8n: no webhook URL in .env (saved locally only)"
    try:
        r = requests.post(url, json=row, timeout=10)
        r.raise_for_status()
        return "n8n: session sent to Google Sheet"
    except requests.RequestException as e:
        return f"n8n: could not send ({e.__class__.__name__})"


_uploads = []   # background upload threads that may still be running


def log_session(row, on_done=None):
    """Save locally right away; send to n8n in the background (no freezing)."""
    save_local(row)

    def work():
        msg = send_to_n8n(row)
        print(msg)
        if on_done:
            on_done(msg)

    t = threading.Thread(target=work, daemon=True)
    t.start()
    _uploads.append(t)


def wait_for_uploads(timeout=10):
    """Call before the app quits. Background threads are killed when the
    program ends, so without this a session could be lost if you close the
    window right after playing (found in the first live test)."""
    for t in _uploads:
        t.join(timeout)


def load_sessions():
    f = path(CFG["logging"]["local_file"])
    if not os.path.exists(f):
        return []
    with open(f, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]
