"""Every figure of the Christmas event, for the players who love charts and tables (page /sablier-enneige/stats, open
once the event is over: it names the secret upgrades and duos). Everything comes from the final figures and the
snapshots taken every ten minutes; the page works out the rest (periods, places, shares, comparisons).

Never given: the device of the players and potato mode (told to the admin of the game only).
"""

import gzip
import json
import time
from datetime import datetime, timezone

from app.database import safe_rows, utc_now
from app.events import chat, elves, recap
from app.events import christmas as game

STEPS = (60, 10)       # minutes between two points: every hour, or every snapshot
KEEP_SECONDS = 600     # worked out again after this long (names and avatars may change)
PREVIEW_SECONDS = 60   # the same, in the preview of the admin before the end

_kept: dict[tuple, tuple[float, bytes]] = {}


def _round(value) -> float:
    """5 significant digits: enough for a chart, and half the size."""
    return float(f"{float(value or 0):.5g}")


def _epoch(at: datetime) -> int:
    return int(at.replace(tzinfo=timezone.utc).timestamp())


def _series(ids: list[int], step: int, at: datetime) -> dict:
    """The snapshots: one time axis, then for each figure one line per player (None: not playing yet). The hourly ones
    also tell the levels bought: [index of the time, player, upgrade, level]."""
    hourly = step == STEPS[0]
    rows = safe_rows(
        "SELECT s.at, s.user_id, s.score, s.flakes, s.per_second, s.clicks" + (", s.upgrades" if hourly else "") + " FROM event_snapshots s "
        + ("JOIN (SELECT MAX(at) AS at FROM event_snapshots WHERE event_key = %(k)s AND at <= %(at)s GROUP BY " + recap._HOUR + ") h ON h.at = s.at " if hourly else "")
        + "WHERE s.event_key = %(k)s AND s.at <= %(at)s ORDER BY s.at", {"k": game.KEY, "at": at})
    times = sorted({row[0] for row in rows})
    index, line = {when: i for i, when in enumerate(times)}, {user_id: i for i, user_id in enumerate(ids)}
    out = {key: [[None] * len(times) for _ in ids] for key in ("score", "flakes", "rate", "clicks")}
    keys, had, buys = [u[0] for u in game.UPGRADES], {}, []
    for when, user_id, score, flakes, rate, clicks, *more in rows:
        i, p = index[when], line.get(int(user_id))
        if p is None:
            continue
        out["score"][p][i], out["flakes"][p][i] = _round(score), _round(flakes)
        out["rate"][p][i], out["clicks"][p][i] = _round(rate), int(clicks)
        if more:
            levels = recap._levels(more[0])
            for u, key in enumerate(keys):
                level = int(levels.get(key, 0) or 0)
                if level != had.get((p, u), 0):
                    had[p, u] = level
                    buys.append([i, p, u, level])
    return {"times": [_epoch(when) for when in times], **out, **({"buys": buys} if hourly else {})}


def _active(at: datetime) -> dict[int, int]:
    """Ten-minute slots in which each player clicked at least once."""
    return {int(user_id): int(slots) for user_id, slots in safe_rows(
        "SELECT user_id, COUNT(*) FILTER (WHERE made > 0) FROM (SELECT user_id, clicks - LAG(clicks, 1, 0::bigint) OVER "
        "(PARTITION BY user_id ORDER BY at) AS made FROM event_snapshots WHERE event_key = %s AND at <= %s) s GROUP BY 1", (game.KEY, at))}


def _games(line: dict[int, int], at: datetime) -> dict[str, list]:
    """Every small game played to the end: {game: [[time, player, score]]}, the oldest first."""
    return {kind: [[_epoch(when), line[int(user_id)], int(score)] for when, user_id, score in safe_rows(
        f"SELECT at, user_id, score FROM event_{kind} WHERE event_key = %s AND whole AND at <= %s ORDER BY at", (game.KEY, at)) if int(user_id) in line]
        for kind in recap.SMALL_GAMES}


def _shares(players: list[dict]) -> dict[str, float]:
    """Part of the production of everybody that would be missing without each upgrade."""
    total, missing = 0.0, dict.fromkeys(game.BY_KEY, 0.0)
    for p in players:
        second = game.rates(p["levels"])[1]
        total += second
        for key in p["levels"]:
            missing[key] += second - game.rates({**p["levels"], key: 0})[1]
    return {key: value / total if total else 0.0 for key, value in missing.items()}


def _compute(step: int, at: datetime) -> dict:
    players = recap._players(at)
    ids = [p["id"] for p in players]
    data = _series(ids, step, at)
    if step != STEPS[0]:
        return data
    active, shares = _active(at), _shares(players)
    line = {user_id: i for i, user_id in enumerate(ids)}
    messages = safe_rows("SELECT date_trunc('hour', created_at), user_id, COUNT(*) FROM event_chat WHERE event_key = %s AND deleted_at IS NULL "
                         "AND body <> %s AND created_at BETWEEN %s AND %s GROUP BY 1, 2 ORDER BY 1", (game.KEY, chat.SHARED, game.start(), at))
    data["players"] = [{
        "id": str(p["id"]), "name": p["name"], "avatar": p["avatar"], "place": None if p["owner"] else p["place"], "elf": p["elf"], "owner": p["owner"], "score": p["score"], "rate": p["rate"],
        "flakes": max(0.0, p["score"] - p["spent"]), "spent": p["spent"], "clicks": p["clicks"], "play": round(p["play"]),
        "active": active.get(p["id"], 0) * game.SNAPSHOT_MINUTES * 60, "bought": p["bought"], "messages": p["messages"], "joined": _epoch(p["joined"]),
        "duos": sorted(game.duos_found(p["raw"])), "emoji": sum(1 for e in chat.emoji_of(p["raw"]) if e["open"] and not e.get("hidden")),
        "levels": p["levels"],
    } for p in players]
    data["games"] = _games(line, at)
    data["shares"] = {key: round(value, 5) for key, value in shares.items()}
    data["messages"] = [[_epoch(hour), line[int(user_id)], int(n)] for hour, user_id, n in messages if int(user_id) in line]
    return data


def payload(step: int, at: datetime | None = None) -> bytes:
    """The figures as compressed JSON, the same for everybody. at: an earlier moment (preview of the end)."""
    key = (step, at is None, frozenset(elves.states().items()))
    kept = _kept.get(key)
    final = at is None and game.settled()
    if kept and time.monotonic() - kept[0] < (KEEP_SECONDS if final else PREVIEW_SECONDS) and (final or at):
        return kept[1]
    data = _compute(step, min(at or utc_now(), game.end()))
    body = gzip.compress(json.dumps(data, separators=(",", ":"), ensure_ascii=False).encode())
    if final or at:
        _kept[key] = (time.monotonic(), body)
    return body
