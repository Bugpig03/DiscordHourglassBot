"""The "mechanical elves" of the Christmas game: players the admin of the game marks one by one (migration 0010), never
the site by itself, because a script caught or bought for them.

From the mark on (christmas._load, christmas._RANKED) they are ranked apart, and their golden snowflakes and gifts only
hold coal. Their village makes nothing until they close the letter from Santa (christmas.FROZEN). That letter offers them a pact with Santa (migration 0012), as long as the event runs: he takes a share of
their snowflakes, their production goes down until the end (christmas.PACTS), and they are back in the ranking, off the
podium. The admin can then forgive them (migration 0020): a nice elf like the others, podium and badges included. Who
starts again after signing is set apart for good. A mark taken back gives everything back.
Every other player gets a letter too: congratulations, and a bonus for a day from its opening (christmas.NICE_BONUS).
event_mark_log keeps their figures at every step, to compare how they played before and after the letter."""

from datetime import timedelta

from app.database import db, safe_rows, utc_now
from app.events import christmas as game

# Catches and purchases made by a script, from which a player marked before the pact gets the level 2, then 3
OLD_LEVELS = (100, 300)
MALUS_MAX = 95


def states() -> dict[int, str]:
    """State of every marked player: old (their letter has not gone out yet: set apart at the end only), naughty, signed, forgiven or broken."""
    return {int(r[0]): game.mark_state(*r[1:]) for r in safe_rows(
        "SELECT user_id, level, signed_at, broken_at, forgiven_at FROM event_marks WHERE event_key = %s", (game.KEY,))}


def marked() -> set[int]:
    """The players set apart at the end."""
    return {user_id for user_id, state in states().items() if state not in ("signed", "forgiven")}


def _scripted(user_id: int, since=None) -> int:
    """Catches and purchases made by a script (since this moment)."""
    total = 0
    for table in ("event_catches", "event_buys"):
        total += int(db.execute_sql(f"SELECT COUNT(*) FROM {table} WHERE event_key = %s AND user_id = %s AND how = 'script' "
                                    "AND (%s::timestamp IS NULL OR at > %s::timestamp)", (game.KEY, user_id, since, since)).fetchone()[0])
    return total


def _row(user_id: int):
    return db.execute_sql("SELECT level, signed_at, broken_at, taken, taken_flakes, read_at, frozen_at, frozen, malus, forgiven_at FROM event_marks WHERE event_key = %s AND user_id = %s",
                          (game.KEY, user_id)).fetchone()


def _open_game(user_id: int) -> dict | None:
    """Their game, locked and brought to now (to the end once it is over). None: they never played."""
    if not db.execute_sql("SELECT 1 FROM event_players WHERE event_key = %s AND user_id = %s FOR UPDATE", (game.KEY, user_id)).fetchone():
        return None
    return game._load(user_id, min(utc_now(), game.end()), lock=True)


def _note(user_id: int, step: str) -> None:
    """Their figures right now, before this step changes them."""
    db.execute_sql(game._RANKED + "INSERT INTO event_mark_log (event_key, user_id, at, step, total, per_second, place, play, clicks) "
                   "SELECT %(k)s, p.user_id, %(now)s, %(step)s, COALESCE(k.score, 0), COALESCE(k.per_second, 0), CASE WHEN NOT k.elf AND NOT k.owner THEN k.place END, "
                   "COALESCE(h.play, 0), COALESCE(h.clicks, 0) FROM event_players p LEFT JOIN ranked k ON k.user_id = p.user_id "
                   "LEFT JOIN event_habits h ON h.event_key = p.event_key AND h.user_id = p.user_id WHERE p.event_key = %(k)s AND p.user_id = %(u)s",
                   {**game._params(u=user_id, step=step), "now": utc_now()})


def _thaw(row, now) -> float:
    """Seconds their village stood still in all."""
    return float(row[7]) + (max(0.0, (now - row[6]).total_seconds()) if row[6] else 0.0)


def mark(user_id: int, level: int) -> bool:
    """Mark a player (level: 1 to 3), change their level before they sign, or take the mark back (0), with what Santa took.
    False: they never played, or they already signed. Before the letters go out, the level is only kept (planned): nothing
    changes for the player until tell_old()."""
    if level and level not in game.PACTS:
        return False
    with db.atomic():
        played = _open_game(user_id)
        if not played:
            return False
        row = _row(user_id)
        if not level:
            if row and row[0]:
                _note(user_id, "removed")
            if row and (row[1] or game.PACT in played["upgrades"] or row[7]):
                played["upgrades"].pop(game.PACT, None)
                now = min(utc_now(), game.end())
                feast = max(row[6] or now, game.party_at())  # with the bonuses of the New Year and of the clean treasures
                more = (game.PARTY_BONUS + game.SHINE_BONUS * game.shine_mean(played["shine"], feast, now)) * max(0.0, (now - feast).total_seconds())
                more += game.BELL_BONUS * game.bells_mean(played["bells"], row[6] or now, now) * max(0.0, (now - (row[6] or now)).total_seconds())
                more += game.EVE_BONUS * max(0.0, (now - max(row[6] or now, game.eve_at())).total_seconds())
                missed = game.rates(played["upgrades"])[1] * (_thaw(row, now) + more)
                played["total"] += float(row[3]) + missed
                played["flakes"] += float(row[4]) + missed
                game._save(user_id, played)
            # Not a naughty elf after all: the congratulations wait for them, with the whole bonus
            if row:
                db.execute_sql("UPDATE event_players SET nice_until = NULL WHERE event_key = %s AND user_id = %s", (game.KEY, user_id))
            db.execute_sql("DELETE FROM event_marks WHERE event_key = %s AND user_id = %s", (game.KEY, user_id))
            return True
        if row and row[1]:
            return False
        if not game.letters_out() and not (row and row[0]):
            db.execute_sql("INSERT INTO event_marks (event_key, user_id, planned) VALUES (%s, %s, %s) "
                           "ON CONFLICT (event_key, user_id) DO UPDATE SET planned = EXCLUDED.planned", (game.KEY, user_id, level))
            return True
        new = (not row or not row[0]) and game.status() == "open"
        _note(user_id, "level" if row and row[0] else "marked")
        if new:
            played["upgrades"][game.PACT] = game.FROZEN
            if played["nice_until"]:  # no more bonus either
                played["nice_until"] = min(played["nice_until"], utc_now())
            played["honey_x"], played["sled_until"] = 0.0, None
            game._save(user_id, played)
        db.execute_sql("INSERT INTO event_marks (event_key, user_id, level, seen, frozen_at) VALUES (%s, %s, %s, %s, %s) "
                       "ON CONFLICT (event_key, user_id) DO UPDATE SET level = EXCLUDED.level, seen = EXCLUDED.seen, malus = NULL, "
                       "frozen_at = COALESCE(event_marks.frozen_at, EXCLUDED.frozen_at)",
                       (game.KEY, user_id, level, _scripted(user_id), utc_now() if new else None))
    return True


def tell_old() -> int:
    """The letters go out: the players marked before get theirs, and their village stands still until they read it. Their
    level is the planned one, else it comes from what a script did for them; the admin can change it. Every worker runs it: the lock on
    the game lets one do it. Players told."""
    if game.status() != "open" or not game.letters_out():
        return 0
    told = 0
    for user_id, planned in db.execute_sql("SELECT user_id, planned FROM event_marks WHERE event_key = %s AND level IS NULL", (game.KEY,)).fetchall():
        with db.atomic():
            row = _row(user_id) if _open_game(user_id) else None
            if row and not row[0]:
                seen = _scripted(user_id)
                told += mark(user_id, planned or (3 if seen >= OLD_LEVELS[1] else 2 if seen >= OLD_LEVELS[0] else 1))
    return told


def read(user_id: int) -> bool:
    """They closed the letter: the village starts again. Closing it once more changes nothing. The congratulations: opened,
    the bonus starts, once."""
    if game.status() != "open":
        return False
    with db.atomic():
        played = _open_game(user_id)
        row = _row(user_id) if played else None
        if played and not row and played["letter"]:
            if not played["nice_until"]:
                played["nice_until"] = utc_now() + timedelta(hours=game.NICE_HOURS)
                game._save(user_id, played)
            return True
        if not row or not row[0]:
            return False
        if not row[5]:
            _note(user_id, "read")
            _start_again(user_id, played, row)
            game._save(user_id, played)
    return True


def _start_again(user_id: int, played: dict, row) -> None:
    if row[1]:
        played["upgrades"][game.PACT] = game.terms(row[0], row[8])[1]
    else:
        played["upgrades"].pop(game.PACT, None)
    now = utc_now()
    db.execute_sql("UPDATE event_marks SET read_at = COALESCE(read_at, %s), frozen = %s, frozen_at = NULL WHERE event_key = %s AND user_id = %s",
                   (now, _thaw(row, now), game.KEY, user_id))


def sign(user_id: int) -> str | None:
    """The player signs the pact. None: done, else why not: closed / none (nothing to sign, or already signed)."""
    if game.status() != "open":
        return "closed"
    with db.atomic():
        played = _open_game(user_id)
        row = _row(user_id) if played else None
        if not row or not row[0] or row[1]:
            return "none"
        if not row[5]:
            _note(user_id, "read")
            _start_again(user_id, played, row)
        _note(user_id, "signed")
        take, malus = game.terms(row[0], row[8])
        total, flakes = played["total"] * take / 100, played["flakes"] * take / 100
        played["total"] -= total
        played["flakes"] -= flakes
        played["upgrades"][game.PACT] = malus  # game.rates() takes it off everything the village makes
        game._save(user_id, played)
        db.execute_sql("UPDATE event_marks SET signed_at = %s, taken = %s, taken_flakes = %s WHERE event_key = %s AND user_id = %s",
                       (utc_now(), total, flakes, game.KEY, user_id))
    return None


def set_malus(user_id: int, malus: int) -> bool:
    """Another production cut for this player (percent), from now on: at once when they signed, else in what the letter offers."""
    if not 0 <= malus <= MALUS_MAX or game.status() != "open":
        return False
    with db.atomic():
        played = _open_game(user_id)  # what was made until now keeps the cut it was made with
        row = _row(user_id) if played else None
        if not row or not row[0] or row[9]:
            return False
        if game.terms(row[0], row[8])[1] == malus:
            return True
        _note(user_id, "malus")
        if row[1] and played["upgrades"].get(game.PACT) != game.FROZEN:
            played["upgrades"][game.PACT] = malus
            game._save(user_id, played)
        db.execute_sql("UPDATE event_marks SET malus = %s WHERE event_key = %s AND user_id = %s", (malus, game.KEY, user_id))
    return True


def forgive(user_id: int, yes: bool = True) -> bool:
    """Make a player who signed the pact a nice elf like the others: no production cut from now on, the podium, and neither
    the badge of the pact nor the one of the mechanical elves. What Santa took stays taken. yes=False: back to the pact."""
    with db.atomic():
        played = _open_game(user_id)  # what was made until now keeps the cut it was made with
        row = _row(user_id) if played else None
        if not row or not row[1] or row[2] or bool(row[9]) == yes:
            return False
        _note(user_id, "forgiven" if yes else "undone")
        if yes:
            played["upgrades"].pop(game.PACT, None)
        else:
            played["upgrades"][game.PACT] = game.terms(row[0], row[8])[1]
        game._save(user_id, played)
        db.execute_sql("UPDATE event_marks SET forgiven_at = %s WHERE event_key = %s AND user_id = %s", (utc_now() if yes else None, game.KEY, user_id))
    return True


def deny(user_id: int) -> bool:
    """The player says they did not cheat: only shown to the admin of the game."""
    with db.atomic():
        first = db.execute_sql("UPDATE event_marks SET denied_at = %s WHERE event_key = %s AND user_id = %s AND level IS NOT NULL AND denied_at IS NULL",
                               (utc_now(), game.KEY, user_id)).rowcount
        if first:
            _note(user_id, "denied")
    row = _row(user_id)
    return bool(row and row[0])


def break_pact(user_id: int) -> bool:
    """They started again after signing: set apart for good, what Santa took stays taken. Another letter to read first."""
    with db.atomic():
        played = _open_game(user_id)
        row = _row(user_id) if played else None
        if not row or not row[1] or row[2]:
            return False
        _note(user_id, "broken")
        now, live = utc_now(), game.status() == "open"
        if live:
            played["upgrades"][game.PACT] = game.FROZEN
            game._save(user_id, played)
        db.execute_sql("UPDATE event_marks SET broken_at = %s, forgiven_at = NULL, read_at = CASE WHEN %s THEN NULL ELSE read_at END, frozen_at = %s WHERE event_key = %s AND user_id = %s",
                       (now, live, now if live else None, game.KEY, user_id))
    return True


def handed() -> bool:
    """The badges of the event were handed out."""
    return bool(safe_rows("SELECT 1 FROM event_badges WHERE event_key = %s LIMIT 1", (game.KEY,)))


def view() -> dict:
    """What the admin page shows. stale: the marks changed since the badges were handed out."""
    marks, given = marked(), handed()
    has = {name: {int(r[0]) for r in safe_rows("SELECT user_id FROM event_badges WHERE event_key = %s AND badge = %s", (game.KEY, name))} if given else set()
           for name in ("participant", "elf", "pact", "honey", "sled")}
    signed = {user_id for user_id, state in states().items() if state == "signed"}  # they get both badges, the pact and the elf
    stale = given and bool(has["participant"] & marks or has["elf"] - marks - signed or has["pact"] - signed or (signed & has["participant"]) - has["pact"]
                          or {k: {a["user_id"]} for k, a in game.aces().items()} != {k: has[k] for k in ("honey", "sled") if has[k]})
    details = {}
    for user_id, level, planned, seen, at, taken, broken, denied, opened, malus, forgiven in safe_rows(
            "SELECT user_id, level, planned, seen, signed_at, taken, broken_at, denied_at, read_at, malus, forgiven_at FROM event_marks WHERE event_key = %s", (game.KEY,)):
        iso = {name: moment.isoformat() + "Z" if moment else None for name, moment in (("signed", at), ("broken", broken), ("denied", denied), ("read", opened), ("forgiven", forgiven))}
        # again: caught or bought by a script since they signed
        details[str(user_id)] = {"state": game.mark_state(level, at, broken, forgiven), "level": level or planned, "seen": seen, "taken": float(taken), **iso,
                                 **(dict(zip(("take", "malus"), game.terms(level, malus))) if level else {}),
                                 "again": _scripted(int(user_id), at) if at else 0}
    return {"marked": sorted(map(str, marks)), "marks": details, "pacts": [{"level": n, "take": p[0], "malus": p[1]} for n, p in game.PACTS.items()],
            "over": game.settled(), "handed": given, "letters": game.letters_at().isoformat() + "Z", "out": game.letters_out(), "stale": stale, "end": game.end().isoformat() + "Z"}
