"""The "mechanical elves" of the Christmas game: players the admin of the game marks one by one (migration 0010), never
the site by itself. Nothing changes for them during the event and nobody is told. Once it is over, the ranking puts them
after the others (christmas._RANKED), among themselves, and they get the badge "elf" (christmas.award)."""

from app.database import db, safe_rows
from app.events import christmas as game


def marked() -> set[int]:
    return {int(row[0]) for row in safe_rows("SELECT user_id FROM event_marks WHERE event_key = %s", (game.KEY,))}


def mark(user_id: int, on: bool) -> bool:
    """Mark a player, or take the mark back. False: they never played."""
    if not on:
        db.execute_sql("DELETE FROM event_marks WHERE event_key = %s AND user_id = %s", (game.KEY, user_id))
        return True
    if not db.execute_sql("SELECT 1 FROM event_players WHERE event_key = %s AND user_id = %s", (game.KEY, user_id)).fetchone():
        return False
    db.execute_sql("INSERT INTO event_marks (event_key, user_id) VALUES (%s, %s) ON CONFLICT DO NOTHING", (game.KEY, user_id))
    return True


def handed() -> bool:
    """The badges of the event were handed out."""
    return bool(safe_rows("SELECT 1 FROM event_badges WHERE event_key = %s LIMIT 1", (game.KEY,)))


def view() -> dict:
    """What the admin page shows. stale: the marks changed since the badges were handed out."""
    marks, given = marked(), handed()
    ranked = {int(r[0]) for r in safe_rows("SELECT user_id FROM event_badges WHERE event_key = %s AND badge = 'participant'", (game.KEY,))} if given else set()
    elves = {int(r[0]) for r in safe_rows("SELECT user_id FROM event_badges WHERE event_key = %s AND badge = 'elf'", (game.KEY,))} if given else set()
    return {"marked": sorted(map(str, marks)), "over": game.settled(), "handed": given, "stale": bool(ranked & marks or elves - marks),
            "end": game.end().isoformat() + "Z"}
