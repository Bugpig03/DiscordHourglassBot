"""Figures of the "Christmas game" section of the admin page (/admin/game): players, production, clicks, play time,
upgrades, duos and chat; and its wiki (/admin/game/wiki): every upgrade, level by level. Read only: nothing here changes a game. The rules are in app/events/christmas.py."""

import json
from collections import Counter
from datetime import datetime, timedelta
from functools import cache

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


@cache
def _spent(key: str) -> tuple[float, ...]:
    """What the upgrade costs in all up to each level (index 0: nothing bought)."""
    out = [0.0]
    for level in range(_highest(game.BY_KEY[key])):
        out.append(out[-1] + game.cost(key, level))
    return tuple(out)


def _payback(levels: dict, key: str, level: int) -> float | None:
    """Seconds this level takes to pay for itself in a village with these levels, with 10 clicks a second (the pace of
    the bear). None: it brings nothing there."""
    before, after = game.rates({**levels, key: level - 1}), game.rates({**levels, key: level})
    if game.BY_KEY[key][6] == "helper":
        gain = game.BEAR_CLICKS * after[0]
    else:
        gain = after[1] - before[1] + game.MAX_CLICKS_PER_SECOND * (after[0] - before[0])
    return game.cost(key, level - 1) / gain if gain > 0 else None


def _items(levels: dict) -> list[dict]:
    """The upgrades of a player: spent so far, share of the production lost without it, then the next level."""
    second, out = game.rates(levels)[1], []
    for key, level in levels.items():
        price = game.cost(key, level)
        out.append({"key": key, "level": level, "spent": _spent(key)[level],
                    "share": 1 - game.rates({**levels, key: 0})[1] / second if second else 0.0,
                    "next": price, "payback": _payback(levels, key, level + 1) if price is not None else None})
    return out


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
        p["items"], p["per_click"] = _items(p["levels"]), game.rates(p["levels"])[0]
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


# ------------------------------------------------------------------------------------------- wiki of the upgrades

def wiki_items(lang: str) -> list[dict]:
    return [{"key": u[0], "name": tr(u[1], u[2], lang), "icon": u[5]} for u in game.UPGRADES]


def _effect(upgrade: tuple, level: int) -> float:
    """What the upgrade itself gives at this level, before every multiplier (the unit depends on its kind)."""
    kind, value = upgrade[6], upgrade[8]
    if level <= 0:
        return 0.0
    if kind in ("click", "auto"):
        return value * level * 2 ** (level / game.TIER_STEP)
    if kind == "auto_add":
        return game.START_OF.get(upgrade[0], 0) + value * level
    return value * level if kind == "click_rate" else value


def _level_rows(upgrade: tuple, levels: dict) -> list[dict]:
    """Every level of the upgrade: price and effect, then what it changes in a village with these levels."""
    key, out = upgrade[0], []
    before = game.rates({**levels, key: 0})
    for level in range(1, _highest(upgrade) + 1):
        after = game.rates({**levels, key: level})
        effect = _effect(upgrade, level)
        out.append({"level": level, "price": game.cost(key, level - 1), "spent": _spent(key)[level],
                    "effect": effect, "more": effect - _effect(upgrade, level - 1),
                    "rate": after[1], "rate_more": after[1] - before[1], "click": after[0], "click_more": after[0] - before[0],
                    "payback": _payback(levels, key, level),
                    "tier": game.tier(level, key) if upgrade[6] not in game.ONCE and game.tier(level, key) > game.tier(level - 1, key) else 0})
        before = after
    return out


def compute_wiki(lang: str, player_id: str) -> dict:
    """Every upgrade level by level, worked out in the village of this player (unknown: an empty village)."""
    now = utc_now()
    players = _players(now, game.status(now) == "open")
    chosen = next((p for p in players if p["id"] == player_id), None)
    levels = chosen["levels"] if chosen else {}
    name = {u[0]: tr(u[1], u[2], lang) for u in game.UPGRADES}
    items = []
    for u in game.UPGRADES:
        key, need, soft = u[0], game.NEEDS.get(u[0]), game.SOFT_OF.get(u[0])
        items.append({
            "key": key, "name": name[key], "what": tr(u[3], u[4], lang), "kind": u[6], "max": _highest(u),
            "growth": game.GROWTH_OF.get(key, game.GROWTH), "soft": {"after": soft[0], "growth": soft[1]} if soft else None,
            "needs": {"name": name[need[0]], "level": need[1]} if need else None,
            "opens": [{"name": name[k], "level": n[1]} for k, n in game.NEEDS.items() if n[0] == key],
            "duos": [{"name": tr(d[1], d[2], lang), "what": tr(d[3], d[4], lang), "level": dict(d[7])[key],
                      "with": [{"name": name[k], "level": level} for k, level in d[7] if k != key]} for d in game.DUOS if key in dict(d[7])],
            "level": levels.get(key, 0),
            "owners": [{"id": p["id"], "name": p["name"], "level": p["levels"][key]}
                       for p in sorted(players, key=lambda p: (-p["levels"].get(key, 0), p["rank"])) if key in p["levels"]],
            "levels": _level_rows(u, levels),
        })
    return {"player": chosen["id"] if chosen else "", "players": [{"id": p["id"], "name": p["name"], "rank": p["rank"]} for p in players],
            "items": items}
