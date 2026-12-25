"""Figures of the "Automation" section of the admin page (/admin/game/automation): who may play with an auto-clicker or a
script, why it looks so, and where the snowflakes of each player come from. Read only, and only clues: a very good player
can look like a tool. The figures are recorded by app/events/habits.py."""

from datetime import datetime, timedelta
from statistics import median

from app.admin.game import _iso, _players
from app.database import safe_rows, utc_now
from app.events import christmas as game
from app.events.habits import SUMS
from app.i18n import tr

SOURCES = ("alone", "bear", "clicks", "golden", "gifts", "bonus")
# Catches needed before judging how fast they are
ENOUGH = {"golden": 20, "gift": 12}
QUICK_MS, QUICK_ALL_MS = 800, 700  # half of the catches under the first is rare; nine in ten under the second is hardly possible by hand
STEADY = 0.3                        # (slowest - quickest, extremes left out) / median: under it, always the same delay
STREAK_GAP = timedelta(minutes=25)  # without a golden snowflake for longer, the page was closed: the streak stops
ENOUGH_BATCHES = 40
# Clicking without a pause, in the snapshots of every 10 minutes (known since the start of the event)
PAUSE_CPS = 0.5
MAX_CATCHES_SHOWN = 300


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


def _speed(rows: list[tuple], kind: str) -> dict:
    """How the player catches this kind: shown with the page open, caught, and the time taken (ms)."""
    mine = [r for r in rows if r[1] == kind]
    times = sorted(r[4] if r[4] is not None else r[3] for r in mine if r[2] != "missed")
    out = {"shown": len(mine), "caught": len(times), "median": None, "quick": None, "slow": None}
    if times:
        out.update(median=median(times), quick=times[int((len(times) - 1) * 0.1)], slow=times[int((len(times) - 1) * 0.9)])
    return out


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


def _signs(sums: dict, rows: list[tuple], golden: dict, gift: dict, streak: dict, clicking: dict | None, lang: str) -> list[dict]:
    """What makes this player look like a tool: [{weight, text}]. 3: hardly possible by hand, 2: rare, 1: a detail."""
    out = []

    def sign(weight: int, fr: str, en: str, **values) -> None:
        out.append({"weight": weight, "text": tr(fr, en, lang, **values)})

    scripted = sum(1 for r in rows if r[2] == "script")
    if sums["fake"] >= 20 or scripted >= 3:
        sign(3, "Clics faits par un script dans la page : {n} clics, {c} flocons ou cadeaux", "Clicks made by a script in the page: {n} clicks, {c} snowflakes or gifts", n=int(sums["fake"]), c=scripted)
    # The page always tells how it caught: nothing told is a request sent without it, or a page not updated yet
    updated = next((i for i, r in enumerate(rows) if r[2] in ("hand", "key", "script")), None)
    bare = sum(1 for r in rows[updated:] if r[2] == "bare") if updated is not None else sum(1 for r in rows if r[2] == "bare")
    if bare >= 5:
        sign(2 if updated is None else 3, "{n} prises envoyées sans passer par la page du jeu (ou page pas encore mise à jour)", "{n} catches sent without the game page (or a page not updated yet)", n=bare)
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
        sign(3 if streak["seconds"] >= 14 * 3600 else 2, "{n} flocons dorés d’affilée sans un raté, pendant {t}", "{n} golden snowflakes in a row without a miss, for {t}", n=streak["count"], t=_time(streak["seconds"]))
    elif golden["shown"] >= 60 and golden["caught"] >= 0.95 * golden["shown"]:
        sign(1, "{n} flocons dorés pris sur {m}", "{n} golden snowflakes caught out of {m}", n=golden["caught"], m=golden["shown"])
    if sums["batches"] >= ENOUGH_BATCHES:
        share = sums["regular"] / sums["batches"]
        if share >= 0.5:
            sign(3 if share >= 0.8 else 2, "Clics réguliers comme une horloge {p} % du temps ({c} par seconde)", "Clicks as regular as a clock {p}% of the time ({c} a second)",
                 p=round(share * 100), c=_number(1000 * sums["batches"] / sums["pace"], lang) if sums["pace"] else "?")
    if sums["clicks"] >= 1000:
        if sums["keyed"] >= 0.5 * sums["clicks"]:
            sign(1, "{p} % des clics au clavier : sans doute une touche maintenue", "{p}% of the clicks with the keyboard: probably a key held down", p=round(100 * sums["keyed"] / sums["clicks"]))
        if sums["still"] >= 0.99 * sums["clicks"]:
            sign(1, "Clique toujours exactement au même endroit", "Always clicks on the exact same spot")
    if clicking and clicking["seconds"] >= 3 * 3600:
        hours = clicking["seconds"] / 3600
        sign(3 if hours >= 10 else 2 if hours >= 6 else 1, "A cliqué {t} sans pause de 10 min, à {c} clics par seconde", "Clicked for {t} without a 10 min pause, at {c} clicks a second",
             t=_time(clicking["seconds"]), c=_number(clicking["cps"], lang))
    return sorted(out, key=lambda s: -s["weight"])


def _level(signs: list[dict], measured: bool) -> str:
    """likely, look, fine, or wait (not enough figures yet)."""
    if any(s["weight"] >= 3 for s in signs) or sum(s["weight"] for s in signs) >= 4:
        return "likely"
    return "look" if signs else "fine" if measured else "wait"


def compute_automation(lang: str) -> dict:
    now = utc_now()
    habits = {int(user_id): (since, dict(zip(SUMS, map(float, sums)))) for user_id, since, *sums in
              safe_rows(f"SELECT user_id, since, {', '.join(SUMS)} FROM event_habits WHERE event_key = %s", (game.KEY,))}
    catches, clicking = _catches(), _clicking()
    players = []
    for p in _players(now, game.status(now) == "open"):
        user_id = int(p["id"])
        since, sums = habits.get(user_id, (None, dict.fromkeys(SUMS, 0.0)))
        rows = catches.get(user_id, [])
        golden, gift, streak = _speed(rows, "golden"), _speed(rows, "gift"), _streak(rows)
        signs = _signs(sums, rows, golden, gift, streak, clicking.get(user_id), lang)
        measured = golden["caught"] >= ENOUGH["golden"] or sums["batches"] >= ENOUGH_BATCHES
        made = {s: sums[f"made_{s}"] for s in SOURCES}
        players.append({
            **{k: p[k] for k in ("id", "name", "avatar", "rank", "total", "rate", "online", "duos")},
            "bought": sum(p["levels"].values()), "level": _level(signs, measured), "signs": signs, "since": _iso(since), "play": sums["play"],
            "golden": golden, "gift": gift, "streak": streak, "clicking": clicking.get(user_id),
            "clicks": sums["clicks"], "batches": sums["batches"], "regular": sums["regular"], "still": sums["still"], "keyed": sums["keyed"], "fake": sums["fake"],
            "cps": 1000 * sums["batches"] / sums["pace"] if sums["pace"] else None,
            "made": made, "made_total": sum(made.values()),
            "catches": [{"at": _iso(at), "kind": kind, "how": how, "ms": page if page is not None else server}
                        for at, kind, how, server, page in rows[-MAX_CATCHES_SHOWN:]],
        })
    return {"generated_at": _iso(now), "since": min((p["since"] for p in players if p["since"]), default=None),
            "enough": ENOUGH["golden"], "players": players}
