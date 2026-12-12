"""Shared pieces of the stat cards: languages, theme, footer, figures, ranks, error cards."""

import os
from concurrent.futures import ThreadPoolExecutor

from peewee import fn

from app.cache import TTLCache
from app.cards import design as d
from app.database import Users
from app.profile.gamification import BADGE_DEFS
from app.i18n import normalize_lang, tr
from app.profile.settings import (
    BACKGROUND_HEX, DEFAULT_ACCENT, PALETTE_HEX, discord_accent_hex, effective_banner_mode, get_profile_settings,
)

W = 1200
M = 48            # outer margin
INNER = W - 2 * M
BANNER_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "static", "images", "profile", "banners")
CARD_CACHE_SECONDS = 120
# Cards embed their pictures (100-250 KB each): a small dedicated cache keeps a worker's memory bounded
card_cache = TTLCache(max_entries=48)

# Languages the card fonts can draw (Latin and Cyrillic); Hindi, Japanese and Korean cards are in English
CARD_LANGS = ("fr", "en", "es", "pt", "it", "de", "pl", "tr", "ru")
PERIODS = {"all": "all", "week": "7d", "month": "1m"}
BADGE_ICONS = {key: icon for key, _fr, _en, _wfr, _wen, icon, _kind, _t in BADGE_DEFS}
PIXEL_FOR = {"headphones": "headphones", "chat": "chat", "star": "star", "trophy": "trophy", "globe": "globe", "calendar_check": "calendar_check",
             "hourglass": "hourglass", "flame": "flame", "infinity": "infinity"}


def card_lang(value: str | None) -> str:
    """Card language from a Discord locale or site code ('pt-BR' -> 'pt'); English when the cards cannot draw it."""
    lang = normalize_lang(value) or "en"
    return lang if lang in CARD_LANGS else "en"


def _prefetch(images: list[tuple[str | None, int]]) -> None:
    """Download the avatars of a card in parallel (they are cached, drawing then reuses them)."""
    jobs = [(url, size) for url, size in images if url]
    if len(jobs) > 1:
        with ThreadPoolExecutor(max_workers=min(10, len(jobs))) as pool:
            list(pool.map(lambda job: d.remote_square(*job), jobs))


class CardNotFound(Exception):
    """The member or server is unknown to Hourglass."""


# ---------------------------------------------------------------------------
# Shared pieces
# ---------------------------------------------------------------------------
def _theme(user_id: int) -> dict:
    """Colors and banner the member picked on the website (defaults otherwise)."""
    settings = get_profile_settings(user_id)
    key = settings.get("accent_color") or DEFAULT_ACCENT
    accent = discord_accent_hex(settings) if key == "discord" else PALETTE_HEX.get(key)
    banner = None
    if effective_banner_mode(settings.get("banner_mode"), settings.get("banner_image")) == "image":
        path = os.path.join(BANNER_DIR, f"{settings['banner_image']}.webp")
        banner = path if os.path.exists(path) else None
    return {
        "accent": accent or PALETTE_HEX[DEFAULT_ACCENT],
        "bg": BACKGROUND_HEX.get(settings.get("background_color")) or d.BG,
        "banner": banner,
        "featured": settings.get("featured_badges") or [],
    }


def _name(value: str | None, fallback: str) -> str:
    """Display name the card fonts can draw (a name made only of emoji or CJK falls back to a generic one)."""
    return d.clean(value) or fallback


def _footer(h: int, accent: str) -> str:
    """Néo Arène footer: the hourglass in the card's colour, the name and the site, quiet."""
    y = h - 32
    return (d.pixel("hourglass", M, y - 27, 32, accent)
            + d.text(M + 46, y, "HOURGLASS", 24, 700, d.SOFT, spacing=3)
            + d.text(W - M, y, d.SITE, 23, 600, d.DIM, "end", font="body"))


def _meta(x: float, y: float, parts: list[tuple[str, str, int]], size: float = 27, max_width: float | None = None,
          anchor: str = "start") -> str:
    """Line of plain text under a name (Néo Arène, no labels in boxes): parts (text, colour, weight) separated
    by a grey dot. The last part is shortened when the line is too long."""
    sep_w = size * 1.3   # gap holding the grey dot
    widths = [d.text_width(t, size, wt, font="body") for t, _, wt in parts]
    if max_width:
        room = max_width - sum(widths[:-1]) - sep_w * (len(parts) - 1)
        last, _ = d.fit_text(parts[-1][0], max(60, room), size, parts[-1][2], size, font="body")
        parts = parts[:-1] + [(last, parts[-1][1], parts[-1][2])]
        widths[-1] = d.text_width(last, size, parts[-1][2], font="body")
    total = sum(widths) + sep_w * (len(parts) - 1)
    cx = x - total if anchor == "end" else x - total / 2 if anchor == "middle" else x
    out = ""
    for i, ((t, color, wt), tw) in enumerate(zip(parts, widths)):
        if i:
            out += d.text(cx + sep_w / 2, y, "·", size, 700, d.DIM, "middle", font="body")
            cx += sep_w
        out += d.text(cx, y, t, size, wt, color, font="body")
        cx += tw
    return out


def _title(x: float, y: float, value: str, size: float = 25, anchor: str = "start") -> str:
    """Card section title, white and uppercase like the website's card titles."""
    return d.text(x, y, value.upper(), size, 700, d.TEXT, anchor, spacing=size * 0.06)


def _figures(x: float, y: float, w: float, items: list, value_size: float = 62) -> tuple[str, float]:
    """Key figures of the website's headers (home page, profiles): a thin line above, then one line of big italic
    figures in the colour of their data type, a small grey caption under each, thin vertical lines between.
    items: (caption, value, colour[, note]) where note is (text, colour) drawn under the caption.
    Returns (svg, height)."""
    has_note = any(len(it) > 3 and it[3] for it in items)
    h = 30 + value_size + 46 + (36 if has_note else 0)
    out = f'<line x1="{x:.1f}" y1="{y:.1f}" x2="{x + w:.1f}" y2="{y:.1f}" stroke="{d.LINE}" stroke-width="2"/>'
    cw = w / len(items)
    for i, item in enumerate(items):
        caption, value, color = item[0], item[1], item[2]
        left = x + i * cw
        tx = left if i == 0 else left + 34
        room = cw - (34 if i else 0) - 24
        if i:
            out += f'<line x1="{left:.1f}" y1="{y + 30:.1f}" x2="{left:.1f}" y2="{y + h - 6:.1f}" stroke="{d.LINE}" stroke-width="2"/>'
        shown, size = d.fit_text(value, room, value_size, 700, value_size * 0.55, italic=True)
        base = y + 30 + value_size * 0.86
        out += d.text(tx, base, shown, size, 700, color, italic=True)
        cap, csize = d.fit_text(caption.upper(), room, 21, 600, 15, spacing=21 * 0.08)
        out += d.caption(tx, base + 42, cap, csize, d.DIM)
        if len(item) > 3 and item[3]:
            note, ncolor = item[3][0], item[3][1]
            arrow = item[3][2] if len(item[3]) > 2 else None
            nx = tx
            if arrow:
                out += d.text(nx, base + 76, arrow[0], 17, 700, arrow[1], font="body")
                nx += 24
            ntxt, nsize = d.fit_text(note, room - (nx - tx), 20, 600, 15, font="body")
            out += d.text(nx, base + 76, ntxt, nsize, 600, ncolor, font="body")
    return out, h


def _delta_note(delta, since: str) -> tuple | None:
    """Change since the period before: grey text, the arrow carries the colour (as on the website)."""
    if delta is None:
        return None
    arrow = ("▲", "#4ade80") if delta >= 0 else ("▼", "#f87171")
    return f"{abs(delta):g} % {since}", d.DIM, arrow


def _rank_block(x_right: float, y: float, caption: str, rank, total: int | None, lang: str) -> str:
    """Rank in big gold italic figures, as in the website's rankings."""
    out = d.caption(x_right, y, caption, 23, anchor="end")
    if isinstance(rank, int) and rank > 0:
        out += d.text(x_right, y + 80, f"#{rank}", 80, 700, d.GOLD, "end", italic=True)
        if total:
            out += d.text(x_right, y + 118, tr("sur {n}", "of {n}", lang, n=d.fmt_int(total, lang)), 25, 600, d.MUTED, "end", font="body")
    else:
        out += d.text(x_right, y + 66, tr("Non classé", "Unranked", lang).upper(), 36, 700, d.MUTED, "end", spacing=2)
    return out


def _int_rank(rank) -> int | None:
    if isinstance(rank, int):
        return rank if rank > 0 else None
    if isinstance(rank, str) and rank.strip().lstrip("#").isdigit():
        return int(rank.strip().lstrip("#"))
    return None


def _tier_paint(badge: dict) -> str:
    return d.HOLO if badge.get("tier_key") == "mythic" else (badge.get("color") or d.MUTED)


# ---------------------------------------------------------------------------
# Error cards and member lookup (routes/cards.py, routes/wrapped.py)
# ---------------------------------------------------------------------------
def error_card(title: str, message: str) -> str:
    h = 300
    color = d.DANGER
    body = d.shape(M, h / 2 - 66, 112, 112, color, 0.14, d.CUT, stroke=color, stroke_opacity=0.6)
    body += d.pixel("alert", M + 26, h / 2 - 40, 60, color)
    title, size = d.fit_text(title.upper(), INNER - 170, 42, 700, 28, spacing=1)
    body += d.text(M + 150, h / 2 - 16, title, size, 700, d.TEXT, spacing=1)
    message, msize = d.fit_text(message, INNER - 170, 28, 400, 22, font="body")
    body += d.text(M + 150, h / 2 + 30, message, msize, 400, d.MUTED, font="body")
    body += _footer(h, color)
    return d.document(W, h, body, color)


def not_found_card(what: str, lang: str = "en") -> str:
    """Error card of the embeddable SVG links, in the requested language."""
    lang = card_lang(lang)
    if what == "server":
        return error_card(tr("Serveur introuvable", "Server not found", lang),
                          tr("Hourglass n’a encore aucune activité enregistrée pour ce serveur.", "Hourglass has no activity recorded for this server yet.", lang))
    return error_card(tr("Membre introuvable", "Member not found", lang),
                      tr("Hourglass n’a encore aucune activité enregistrée pour ce membre.", "Hourglass has no activity recorded for this member yet.", lang))


def resolve_user_id(identifier: str) -> int | None:
    """Member by id or username (the embeddable cards accept both)."""
    raw = str(identifier or "").strip()
    user = Users.get_or_none(Users.user_id == int(raw)) if raw.isdigit() else None
    if not user:
        user = Users.select().where(Users.username == raw).first() or \
            Users.select().where(fn.LOWER(Users.username) == raw.lower()).first()
    return int(user.user_id) if user else None
