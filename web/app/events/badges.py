"""Event badges (category "Events"): handed out at the end of an event and kept for good (table event_badges).

They show next to the badge families: in the Badges tab of the profile, in the showcase (they can be pinned),
on the member card of the bot and in the hover cards. Same shape as the family badges (gamification), so the
showcase, the cards and the customization page use them as they are.
"""

import json

from markupsafe import Markup

from app.database import safe_rows
from app.i18n import tr
from app.profile.gamification import TIERS

TIER_OF = {t[0]: t for t in TIERS}
# Participant: platinum (icy teal); top 1: mythic, 2-3: legend, 4-5: diamond, 6-10: platinum
RARITY = {"participant": ("platinum", 4), "top1": ("mythic", 7), "top2": ("legend", 6), "top3": ("legend", 6),
          "top4": ("diamond", 5), "top5": ("diamond", 5), **{f"top{n}": ("platinum", 4) for n in range(6, 11)}, "together": ("legend", 6), "together2": ("mythic", 7), "together3": ("mythic", 7), "together4": ("mythic", 7), "elf": ("bronze", 1), "pact": ("silver", 2)}
ORDER = [*(f"top{n}" for n in range(1, 11)), "together4", "together3", "together2", "together", "participant", "pact", "elf"]

# 3 x 5 digits (10: 5 x 5) drawn in the middle of the snowflake of the top 10 badges
DIGITS = {
    1: [".#.", "##.", ".#.", ".#.", "###"],
    2: ["##.", "..#", ".#.", "#..", "###"],
    3: ["##.", "..#", ".#.", "..#", "##."],
    4: ["#.#", "#.#", "###", "..#", "..#"],
    5: ["###", "#..", "##.", "..#", "##."],
    6: [".##", "#..", "###", "#.#", "###"],
    7: ["###", "..#", ".#.", ".#.", ".#."],
    8: ["###", "#.#", "###", "#.#", "###"],
    9: ["###", "#.#", "###", "..#", "##."],
    10: ["#.###", "#.#.#", "#.#.#", "#.#.#", "#.###"],
}

# 7 x 7 star in the middle of the snowflake: second step of the shared goal
STAR = ["...#...", "...#...", "#######", ".#####.", "..###..", ".##.##.", ".#...#."]
# 7 x 7 crown: its third step
CROWN = [".......", "#..#..#", "##.#.##", "#######", "#######", ".......", "#######"]
# 7 x 7 hourglass: its fourth step, and the cells of its sand
GLASS = ["#######", ".#...#.", "..#.#..", "...#...", "..#.#..", ".#...#.", "#######"]
SAND = "M5 4h3v1h-3zM6 5h1v1h-1zM6 7h1v1h-1zM5 8h3v1h-3z"
# 7 x 7 cogwheel: the mechanical elves
PEN = [".....##", "....###", "...###.", "..###..", ".###...", "###....", "##....."]
COG = [".#.#.#.", "#######", ".#...#.", "##...##", ".#...#.", "#######", ".#.#.#."]


def _flake_cells() -> set[tuple[int, int]]:
    """A 13 x 13 pixel snowflake: the six arms and a small branch on each."""
    cells = set()
    for i in range(13):
        cells |= {(6, i), (i, 6), (i, i), (i, 12 - i)}
    for x, y in [(4, 1), (8, 1), (4, 11), (8, 11), (1, 4), (1, 8), (11, 4), (11, 8)]:
        cells.add((x, y))
    return cells


FLAKE = _flake_cells()


_FACE = {"g": "#2fae62", "d": "#1f7a45", "r": "#e5483a", "e": "#8f2a22", "s": "#f2c39b", "k": "#1b1b24", "w": "#f4f8ff", "p": "#ff9fb0", "y": "#f5c542", "b": "#4a90e2"}
NICE = ["......ww.", ".....gww.", "...ggggg.", "..gggggg.", ".wwwwwww.", "sskssskss", ".psssssp.", ".sskkkss.", "..sssss.."]
NAUGHTY = [".r.....r.", ".rr...rr.", ".rrrrrrr.", ".eeeeeee.", ".kssssks.", "ssksskkss", ".sksssks.", ".sskkkss.", "..ksssk.."]
REFORMED = ["..yyyyy..", "r.......r", "rrbbbbbrr", ".bbbbbbb.", ".wwwwwww.", "sskssskss", ".psssssp.", ".sskkkss.", "..sssss.."]


# The snowman of the village (its sprite in event_christmas.js)
_SNOW = {"K": "#1b1b24", "R": "#e5483a", "r": "#a8322a", "W": "#f4f8ff", "w": "#c9dcf2", "O": "#f97316"}
SNOWMAN = ["...KKKKK...", "...KKKKK...", "..RRRRRRR..", "...WWWWW...", "..WWKWKWW..", "..WWWOOWW..", "..WWWWWWW..",
           ".RRRRRRRRr.", "..WWWrWWW..", ".WWWWKWWWW.", "WWWWWWWWWWW", "WWWWWKWWWWW", ".WWWWWWWWW.", "..wwwwwww.."]


def _pixels(rows: list[str], colors: dict[str, str], size: int) -> Markup:
    rects = "".join(f'<rect x="{x}" y="{y}" width="1" height="1" fill="{colors[c]}"/>' for y, row in enumerate(rows) for x, c in enumerate(row) if c != ".")
    return Markup(f'<svg width="{size}" height="{size}" viewBox="0 0 {len(rows[0])} {len(rows)}" shape-rendering="crispEdges" aria-hidden="true">{rects}</svg>')


# The small games of the event (their sprites in event_christmas.js)
_GAME = {"W": "#f4f8ff", "w": "#c9dcf2", "Y": "#f5c542", "b": "#a8683c", "B": "#7a4a2a", "L": "#6fb6ff", "R": "#e5483a", "r": "#a8322a", "G": "#2fae62", "g": "#1f7a45", "S": "#f2c39b", "K": "#1b1b24"}
SMALL_GAMES = {
    "honey": [".WWWWWWWW.", ".wYYYYYYw.", "..YbbbbY..", ".bYbbbbbb.", "bbbbbbbbbb", "bbLLLLLLbb", "bbbbbbbbbb", ".BBBBBBBB."],
    "sled": [".........YRR........", "........RRRRR.......", ".......RRRRRRR......", "R.r....WWWWWWW......", "W.W....SSSKSKS......", "R.R.Y..SSSSSSS......", "W.W.G...SRRSS.......", "b.b.W..GGGGG........",
             ".b..G.GGGGGGSS......", ".b..b.GGgGGG........", "R...b.gGGGGGKK....RR", "RRRRRRRRRRRRRRRRRRR.", ".RrrrrrrrrrrrrrrRR..", "..b...b....b...b....", ".YYYYYYYYYYYYYYYYYY.", "..................Y."],
}


def small_game(kind: str, size: int = 90) -> Markup:
    """The pot of the honey rush, or the New Year sled."""
    return _pixels(SMALL_GAMES[kind], _GAME, size)


def elf_face(naughty: bool, size: int = 18) -> Markup:
    """The small face beside the name of a player: a nice elf, or a naughty one with its horns."""
    return _pixels(NAUGHTY if naughty else NICE, _FACE, size)


def reformed_face(size: int = 18) -> Markup:
    """Who signed the pact: still the horns, now with a halo, a blue hat and a smile."""
    return _pixels(REFORMED, _FACE, size)


def snowman(size: int = 20) -> Markup:
    """In place of the elf of the admin of the game, who made it: out of the places."""
    return _pixels(SNOWMAN, _SNOW, size)


def badge_icon(place: int | None = None, size: int = 24, step: int = 1, cog: bool = False, pen: bool = False) -> Markup:
    """The snowflake of the event badges, with the place (1 to 10) in its middle for the top 10, or a golden
    star, crown or hourglass (second, third and fourth step of the shared goal), or a cogwheel, or a quill (the pact)."""
    cells = set(FLAKE)
    extra = ""
    if place in DIGITS:
        left = 3 if place > 9 else 4  # two figures: a wider plate
        cells -= {(x, y) for x in range(left, 13 - left) for y in range(3, 10)}
        digit = "".join(f"M{left + 1 + c} {4 + r}h1v1h-1z" for r, row in enumerate(DIGITS[place]) for c, ch in enumerate(row) if ch == "#")
        extra = f'<path d="M{left} 3h{13 - 2 * left}v7h-{13 - 2 * left}z" fill="#0b0b13" fill-opacity="0.85"/><path d="{digit}" fill="#ffffff"/>'
    if step > 1:
        cells -= {(x, y) for x in range(3, 10) for y in range(3, 10)}
        gold = "".join(f"M{3 + c} {3 + r}h1v1h-1z" for r, row in enumerate({3: CROWN, 4: GLASS}.get(step, STAR)) for c, ch in enumerate(row) if ch == "#")
        extra = f'<path d="{gold}" fill="#ffd23f"/><path d="{ {3: "M6 6h1v1h-1z", 4: SAND}.get(step, "M6 5h1v3h-1z") }" fill="#fff6c9"/>'
    if cog or pen:
        cells -= {(x, y) for x in range(3, 10) for y in range(3, 10)}
        extra = f'<path d="{"".join(f"M{3 + c} {3 + r}h1v1h-1z" for r, row in enumerate(COG if cog else PEN) for c, ch in enumerate(row) if ch == "#")}" fill="#dfe5ee"/>'
    flake = "".join(f"M{x} {y}h1v1h-1z" for x, y in sorted(cells))
    return Markup(f'<svg width="{size}" height="{size}" aria-hidden="true" viewBox="0 0 13 13" fill="currentColor" '
                  f'shape-rendering="crispEdges"><path d="{flake}"/>{extra}</svg>')


def _short(n: float, lang: str) -> str:
    """12 345 678 -> "12,35 M" (French units: k, M, Md, billions), in full under a million."""
    units = ((1e18, " trillions", " trillion"), (1e15, " billiards", " billiard"), (1e12, " billions", " billion"),
             (1e9, " Md", " Md"), (1e6, " M", " M")) if lang == "fr" else \
        ((1e15, " quadrillion", " quadrillion"), (1e12, " trillion", " trillion"), (1e9, " billion", " billion"),
         (1e6, " million", " million"))
    for size, many, one in units:
        if n >= size:
            value = n / size
            text = f"{value:,.2f}".rstrip("0").rstrip(".").replace(",", "\u202f")
            if lang == "fr":
                text = text.replace(".", ",")
            return text + (many if value >= 2 else one)
    return f"{int(n):,}".replace(",", "\u202f")


def _keepsake(levels: dict, lang: str) -> str:
    """What the member's village reached, written after the badge text (a keepsake of the event)."""
    parts = []
    if levels.get("comet"):
        parts.append(tr("Comète niv. {n}", "Comet lvl {n}", lang, n=int(levels["comet"])))
    if levels.get("sky_hourglass"):
        parts.append(tr("Sablier céleste niv. {n}", "Celestial hourglass lvl {n}", lang, n=int(levels["sky_hourglass"])))
    if levels.get("cosmic_hourglass"):
        parts.append(tr("Sablier cosmique niv. {n}", "Cosmic hourglass lvl {n}", lang, n=int(levels["cosmic_hourglass"])))
    if levels.get("winter_heart"):
        parts.append(tr("Cœur de l’Hiver niv. {n}", "Heart of winter lvl {n}", lang, n=int(levels["winter_heart"])))
    if levels.get("divine_elf"):
        parts.append(tr("Lutin divin niv. {n}", "Divine elf lvl {n}", lang, n=int(levels["divine_elf"])))
    if levels.get("divine_snowman"):
        parts.append(tr("Bonhomme de neige divin niv. {n}", "Divine snowman lvl {n}", lang, n=int(levels["divine_snowman"])))
    if levels.get("reindeer"):
        parts.append(tr("Renne niv. {n}", "Reindeer lvl {n}", lang, n=int(levels["reindeer"])))
    if levels.get("ice_queen"):
        parts.append(tr("Reine des glaces niv. {n}", "Ice queen lvl {n}", lang, n=int(levels["ice_queen"])))
    if levels.get("ice_king"):
        parts.append(tr("Roi des glaces niv. {n}", "Ice king lvl {n}", lang, n=int(levels["ice_king"])))
    return (" " + " · ".join(parts) + ".") if parts else ""


def _badge(event_key: str, badge: str, total: float | None, lang: str, levels: dict | None = None) -> dict:
    rarity, tier = RARITY[badge]
    _key, label_fr, label_en, color = TIER_OF[rarity]
    place = int(badge[3:]) if badge.startswith("top") else None
    flakes = _short(total or 0, lang)
    year = event_key.rsplit("-", 1)[-1]  # sablier-enneige-2026 -> 2026: the badges carry the season they come from
    if badge == "together":
        label = tr("Tous ensemble Neige {y}", "All together Snow {y}", lang, y=year)
        description = tr("Le sablier enneigé : objectif commun atteint par tous les joueurs ({flakes} flocons récoltés).",
                         "The snowy hourglass: shared goal reached by all the players ({flakes} snowflakes collected).", lang, flakes=flakes)
    elif badge == "together2":
        label = tr("Tous ensemble II Neige {y}", "All together II Snow {y}", lang, y=year)
        description = tr("Le sablier enneigé : les deux étapes de l’objectif commun atteintes par tous les joueurs ({flakes} flocons récoltés).",
                         "The snowy hourglass: both steps of the shared goal reached by all the players ({flakes} snowflakes collected).", lang, flakes=flakes)
    elif badge == "together3":
        label = tr("Tous ensemble III Neige {y}", "All together III Snow {y}", lang, y=year)
        description = tr("Le sablier enneigé : les trois étapes de l’objectif commun atteintes par tous les joueurs ({flakes} flocons récoltés).",
                         "The snowy hourglass: all three steps of the shared goal reached by all the players ({flakes} snowflakes collected).", lang, flakes=flakes)
    elif badge == "together4":
        label = tr("Tous ensemble IV Neige {y}", "All together IV Snow {y}", lang, y=year)
        description = tr("Le sablier enneigé : les quatre étapes de l’objectif commun atteintes par tous les joueurs ({flakes} flocons récoltés).",
                         "The snowy hourglass: all four steps of the shared goal reached by all the players ({flakes} snowflakes collected).", lang, flakes=flakes)
    elif badge == "elf":
        label = tr("Lutin mécanique {y}", "Mechanical elf {y}", lang, y=year)
        description = tr("Le sablier enneigé : a laissé une machine attraper les cadeaux à sa place ({flakes} flocons).",
                         "The snowy hourglass: let a machine catch the gifts in their place ({flakes} snowflakes).", lang, flakes=flakes)
    elif badge == "pact":
        label = tr("Lutin repenti {y}", "Reformed elf {y}", lang, y=year)
        description = tr("Le sablier enneigé : a signé un pacte avec le Père Noël pour revenir chez les gentils lutins ({flakes} flocons).",
                         "The snowy hourglass: signed a pact with Santa to come back among the nice elves ({flakes} snowflakes).", lang, flakes=flakes)
    elif place:
        label = tr("Top {n} Neige {y}", "Top {n} Snow {y}", lang, n=place, y=year)
        description = tr("Le sablier enneigé : {n}e place du classement avec {flakes} flocons.",
                         "The snowy hourglass: #{n} of the ranking with {flakes} snowflakes.", lang, n=place, flakes=flakes)
    else:
        label = tr("Participant Neige {y}", "Participant Snow {y}", lang, y=year)
        description = tr("Le sablier enneigé : a participé à l’événement ({flakes} flocons).",
                         "The snowy hourglass: took part in the event ({flakes} snowflakes).", lang, flakes=flakes)
    description += _keepsake(levels or {}, lang)
    return {
        "id": f"{event_key}_{badge}" if place or badge != "participant" else event_key,
        "name": tr("Le sablier enneigé", "The snowy hourglass", lang),
        "description": description,
        "icon": str(badge_icon(place, step={"together2": 2, "together3": 3, "together4": 4}.get(badge, 1), cog=badge == "elf", pen=badge == "pact")),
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
    """The member's event badges, best first (top 10 places, then participation)."""
    rows = safe_rows("SELECT b.event_key, b.badge, b.total, p.upgrades FROM event_badges b "
                     "LEFT JOIN event_players p ON p.event_key = b.event_key AND p.user_id = b.user_id "
                     "WHERE b.user_id = %s", (int(user_id),))
    rows = [r for r in rows if r[1] in RARITY]
    rows.sort(key=lambda r: ORDER.index(r[1]))
    return [_badge(r[0], r[1], r[2], lang, _levels(r[3])) for r in rows]


def _levels(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
