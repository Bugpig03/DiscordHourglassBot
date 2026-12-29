"""How the players of the Christmas game play (migrations 0009, 0011 and 0016): where their snowflakes come from, how they click,
how they catch the golden snowflakes and the gifts, and how they buy. Only read by the admin page
(app/admin/automation.py, and app/admin/game.py for the small games): nothing here changes a game, and a failure never stops one."""

import logging
import math
from datetime import datetime

from app.database import db

log = logging.getLogger(__name__)

SUMS = ("play", "made_alone", "made_golden", "made_bonus", "made_bear", "made_clicks", "made_gifts",
        "clicks", "fake", "keyed", "still", "batches", "regular", "pace", "pace_sq", "refused")
MIN_GAPS = 8        # pauses between clicks needed to judge how regular a group is
REGULAR = 0.1       # spread of the pauses / their average: under it, a group is regular (a hand is around 0.2)
MAX_MS = 120_000


def add(game: dict, **sums: float) -> None:
    """Remember these sums until the game is saved."""
    notes = game.setdefault("notes", {})
    for key, value in sums.items():
        if value:
            notes[key] = notes.get(key, 0.0) + float(value)


def _told(told) -> tuple[str | None, int | None]:
    """(by, ms) as the page tells them, None for what is missing or makes no sense."""
    told = told if isinstance(told, dict) else {}
    ms, by = told.get("ms"), told.get("by")
    return (by if by in ("hand", "key", "script") else None,
            min(MAX_MS, max(0, int(ms))) if isinstance(ms, (int, float)) and math.isfinite(ms) else None)


def bought(game: dict, key: str, levels: int, told: dict | None) -> None:
    """A purchase. told: {ms, by}, ms only when the player had to wait for the price."""
    by, ms = _told(told)
    game.setdefault("buys", []).append((key, levels, by or "bare", ms if by else None))


def caught(game: dict, kind: str, fell_at: datetime, now: datetime, told: dict | None) -> None:
    """A golden snowflake or a gift caught. told: what the page says of it ({ms, by})."""
    by, ms = _told(told)
    how = by if by and ms is not None else "bare"
    game.setdefault("catches", []).append((kind, how, min(MAX_MS, max(0, int((now - fell_at).total_seconds() * 1000))), ms))


def missed(game: dict, kind: str) -> None:
    game.setdefault("catches", []).append((kind, "missed", None, None))


def honey(game: dict, score: int, whole: bool) -> None:
    """A game of honey rush brought back."""
    game.setdefault("honeys", []).append((score, whole))


def sled(game: dict, score: int, whole: bool) -> None:
    """A game of the New Year sled brought back."""
    game.setdefault("sleds", []).append((score, whole))


def hand(game: dict, told) -> None:
    """A group of clicks as the page describes it: {n, fake, keys, still, gaps, sum, sq} (pauses in ms)."""
    if not isinstance(told, dict):
        return
    try:
        n, fake, keys, still, gaps, total, squares = (min(1e10, max(0.0, float(told.get(k) or 0))) for k in ("n", "fake", "keys", "still", "gaps", "sum", "sq"))
    except (TypeError, ValueError):
        return
    if not 1 <= n <= 2000:  # nan too
        return
    add(game, clicks=n, fake=min(n, fake), keyed=min(n, keys), still=min(n, still))
    if gaps >= MIN_GAPS and total > 0:
        mean = total / gaps
        spread = math.sqrt(max(0.0, squares / gaps - mean * mean)) / mean
        # A key held down repeats like a clock: told apart by keyed
        add(game, batches=1, regular=1 if spread < REGULAR and keys * 2 < n else 0, pace=mean, pace_sq=mean * mean)


def save(event_key: str, user_id: int, game: dict, now: datetime) -> None:
    """Write what was remembered, in the transaction of the game but in its own savepoint."""
    notes, catches, buys = game.pop("notes", None), game.pop("catches", None), game.pop("buys", None)
    honeys, sleds = game.pop("honeys", None), game.pop("sleds", None)
    if not notes and not catches and not buys and not honeys and not sleds:
        return
    try:
        with db.atomic():
            if notes:
                sums = [notes.get(k, 0.0) for k in SUMS]
                db.execute_sql(
                    f"INSERT INTO event_habits (event_key, user_id, since, {', '.join(SUMS)}) VALUES (%s, %s, %s{', %s' * len(SUMS)}) "
                    f"ON CONFLICT (event_key, user_id) DO UPDATE SET {', '.join(f'{k} = event_habits.{k} + EXCLUDED.{k}' for k in SUMS)}",
                    (event_key, user_id, now, *sums))
            for catch in catches or ():
                db.execute_sql("INSERT INTO event_catches (event_key, user_id, at, kind, how, server_ms, page_ms) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                               (event_key, user_id, now, *catch))
            for buy in buys or ():
                db.execute_sql("INSERT INTO event_buys (event_key, user_id, at, upgrade, levels, how, page_ms) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                               (event_key, user_id, now, *buy))
            for table, games in (("event_honey", honeys), ("event_sled", sleds)):
                for played in games or ():
                    db.execute_sql(f"INSERT INTO {table} (event_key, user_id, at, score, whole) VALUES (%s, %s, %s, %s, %s)", (event_key, user_id, now, *played))
    except Exception:
        log.exception("Habits of the event player not written")
