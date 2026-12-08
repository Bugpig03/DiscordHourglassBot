"""Live figures of the pages (home, server, member profile, Analyses): the page reads them again every 30 seconds
while it is visible (static/js/live-figures.js) and makes the voice hours grow between two readings.

Each reading is computed at most once every 30 seconds for every visitor together (shared cache). The voice
seconds are brought to the second of the answer: the open sessions kept going since the reading.
"""

import time

from flask import jsonify

from app.cache import cache
from app.database import db

LIVE_SECONDS = 30
VOICE_KEYS = ("voice_secs", "voice_30d_secs")
# the open sessions a voice figure grows with, when not all of them (default: in_voice_sessions)
SESSIONS_OF = {"voice_30d_secs": "in_voice_30d_sessions"}


def open_sessions(user_id: int | None = None, server_id: int | None = None) -> tuple[int, int]:
    """Seconds already spent in the voice sessions still open, and how many there are (same rule as the totals of
    the pages: every session not closed yet)."""
    where, params = ["left_at IS NULL"], []
    if user_id is not None:
        where.append("user_id = %s")
        params.append(int(user_id))
    if server_id is not None:
        where.append("server_id = %s")
        params.append(int(server_id))
    secs, count = db.execute_sql(
        "SELECT COALESCE(SUM(GREATEST(0, EXTRACT(EPOCH FROM (NOW() - joined_at))::INT)), 0), COUNT(*) "
        f"FROM voice_sessions WHERE {' AND '.join(where)}", tuple(params)).fetchone()
    return int(secs or 0), int(count or 0)


def respond(key: tuple, compute):
    """The JSON answer of a live figures address: `compute()` returns a dict with `in_voice_sessions` and voice
    seconds (VOICE_KEYS), read at most every LIVE_SECONDS and brought to this second."""
    def read() -> dict:
        try:
            out = compute()
        except Exception:
            db.rollback()
            raise
        out["_at"] = time.time()
        return out

    d = dict(cache.get_or_set(("live",) + key, LIVE_SECONDS, read))
    gone = max(0.0, time.time() - d.pop("_at"))
    for k in VOICE_KEYS:
        if k in d:
            d[k] += int(d.get(SESSIONS_OF.get(k), d.get("in_voice_sessions", 0)) * gone)
    response = jsonify(d)
    response.headers["Cache-Control"] = "no-store"
    return response
