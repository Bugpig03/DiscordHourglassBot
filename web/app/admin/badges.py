"""Admin page of the Christmas game, "Badges" section: who gets which badge and why, before and after they are handed out."""

from app.database import safe_rows
from app.events import christmas as game
from app.events.badges import ORDER, _badge, _short
from app.i18n import tr


def _rule(badge: str, lang: str) -> str:
    """Who earns this badge (christmas.badge_plan)."""
    least = game.PARTICIPANT_MIN
    if badge.startswith("top"):
        return tr("Place n° {n} du classement final, sans compter le créateur du jeu ni les méchants lutins.", "Place #{n} of the final ranking, without the creator of the game and the naughty elves.", lang, n=badge[3:])
    if badge.startswith("together"):
        return tr("Objectif commun, palier {n} atteint : chaque joueur à {m} flocons ou plus.", "Shared goal, step {n} reached: every player with {m} snowflakes or more.", lang,
                  n=badge[8:] or 1, m=least)
    return {
        "honey": tr("Meilleur score à la ruée vers le miel, créateur du jeu et méchants lutins exclus.", "Best score at the honey rush, without the creator of the game and the naughty elves.", lang),
        "sled": tr("Meilleur score à la luge du Nouvel An, créateur du jeu et méchants lutins exclus.", "Best score at the New Year sled, without the creator of the game and the naughty elves.", lang),
        "participant": tr("{m} flocons ou plus, sans jamais avoir été marqué méchant lutin.", "{m} snowflakes or more, and never marked as a naughty elf.", lang, m=least),
        "pact": tr("N’existe plus : remplacé par « Participant Mécanique ».", "No longer exists: replaced by “Mechanical participant”.", lang),
        "elf": tr("{m} flocons ou plus, et marqué méchant lutin un jour : toujours méchant, repenti ou pardonné. Remplace « Participant Neige ».", "{m} snowflakes or more, and marked as a naughty elf one day: still naughty, reformed or forgiven. Replaces “Participant Snow”.", lang, m=least),
    }[badge]


def compute_badges(lang: str) -> dict:
    """state of each badge of a player: have (on their profile), add (the next distribution gives it), remove (it takes it back)."""
    plan = game.badge_plan()
    planned = {(row[0], row[1]): row[3] for row in plan["rows"]}
    given = {(int(r[0]), r[1]): r[2] for r in safe_rows("SELECT user_id, badge, total FROM event_badges WHERE event_key = %s", (game.KEY,))}
    at = safe_rows("SELECT MAX(awarded_at) FROM event_badges WHERE event_key = %s", (game.KEY,))
    names = {int(r[0]): (r[1] or str(r[0]), r[2]) for r in safe_rows(
        "SELECT k.user_id, " + game.NAME + " FROM event_players k " + game.JOIN_NAMES + " WHERE k.event_key = %s", (game.KEY,))}
    state = {key: "have" if key in planned and key in given else "add" if key in planned else "remove" for key in {**planned, **given}}
    badges, held = [], {}
    place = {p["id"]: n for n, p in enumerate(plan["players"])}
    for badge in ORDER:
        who = sorted((u for u, b in state if b == badge), key=lambda u: place.get(u, len(place)))
        if not who:
            continue
        look = _badge(game.KEY, badge, 0, lang)
        badges.append({"key": badge, "name": look["tier_label"], "icon": look["icon"], "color": look["color"], "rule": _rule(badge, lang),
                       "players": [{"id": str(u), "state": state[u, badge]} for u in who]})
        for u in who:
            held.setdefault(u, []).append({"key": badge, "state": state[u, badge]})
    forgiven = {int(r[0]) for r in safe_rows("SELECT user_id FROM event_marks WHERE event_key = %s AND forgiven_at IS NOT NULL", (game.KEY,))}
    players = [{"id": str(p["id"]), "name": names.get(p["id"], (str(p["id"]), None))[0], "avatar": names.get(p["id"], (None, None))[1], "score": _short(p["score"], lang),
                "place": p["own"] if p["elf"] else None if p["owner"] else p["place"], "elf": p["elf"], "pact": p["pact"], "forgiven": p["id"] in forgiven, "owner": p["owner"], "badges": held.get(p["id"], [])} for p in plan["players"]]
    count = lambda *kinds: sum(1 for s in state.values() if s in kinds)  # noqa: E731
    return {"over": game.settled(), "end": game.end().isoformat() + "Z", "handed": bool(given), "at": at[0][0].isoformat() + "Z" if at and at[0][0] else None,
            "least": game.PARTICIPANT_MIN, "total": count("have", "add"), "add": count("add"), "remove": count("remove"), "winners": len({u for u, _b in planned}),
            "badges": badges, "players": players}
