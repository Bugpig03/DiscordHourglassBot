"""End of the Christmas event: the recap of one player and the results of everybody (shown as stories: templates/
event_slides.html, on the game page once it is frozen and in the Wrapped of the year).

Everything comes from the final figures (christmas._RANKED at the end) and the snapshots taken every ten minutes, never
from the badges themselves: both can be shown as soon as the event is over. at: an earlier moment, for the preview of the end.
"""

import json
import math
import time
from datetime import datetime

from app.database import safe_rows, utc_now
from app.events import chat
from app.events import christmas as game
from app.events import elves
from app.events.badges import ORDER, _badge, _short, small_game, snowman
from app.tools.wrapped import _top_percent

KEEP_SECONDS = 600     # the results are worked out again after this long (names and avatars may change)
MILESTONES = (1e3, 1e6, 1e9, 1e12, 1e15, 1e18)
MILESTONES_SHOWN = 4   # the last ones reached
ELVES_SHOWN = 5
TOP_PERCENTS = ("score", "clicks", "play", "bought")  # figures of the recap shown with "Top n %"
TOP_SHOWN = game.TOP  # places shown in the results: every one that earns a badge
SMALL_GAMES = ("honey", "sled")
GAME_TOP = 3           # players on the page of each small game
CURVE_MIN = 6          # hours of snapshots needed to draw the curve
# An hour is known by its last snapshot: the one of 21:00 closes the hour that started at 20:00
_HOUR = "date_trunc('hour', at - INTERVAL '1 minute')"

_results: tuple[float, dict, dict] | None = None


def _levels(raw) -> dict:
    return raw if isinstance(raw, dict) else json.loads(raw or "{}")


def _players(at: datetime) -> list[dict]:
    """Every ranked player, the first one first; the mechanical elves after the others (own: place in their own group)."""
    rows = safe_rows(
        game._RANKED + "SELECT k.user_id, " + game.NAME + ", k.score, k.place, p.flakes - p.total, p.clicks, p.play_seconds, p.upgrades, k.per_second, p.created_at, k.elf, k.own, k.pact, k.owner, "
        "(SELECT COUNT(*) FROM event_chat c WHERE c.event_key = %(k)s AND c.user_id = k.user_id AND c.deleted_at IS NULL "
        "AND c.body <> %(shared)s AND c.created_at <= %(until)s) "
        "FROM ranked k JOIN event_players p ON p.event_key = %(k)s AND p.user_id = k.user_id " + game.JOIN_NAMES + " ORDER BY k.place",
        game._params(at, shared=chat.SHARED, final=True))
    out = []
    for user_id, name, avatar, score, place, unspent, clicks, play, upgrades, rate, joined, elf, own, pact, owner, messages in rows:
        levels = _levels(upgrades)
        owned = {u[0]: int(levels[u[0]]) for u in game.UPGRADES if int(levels.get(u[0], 0) or 0) > 0}
        out.append({"id": int(user_id), "name": name or str(user_id), "avatar": avatar, "score": float(score), "place": int(place), "elf": bool(elf), "own": int(own), "pact": bool(pact and not elf), "owner": bool(owner and not elf),
                    # Collected less what is left (flakes and total only differ by the purchases)
                    "spent": max(0.0, -float(unspent)), "clicks": int(clicks), "play": float(play or 0), "rate": float(rate or 0), "joined": joined, "messages": int(messages),
                    "bought": sum(owned.values()), "levels": owned, "raw": levels})
    return out


def _busiest_hour(user_id: int | None = None, leave_out: list[int] = ()) -> tuple[int, datetime, int] | None:
    """(player, start of the hour in UTC, clicks) of the hour with the most clicks: of this member, or of everybody (the
    mechanical elves and leave_out set aside)."""
    only = "AND user_id = %(u)s " if user_id else "AND user_id NOT IN (SELECT user_id FROM event_marks WHERE event_key = %(k)s AND forgiven_at IS NULL) AND user_id <> ALL(%(o)s::bigint[]) "
    rows = safe_rows(
        "WITH h AS (SELECT user_id, " + _HOUR + " AS hour, MAX(clicks) AS clicks FROM event_snapshots "
        "WHERE event_key = %(k)s " + only + "GROUP BY 1, 2), "
        "made AS (SELECT user_id, hour, clicks - LAG(clicks) OVER w AS clicks, hour - LAG(hour) OVER w AS gap FROM h WINDOW w AS (PARTITION BY user_id ORDER BY hour)) "
        # Right after a hole in the snapshots, the clicks belong to several hours
        "SELECT user_id, hour, clicks FROM made WHERE clicks > 0 AND gap = INTERVAL '1 hour' ORDER BY clicks DESC, hour LIMIT 1",
        {"k": game.KEY, "u": user_id, "o": list(leave_out)})
    return (int(rows[0][0]), rows[0][1], int(rows[0][2])) if rows else None


def _curve(user_id: int, at: datetime, score: float) -> dict | None:
    """The total hour after hour, on a scale where each step is ten times more (the game grows that way): points of an
    SVG path in a 100 x 100 box, and when the big round figures were passed."""
    rows = [(when, float(total)) for when, total in safe_rows(
        "SELECT MAX(at), MAX(score) FROM event_snapshots WHERE event_key = %s AND user_id = %s AND at <= %s AND score >= 1 "
        "GROUP BY " + _HOUR + " ORDER BY 1", (game.KEY, user_id, at))]
    if len(rows) < CURVE_MIN:
        return None
    if at > rows[-1][0] and score >= rows[-1][1]:
        rows.append((at, score))
    first, last = rows[0][0], rows[-1][0]
    low, high = math.log10(rows[0][1]), math.log10(max(row[1] for row in rows))
    span, rise = max(1.0, (last - first).total_seconds()), max(0.1, high - low)

    def spot(when, total):
        return round((when - first).total_seconds() / span * 100, 2), round(100 - (math.log10(total) - low) / rise * 100, 2)

    passed = []
    for goal in MILESTONES:
        if goal > rows[0][1]:  # already there at the first snapshot: nobody knows when
            when = next((row for row in rows if row[1] >= goal), None)
            if when:
                x, y = spot(*when)
                passed.append({"n": goal, "at": when[0].isoformat() + "Z", "x": x, "y": y})
    return {"points": [spot(*row) for row in rows], "from": first.isoformat() + "Z", "to": last.isoformat() + "Z",
            "milestones": passed[-MILESTONES_SHOWN:]}


def _favorite(levels: dict) -> tuple[str, int, float] | None:
    """(upgrade, level, share of the production it makes) of the one the village owes the most to; before any
    production, the click upgrade with the highest level."""
    second = game.rates(levels)[1]
    kinds = {key: game.BY_KEY[key][6] for key in levels}
    if second:
        shares = {key: 1 - game.rates({**levels, key: 0})[1] / second for key, kind in kinds.items() if kind in ("auto", "auto_add")}
        key = max(shares, key=shares.get)
        return key, levels[key], shares[key]
    clicks = [key for key, kind in kinds.items() if kind == "click"]
    return (max(clicks, key=levels.get), max(levels[key] for key in clicks), 0.0) if clicks else None


def _badges(player: dict, together: float, lang: str) -> list[dict]:
    """The badges these figures earn (same rules as christmas.award), the best one first."""
    if player["score"] < game.PARTICIPANT_MIN:
        return []
    names = [f"top{player['place']}"] if not player["elf"] and not player["owner"] and game.on_podium(player["place"], player["pact"]) else []
    step = _steps(together)
    if step and not player["elf"]:
        names.append("together" + (str(step) if step > 1 else ""))
    names += ["elf" if player["elf"] else "participant"] + (["pact", "elf"] if player["pact"] else [])
    best = {kind: ace for kind, ace in game.aces().items() if ace["user_id"] == player["id"]}
    return [_badge(game.KEY, name, best[name]["score"] if name in best else player["score"], lang, facts=best.get(name))
            for name in sorted([*names, *best], key=ORDER.index)]


def _card(p: dict) -> dict:
    return {"id": str(p["id"]), "name": p["name"], "avatar": p["avatar"], "score": p["score"], "place": p["own"] if p["elf"] else p["place"]}


def _elves(players: list[dict]) -> dict:
    """The mechanical elves among themselves, the best ones first."""
    found = [p for p in players if p["elf"]]
    return {"count": len(found), "top": [_card(p) for p in found[:ELVES_SHOWN]]}


def _games_of(kind: str) -> dict[int, tuple[int, int]]:
    """{player: (games played to the end, what they brought back in all)} of a small game."""
    return {int(r[0]): (int(r[1]), int(r[2])) for r in safe_rows(
        f"SELECT user_id, COUNT(*), SUM(score) FROM event_{kind} WHERE event_key = %s AND whole GROUP BY user_id", (game.KEY,))}


def _champions(players: list[dict]) -> list[dict]:
    """The small games: the best scores (the same list as in their window), who played the most, and what everybody brought back."""
    out, fair = [], {p["id"]: p for p in players if not p["elf"]}
    for kind in SMALL_GAMES:
        top, played = game._best_scores(kind, None)[:GAME_TOP], _games_of(kind)
        if not top:
            continue
        most = max((u for u in played if u in fair), key=lambda u: (played[u][0], -fair[u]["place"]), default=None)
        out.append({"kind": kind, "icon": small_game(kind), "top": [{**p, "owner": snowman(24) if p.get("owner") else None} for p in top],
                    "games": sum(n for n, _score in played.values()), "score": sum(score for _n, score in played.values()),
                    "most": {"name": fair[most]["name"], "games": played[most][0]} if most else None})
    return out


def _tops(me: dict, players: list[dict]) -> dict:
    """{figure: 3 for "top 3 %"} of this player among the others (nothing for a mechanical elf). The creator of the game
    does not count for the others, and has no place for the snowflakes."""
    if me["elf"]:
        return {}
    fair = [p for p in players if not p["elf"] and (p is me or not p["owner"])]
    return {key: _top_percent(me[key], [p[key] for p in fair]) for key in TOP_PERCENTS if not (me["owner"] and key == "score")}


def _my_games(user_id: int, players: list[dict]) -> list[dict]:
    """The small games of this member: their best score, their place (None: set apart) and its "top n %" among who played,
    how often they played, and who is the best."""
    out, fair = [], {p["id"] for p in players if not p["elf"]}
    for kind in SMALL_GAMES:
        played = _games_of(kind)
        games, score = played.get(user_id, (0, 0))
        if games and score:
            top = game._best_scores(kind, user_id)
            line = next((p for p in top if p.get("me")), None)
            best = line["best"] if line else int(safe_rows(f"SELECT {kind}_best FROM event_players WHERE event_key = %s AND user_id = %s", (game.KEY, user_id))[0][0])
            out.append({"kind": kind, "icon": small_game(kind, 58), "best": best, "place": line and line["rank"], "games": games,
                        "top": max(1, min(100, math.ceil(100 * line["rank"] / max(1, len(fair & played.keys()))))) if line else None,
                        "champion": next((p for p in top if p["rank"] == 1 and not p.get("me")), None)})
    return out


def _steps(total: float) -> int:
    """Steps of the shared goal reached (0 to 4)."""
    return game.steps_reached(total)


def mine(user_id: int, lang: str, at: datetime | None = None) -> dict | None:
    """The recap of this member. None: they did not play."""
    from app.i18n import tr

    at = min(at or utc_now(), game.end())
    players = _players(at)
    me = next((p for p in players if p["id"] == int(user_id)), None)
    if not me:
        return None
    favorite = _favorite(me["levels"])
    upgrade = game.BY_KEY[favorite[0]] if favorite else None
    together = sum(p["score"] for p in players) + game.taken()
    hour = _busiest_hour(int(user_id))
    emoji = [e for e in chat.emoji_of(me["raw"]) if not e.get("hidden")]
    return {
        "name": me["name"], "avatar": me["avatar"], "score": me["score"], "score_text": _short(me["score"], lang),
        "place": None if me["owner"] else me["place"], "owner": snowman(36) if me["owner"] else None, "players": len(players), "part": me["score"] / together if together else 0.0,  # of the shared goal
        "clicks": me["clicks"], "play": me["play"],
        "spent": me["spent"], "spent_text": _short(me["spent"], lang), "bought": me["bought"],
        "hour": {"at": hour[1].isoformat() + "Z", "clicks": hour[2]} if hour else None,
        "curve": _curve(int(user_id), at, me["score"]),
        "favorite": {"name": tr(upgrade[1], upgrade[2], lang), "icon": upgrade[5], "level": favorite[1], "share": favorite[2]} if upgrade else None,
        "games": _my_games(int(user_id), players), "tops": _tops(me, players),
        "duos": len(game.duos_found(me["raw"])), "duos_all": len(game.duos(me["raw"], lang)),  # as many as the shop shows
        "emoji": sum(1 for e in emoji if e["open"]), "emoji_all": len(emoji),
        "badges": _badges(me, together, lang), "handed": elves.handed(),
        "elf": me["own"] if me["elf"] else None, "elves": _elves(players) if me["elf"] else None,
    }


def results(at: datetime | None = None) -> dict | None:
    """The results of the event, the same for everybody. None: nobody played."""
    global _results
    final = at is None and game.settled()
    marks = elves.states()
    if final and _results and time.monotonic() - _results[0] < KEEP_SECONDS and _results[1] == marks:
        return _results[2]
    players = _players(min(at or utc_now(), game.end()))
    if not players:
        return None
    fair, records = [p for p in players if not p["elf"]], []
    clean = [p for p in fair if not p["pact"] and not p["owner"]]  # the records are for who never cheated, and not for the creator of the game
    for key in ("play", "clicks", "bought", "spent", "messages"):
        best = max(clean, key=lambda p: (p[key], -p["place"]), default=None)
        if best and best[key] > 0:
            records.append({"key": key, "value": best[key], **_card(best)})
    hour = _busiest_hour(leave_out=[p["id"] for p in players if p["owner"]])
    who = next((p for p in players if hour and p["id"] == hour[0]), None)
    if who:
        records.append({"key": "hour", "value": hour[2], "at": hour[1].isoformat() + "Z", **_card(who)})
    total = sum(p["score"] for p in players) + game.taken()
    out = {
        "total": total, "steps": _steps(total), "goal": game.COMMUNITY_GOAL, "players": len(players),
        "clicks": sum(p["clicks"] for p in players), "play": sum(p["play"] for p in players),
        "top": [_card(p) for p in fair if not p["owner"] and p["score"] >= game.PARTICIPANT_MIN][:TOP_SHOWN],
        "records": records, "champions": _champions(players), "elves": _elves(players), "names": [p["name"] for p in players],
    }
    if final:
        _results = (time.monotonic(), marks, out)
    return out
