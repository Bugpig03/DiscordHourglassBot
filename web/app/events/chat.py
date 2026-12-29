"""Chat of the Christmas event: short plain-text messages of the signed-in members, shown at the bottom of the game.

Pixel emoji: :key: is the sprite of an upgrade the member bought (level 1 at least), :key.N: its variant of tier N
(1 Amethyst, 2 Gold, 3 Diamond, 4 Mythic: levels 25, 50, 75, 100), for the upgrades whose look changes with the tiers.
:flake: is free; :duo_...: comes with a secret duo, :honey_pot: with a game of honey rush, :firework: with one of the New Year sled. The server checks every emoji against the member's game when posting; the page draws them.
Anti-spam: a few seconds between two messages, a cap per minute, the same text not twice in a row.
"""

import json
import re
from datetime import timedelta

from app.database import db, safe_rows, utc_now
from app.events import christmas as game

FREE = ("flake",)
# Upgrades whose sprite takes the tier colors (the others look the same at every level: base emoji only)
TIERED = ("mittens", "snowman", "elf", "sleigh", "fir_tree", "workshop", "north_star", "comet", "sky_hourglass",
          "santa_gloves", "cosmic_hourglass", "winter_heart", "divine_elf", "divine_snowman", "reindeer", "ice_queen", "ice_king")
MAX_CHARS = 200       # text of a message, each emoji counting as one character
MAX_EMOJI = 12
MIN_GAP_SECONDS = 3
MAX_PER_MINUTE = 10
SAME_TEXT_SECONDS = 60
DAYS_AFTER = 7        # the chat stays open this many days after the end of the event, then it can only be read
HISTORY = 60          # messages given when the page opens
EMOJI = re.compile(r":([a-z_]+)(?:\.([1-4]))?:")
# Body of the line written when a player shares a gift: the page tells it in the language of the reader. A member
# cannot post it (control characters are taken out of what they write)
SHARED = "\x01shared"
_CONTROL = re.compile(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2060-\u2069]")


def emoji_of(levels: dict) -> list[dict]:
    """Every pixel emoji of the event, in the shop order, and whether these levels unlocked it."""
    out = [{"code": f":{key}:", "key": key, "tier": 0, "open": True} for key in FREE]
    for u in game.UPGRADES:
        key, level = u[0], int(levels.get(u[0], 0) or 0)
        out.append({"code": f":{key}:", "key": key, "tier": 0, "open": level >= 1})
        if key in TIERED:
            reached = game.tier(level, key)
            out += [{"code": f":{key}.{n}:", "key": key, "tier": n, "open": reached >= n} for n in range(1, 5)]
    found = game.duos_found(levels)
    out += [{"code": f":{d[0]}:", "key": d[0], "tier": 0, "open": d[0] in found} for d in game.DUOS]
    out += [{"code": f":{key}:", "key": key, "tier": 0, "open": bool(levels.get(key))} for key in (game.HONEY_EMOJI, game.RARE_EMOJI)]
    # Shown to nobody before the sled is there
    out.append({"code": f":{game.SLED_EMOJI}:", "key": game.SLED_EMOJI, "tier": 0, "open": bool(levels.get(game.SLED_EMOJI)),
                "hidden": not levels.get(game.SLED_EMOJI) and utc_now() < game.party_at()})
    out.append({"code": f":{game.BELL_EMOJI}:", "key": game.BELL_EMOJI, "tier": 0, "open": bool(levels.get(game.BELL_EMOJI)),
                "hidden": not levels.get(game.BELL_EMOJI) and not game.bells_out()})
    # Only won on 25 December: the list of who does not have it never shows it
    for key in game.TREE_EMOJI:
        out.append({"code": f":{key}:", "key": key, "tier": 0, "open": bool(levels.get(key)), "hidden": not levels.get(key)})
    return out


ALL = frozenset(e["code"] for e in emoji_of({u[0]: game.MAX_LEVEL for u in game.UPGRADES}))


def is_open(now=None) -> bool:
    """Players can write: during the event, and DAYS_AFTER days more."""
    return game.start() <= (now or utc_now()) <= game.end() + timedelta(days=DAYS_AFTER)


def levels_of(user_id: int) -> dict:
    rows = safe_rows("SELECT upgrades FROM event_players WHERE event_key = %s AND user_id = %s", (game.KEY, user_id))
    if not rows:
        return {}
    return rows[0][0] if isinstance(rows[0][0], dict) else json.loads(rows[0][0] or "{}")


def clean(text: str, levels: dict) -> tuple[str, str | None]:
    """(text to keep, None) or ("", error: empty / long / emoji / locked)."""
    text = " ".join(_CONTROL.sub(" ", str(text or "")).split())
    if not text:
        return "", "empty"
    found = EMOJI.findall(text)
    if len(EMOJI.sub("x", text)) > MAX_CHARS:
        return "", "long"
    if len(found) > MAX_EMOJI:
        return "", "emoji"
    # A code that is no emoji of the event (":)" or ":hello:") stays plain text; a real one must be unlocked
    unlocked = {e["code"] for e in emoji_of(levels) if e["open"]}
    for key, n in found:
        code = f":{key}.{n}:" if n else f":{key}:"
        if code in ALL and code not in unlocked:
            return "", "locked"
    return text, None


def post(user_id: int, text: str) -> tuple[dict | None, str | None]:
    """Post a message: (message, None) or (None, error: closed / empty / long / emoji / locked / fast / same)."""
    if not is_open():
        return None, "closed"
    body, error = clean(text, levels_of(user_id))
    if error:
        return None, error
    now = utc_now()
    with db.atomic():
        # One member at a time: two quick posts of the same member cannot both pass the checks
        db.execute_sql("SELECT pg_advisory_xact_lock(%s)", (int(user_id) % (2 ** 62),))
        recent = db.execute_sql(
            "SELECT created_at, body FROM event_chat WHERE event_key = %s AND user_id = %s AND created_at >= %s "
            "ORDER BY id DESC", (game.KEY, user_id, now - timedelta(seconds=max(60, SAME_TEXT_SECONDS)))).fetchall()
        if recent and (now - recent[0][0]).total_seconds() < MIN_GAP_SECONDS:
            return None, "fast"
        if sum(1 for r in recent if (now - r[0]).total_seconds() < 60) >= MAX_PER_MINUTE:
            return None, "fast"
        if recent and recent[0][1] == body and (now - recent[0][0]).total_seconds() < SAME_TEXT_SECONDS:
            return None, "same"
        new_id = db.execute_sql("INSERT INTO event_chat (event_key, user_id, body, created_at) VALUES (%s, %s, %s, %s) RETURNING id",
                                (game.KEY, user_id, body, now)).fetchone()[0]
    return next((m for m in messages(user_id, after=new_id - 1)["messages"] if m["id"] == new_id), None), None


def say_shared(user_id: int, now) -> None:
    db.execute_sql("INSERT INTO event_chat (event_key, user_id, body, created_at) VALUES (%s, %s, %s, %s)", (game.KEY, user_id, SHARED, now))


def messages(user_id: int | None, after: int = 0) -> dict:
    """Messages after this id (the last HISTORY when 0), oldest first, and the ids removed lately (so the open pages
    take them away)."""
    params = {"k": game.KEY, "after": max(0, int(after or 0)), "n": HISTORY}
    rows = safe_rows(
        "SELECT * FROM (SELECT c.id, c.user_id, COALESCE(u.username, a.username, ''), COALESCE(u.avatar, a.avatar), c.body, c.created_at, "
        "u.user_id IS NOT NULL FROM event_chat c LEFT JOIN users u ON u.user_id = c.user_id "
        "LEFT JOIN web_accounts a ON a.user_id = c.user_id WHERE c.event_key = %(k)s AND c.deleted_at IS NULL AND c.id > %(after)s "
        "ORDER BY c.id DESC LIMIT %(n)s) m ORDER BY 1", params)
    removed = safe_rows("SELECT id FROM event_chat WHERE event_key = %s AND deleted_at >= %s",
                        (game.KEY, utc_now() - timedelta(minutes=10)))
    return {"messages": [{"id": int(r[0]), "user_id": str(r[1]), "name": r[2] or str(r[1]), "avatar": r[3],
                          "body": "" if r[4] == SHARED else r[4], "shared": r[4] == SHARED,
                          "at": r[5].isoformat() + "Z", "profile": bool(r[6]), "mine": bool(user_id and int(r[1]) == int(user_id))} for r in rows],
            "removed": [int(r[0]) for r in removed]}


def delete(message_id: int, user_id: int, admin: bool) -> bool:
    """Remove a message: its author or an admin. True when it was removed."""
    cur = db.execute_sql(
        "UPDATE event_chat SET deleted_at = %s, deleted_by = %s WHERE id = %s AND event_key = %s AND deleted_at IS NULL"
        + ("" if admin else " AND user_id = %s"),
        (utc_now(), user_id, int(message_id), game.KEY) + (() if admin else (user_id,)))
    return cur.rowcount > 0
