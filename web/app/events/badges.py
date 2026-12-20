"""Event badges (category "Events"): handed out at the end of an event and kept for good (table event_badges).

They show next to the badge families: in the Badges tab of the profile, in the showcase (they can be pinned),
on the member card of the bot and in the hover cards. Same shape as the family badges (gamification), so the
showcase, the cards and the customization page use them as they are.
"""

from markupsafe import Markup

from app.database import safe_rows
from app.i18n import tr
from app.profile.gamification import TIERS

TIER_OF = {t[0]: t for t in TIERS}
# Participant: platinum (icy teal); top 1: mythic, 2-3: legend, 4-5: diamond
RARITY = {"participant": ("platinum", 4), "top1": ("mythic", 7), "top2": ("legend", 6), "top3": ("legend", 6),
          "top4": ("diamond", 5), "top5": ("diamond", 5)}
ORDER = ["top1", "top2", "top3", "top4", "top5", "participant"]

# 3 x 5 digits drawn in the middle of the snowflake of the top 5 badges
DIGITS = {
    1: [".#.", "##.", ".#.", ".#.", "###"],
    2: ["##.", "..#", ".#.", "#..", "###"],
    3: ["##.", "..#", ".#.", "..#", "##."],
    4: ["#.#", "#.#", "###", "..#", "..#"],
    5: ["###", "#..", "##.", "..#", "##."],
}


def _flake_cells() -> set[tuple[int, int]]:
    """A 13 x 13 pixel snowflake: the six arms and a small branch on each."""
    cells = set()
    for i in range(13):
        cells |= {(6, i), (i, 6), (i, i), (i, 12 - i)}
    for x, y in [(4, 1), (8, 1), (4, 11), (8, 11), (1, 4), (1, 8), (11, 4), (11, 8)]:
        cells.add((x, y))
    return cells


FLAKE = _flake_cells()


def badge_icon(place: int | None = None, size: int = 24) -> Markup:
    """The snowflake of the event badges, with the place (1 to 5) in its middle for the top 5."""
    cells = set(FLAKE)
    extra = ""
    if place in DIGITS:
        cells -= {(x, y) for x in range(4, 9) for y in range(3, 10)}
        digit = "".join(f"M{5 + c} {4 + r}h1v1h-1z" for r, row in enumerate(DIGITS[place]) for c, ch in enumerate(row) if ch == "#")
        extra = f'<path d="M4 3h5v7h-5z" fill="#0b0b13" fill-opacity="0.85"/><path d="{digit}" fill="#ffffff"/>'
    flake = "".join(f"M{x} {y}h1v1h-1z" for x, y in sorted(cells))
    return Markup(f'<svg width="{size}" height="{size}" aria-hidden="true" viewBox="0 0 13 13" fill="currentColor" '
                  f'shape-rendering="crispEdges"><path d="{flake}"/>{extra}</svg>')


def _badge(event_key: str, badge: str, total: float | None, lang: str) -> dict:
    rarity, tier = RARITY[badge]
    _key, label_fr, label_en, color = TIER_OF[rarity]
    place = int(badge[3:]) if badge.startswith("top") else None
    flakes = f"{int(total or 0):,}".replace(",", "\u202f")
    if place:
        label = tr("Top {n}", "Top {n}", lang, n=place)
        description = tr("Le sablier enneigé : {n}e place du classement avec {flakes} flocons.",
                         "The snowy hourglass: #{n} of the ranking with {flakes} snowflakes.", lang, n=place, flakes=flakes)
    else:
        label = tr("Participant", "Participant", lang)
        description = tr("Le sablier enneigé : a participé à l’événement ({flakes} flocons).",
                         "The snowy hourglass: took part in the event ({flakes} snowflakes).", lang, flakes=flakes)
    return {
        "id": f"{event_key}_{badge}" if place else event_key,
        "name": tr("Le sablier enneigé", "The snowy hourglass", lang),
        "description": description,
        "icon": str(badge_icon(place)),
        "pixel": "snowflake",
        "tier": tier,
        "tier_key": rarity,
        "tier_label": label,
        "color": color,
        "rarity": rarity,
        "unlocked": True,
        "event": True,
        "url": "/sablier-enneige",  # app/routes/event.py (also used outside a request: bot cards)
    }


def event_badges(user_id: int, lang: str = "fr") -> list[dict]:
    """The member's event badges, best first (top 5 places, then participation)."""
    rows = safe_rows("SELECT event_key, badge, total FROM event_badges WHERE user_id = %s", (int(user_id),))
    rows = [r for r in rows if r[1] in RARITY]
    rows.sort(key=lambda r: ORDER.index(r[1]))
    return [_badge(r[0], r[1], r[2], lang) for r in rows]
