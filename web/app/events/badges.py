"""Event badges (category "Events"): handed out at the end of an event and kept for good (table event_badges).

They show next to the badge families: in the Badges tab of the profile, in the showcase (they can be pinned),
on the member card of the bot and in the hover cards. Same shape as the family badges (gamification), so the
showcase, the cards and the customization page use them as they are.
"""

import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from markupsafe import Markup

from app.database import safe_rows
from app.i18n import day_month_year, format_number, tr
from app.icons.pixel import BITMAPS, pixel_svg
from app.profile.gamification import TIERS

TIER_OF = {t[0]: t for t in TIERS}
# Participant: platinum (icy teal); top 1: mythic, 2-3: legend, 4-6: diamond, 7-10: platinum
RARITY = {"participant": ("platinum", 4), "top1": ("mythic", 7), "top2": ("legend", 6), "top3": ("legend", 6),
          "top4": ("diamond", 5), "top5": ("diamond", 5), "top6": ("diamond", 5), **{f"top{n}": ("platinum", 4) for n in range(7, 11)}, "together": ("legend", 6), "together2": ("mythic", 7), "together3": ("mythic", 7), "together4": ("mythic", 7), "honey": ("mythic", 7), "sled": ("mythic", 7), "elf": ("bronze", 1), "pact": ("silver", 2)}
ORDER = [*(f"top{n}" for n in range(1, 11)), "honey", "sled", "together4", "together3", "together2", "together", "participant", "pact", "elf"]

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
# 7 x 7 pot of honey and sled with its gift (colors: _GAME): the best player of each small game
ACES = {"honey": [".WWWWW.", ".YYYYY.", "bYbYYbb", "bbbYbbb", "bLLLLLb", "bbbbbbb", ".BBBBB."],
        "sled": ["..GYG..", "..YYY..", "..GYG..", "R.GYG..", "RRRRRRR", ".b...b.", "YYYYYYY"]}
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


def badge_icon(place: int | None = None, size: int = 24, step: int = 1, cog: bool = False, pen: bool = False, ace: str | None = None) -> Markup:
    """The snowflake of the event badges, with the place (1 to 10) in its middle for the top 10, or a golden
    star, crown or hourglass (second, third and fourth step of the shared goal), or a cogwheel, or a quill (the pact), or the pot or sled of a small game (ace)."""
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
    if ace:
        cells -= {(x, y) for x in range(3, 10) for y in range(3, 10)}
        extra = '<path d="M3 3h7v7h-7z" fill="#0b0b13" fill-opacity="0.85"/>' + "".join(f'<path d="M{3 + c} {3 + r}h1v1h-1z" fill="{_GAME[ch]}"/>' for r, row in enumerate(ACES[ace]) for c, ch in enumerate(row) if ch != ".")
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


VILLAGE = ("comet", "sky_hourglass", "cosmic_hourglass", "winter_heart", "divine_elf", "divine_snowman", "reindeer", "ice_queen", "ice_king")


def _keepsake(levels: dict, lang: str) -> list[dict]:
    """What the member's village reached (a keepsake of the event): its best upgrades and their levels."""
    from app.events.christmas import BY_KEY
    return [{"icon": str(pixel_svg(BY_KEY[key][5], 14)), "name": tr(BY_KEY[key][1], BY_KEY[key][2], lang), "level": tr("niv. {n}", "lvl {n}", lang, n=int(levels[key]))}
            for key in VILLAGE if levels.get(key)]


def _percent(share: float, lang: str) -> str:
    """0.0346 -> "3,5" (two figures after the comma under 0.1 %)."""
    n = share * 100
    text = "< 0.01" if 0 < n < 0.01 else f"{n:.2f}" if n < 0.1 else f"{n:.1f}".removesuffix(".0")
    return text.replace(".", ",") if lang == "fr" else text


def _day(at: str, lang: str) -> str:
    day = datetime.fromisoformat(at).replace(tzinfo=timezone.utc).astimezone(ZoneInfo("Europe/Paris"))
    return day_month_year(day.day, day.month, day.year, lang)


def _card(badge: str, facts: dict, flakes: str, levels: dict, lang: str) -> dict:
    """The game of the member, for the tooltip of this badge (facts: christmas._keep_facts): lines (label, value), the
    steps of the shared goal, the village."""
    if badge in ACES:
        rows = [(tr("Meilleur score", "Best score", lang), flakes)]
        if facts["at"]:
            rows.append((tr("Record réalisé", "Record set", lang), _day(facts["at"], lang)))
        if facts["lead"]:
            rows.append((tr("Avance sur le 2e", "Lead over the 2nd", lang), f"+{_short(facts['lead'], lang)}"))
        return {"rows": rows}
    since = (tr("Début de partie", "Started", lang), _day(facts["since"], lang))
    collected = (tr("Flocons récoltés", "Snowflakes collected", lang), flakes)
    if badge.startswith("together"):
        return {"rows": [(tr("Part du total de tous", "Share of everybody’s total", lang), f"{_percent(facts['share'], lang)} %" if lang == "fr" else f"{_percent(facts['share'], lang)}%")],
                "steps": [{"icon": str(badge_icon(None, 26, step=n)), "name": tr("Palier {n}", "Step {n}", lang, n=n), "goal": _short(s["goal"], lang), "done": s["done"],
                           "day": _day(s["at"], lang) if s["at"] else "" if s["done"] else tr("Pas atteint", "Not reached", lang)} for n, s in enumerate(facts["steps"], start=1)]}
    where = tr("Créateur du jeu", "Creator of the game", lang) if not facts["place"] else \
        f"#{facts['place']} {tr('des méchants lutins', 'of the naughty elves', lang)}" if facts.get("elf") else f"#{facts['place']} / {facts['players']}"
    place = (tr("Place", "Place", lang), where)
    if not badge.startswith("top"):
        return {"rows": [since, collected, place], "village": _keepsake(levels, lang) if badge in ("participant", "elf") else []}
    rows = [place, collected]
    if facts.get("lead"):
        rows.append((tr("Avance sur le 2e", "Lead over the 2nd", lang), f"+{_percent(facts['lead'], lang)}{' ' if lang == 'fr' else ''}%"))
    if facts["clicks"]:
        rows.append((tr("Clics à la main", "Clicks by hand", lang), _short(facts["clicks"], lang)))
    if facts["play"] >= 60:
        hours = int(facts["play"] // 3600)
        rows.append((tr("Temps de jeu", "Play time", lang), tr("{n} h", "{n} h", lang, n=hours) if hours else tr("{n} min", "{n} min", lang, n=int(facts["play"] // 60))))
    return {"rows": rows}


def _badge(event_key: str, badge: str, total: float | None, lang: str, levels: dict | None = None, facts: dict | None = None) -> dict:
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
    elif badge == "honey":
        label = tr("As du miel Neige {y}", "Honey ace Snow {y}", lang, y=year)
        description = tr("Le sablier enneigé : meilleur score de tous à la ruée vers le miel ({n}).", "The snowy hourglass: best score of all at the honey rush ({n}).", lang, n=flakes)
    elif badge == "sled":
        label = tr("As de la luge Neige {y}", "Sled ace Snow {y}", lang, y=year)
        description = tr("Le sablier enneigé : meilleur score de tous à la luge du Nouvel An ({n}).", "The snowy hourglass: best score of all at the New Year sled ({n}).", lang, n=flakes)
    elif badge == "elf":
        label = tr("Participant Mécanique {y}", "Mechanical participant {y}", lang, y=year)
        description = tr("Le sablier enneigé : a participé à l’événement, avec l’aide d’une machine pour attraper les cadeaux ({flakes} flocons).",
                         "The snowy hourglass: took part in the event, with the help of a machine to catch the gifts ({flakes} snowflakes).", lang, flakes=flakes)
    elif badge == "pact":  # no longer given: only until the badges are updated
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
    # A small card when the mouse is over the badge (templates/event_badges.html); the same in one text where there is no card
    card = _card(badge, facts, flakes, levels or {}, lang) if facts and badge != "pact" else None
    if card:
        lines = [f"{k} : {v}" if lang == "fr" else f"{k}: {v}" for k, v in card["rows"]]
        lines += [" · ".join(x for x in (step["name"], step["goal"], step["day"]) if x) for step in card.get("steps", [])]
        description = "\n".join([description, *lines])
    group = tr("Neige {y}", "Snow {y}", lang, y=year)
    return {
        "id": f"{event_key}_{badge}" if place or badge != "participant" else event_key,
        "name": tr("Le sablier enneigé", "The snowy hourglass", lang),
        "card": card,
        # On the cards of the Badges tab, under the title of their event: its name is not said again
        "short": {"name": label.replace(group, "").replace(year, "").strip(), "label": tr(label_fr, label_en, lang)},
        "group": {"key": event_key, "label": group},
        "tier_name": tr(label_fr, label_en, lang),
        "description": description,
        "icon": str(badge_icon(place, step={"together2": 2, "together3": 3, "together4": 4}.get(badge, 1), cog=badge == "elf", pen=badge == "pact", ace=badge if badge in ACES else None)),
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


def wrapped_icon(style_icon: str | None = None, size: int = 24) -> Markup:
    """The Wrapped badge: a page of the story, with the icon of the style of the year in its middle (a spark until the Wrapped was opened)."""
    cells = {(x, y) for x in range(13) for y in range(13) if (x in (0, 12)) != (y in (0, 12))}
    cells |= {(x + 2, y + 2) for y, row in enumerate(BITMAPS[style_icon or "sparkle"]) for x, c in enumerate(row) if c == "#"}
    path = "".join(f"M{x} {y}h1v1h-1z" for x, y in sorted(cells))
    return Markup(f'<svg width="{size}" height="{size}" aria-hidden="true" viewBox="0 0 13 13" fill="currentColor" shape-rendering="crispEdges"><path d="{path}"/></svg>')


def wrapped_badges(user_id: int, lang: str = "fr") -> list[dict]:
    """One badge per year whose Wrapped is open, for who was active that year: it leads to the member's Wrapped."""
    from app.tools import wrapped as wr
    rarity, tier = "platinum", 4
    _key, tier_fr, tier_en, color = TIER_OF[rarity]
    out = []
    for year in sorted(wr.OPEN_AT, reverse=True):
        f = wr.figures(user_id, year)
        if not f:
            continue
        style = wr.personalities(lang)[f["style"]] if f["style"] else None
        rows = [(tr("En vocal", "In voice", lang), f"{format_number(round(f['voice'] / 3600), 0, lang)} h"),
                (tr("Messages", "Messages", lang), format_number(f["messages"], 0, lang))]
        if f["days"] is not None:
            rows.append((tr("Jours actifs", "Active days", lang), str(f["days"])))
        if style:
            rows.insert(0, (tr("Style de l’année", "Style of the year", lang), style[0]))
        description = tr("Le résumé de l’année {y}", "The summary of the year {y}", lang, y=year)
        out.append({
            "id": f"wrapped-{year}",
            "name": "Hourglass Wrapped",
            "card": {"rows": rows},
            "short": {"name": f"Wrapped {year}", "label": style[0] if style else tr(tier_fr, tier_en, lang)},
            "group": {"key": "wrapped", "label": "Wrapped"},
            "tier_name": tr(tier_fr, tier_en, lang),
            "description": "\n".join([description, *(f"{k} : {v}" if lang == "fr" else f"{k}: {v}" for k, v in rows)]),
            "icon": str(wrapped_icon(style[2] if style else None)),
            "pixel": style[2] if style else "sparkle",
            "tier": tier,
            "tier_key": rarity,
            "tier_label": f"Wrapped {year}",
            "color": color,
            "rarity": rarity,
            "unlocked": True,
            "event": True,
            "url": f"/wrapped/{year}/{int(user_id)}",  # app/routes/wrapped.py (also used outside a request: bot cards)
        })
    return out


def event_badges(user_id: int, lang: str = "fr") -> list[dict]:
    """The member's event badges, best first (top 10 places, small games, then participation), then their Wrapped."""
    rows = safe_rows("SELECT b.event_key, b.badge, b.total, p.upgrades, b.facts FROM event_badges b "
                     "LEFT JOIN event_players p ON p.event_key = b.event_key AND p.user_id = b.user_id "
                     "WHERE b.user_id = %s", (int(user_id),))
    rows = [r for r in rows if r[1] in RARITY]
    rows.sort(key=lambda r: ORDER.index(r[1]))
    return [_badge(r[0], r[1], r[2], lang, _levels(r[3]), _levels(r[4])) for r in rows] + wrapped_badges(user_id, lang)


def by_event(badges: list[dict]) -> list[dict]:
    """The badges of the profile under the event they come from: the Wrapped of each year, then the latest event first."""
    groups = {}
    for b in badges:
        groups.setdefault(b["group"]["key"], {**b["group"], "badges": []})["badges"].append(b)
    return sorted(groups.values(), key=lambda g: (g["key"] == "wrapped", g["key"].rsplit("-", 1)[-1]), reverse=True)


def _levels(raw) -> dict:
    if isinstance(raw, dict):
        return raw
    try:
        return json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
