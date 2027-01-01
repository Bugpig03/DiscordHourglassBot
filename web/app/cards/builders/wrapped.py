"""Wrapped: a member's year (routes/wrapped.py), the recap as an image to share.

The same poster as the recap at the end of the Wrapped (templates/wrapped.html, css/pages/wrapped.css): dark stage,
then tiles painted in the colors of the slides, white text and big italic figures, with every figure of the page.
"""

import math
import re

from app.cards import design as d
from app.cards.builders.common import W, _name, _prefetch, card_lang
from app.i18n import format_number, tr

EDGE, GAP, PAD = 20, 12, 28
FULL = W - 2 * EDGE
COL = (FULL - 2 * GAP) / 3
WHITE, INK = "#ffffff", "#14151e"
# The gradients of the page (.wr-poster[data-tone]): angle in degrees, then color and position of each stop
TONES = {
    "intro": (135, [("#3b2fb0", 0), ("#717cf8", 0.55), ("#b07cff", 1)]),
    "voice": (150, [("#1f2a8a", 0), ("#4451e6", 0.6), ("#717cf8", 1)]),
    "messages": (150, [("#04503a", 0), ("#0e9f72", 0.6), ("#3fd1a0", 1)]),
    "days": (150, [("#6b3d02", 0), ("#c47c08", 0.6), ("#f5b03b", 1)]),
    "best": (150, [("#6e1209", 0), ("#d2402f", 0.6), ("#ff6b5e", 1)]),
    "habits": (150, [("#0b0b2b", 0), ("#24206b", 0.6), ("#4b3ec4", 1)]),
    "servers": (150, [("#6b0f3e", 0), ("#c42a77", 0.6), ("#f472b6", 1)]),
    "friends": (150, [("#3a0f7a", 0), ("#7c3aed", 0.6), ("#b07cff", 1)]),
    "records": (150, [("#063d38", 0), ("#0f8a7c", 0.6), ("#2dd4bf", 1)]),
    "ice": (150, [("#0a3a78", 0), ("#1f7ccc", 0.6), ("#8fd3ff", 1.2)]),
    "style": (120, [("#ff7bd5", 0), ("#ffd36e", 0.45), ("#5ff0b0", 0.9), ("#6fb6ff", 1.3)]),
}


def _gradient(uid: str, tone: str, w: float, h: float) -> str:
    """A CSS linear-gradient in SVG: same angle and same length as the browser draws it."""
    angle, stops = TONES[tone]
    dx, dy = math.sin(math.radians(angle)), -math.cos(math.radians(angle))
    half = (abs(w * dx) + abs(h * dy)) / 2
    last = max(1, stops[-1][1])   # a stop past the end: a longer line
    x1, y1 = w / 2 - dx * half, h / 2 - dy * half
    x2, y2 = x1 + dx * 2 * half * last, y1 + dy * 2 * half * last
    marks = "".join(f'<stop offset="{at / last:.3f}" stop-color="{color}"/>' for color, at in stops)
    return f'<linearGradient id="{uid}" gradientUnits="userSpaceOnUse" x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}">{marks}</linearGradient>'


def _tile(x: float, y: float, w: float, h: float, tone: str, body: str) -> str:
    """One tile: body is drawn from its own top left corner, and never goes out of it."""
    uid = f"g{round(x)}_{round(y)}"
    return (f'<svg x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" viewBox="0 0 {w:.1f} {h:.1f}"><defs>{_gradient(uid, tone, w, h)}</defs>'
            f'<rect width="{w:.1f}" height="{h:.1f}" fill="url(#{uid})"/>{body}</svg>')


def _squares(w: float, h: float) -> str:
    """The floating squares behind the header."""
    return (f'<g fill="none" stroke="#fff" stroke-opacity="0.18"><rect x="{w - 190}" y="-30" width="170" height="170" stroke-width="4" transform="rotate(14 {w - 105} 55)"/>'
            f'<rect x="-120" y="-130" width="320" height="320" stroke-width="3" transform="rotate(6 40 30)"/></g>'
            f'<g fill="#fff"><rect x="{w * 0.62:.0f}" y="{h - 62}" width="44" height="44" fill-opacity="0.12"/><rect x="{w * 0.74:.0f}" y="34" width="22" height="22" fill-opacity="0.22"/></g>')


def _kicker(icon: str, label: str, w: float, color: str = WHITE) -> str:
    shown, size = d.fit_text(label.upper(), w - 2 * PAD - 30, 20, 700, 15, spacing=2.6)
    return d.pixel(icon, PAD, 30, 20, color) + d.text(PAD + 30, 47, shown, size, 700, color, opacity=0.88, spacing=2.6)


def _big(y: float, value: str, unit: str, size: float, w: float) -> str:
    """The big italic figure and its small unit."""
    unit_size = size * 0.42
    unit_w = d.text_width(unit, unit_size, 700) + 12 if unit else 0
    value, size = d.fit_text(value, w - 2 * PAD - unit_w, size, 700, 34, italic=True)
    out = d.text(PAD, y, value, size, 700, WHITE, italic=True)
    if unit:
        out += d.text(PAD + d.text_width(value, size, 700, italic=True) + 12, y, unit, unit_size, 700, WHITE, opacity=0.85)
    return out


def _wrap(value: str, width: float, size: float, weight: int, lines: int) -> list[str]:
    out, line = [], ""
    for word in d.clean(value).split():
        longer = f"{line} {word}".strip()
        if line and d.text_width(longer, size, weight, font="body") > width:
            if len(out) == lines - 1:   # the rest stays on the last line, shortened
                line = longer
                continue
            out.append(line)
            line = word
        else:
            line = longer
    return [d.fit_text(text, width, size, weight, size, font="body")[0] for text in [*out, line] if text]


def _lead(y: float, value: str, w: float, size: float = 22, color: str = WHITE, lines: int = 2) -> str:
    return "".join(d.text(PAD, y + i * size * 1.35, text, size, 600, color, opacity=0.92, font="body")
                   for i, text in enumerate(_wrap(value, w - 2 * PAD, size, 600, lines)))


def _chip(x: float, y: float, label: str, dark: bool = False, size: float = 20, icon: str | None = None, room: float = 600) -> tuple[str, float]:
    """White label (or a dark one), 40 px high: its drawing and its width."""
    left = 42 if icon else 14
    shown, size = d.fit_text(label.upper(), room - left - 14, size, 700, 14, spacing=1)
    width = left + d.text_width(shown, size, 700) + len(shown) + 14
    color = WHITE if dark else INK
    opacity = ' fill-opacity="0.24"' if dark else ""
    out = f'<rect x="{x:.1f}" y="{y:.1f}" width="{width:.1f}" height="40" fill="{"#000" if dark else "#fff"}"{opacity}/>'
    if icon:
        out += d.pixel(icon, x + 13, y + 10, 20, color)
    return out + d.text(x + left, y + 20 + size * 0.35, shown, size, 700, color, spacing=1), width


def _title(x: float, y: float, value: str, room: float, color: str = WHITE, size: float = 36) -> str:
    shown, size = d.fit_text(value.upper(), room, size, 700, 23)
    return d.text(x, y, shown, size, 700, color)


def _picture(uri: str | None, x: float, y: float, size: float, uid: str, round_: bool, fallback: str) -> str:
    if not uri:
        return f'<rect x="{x}" y="{y}" width="{size}" height="{size}" fill="#000" fill-opacity="0.2"/>' + d.pixel(fallback, x + size * 0.28, y + size * 0.28, size * 0.44, WHITE)
    c, r = size / 2, size / 2
    clip = f'<circle cx="{x + c}" cy="{y + c}" r="{r}"/>' if round_ else f'<rect x="{x}" y="{y}" width="{size}" height="{size}"/>'
    ring = f'<circle cx="{x + c}" cy="{y + c}" r="{r + 5}" fill="#fff" fill-opacity="0.25"/>' if round_ else ""
    return f'{ring}<clipPath id="{uid}">{clip}</clipPath><image href="{uri}" x="{x}" y="{y}" width="{size}" height="{size}" clip-path="url(#{uid})"/>'


def _badge(badge: dict, x: float, y: float) -> str:
    icon = re.sub(r'^<svg width="\d+" height="\d+"', f'<svg x="{x + 7:.1f}" y="{y + 7:.1f}" width="34" height="34"', badge["icon"])
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="48" height="48" fill="{INK}"/><g color="{badge["color"]}">{icon}</g>'


def wrapped_card(w: dict, member: dict, lang: str, styles: dict, event: dict | None = None) -> str:
    """w: the Wrapped with its names (routes/wrapped.view, in the language of the card); event: the member's recap of
    the snowy hourglass (events/recap.mine), for who played."""
    lang = card_lang(lang)
    num = lambda n: d.fmt_int(n, lang)
    hours = lambda s: format_number(round(s / 3600, 1), 1, lang).removesuffix(",0").removesuffix(".0") if s < 360000 else num(round(s / 3600))
    name = _name(member.get("name"), "?")
    style, line, style_icon = styles.get(w.get("style") or "chill", styles["chill"])
    server = w["servers"][0] if w.get("servers") else None
    friend = w["friends"][0] if w.get("friends") else None
    _prefetch([(member.get("avatar"), 256), (server and server["avatar"], 128), (friend and friend["avatar"], 128)])

    # Header: who, their style, and where the image comes from
    head_h = 240
    shown, size = d.fit_text(name.upper(), FULL - 236 - 330, 76, 700, 36, italic=True)
    chip, _ = _chip(226, 166, style, icon=style_icon)
    site_w = d.text_width("HOURGLASS", 28, 700) + 9 * 3
    head = (_squares(FULL, head_h) + d.avatar(118, head_h / 2, 82, d.remote_square(member.get("avatar"), 256), name, "#a6abfb", "me")
            + d.text(226, 72, f"HOURGLASS WRAPPED {w['year']}", 22, 700, WHITE, opacity=0.88, spacing=4)
            + d.text(224, 142, shown, size, 700, WHITE, italic=True) + chip
            + d.pixel("hourglass", FULL - PAD - site_w - 44, 42, 32, WHITE) + d.text(FULL - PAD - site_w, 68, "HOURGLASS", 28, 700, WHITE, spacing=3)
            + d.text(FULL - PAD, 100, d.SITE, 21, 600, WHITE, "end", 0.85, font="body"))
    y = EDGE
    body = _tile(EDGE, y, FULL, head_h, "intro", head)
    y += head_h + GAP

    # The three big figures
    def chips(pct, extra: str | None = None) -> str:
        out, x = "", PAD
        if pct and pct <= 50:
            out, width = _chip(x, 158, tr("Top {n} %", "Top {n}%", lang, n=pct))
            x += width + 8
        return out + (_chip(x, 158, extra, dark=True, size=18, room=COL - x - 14)[0] if extra else "")

    streak = tr("Série : {n} j", "Streak: {n} d", lang, n=w["streak"]) if (w.get("streak") or 0) >= 2 else None
    trio = [
        ("voice", "mic", tr("En vocal", "In voice", lang), hours(w["voice"]), "h", chips(w.get("top_voice"))),
        ("messages", "chat", tr("Messages", "Messages", lang), num(w["messages"]), "", chips(w.get("top_messages"))),
        ("days", "calendar_check", tr("Jours actifs", "Active days", lang), str(w["active_days"]), f"/ {w['days_in_year']}", chips(w.get("top_days"), streak)),
    ]
    for i, (tone, icon, label, value, unit, foot) in enumerate(trio):
        body += _tile(EDGE + i * (COL + GAP), y, COL, 222, tone, _kicker(icon, label, COL) + _big(132, value, unit, 88, COL) + foot)
    y += 222 + GAP

    # The mosaic: only what the member has, the style of the year takes what is left of the last row
    tiles = []
    if w.get("best_day"):
        day = w["best_day"]
        said = [f"{hours(day['voice'])} h {tr('en vocal', 'in voice', lang)}" if day["voice"] >= 60 else "", f"{num(day['messages'])} {tr('messages', 'messages', lang)}" if day["messages"] else ""]
        tiles.append(("best", "star", tr("Meilleur jour", "Best day", lang), _title(PAD, 108, day["label"], COL - 2 * PAD) + _lead(150, " · ".join(filter(None, said)), COL)))
    if server:
        where = w.get("voice_channel") or w.get("text_channel")
        channel = d.clean(where["name"]) if where else ""
        tiles.append(("servers", "servers", tr("Serveur préféré", "Favorite server", lang),
                      _picture(d.remote_square(server["avatar"], 128), PAD, 68, 68, "srv", False, "lock" if server["private"] else "servers")
                      + _title(PAD + 86, 114, _name(server["name"], "?"), COL - 2 * PAD - 86)
                      + (d.pixel("mic" if w.get("voice_channel") else "chat", PAD, 156, 20, WHITE) + d.text(PAD + 30, 174, d.fit_text(channel, COL - 2 * PAD - 30, 22, 600, 18, font="body")[0], 22, 600, WHITE, opacity=0.92, font="body") if channel else "")))
    if friend:
        together, together_size = d.fit_text(tr("{h} h passées ensemble en vocal.", "{h} h spent together in voice.", lang, h=hours(friend["seconds"])), COL - 2 * PAD, 22, 600, 15, font="body")
        tiles.append(("friends", "users", tr("Meilleur ami", "Best friend", lang),
                      (_picture(d.remote_square(friend["avatar"], 128), PAD + 3, 70, 64, "frd", True, "user")) + _title(PAD + 88, 114, "@" + _name(friend["name"], "?"), COL - 2 * PAD - 88)
                      + d.text(PAD, 174, together, together_size, 600, WHITE, opacity=0.92, font="body")))
    if w.get("hour") is not None:
        days = [tr("lundi", "Monday", lang), tr("mardi", "Tuesday", lang), tr("mercredi", "Wednesday", lang), tr("jeudi", "Thursday", lang),
                tr("vendredi", "Friday", lang), tr("samedi", "Saturday", lang), tr("dimanche", "Sunday", lang)]
        tiles.append(("habits", "clock", tr("Heure préférée", "Favorite hour", lang), _big(122, str(w["hour"]), "h", 66, COL)
                      + (_lead(162, tr("Jour préféré : le {d}.", "Favorite day: {d}.", lang, d=days[w["weekday"]]), COL) if w.get("weekday") is not None else "")))
    gained = w.get("prestige") and w["prestige"][1] > w["prestige"][0]
    if w.get("longest") or gained:
        inner = ""
        if w.get("longest"):
            inner = _big(122, hours(w["longest"]["seconds"]), "h", 66, COL) + _lead(158, tr("La plus longue session vocale, le {d}.", "The longest voice session, on {d}.", lang, d=w["longest"]["label"]), COL)
        if gained:
            at = 204 if inner else 80
            label = tr("Prestige", "Prestige", lang).upper()
            lw = d.text_width(label, 18, 700) + len(label) * 2
            a, b = (str(n) for n in w["prestige"])
            aw, bw = d.text_width(a, 32, 700, italic=True), d.text_width(b, 32, 700, italic=True)
            inner += (f'<rect x="{PAD}" y="{at}" width="{lw + aw + bw + 104:.0f}" height="48" fill="#000" fill-opacity="0.22"/>' + d.text(PAD + 16, at + 31, label, 18, 700, WHITE, opacity=0.85, spacing=2)
                      + d.text(PAD + lw + 30, at + 35, a, 32, 700, WHITE, italic=True) + d.pixel("arrow_right", PAD + lw + aw + 42, at + 15, 20, WHITE) + d.text(PAD + lw + aw + 76, at + 35, b, 32, 700, WHITE, italic=True))
        tiles.append(("records", "trophy", tr("Les records", "The records", lang), inner))
    if event:
        place = f"#{num(event['elf'])} {tr('des méchants lutins', 'of the naughty elves', lang)}" if event["elf"] else tr("Créateur du jeu, hors classement", "Creator of the game, not ranked", lang) if event["owner"] \
            else f"#{num(event['place'])} {tr('sur {n} joueurs', 'out of {n} players', lang, n=num(event['players']))}"
        tiles.append(("ice", "snowflake", tr("Le sablier enneigé", "The snowy hourglass", lang), _big(122, event["score_text"], "", 66, COL)
                      + _lead(158, f"{tr('flocons', 'snowflakes', lang)} · {place}", COL) + "".join(_badge(b, PAD + i * 54, 204) for i, b in enumerate(event["badges"][:6]))))
    full_row = len(tiles) % 3 == 0
    rows = [tiles[i:i + 3] for i in range(0, len(tiles), 3)]
    for n, row in enumerate(rows):
        h = 276 if any(tone in ("records", "ice") for tone, *_ in row) else 206 if len(row) == 3 else 240   # the style beside needs two lines
        for i, (tone, icon, label, inner) in enumerate(row):
            body += _tile(EDGE + i * (COL + GAP), y, COL, h, tone, _kicker(icon, label, COL) + inner)
        if n < len(rows) - 1 or full_row:
            y += h + GAP
    left = 0 if full_row else len(rows[-1]) if rows else 0
    if full_row:
        h = 206
    sx, sw = EDGE + left * (COL + GAP), FULL - left * (COL + GAP)
    label = tr("Le style de l’année", "The style of the year", lang).upper()
    body += _tile(sx, y, sw, h, "style", d.text(PAD, 47, label, 20, 700, INK, opacity=0.82, spacing=2.6) + f'<rect x="{PAD}" y="68" width="72" height="72" fill="{INK}"/>'
                  + d.pixel(style_icon, PAD + 16, 84, 40, WHITE) + _title(PAD + 92, 120, style, sw - 2 * PAD - 92, INK, 48) + _lead(176, line, sw, 22, INK))
    y += h + GAP

    # Hours of each month
    peak = max((m[0] for m in w.get("months") or []), default=0)
    if peak:
        title = tr("Heures en vocal par mois", "Voice hours per month", lang)
        best = w.get("best_month")
        if best:
            title += " · " + tr("Mois le plus actif : {m}", "Busiest month: {m}", lang, m=best["label"])
        inner, step, base = _kicker("chart", title, FULL), (FULL - 2 * PAD + 12) / 12, 250
        for i, (seconds, _messages) in enumerate(w["months"]):
            x, bar = PAD + i * step, max(2, 150 * seconds / peak) if seconds else 0
            top = bool(best) and best["month"] == i + 1
            inner += f'<rect x="{x:.1f}" y="{base - bar:.1f}" width="{step - 12:.1f}" height="{bar:.1f}" fill="#fff" fill-opacity="{1 if top else 0.35}"/>'
            inner += d.text(x + (step - 12) / 2, base + 32, w["month_names"][i].upper(), 19, 700, WHITE, "middle", 1 if top else 0.75)
            if seconds >= 1800:
                inner += d.text(x + (step - 12) / 2, base - bar - 8, f"{num(round(seconds / 3600))} h", 18, 600, WHITE, "middle", 1 if top else 0.75, font="body")
        body += _tile(EDGE, y, FULL, 306, "habits", inner)
        y += 306 + GAP
    if w.get("exact_label"):
        note = tr("Salons, heures de la journée, plus longue session et amis : mesurés depuis le {d}, date du nouveau suivi vocal d’Hourglass.",
                  "Channels, hours of the day, longest session and friends: measured since {d}, when Hourglass started its new voice tracking.", lang, d=w["exact_label"])
        for text in _wrap(note, FULL - 8, 18, 400, 2):
            body += d.text(EDGE + 4, y + 18, text, 18, 400, WHITE, opacity=0.55, font="body")
            y += 25
        y += 4
    return _stage(round(y - GAP + EDGE), body)


def _stage(h: int, body: str) -> str:
    """The dark background of the recap and its two glows."""
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W // 2}" height="{h // 2}" viewBox="0 0 {W} {h}"><defs>'
            f'<radialGradient id="glow1" gradientUnits="userSpaceOnUse" cx="180" cy="0" r="700"><stop offset="0" stop-color="#717cf8" stop-opacity="0.35"/><stop offset="1" stop-color="#717cf8" stop-opacity="0"/></radialGradient>'
            f'<radialGradient id="glow2" gradientUnits="userSpaceOnUse" cx="{W}" cy="{h}" r="800"><stop offset="0" stop-color="#ff7bd5" stop-opacity="0.22"/><stop offset="1" stop-color="#ff7bd5" stop-opacity="0"/></radialGradient></defs>'
            f'<rect width="{W}" height="{h}" fill="#07070d"/><rect width="{W}" height="{h}" fill="url(#glow1)"/><rect width="{W}" height="{h}" fill="url(#glow2)"/>{body}</svg>')
