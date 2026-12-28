"""Figures of the "Automation" section of the admin page (/admin/game/automation): who may catch
or buy with a tool, why it looks so, and where the snowflakes of each player come from. Read only, and only clues: a very
good player can look like a tool. The figures are recorded by app/events/habits.py."""

import json
from datetime import datetime, timedelta
from statistics import median

from app.admin.game import _iso, _players
from app.database import safe_rows, utc_now
from app.events import christmas as game
from app.events.habits import SUMS
from app.i18n import tr

SOURCES = ("alone", "bear", "clicks", "golden", "gifts", "bonus")
# Catches needed before judging how fast they are
ENOUGH = {"golden": 20, "gift": 12, "buy": 20}
QUICK_MS, QUICK_ALL_MS = 800, 700  # half of the catches under the first is rare; nine in ten under the second is hardly possible by hand
STEADY = 0.3                        # (slowest - quickest, extremes left out) / median: under it, always the same delay
STREAK_GAP = timedelta(minutes=25)  # without a golden snowflake for longer, the page was closed: the streak stops
# Clicking without a pause, in the snapshots of every 10 minutes (known since the start of the event)
PAUSE_CPS = 0.5
MAX_CATCHES_SHOWN = 300
# Buying around the clock, in the same snapshots: a rest longer than this ends the run
BUY_REST = timedelta(minutes=45)


def _number(n: float, lang: str, digits: int = 1) -> str:
    text = f"{n:.{digits}f}"
    return text if lang == "en" else text.replace(".", ",")


def _time(seconds: float) -> str:
    minutes = round(seconds / 60)
    return f"{minutes // 60} h {minutes % 60:02d}" if minutes >= 60 else f"{minutes} min"


def _clicking() -> dict[int, dict]:
    """Longest time each player clicked without a pause: {seconds, cps, start}."""
    out, last = {}, {}
    slot = game.SNAPSHOT_MINUTES * 60
    for user_id, at, clicks in safe_rows("SELECT user_id, at, clicks FROM event_snapshots WHERE event_key = %s ORDER BY user_id, at", (game.KEY,)):
        before, last[user_id] = last.get(user_id), (at, int(clicks), None)
        if not before:
            continue
        seconds, made = (at - before[0]).total_seconds(), int(clicks) - before[1]
        if not 0 < seconds <= slot * 1.5 or made < PAUSE_CPS * seconds:
            continue
        start, count = before[2] or (before[0], 0)
        run = (start, count + made)
        last[user_id] = (at, int(clicks), run)
        length = (at - start).total_seconds()
        if length > out.get(int(user_id), {"seconds": 0})["seconds"]:
            out[int(user_id)] = {"seconds": length, "cps": run[1] / length, "start": _iso(start)}
    return out


def _catches() -> dict[int, list[tuple]]:
    out: dict[int, list[tuple]] = {}
    for user_id, *row in safe_rows("SELECT user_id, at, kind, how, server_ms, page_ms FROM event_catches WHERE event_key = %s ORDER BY user_id, at", (game.KEY,)):
        out.setdefault(int(user_id), []).append(tuple(row))
    return out


def _buying() -> dict[int, dict]:
    """Longest time each player went on buying, never resting more than BUY_REST: {seconds, levels, start}."""
    out: dict[int, dict] = {}
    last: dict[int, tuple] = {}
    run: dict[int, tuple] = {}  # (start, last purchase, levels)
    for user_id, at, upgrades in safe_rows("SELECT user_id, at, upgrades FROM event_snapshots WHERE event_key = %s ORDER BY user_id, at", (game.KEY,)):
        held = upgrades if isinstance(upgrades, dict) else json.loads(upgrades or "{}")
        levels = sum(int(held.get(key, 0)) for key in game.BY_KEY)
        before, last[user_id] = last.get(user_id), (at, levels)
        # A hole in the snapshots: nobody knows when it was bought
        if not before or levels <= before[1] or at - before[0] > BUY_REST:
            continue
        start, bought_at, count = run.get(user_id) or (before[0], before[0], 0)
        if at - bought_at > BUY_REST:
            start, count = before[0], 0
        run[user_id] = (start, at, count + levels - before[1])
        length = (at - start).total_seconds()
        if length > out.get(int(user_id), {"seconds": 0})["seconds"]:
            out[int(user_id)] = {"seconds": length, "levels": run[user_id][2], "start": _iso(start)}
    return out


def _purchases() -> dict[int, list[tuple]]:
    """Purchases of each player, as the rows of _catches()."""
    out: dict[int, list[tuple]] = {}
    for user_id, at, how, ms in safe_rows("SELECT user_id, at, how, page_ms FROM event_buys WHERE event_key = %s ORDER BY user_id, at", (game.KEY,)):
        out.setdefault(int(user_id), []).append((at, "buy", how, None, ms))
    return out


def _bare(rows: list[tuple]) -> tuple[int, bool]:
    """Requests the page told nothing about, and whether it had told something before: (count, updated)."""
    updated = next((i for i, r in enumerate(rows) if r[2] in ("hand", "key", "script")), None)
    return sum(1 for r in rows[updated or 0:] if r[2] == "bare"), updated is not None


def _speed(rows: list[tuple], kind: str) -> dict:
    """How the player catches this kind: shown with the page open, caught, and the time taken (ms)."""
    mine = [r for r in rows if r[1] == kind]
    times = sorted(r[4] if r[4] is not None else r[3] for r in mine if r[2] != "missed")
    out = {"shown": len(mine), "caught": len(times), "median": None, "quick": None, "slow": None}
    if times:
        out.update(median=median(times), quick=times[int((len(times) - 1) * 0.1)], slow=times[int((len(times) - 1) * 0.9)])
    return out


def _timed(buys: list[tuple]) -> dict:
    """How fast the player buys what they had to wait for."""
    return _speed([r for r in buys if r[4] is not None], "buy")


def _streak(rows: list[tuple]) -> dict:
    """Longest time catching every golden snowflake, page never closed: {seconds, count}."""
    best = {"seconds": 0.0, "count": 0}
    start: datetime | None = None
    last, count = None, 0
    for at, kind, how, *_ in rows:
        if kind != "golden":
            continue
        if how == "missed":
            start, count = None, 0
            continue
        if start is None or at - last > STREAK_GAP:
            start, count = at, 0
        last, count = at, count + 1
        if count > best["count"]:
            best = {"seconds": (at - start).total_seconds(), "count": count}
    return best


def _signs(sums: dict, rows: list[tuple], golden: dict, gift: dict, streak: dict, lang: str,
           buys: list[tuple] = (), buying: dict | None = None) -> list[dict]:
    """What makes this player look like a tool: [{weight, proof, text}], proofs first. proof: the page saw a script act;
    the rest is only a suspicion, from the speed or the time played. 3: hardly possible by hand, 2: rare, 1: a detail.
    Clicking with a tool is allowed: the clicks never count here, the page only shows their figures."""
    out = []

    def sign(weight: int, fr: str, en: str, proof: bool = False, **values) -> None:
        out.append({"weight": weight, "proof": proof, "text": tr(fr, en, lang, **values)})

    scripted = sum(1 for r in rows if r[2] == "script")
    if scripted >= 3:
        sign(3, "{n} flocons dorés ou cadeaux pris par un script dans la page", "{n} golden snowflakes or gifts caught by a script in the page", proof=True, n=scripted)
    # The page always tells how it caught: nothing told is a request sent without it, or a tab
    # never reloaded (maybe on another device): a suspicion, never a proof
    bare, updated = _bare(rows)
    if bare >= 5:
        sign(3 if updated else 2, "{n} prises envoyées sans passer par la page du jeu (ou page pas encore mise à jour)", "{n} catches sent without the game page (or a page not updated yet)", n=bare)
    for kind, speed in (("golden", golden), ("gift", gift)):
        if speed["caught"] < ENOUGH[kind]:
            continue
        what = tr("Flocons dorés", "Golden snowflakes", lang) if kind == "golden" else tr("Cadeaux", "Gifts", lang)
        values = {"what": what, "m": _number(speed["median"] / 1000, lang), "q": _number(speed["quick"] / 1000, lang), "s": _number(speed["slow"] / 1000, lang), "n": speed["caught"]}
        if speed["slow"] <= QUICK_ALL_MS:
            sign(3, "{what} : pris en moins de {s} s neuf fois sur dix ({n} prises)", "{what}: caught in under {s} s nine times out of ten ({n} catches)", **values)
        elif speed["slow"] - speed["quick"] < STEADY * speed["median"]:
            sign(3, "{what} : toujours le même délai, entre {q} et {s} s ({n} prises)", "{what}: always the same delay, between {q} and {s} s ({n} catches)", **values)
        elif speed["median"] <= QUICK_MS:
            sign(2, "{what} : réaction très rapide, {m} s une fois sur deux ({n} prises)", "{what}: very quick, {m} s half of the time ({n} catches)", **values)
    if streak["seconds"] >= 8 * 3600:
        # A very attentive player can do it: it only counts with a reaction that looks like a tool
        odd = golden["caught"] >= ENOUGH["golden"] and (golden["median"] <= QUICK_MS or golden["slow"] - golden["quick"] < STEADY * golden["median"])
        sign(1 if not odd else 3 if streak["seconds"] >= 14 * 3600 else 2, "{n} flocons dorés d’affilée sans un raté, pendant {t}", "{n} golden snowflakes in a row without a miss, for {t}", n=streak["count"], t=_time(streak["seconds"]))
    elif golden["shown"] >= 60 and golden["caught"] >= 0.95 * golden["shown"]:
        sign(1, "{n} flocons dorés pris sur {m}", "{n} golden snowflakes caught out of {m}", n=golden["caught"], m=golden["shown"])
    # Purchases: the same clues, on the time between "can be bought" and the click
    scripted = sum(1 for r in buys if r[2] == "script")
    if scripted >= 3:
        sign(3, "{n} achats faits par un script dans la page", "{n} purchases made by a script in the page", proof=True, n=scripted)
    bare, updated = _bare(buys)
    if bare >= 5:
        sign(3 if updated else 2, "{n} achats envoyés sans passer par la page du jeu (ou page pas encore mise à jour)", "{n} purchases sent without the game page (or a page not updated yet)", n=bare)
    timed = _timed(buys)
    if timed["caught"] >= ENOUGH["buy"]:
        values = {"m": _number(timed["median"] / 1000, lang), "q": _number(timed["quick"] / 1000, lang), "s": _number(timed["slow"] / 1000, lang), "n": timed["caught"]}
        if timed["slow"] <= QUICK_ALL_MS:
            # An auto-clicker left on the button does the same, and it is allowed
            sign(1, "Achats : faits en moins de {s} s dès que c’est possible, neuf fois sur dix ({n} achats)",
                 "Purchases: made in under {s} s once possible, nine times out of ten ({n} purchases)", **values)
        elif timed["slow"] - timed["quick"] < STEADY * timed["median"]:
            sign(3, "Achats : toujours le même délai, entre {q} et {s} s ({n} achats)", "Purchases: always the same delay, between {q} and {s} s ({n} purchases)", **values)
        elif timed["median"] <= QUICK_MS:
            sign(1, "Achats : très rapides, {m} s une fois sur deux ({n} achats)", "Purchases: very quick, {m} s half of the time ({n} purchases)", **values)
    if sums["refused"] >= 50 and sums["refused"] > len(buys):
        sign(2, "{n} achats demandés sans avoir assez de flocons : la page ne le permet pas", "{n} purchases asked without enough snowflakes: the page does not allow it", n=int(sums["refused"]))
    if buying and buying["seconds"] >= 12 * 3600:
        sign(2, "A acheté des améliorations pendant {t} sans pause de 45 min ({n} niveaux)", "Bought upgrades for {t} without a 45 min pause ({n} levels)",
             t=_time(buying["seconds"]), n=buying["levels"])
    return sorted(out, key=lambda s: (not s["proof"], -s["weight"]))


def _level(signs: list[dict], measured: bool) -> str:
    """script (seen by the page), doubt (hardly possible by hand), look, fine, or wait (not enough figures yet). A detail
    alone changes nothing."""
    if any(s["proof"] for s in signs):
        return "script"
    total = sum(s["weight"] for s in signs)
    if total >= 4 or any(s["weight"] >= 3 for s in signs):
        return "doubt"
    return "look" if total >= 2 else "fine" if measured else "wait"


def _letters() -> dict[int, dict]:
    """What was noted when each marked player got the letter from Santa, read it, signed... (app/events/elves.py): {step: figures},
    since their last mark."""
    out: dict[int, dict] = {}
    for user_id, step, *row in safe_rows("SELECT user_id, step, at, total, per_second, place, play, clicks FROM event_mark_log "
                                         "WHERE event_key = %s ORDER BY user_id, at", (game.KEY,)):
        if step in ("marked", "removed"):
            out[int(user_id)] = {}
        if step != "removed":
            out[int(user_id)][step] = dict(zip(("at", "total", "rate", "place", "play", "clicks"), row))
    return out


def _phases(steps: dict, now: dict, rows: list[tuple], buys: list[tuple], since: datetime | None) -> list[dict]:
    """How the player played before the letter, since they read it, and since they signed: the same figures for each, so
    they can be compared. The time their village stood still, waiting for the letter to be read, belongs to none."""
    out = []
    start = {"at": since, "total": None, "play": 0.0, "clicks": 0.0}
    for key, first, last in (("before", start, steps.get("marked")), ("letter", steps.get("read"), now), ("pact", steps.get("signed"), now)):
        if not first or not last or not first["at"]:
            continue
        mine = [r for r in rows if first["at"] <= r[0] < last["at"]]
        bought = [r for r in buys if first["at"] <= r[0] < last["at"]]
        got = [r for r in mine if r[2] != "missed"]
        times = [r[4] if r[4] is not None else r[3] for r in got]
        out.append({
            "key": key, "from": _iso(first["at"]), "to": _iso(last["at"]), "seconds": (last["at"] - first["at"]).total_seconds(),
            "play": max(0.0, float(last["play"]) - float(first["play"])), "clicks": max(0.0, float(last["clicks"]) - float(first["clicks"])),
            "shown": len(mine), "caught": len(got), "scripted": sum(1 for r in got if r[2] == "script"), "median": median(times) if times else None,
            "buys": len(bought), "scripted_buys": sum(1 for r in bought if r[2] == "script"),
            "rate": float(last["rate"]), "total": float(last["total"]), "place": last["place"],
        })
    return out


def _since_pact(signed: dict, now: dict, rows: list[tuple], buys: list[tuple], lang: str) -> dict:
    """Did they start again? The verdict worked out on nothing but what they did since they signed. A single catch or
    purchase by a script is already worth a look, three are a proof (_signs)."""
    rows, buys = ([r for r in part if r[0] > signed["at"]] for part in (rows, buys))
    golden, gift, timed = _speed(rows, "golden"), _speed(rows, "gift"), _timed(buys)
    signs = _signs({"refused": 0}, rows, golden, gift, _streak(rows), lang, buys)  # refused: not known by date
    level = _level(signs, golden["caught"] >= ENOUGH["golden"] or timed["caught"] >= ENOUGH["buy"])
    got, scripts = [r for r in rows if r[2] != "missed"], sorted(r[0] for r in rows + buys if r[2] == "script")
    if scripts and level in ("fine", "wait"):
        level = "look"
    return {
        "signed": _iso(signed["at"]), "level": level, "signs": signs, "play": max(0.0, float(now["play"]) - float(signed["play"])),
        "caught": len(got), "scripted": sum(1 for r in got if r[2] == "script"), "buys": len(buys), "scripted_buys": sum(1 for r in buys if r[2] == "script"),
        "median": golden["median"], "first_script": _iso(scripts[0]) if scripts else None, "last_script": _iso(scripts[-1]) if scripts else None,
    }


def _script_gain(steps: dict, sums: dict, rows: list[tuple]) -> float | None:
    """What the catches by a script brought before the letter, at the average value of a catch of this player: an estimate,
    and a low one (nothing before the figures began, nor what the snowflakes bought then made, nor the purchases by a script).
    The catches that only gave coal are left out. None: nothing caught."""
    marked, signed, broken = (steps[s]["at"] if s in steps else None for s in ("marked", "signed", "broken"))
    paid = [r for r in rows if r[2] != "missed" and (not marked or r[0] < marked or (signed and r[0] > signed and not (broken and r[0] > broken)))]
    scripted = sum(1 for r in paid if r[2] == "script" and (not marked or r[0] < marked))
    return (sums["made_golden"] + sums["made_gifts"]) * scripted / len(paid) if paid else None


def compute_automation(lang: str) -> dict:
    now = utc_now()
    habits = {int(user_id): (since, dict(zip(SUMS, map(float, sums)))) for user_id, since, *sums in
              safe_rows(f"SELECT user_id, since, {', '.join(SUMS)} FROM event_habits WHERE event_key = %s", (game.KEY,))}
    catches, clicking, purchases, buying, letters = _catches(), _clicking(), _purchases(), _buying(), _letters()
    players = []
    for p in _players(now, game.status(now) == "open"):
        user_id = int(p["id"])
        since, sums = habits.get(user_id, (None, dict.fromkeys(SUMS, 0.0)))
        rows, buys = catches.get(user_id, []), purchases.get(user_id, [])
        golden, gift, streak = _speed(rows, "golden"), _speed(rows, "gift"), _streak(rows)
        timed = _timed(buys)
        signs = _signs(sums, rows, golden, gift, streak, lang, buys, buying.get(user_id))
        measured = golden["caught"] >= ENOUGH["golden"] or timed["caught"] >= ENOUGH["buy"]
        current = {"at": now, "total": p["total"], "rate": p["rate"], "place": None if p["elf"] or p["owner"] else p["rank"], "play": sums["play"], "clicks": sums["clicks"]}
        made = {s: sums[f"made_{s}"] for s in SOURCES}
        players.append({
            **{k: p[k] for k in ("id", "name", "avatar", "rank", "total", "rate", "online", "duos")},
            "bought": sum(p["levels"].values()), "level": _level(signs, measured), "signs": signs, "since": _iso(since), "play": sums["play"],
            "scripted": sum(1 for r in rows + buys if r[2] == "script"),
            "phases": _phases(letters[user_id], current, rows, buys, since) if user_id in letters else [],
            "script_gain": _script_gain(letters.get(user_id, {}), sums, rows),
            "pact": _since_pact(letters[user_id]["signed"], current, rows, buys, lang) if "signed" in letters.get(user_id, ()) else None,
            "golden": golden, "gift": gift, "streak": streak, "clicking": clicking.get(user_id),
            "buy": {**timed, "count": len(buys)}, "buying": buying.get(user_id), "refused": sums["refused"],
            "clicks": sums["clicks"], "batches": sums["batches"], "regular": sums["regular"], "still": sums["still"], "keyed": sums["keyed"], "fake": sums["fake"],
            "cps": 1000 * sums["batches"] / sums["pace"] if sums["pace"] else None,
            "made": made, "made_total": sum(made.values()),
            "catches": [{"at": _iso(at), "kind": kind, "how": how, "ms": page if page is not None else server}
                        for at, kind, how, server, page in rows[-MAX_CATCHES_SHOWN:] + [r for r in buys if r[4] is not None][-MAX_CATCHES_SHOWN:]],
        })
    return {"generated_at": _iso(now), "since": min((p["since"] for p in players if p["since"]), default=None),
            "enough": ENOUGH["golden"], "players": players}
