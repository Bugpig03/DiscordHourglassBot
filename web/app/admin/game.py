"""Figures of the "Christmas game" section of the admin page (/admin/game): players, production, clicks, play time,
upgrades, duos and chat. Read only: nothing here changes a game. The rules are in app/events/christmas.py."""

import json
from collections import Counter
from datetime import datetime, timedelta

from flask import url_for

from app.database import safe_rows, utc_now
from app.events import chat, christmas as game
from app.i18n import tr


def _iso(at: datetime | None) -> str | None:
    return at.isoformat(timespec="seconds") + "Z" if at else None


def _levels(raw) -> dict:
    return raw if isinstance(raw, dict) else json.loads(raw or "{}")


def _highest(upgrade: tuple) -> int:
    return 1 if upgrade[6] in game.ONCE else game.max_level(upgrade[0])


def _hours() -> tuple[list[datetime], dict[int, dict[datetime, tuple]]]:
    """The last snapshot of each hour: the moments, and for each player {moment: (score, per_second, clicks)}.
    The snapshots of a slot share the same time, so an hour has one moment for everybody."""
    rows = safe_rows(
        "SELECT s.at, s.user_id, s.score, s.per_second, s.clicks FROM event_snapshots s JOIN ("
        "SELECT MAX(at) AS at FROM event_snapshots WHERE event_key = %s GROUP BY date_trunc('hour', at)) h ON h.at = s.at "
        "WHERE s.event_key = %s ORDER BY s.at", (game.KEY, game.KEY))
    moments, players = [], {}
    for at, user_id, score, rate, clicks in rows:
        if not moments or moments[-1] != at:
            moments.append(at)
        players.setdefault(int(user_id), {})[at] = (float(score), float(rate), int(clicks))
    return moments, players


def _timeline(moments: list[datetime], players: dict[int, dict[datetime, tuple]]) -> dict:
    """Everybody together at each moment, then the hand-made clicks and the players who clicked since the one before
    (None for the first moment: what came before the first snapshot has no date)."""
    total, rate, clicks, clickers = [], [], [], []
    for i, at in enumerate(moments):
        here = [p[at] for p in players.values() if at in p]
        total.append(sum(h[0] for h in here))
        rate.append(sum(h[1] for h in here))
        if i == 0:
            clicks.append(None)
            clickers.append(None)
            continue
        before = moments[i - 1]
        made = [max(0, p[at][2] - (p[before][2] if before in p else 0)) for p in players.values() if at in p]
        clicks.append(sum(made))
        clickers.append(sum(1 for m in made if m))
    return {"at": [_iso(at) for at in moments], "total": total, "rate": rate, "clicks": clicks, "clickers": clickers}


def _scores_at(at: datetime) -> dict[int, float]:
    """Totals in the last snapshot taken before this moment (empty: nothing recorded yet)."""
    return {int(user_id): float(score) for user_id, score in safe_rows(
        "SELECT user_id, score FROM event_snapshots WHERE event_key = %s AND at = "
        "(SELECT MAX(at) FROM event_snapshots WHERE event_key = %s AND at <= %s)", (game.KEY, game.KEY, at))}


def _players(now: datetime, live: bool) -> list[dict]:
    """Every ranked player, the first one first. levels goes with the name: only upgrades that still exist."""
    rows = safe_rows(
        game._RANKED + "SELECT k.user_id, " + game.NAME + ", " + game.HAS_PROFILE + ", k.score, k.per_second, k.place, k.last_tick, "
        "p.flakes + k.score - p.total, p.clicks, p.play_seconds, p.created_at, p.upgrades, "
        "(SELECT COUNT(*) FROM event_chat c WHERE c.event_key = %(k)s AND c.user_id = k.user_id AND c.deleted_at IS NULL AND c.body <> %(shared)s) "
        "FROM ranked k JOIN event_players p ON p.event_key = %(k)s AND p.user_id = k.user_id " + game.JOIN_NAMES + " ORDER BY k.place",
        game._params(now, shared=chat.SHARED))
    hour, day = _scores_at(now - timedelta(hours=1)), _scores_at(now - timedelta(days=1))
    out = []
    for (user_id, name, avatar, profile, score, rate, place, seen, flakes, clicks, play, joined, upgrades, messages) in rows:
        user_id, score, levels = int(user_id), float(score), _levels(upgrades)
        out.append({
            "id": str(user_id), "name": name or str(user_id), "avatar": avatar,
            "url": url_for("user_profile.profile", username=user_id) if profile else None,
            "rank": int(place), "total": score, "rate": float(rate) if live else 0.0, "flakes": max(0.0, float(flakes)),
            # None before the first snapshot; a player who was not there yet made everything since
            "hour": score - hour.get(user_id, 0.0) if hour else None, "day": score - day.get(user_id, 0.0) if day else None,
            "clicks": int(clicks), "play": float(play), "messages": int(messages),
            "seen": _iso(seen), "joined": _iso(joined),
            "online": bool(live and seen >= now - timedelta(seconds=game.ONLINE_SECONDS)),
            "levels": {u[0]: int(levels[u[0]]) for u in game.UPGRADES if int(levels.get(u[0], 0) or 0) > 0},
            "duos": [d[0] for d in game.DUOS if d[0] in game.duos_found(levels)],
        })
    return out


def _upgrades(players: list[dict], lang: str) -> list[dict]:
    out = []
    for u in game.UPGRADES:
        levels = [p["levels"][u[0]] for p in players if u[0] in p["levels"]]
        out.append({"key": u[0], "name": tr(u[1], u[2], lang), "max": _highest(u), "owners": len(levels),
                    "average": sum(levels) / len(levels) if levels else 0.0, "best": max(levels, default=0),
                    "maxed": sum(1 for level in levels if level >= _highest(u))})
    return out


def compute_game(lang: str) -> dict:
    now = utc_now()
    status = game.status(now)
    live = status == "open"
    players = _players(now, live)
    moments, series = _hours()
    goal = game.community()
    left = max(0.0, (game.end() - now).total_seconds()) if live else 0.0
    messages = safe_rows(
        "SELECT COUNT(*), COUNT(*) FILTER (WHERE created_at >= %s) FROM event_chat WHERE event_key = %s AND deleted_at IS NULL AND body <> %s",
        (now - timedelta(days=1), game.KEY, chat.SHARED))
    found = Counter(d for p in players for d in p["duos"])
    for p in players:
        mine = series.get(int(p["id"]), {})
        p["series"] = {"total": [mine[at][0] if at in mine else None for at in moments],
                       "rate": [mine[at][1] if at in mine else None for at in moments]}
    return {
        "generated_at": _iso(now), "status": status, "start": _iso(game.start()), "end": _iso(game.end()),
        "goal": {**goal, "seconds": (goal["goal"] - goal["total"]) / goal["rate"] if goal["rate"] and goal["total"] < goal["goal"] else None,
                 "at_end": goal["total"] + goal["rate"] * left},
        "seen_day": sum(1 for p in players if p["seen"] >= _iso(now - timedelta(days=1))),
        "messages": int(messages[0][0]) if messages else 0, "messages_day": int(messages[0][1]) if messages else 0,
        "timeline": _timeline(moments, series),
        "players": players,
        "upgrades": _upgrades(players, lang),
        "duos": [{"key": d[0], "name": tr(d[1], d[2], lang), "count": found[d[0]],
                  "players": [p["name"] for p in players if d[0] in p["duos"]]} for d in game.DUOS],
    }
