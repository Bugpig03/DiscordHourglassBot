"""Stat cards: data (reusing the website's own computations) and layout, in the language of the Discord member who
asked (French, English, Spanish, Portuguese, Italian, German, Polish, Turkish or Russian; the other site languages
fall back to English until the cards have fonts for their scripts).

Canvas sizes are 2x (1200 px wide); see app.cards.design for the readability rules.
"""

import os
from concurrent.futures import ThreadPoolExecutor

from peewee import fn

from app.cache import TTLCache, cache
from app.cards import design as d
from app.database import Servers, Stats, Users, db
from app.functions import (
    get_activity_sum_last_X_days,
    get_daily_hours_diff,
    get_global_nb_server,
    get_global_nb_user,
    get_server_avatar_url,
    get_server_live_status,
    get_server_rank,
    get_server_raw_join_date,
    get_total_message_by_server_id,
    get_total_seconds_by_server_id,
    get_user_avatar_url,
    get_user_count_by_server_id,
    get_user_rank_in_server,
    get_user_raw_join_date,
)
from app.gamification import BADGE_DEFS, calculate_user_badges, calculate_user_xp_and_level, member_votes
from app.i18n import format_number, normalize_lang, tr
from app.profile_records import featured_badges
from app.profile_settings import (
    BACKGROUND_HEX, DEFAULT_ACCENT, PALETTE_HEX, discord_accent_hex, effective_banner_mode, get_profile_settings, resolve_layout,
)

W = 1200
M = 48            # outer margin
INNER = W - 2 * M
BANNER_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "images", "profile", "banners")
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
# 1. Member card (/stats on a server, /allstats everywhere)
# ---------------------------------------------------------------------------
def member_card(user_id: int, server_id: int | None = None, lang: str = "en", public: bool = False) -> str:
    """Member card; public=True (website embeds and link previews) follows the profile's privacy settings."""
    lang = card_lang(lang)
    key = ("card_member", int(user_id), server_id, lang, public)
    return card_cache.get_or_set(key, CARD_CACHE_SECONDS, lambda: _member_card(int(user_id), server_id, lang, public))


def _member_card(user_id: int, server_id: int | None, lang: str, public: bool = False) -> str:
    from app.routes.user_profile import load_user_profile_stats  # the profile page's own figures

    user = Users.get_or_none(Users.user_id == user_id)
    if not user:
        raise CardNotFound("member")
    member_label = tr("Membre {id}", "Member {id}", lang, id=user_id)
    profile = load_user_profile_stats(user_id, user.username or member_label, can_view_presence=False)
    name = _name(user.username, member_label)
    theme = _theme(user_id)
    accent = theme["accent"]

    if server_id:
        server = Servers.get_or_none(Servers.server_id == server_id)
        stat = Stats.get_or_none((Stats.user_id == user_id) & (Stats.server_id == server_id))
        seconds, messages = (stat.seconds or 0, stat.messages or 0) if stat else (0, 0)
        rank, total = get_user_rank_in_server(user_id, server_id), get_user_count_by_server_id(server_id)
        last_30 = get_activity_sum_last_X_days(user_id, 30, server_id=server_id).get("seconds", 0)
        tracked = get_user_raw_join_date(user_id, server_id)  # first activity on this server
        scope = _name(server.servername if server else None, tr("Ce serveur", "This server", lang))
        rank_caption = tr("Rang serveur", "Server rank", lang)
    else:
        seconds, messages = profile["total_seconds"], profile["total_message"] or 0
        rank, total = profile["rank"], profile["total_user"]
        last_30 = profile["total_time_last_30d"]
        tracked = profile["raw_join_date"]  # first activity on any server
        scope = tr("Tous les serveurs", "All servers", lang)
        rank_caption = tr("Rang global", "Global rank", lang)

    # Votes belong to no server: they only add to the global card
    xp = calculate_user_xp_and_level(seconds, messages, 0 if server_id else member_votes(user_id))
    # Badges belong to the member (global figures), like the showcase of the profile page
    showcase = featured_badges(calculate_user_badges(profile, lang=lang), theme["featured"])
    # A badge showcase hidden from visitors (or a private profile) stays off the public cards
    if public and not resolve_layout(get_profile_settings(user_id), is_owner=False)["visible"]["showcase"]:
        showcase = []

    banner = theme["banner"]
    top = 210 if banner else 140          # vertical center of the avatar
    tiles_y = top + 196
    fig_h = 30 + 62 + 46
    badges_y = tiles_y + fig_h + 30
    h = (badges_y + 104 if showcase else tiles_y + fig_h) + 96

    body = ""
    if banner:
        uri = d.local_cover(banner, W, 220)
        if uri:
            body += (f'<image href="{uri}" x="0" y="0" width="{W}" height="220" preserveAspectRatio="xMidYMid slice"/>'
                     f'<defs><linearGradient id="fade" x1="0" y1="0" x2="0" y2="1">'
                     f'<stop offset="0.35" stop-color="{theme["bg"]}" stop-opacity="0"/>'
                     f'<stop offset="1" stop-color="{theme["bg"]}" stop-opacity="1"/></linearGradient></defs>'
                     f'<rect x="0" y="0" width="{W}" height="221" fill="url(#fade)"/>')

    # Identity
    av_r = 90
    body += _rank_block(W - M, top - 76, rank_caption, _int_rank(rank), total, lang)
    body += d.avatar(M + av_r + 8, top, av_r, d.remote_square(get_user_avatar_url(user_id), 2 * av_r), name, accent, "av")
    name_x = M + 2 * av_r + 52
    shown, size = d.fit_text(name.upper(), 860 - name_x, 60, 700, 38, spacing=1)
    body += d.text(name_x, top - 14, shown, size, 700, d.TEXT, spacing=1)
    title = tr(xp["title_fr"], xp["title_en"], lang)
    room = 930 - name_x   # up to the rank block
    # On a server: the level on that server; everywhere: the prestige, with its title. Plain text, like the
    # website's header line (no labels in boxes)
    level_text = (tr("Niveau {n}", "Level {n}", lang, n=xp["level"]) if server_id
                  else tr("Prestige {n} · {title}", "Prestige {n} · {title}", lang, n=xp["level"], title=title))
    body += _meta(name_x, top + 40, [(level_text, accent, 700), (scope, d.MUTED, 600)], 28, room)

    # Progress to the next level
    bar_y = top + 150
    body += d.text(M, bar_y - 16, f"{d.fmt_int(xp['total_xp'], lang)} XP", 28, 700, d.XP, italic=True)
    percent = xp["progress_percent"]
    pct = format_number(percent, 0 if float(percent).is_integer() else 1, lang)
    progress = (tr("{p} % vers le niveau {n}", "{p}% to level {n}", lang, p=pct, n=xp["level"] + 1) if server_id
                else tr("{p} % vers le prestige {n}", "{p}% to prestige {n}", lang, p=pct, n=xp["level"] + 1))
    body += d.text(W - M, bar_y - 16, progress, 24, 600, d.MUTED, "end", font="body")
    body += d.progress(M, bar_y, INNER, 14, xp["progress_percent"] / 100, accent)

    # Key figures: one line, each figure in the colour of its data type (as on the website's headers)
    figures, _ = _figures(M, tiles_y, INNER, [
        (tr("En vocal", "In voice", lang), d.fmt_hours(seconds, lang), d.VOICE),
        (tr("Messages", "Messages", lang), d.fmt_int(messages, lang), d.MESSAGES),
        (tr("Vocal 30 j", "Voice 30 d", lang), d.fmt_hours(last_30, lang), d.VOICE),
        (tr("Suivi depuis", "Tracked since", lang), d.fmt_date(tracked, lang), d.SOFT),
    ])
    body += figures

    # Showcase: the badges the member chose (or the highest tiers), in their tier color
    if showcase:
        bw = (INNER - 2 * 20) / 3
        for i, badge in enumerate(showcase[:3]):
            x = M + i * (bw + 20)
            paint = _tier_paint(badge)
            color = badge.get("color") or d.MUTED
            body += d.panel(x, badges_y, bw, 104)
            body += d.shape(x + 20, badges_y + 20, 64, 64, color, 0.16, d.CUT_S)
            body += d.pixel(PIXEL_FOR.get(BADGE_ICONS.get(badge.get("id")), "star"), x + 34, badges_y + 34, 36, paint)
            title_txt, tsize = d.fit_text(badge.get("name", ""), bw - 124, 29, 700, 21)
            body += d.text(x + 104, badges_y + 48, title_txt, tsize, 700, d.TEXT)
            body += d.text(x + 104, badges_y + 82, (badge.get("tier_label") or "").upper(), 21, 700, paint, spacing=2)

    body += _footer(h, accent)
    return d.document(W, h, body, accent, theme["bg"])


# ---------------------------------------------------------------------------
# 1b. Level-up card (server management > Levels: posted by the bot when a member levels up on a server)
# ---------------------------------------------------------------------------
def levelup_card(user_id: int, server_id: int, level: int | None = None, lang: str = "en") -> str:
    lang = card_lang(lang)
    key = ("card_levelup", int(user_id), int(server_id), level, lang)
    return card_cache.get_or_set(key, CARD_CACHE_SECONDS, lambda: _levelup_card(int(user_id), int(server_id), level, lang))


def _open_voice_seconds(user_id: int, server_id: int) -> int:
    """Time of the voice session still open on this server: the bot counts it when it checks for a new level
    (MemberServerActivity in bot/database/levelup.go), so the card counts it too."""
    try:
        row = db.execute_sql(
            "SELECT COALESCE(SUM(GREATEST(0, EXTRACT(EPOCH FROM (NOW() - joined_at))))::BIGINT, 0) FROM voice_sessions "
            "WHERE user_id = %s AND server_id = %s AND left_at IS NULL AND NOT COALESCE(is_legacy, FALSE)",
            (user_id, server_id)).fetchone()
        return int(row[0] or 0)
    except Exception:
        db.rollback()
        return 0


def _levelup_card(user_id: int, server_id: int, level: int | None, lang: str) -> str:
    user = Users.get_or_none(Users.user_id == user_id)
    if not user:
        raise CardNotFound("member")
    server = Servers.get_or_none(Servers.server_id == server_id)
    stat = Stats.get_or_none((Stats.user_id == user_id) & (Stats.server_id == server_id))
    seconds, messages = (stat.seconds or 0, stat.messages or 0) if stat else (0, 0)
    # Same figures as the bot when it announced the level: the session still in progress counts
    seconds += _open_voice_seconds(user_id, server_id)
    xp = calculate_user_xp_and_level(seconds, messages, 0)  # the level on this server (votes belong to no server)
    level = int(level or xp["level"])
    # The bar shows the way from the announced level to the next one: just reached, it starts near 0
    # (never the end of the level before, when the figures here lag behind the bot's)
    progress = xp["progress_percent"] / 100 if xp["level"] == level else (1.0 if xp["level"] > level else 0.0)
    name = _name(user.username, tr("Membre {id}", "Member {id}", lang, id=user_id))
    theme = _theme(user_id)
    accent = theme["accent"]
    h = 520

    body = ""
    # The member's banner faded in the background, when they chose one
    if theme["banner"]:
        uri = d.local_cover(theme["banner"], W, 300)
        if uri:
            body += (f'<image href="{uri}" x="0" y="0" width="{W}" height="300" preserveAspectRatio="xMidYMid slice" opacity="0.55"/>'
                     f'<defs><linearGradient id="lvfade" x1="0" y1="0" x2="0" y2="1">'
                     f'<stop offset="0.2" stop-color="{theme["bg"]}" stop-opacity="0"/>'
                     f'<stop offset="1" stop-color="{theme["bg"]}" stop-opacity="1"/></linearGradient></defs>'
                     f'<rect x="0" y="0" width="{W}" height="301" fill="url(#lvfade)"/>')

    # The new level, huge, on the right
    body += d.caption(W - M, 120, tr("Niveau", "Level", lang).upper(), 30, accent, anchor="end")
    body += d.text(W - M, 290, str(level), 190, 700, accent, "end", italic=True)

    # Who and where
    av_r = 100
    cy = 210
    body += d.avatar(M + av_r + 8, cy, av_r, d.remote_square(get_user_avatar_url(user_id), 2 * av_r), name, accent, "lv")
    x = M + 2 * av_r + 56
    room = W - M - 330 - x
    body += d.caption(x, cy - 62, tr("Niveau supérieur !", "Level up!", lang).upper(), 26, accent)
    shown, size = d.fit_text(name.upper(), room, 64, 700, 36, spacing=1)
    body += d.text(x, cy + 6, shown, size, 700, d.TEXT, spacing=1)
    scope = _name(server.servername if server else None, tr("Ce serveur", "This server", lang))
    body += _meta(x, cy + 58, [(tr("Sur {server}", "On {server}", lang, server=scope), d.MUTED, 600)], 28, room)

    # Progress to the next level, and what made it
    bar_y = 380
    body += d.text(M, bar_y - 18, f"{d.fmt_int(xp['total_xp'], lang)} XP", 30, 700, d.XP, italic=True)
    body += d.text(W - M, bar_y - 18, tr("{h} en vocal · {m} messages", "{h} in voice · {m} messages", lang,
                                          h=d.fmt_hours(seconds, lang), m=d.fmt_int(messages, lang)), 24, 600, d.MUTED, "end", font="body")
    body += d.progress(M, bar_y, INNER, 16, progress, accent)
    nxt = tr("Prochain niveau : {n}", "Next level: {n}", lang, n=level + 1)
    body += d.text(M, bar_y + 52, nxt, 23, 600, d.DIM, font="body")

    body += _footer(h, accent)
    return d.document(W, h, body, accent, theme["bg"])


# ---------------------------------------------------------------------------
# 2. Versus card (/versus, on this server or everywhere)
# ---------------------------------------------------------------------------
def _rounds(lang: str) -> list[tuple[str, str]]:
    return [("hours", tr("Temps vocal", "Voice time", lang)), ("messages", tr("Messages", "Messages", lang)),
            ("activity_30d", tr("30 derniers jours", "Last 30 days", lang)), ("rank", tr("Rang", "Rank", lang)),
            ("badges", tr("Paliers de badges", "Badge tiers", lang))]


def versus_card(user1_id: int, user2_id: int, server_id: int | None = None, lang: str = "en") -> str:
    lang = card_lang(lang)
    key = ("card_versus", int(user1_id), int(user2_id), server_id, lang)
    return card_cache.get_or_set(key, CARD_CACHE_SECONDS, lambda: _versus_card(int(user1_id), int(user2_id), server_id, lang))


def _versus_card(user1_id: int, user2_id: int, server_id: int | None, lang: str) -> str:
    from app.routes.versus import compare_user_metrics, load_user_versus_data  # the /versus page's own figures

    u1, u2 = Users.get_or_none(Users.user_id == user1_id), Users.get_or_none(Users.user_id == user2_id)
    if not u1 or not u2:
        raise CardNotFound("member")
    p1 = load_user_versus_data(u1, lang=lang, server_id=server_id)
    p2 = load_user_versus_data(u2, lang=lang, server_id=server_id)
    p1["username"] = _name(p1["username"], tr("Joueur 1", "Player 1", lang))
    p2["username"] = _name(p2["username"], tr("Joueur 2", "Player 2", lang))
    metrics = {m["key"]: m for m in compare_user_metrics(p1, p2)["metrics"]}
    rounds = [(metrics[k], caption) for k, caption in _rounds(lang) if k in metrics]
    score1 = sum(1 for m, _ in rounds if m["winner"] == "1")
    score2 = sum(1 for m, _ in rounds if m["winner"] == "2")

    # Each side wears its member's profile color; a second color when both are too alike
    _prefetch([(p1.get("avatar"), 156), (p2.get("avatar"), 156)])
    c1, c2 = _theme(user1_id)["accent"], _theme(user2_id)["accent"]
    if d.color_distance(c1, c2) < 110:
        c2 = d.SERVER if d.color_distance(c1, d.SERVER) >= 110 else d.MESSAGES

    if server_id:
        server = Servers.get_or_none(Servers.server_id == server_id)
        scope = tr("Sur {server}", "On {server}", lang, server=_name(server.servername if server else None, tr("ce serveur", "this server", lang)))
    else:
        scope = tr("Tous les serveurs", "All servers", lang)

    row_h, rows_y = 92, 420
    h = rows_y + len(rounds) * row_h + 92
    body = ""
    # Two halves tinted with the players' colors
    body += (f'<defs><linearGradient id="sides" x1="0" y1="0" x2="1" y2="0">'
             f'<stop offset="0" stop-color="{c1}" stop-opacity="0.18"/><stop offset="0.5" stop-color="{c1}" stop-opacity="0"/>'
             f'<stop offset="0.5" stop-color="{c2}" stop-opacity="0"/><stop offset="1" stop-color="{c2}" stop-opacity="0.18"/>'
             f'</linearGradient><linearGradient id="sidesfade" x1="0" y1="0" x2="0" y2="1"><stop offset="0.45" stop-color="#fff"/>'
             f'<stop offset="1" stop-color="#000"/></linearGradient><mask id="sidesmask"><rect width="{W}" height="300" fill="url(#sidesfade)"/></mask>'
             f'</defs><rect width="{W}" height="300" fill="url(#sides)" mask="url(#sidesmask)"/>')
    body += _meta(W / 2, 70, [(scope, d.MUTED, 600)], 26, 560, "middle")

    av_r = 78
    vs_half = 56  # the VS box in the middle
    for side, (p, color) in enumerate(((p1, c1), (p2, c2))):
        cx = M + av_r + 10 if side == 0 else W - M - av_r - 10
        body += d.avatar(cx, 186, av_r, d.remote_square(p.get("avatar"), 2 * av_r), p["username"], color, f"v{side}")
        anchor = "start" if side == 0 else "end"
        tx = cx + av_r + 32 if side == 0 else cx - av_r - 32
        # Room between the avatar and the VS box (a long name used to run under it): shrink, then shorten with "…"
        room = (W / 2 - vs_half - 24) - tx if side == 0 else tx - (W / 2 + vs_half + 24)
        shown, size = d.fit_text(p["username"].upper(), room, 46, 700, 26, spacing=1)
        body += d.text(tx, 180, shown, size, 700, d.TEXT, anchor, spacing=1)
        level_label = tr("Niveau {n}", "Level {n}", lang, n=p["level"]) if server_id else tr("Prestige {n}", "Prestige {n}", lang, n=p["level"])
        body += d.text(tx, 226, level_label.upper(), 28, 700, color, anchor, spacing=2)

    body += d.text(W / 2, 208, "VS", 60, 700, d.DIM, "middle", italic=True)

    # Verdict
    if score1 != score2:
        winner, color = (p1, c1) if score1 > score2 else (p2, c2)
        verdict = tr("{name} gagne {a}–{b}", "{name} wins {a}–{b}", lang, name=winner["username"], a=max(score1, score2), b=min(score1, score2))
    else:
        color, verdict = d.SOFT, tr("Égalité {a}–{b}", "It's a tie {a}–{b}", lang, a=score1, b=score2)
    body += f'<line x1="{M}" y1="300" x2="{W - M}" y2="300" stroke="{d.LINE}" stroke-width="2"/>'
    body += f'<line x1="{M}" y1="388" x2="{W - M}" y2="388" stroke="{d.LINE}" stroke-width="2"/>'
    verdict, vsize = d.fit_text(verdict.upper(), INNER - 160, 40, 700, 28, spacing=2)
    vw = d.text_width(verdict, vsize, 700) + 2 * len(verdict)
    left = W / 2 - (vw + 60) / 2   # crown + gap + text, centered together
    body += d.pixel("crown", left, 324, 40, color)
    body += d.text(left + 60, 358, verdict, vsize, 700, color, spacing=2)

    # Rounds: values on each side, winner highlighted, bar split by share
    for i, (m, caption) in enumerate(rounds):
        y = rows_y + i * row_h
        v1, v2 = m["v1"], m["v2"]
        if m["key"] == "rank":
            r1, r2 = _int_rank(v1), _int_rank(v2)
            s1, s2 = (f"#{r1}" if r1 else "—"), (f"#{r2}" if r2 else "—")
            share = (r2 / (r1 + r2)) if r1 and r2 else (1.0 if r1 else 0.0 if r2 else 0.5)  # lower is better
        else:
            fmt = (lambda v: d.fmt_hours(v * 3600, lang)) if m["key"] in ("hours", "activity_30d") else (lambda v: d.fmt_int(v, lang))
            s1, s2 = fmt(v1), fmt(v2)
            share = v1 / (v1 + v2) if (v1 or 0) + (v2 or 0) > 0 else 0.5
        w1, w2 = m["winner"] == "1", m["winner"] == "2"
        body += d.caption(W / 2, y + 30, caption, 23, anchor="middle")
        body += d.text(M, y + 36, s1, 40, 700, c1 if w1 else d.SOFT, opacity=None if w1 or not w2 else 0.5, italic=True)
        body += d.text(W - M, y + 36, s2, 40, 700, c2 if w2 else d.SOFT, "end", opacity=None if w2 or not w1 else 0.5, italic=True)
        share = max(0.03, min(0.97, share))
        bar_y = y + 54
        split = M + INNER * share
        body += (f'<rect x="{M}" y="{bar_y}" width="{split - M - 3:.1f}" height="12" rx="6" fill="{c1}" fill-opacity="{1 if not w2 else 0.35}"/>'
                 f'<rect x="{split + 3:.1f}" y="{bar_y}" width="{M + INNER - split - 3:.1f}" height="12" rx="6" fill="{c2}" fill-opacity="{1 if not w1 else 0.35}"/>')

    body += _footer(h, c1)
    return d.document(W, h, body, c1, halo=c2)


# ---------------------------------------------------------------------------
# 3. Leaderboard card (/top on a server, /alltop everywhere)
# ---------------------------------------------------------------------------
def top_card(metric: str = "voice", period: str = "all", server_id: int | None = None, lang: str = "en") -> str:
    metric = "messages" if metric == "messages" else "voice"
    period = period if period in PERIODS else "all"
    lang = card_lang(lang)
    key = ("card_top", metric, period, server_id, lang)
    return card_cache.get_or_set(key, CARD_CACHE_SECONDS, lambda: _top_card(metric, period, server_id, lang))


def _period_label(period: str, lang: str) -> str:
    return {"all": tr("Toujours", "All time", lang), "week": tr("7 derniers jours", "Last 7 days", lang),
            "month": tr("30 derniers jours", "Last 30 days", lang)}[period]


def _top_card(metric: str, period: str, server_id: int | None, lang: str) -> str:
    from app.routes.top import RANKING_CACHE_SECONDS, _compute_user_ranking, without_bots  # the /members ranking

    site_period = PERIODS[period]
    scope_key = str(server_id) if server_id else "all"
    rows = cache.get_or_set(("members", site_period, scope_key), RANKING_CACHE_SECONDS,
                            lambda: _compute_user_ranking(site_period, scope_key))
    rows = without_bots(rows)  # real members only, like the default view of the Members page
    field = "messages" if metric == "messages" else "seconds"
    top = sorted((r for r in rows if (r.get(field) or 0) > 0), key=lambda r: -r[field])[:10]
    color = d.MESSAGES if metric == "messages" else d.VOICE
    fmt = (lambda v: d.fmt_int(v, lang)) if metric == "messages" else (lambda v: d.fmt_hours(v, lang))

    if server_id:
        server = Servers.get_or_none(Servers.server_id == server_id)
        scope = _name(server.servername if server else None, tr("Ce serveur", "This server", lang))
    else:
        scope = tr("Tous les serveurs", "All servers", lang)

    _prefetch([(r.get("avatar_url"), 128 if i < 3 else 44) for i, r in enumerate(top)])
    rest = top[3:]
    list_rows = (len(rest) + 1) // 2
    h = 560 + (list_rows * 76 + 20 if rest else 0) + 84
    if not top:
        h = 420

    body = d.pixel("trophy", M, 52, 48, d.GOLD)
    title = tr("Top 10 · Messages", "Top 10 · Messages", lang) if metric == "messages" else tr("Top 10 · Vocal", "Top 10 · Voice", lang)
    title_txt, tsize = d.fit_text(title.upper(), INNER - 70, 50, 700, 32, spacing=2)
    body += d.text(M + 70, 94, title_txt, tsize, 700, d.TEXT, spacing=2)
    # Scope and period: plain text, like the website's header line
    body += _meta(M + 70, 134, [(_period_label(period, lang), color, 700), (scope, d.MUTED, 600)], 26, INNER - 70)

    if not top:
        body += d.panel(M, 160, INNER, 160)
        body += d.text(W / 2, 255, tr("Pas encore d’activité sur cette période", "No activity in this period yet", lang), 34, 600, d.MUTED, "middle", font="body")
        body += _footer(h, color)
        return d.document(W, h, body, color)

    # Podium: 2nd, 1st (raised), 3rd, in gold, silver and bronze with their number huge behind
    medals = {1: d.GOLD, 2: d.SILVER, 3: d.BRONZE}
    col_w = (INNER - 2 * 24) / 3
    for slot, place in enumerate((2, 1, 3)):
        if place > len(top):
            continue
        r = top[place - 1]
        x = M + slot * (col_w + 24)
        y = 160 if place == 1 else 196
        medal = medals[place]
        body += d.panel(x, y, col_w, 520 - y)
        cx = x + col_w / 2
        body += d.avatar(cx, y + 104, 62, d.remote_square(r.get("avatar_url"), 124), r.get("username"), medal, f"t{place}", 6)
        body += d.text(x + 28, y + 62, str(place), 46, 700, medal, italic=True)
        name, size = d.fit_text(_name(r.get("username"), tr("Membre", "Member", lang)), col_w - 40, 34, 700, 24)
        body += d.text(cx, y + 222, name, size, 700, d.TEXT, "middle")
        body += d.text(cx, y + 282, fmt(r[field]), 48, 700, color, "middle", italic=True)

    # Places 4 to 10, in two columns, rows split by thin lines (as the website's ranking lists)
    half = (INNER - 48) / 2
    for i, r in enumerate(rest):
        col, row = (0, i) if i < list_rows else (1, i - list_rows)
        x, y = M + col * (half + 48), 560 + row * 76
        if row:
            body += f'<line x1="{x:.1f}" y1="{y - 6:.1f}" x2="{x + half:.1f}" y2="{y - 6:.1f}" stroke="{d.LINE}" stroke-width="2"/>'
        body += d.text(x + 36, y + 44, str(i + 4), 30, 700, d.MUTED, "middle", italic=True)
        body += d.avatar(x + 94, y + 32, 22, d.remote_square(r.get("avatar_url"), 44), r.get("username"), d.PANEL_2, f"l{i}", 2)
        value = fmt(r[field])
        vw = d.text_width(value, 30, 700, italic=True)
        name, size = d.fit_text(_name(r.get("username"), tr("Membre", "Member", lang)), half - 160 - vw - 24, 28, 600, 22, font="body")
        body += d.text(x + 130, y + 42, name, size, 600, d.TEXT, font="body")
        body += d.text(x + half - 22, y + 44, value, 30, 700, color, "end", italic=True)

    body += _footer(h, color)
    return d.document(W, h, body, color, halo=d.GOLD)


# ---------------------------------------------------------------------------
# 4. Server card (/server)
# ---------------------------------------------------------------------------
def server_card(server_id: int, lang: str = "en", locked: bool = False) -> str:
    """The server card; locked: the public version of a private server (name, icon, padlock and totals only)."""
    lang = card_lang(lang)
    return card_cache.get_or_set(("card_server", int(server_id), lang, locked), CARD_CACHE_SECONDS,
                                 lambda: _server_card(int(server_id), lang, locked))


def _server_card(server_id: int, lang: str, locked: bool = False) -> str:
    server = Servers.get_or_none(Servers.server_id == server_id)
    if not server:
        raise CardNotFound("server")
    name = _name(server.servername, tr("Serveur {id}", "Server {id}", lang, id=server_id))
    seconds = get_total_seconds_by_server_id(server_id) or 0
    messages = get_total_message_by_server_id(server_id) or 0
    if locked:
        return _locked_server_card(server_id, name, seconds, messages, lang)
    members = get_user_count_by_server_id(server_id) or 0
    live = get_server_live_status(server_id)
    daily = get_daily_hours_diff(server_id=server_id, days=30)
    accent = d.SERVER

    h = 724
    top = 150
    body = _rank_block(W - M, top - 76, tr("Rang serveur", "Server rank", lang), get_server_rank(server_id), get_global_nb_server(), lang)
    body += d.server_icon(M + 6, top - 80, 160, d.remote_square(get_server_avatar_url(server_id), 160), name, accent, "srv")
    name_x = M + 6 + 160 + 44
    shown, size = d.fit_text(name.upper(), 860 - name_x, 58, 700, 36, spacing=1)
    body += d.text(name_x, top - 12, shown, size, 700, d.TEXT, spacing=1)
    tracked = get_server_raw_join_date(server_id)
    since = tr("Suivi depuis le {date}", "Tracked since {date}", lang, date=d.fmt_date(tracked, lang)) if tracked \
        else tr("Suivi par Hourglass", "Tracked by Hourglass", lang)
    body += _meta(name_x, top + 44, [(since, d.MUTED, 600)], 27, 860 - name_x)

    tiles_y = top + 120
    voice_now = int(live.get("voice_count") or 0)
    figures, fig_h = _figures(M, tiles_y, INNER, [
        (tr("En vocal", "In voice", lang), d.fmt_hours(seconds, lang), d.VOICE),
        (tr("Messages", "Messages", lang), d.fmt_int(messages, lang), d.MESSAGES),
        (tr("Membres", "Members", lang), d.fmt_int(members, lang), d.MEMBER),
        (tr("En vocal maintenant", "In voice now", lang), d.fmt_int(voice_now, lang), d.VOICE),
    ])
    body += figures

    # Voice hours per day over 30 days
    chart_y, chart_h = tiles_y + fig_h + 26, 210
    body += d.panel(M, chart_y, INNER, chart_h)
    values = [float(r.get("hours_this_day") or 0) for r in daily]
    total_30 = sum(values)
    body += _title(M + 28, chart_y + 46, tr("Vocal · 30 derniers jours", "Voice · last 30 days", lang), 23)
    body += d.text(W - M - 28, chart_y + 46, tr("{h} au total", "{h} in total", lang, h=d.fmt_hours(int(total_30 * 3600), lang)),
                   26, 700, d.VOICE, "end", italic=True)
    if values and max(values) > 0:
        x0, x1, y0, y1 = M + 28, W - M - 28, chart_y + 76, chart_y + chart_h - 26
        step = (x1 - x0) / max(1, len(values) - 1)
        peak = max(values)
        pts = [(x0 + i * step, y1 - (v / peak) * (y1 - y0)) for i, v in enumerate(values)]
        line = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        body += (f'<defs><linearGradient id="area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{d.VOICE}" stop-opacity="0.35"/>'
                 f'<stop offset="1" stop-color="{d.VOICE}" stop-opacity="0"/></linearGradient></defs>'
                 f'<polygon points="{x0},{y1} {line} {x1:.1f},{y1}" fill="url(#area)"/>'
                 f'<polyline points="{line}" fill="none" stroke="{d.VOICE}" stroke-width="5" stroke-linejoin="round"/>')
    else:
        body += d.text(W / 2, chart_y + 150, tr("Aucune activité vocale ces 30 derniers jours", "No voice activity in the last 30 days", lang),
                       28, 600, d.MUTED, "middle", font="body")

    body += _footer(h, accent)
    return d.document(W, h, body, accent, halo=d.VOICE)


def _locked_server_card(server_id: int, name: str, seconds: int, messages: int, lang: str) -> str:
    """Public card of a private server: name, icon, a padlock and the two totals."""
    accent = d.SERVER
    h = 520
    top = 150
    body = d.server_icon(M + 6, top - 80, 160, d.remote_square(get_server_avatar_url(server_id), 160), name, accent, "srv")
    name_x = M + 6 + 160 + 44
    shown, size = d.fit_text(name.upper(), W - M - name_x, 58, 700, 36, spacing=1)
    body += d.text(name_x, top - 12, shown, size, 700, d.TEXT, spacing=1)
    body += d.pixel("lock", name_x, top + 18, 28, d.GOLD)
    body += _meta(name_x + 40, top + 42, [(tr("Serveur privé", "Private server", lang), d.GOLD, 700)], 27, W - M - name_x - 40)
    tiles_y = top + 120
    figures, _ = _figures(M, tiles_y, INNER, [
        (tr("En vocal", "In voice", lang), d.fmt_hours(seconds, lang), d.VOICE),
        (tr("Messages", "Messages", lang), d.fmt_int(messages, lang), d.MESSAGES),
    ])
    body += figures
    body += _footer(h, accent)
    return d.document(W, h, body, accent, halo=d.VOICE)


# ---------------------------------------------------------------------------
# 4b. Automatic report card (server management > Reports: daily, weekly or monthly summary of a server)
# ---------------------------------------------------------------------------
def report_card(server_id: int, kind: str, start, lang: str = "en") -> str:
    from app.reports import KINDS, server_timezone

    lang = card_lang(lang)
    if kind not in KINDS:
        raise CardNotFound("report")
    tz = server_timezone(server_id)
    key = ("card_report", int(server_id), kind, str(start), tz, lang)
    return card_cache.get_or_set(key, CARD_CACHE_SECONDS, lambda: _report_card(int(server_id), kind, start, tz, lang))


def _period_text(kind: str, first, last, lang: str) -> str:
    from app.i18n import day_month, day_month_year, month_year

    if kind == "daily":
        return day_month_year(first.day, first.month, first.year, lang)
    if kind == "monthly":
        return month_year(first.month, first.year, lang)
    return f"{day_month(first.day, first.month, lang)} – {day_month_year(last.day, last.month, last.year, lang)}"


def _nice_scale(peak: float, steps: int = 4) -> tuple[float, float]:
    """Round step and top of a value axis in hours (e.g. 0 / 10 / 20 / 30 h, or 15 / 30 / 45 min)."""
    import math

    raw = peak / steps
    mag = 10 ** math.floor(math.log10(raw)) if raw > 0 else 1
    step = next(m * mag for m in (1, 2, 2.5, 5, 10) if m * mag >= raw)
    if step < 1:  # under an hour: steps of 5, 10, 15, 30 minutes
        step = next((m / 60 for m in (5, 10, 15, 20, 30, 60) if m / 60 >= raw), 1)
    return step, step * math.ceil(peak / step - 1e-9)


def _axis_hours(value: float, step: float, lang: str) -> str:
    """Label of a scale step: 0, 15m, 30m, 1h, 2.5h, 10h (minutes when the steps are under an hour)."""
    from app.i18n import format_number

    if value == 0:
        return "0"
    if step < 1:
        minutes = round(value * 60)
        return f"{minutes}m" if minutes < 60 or minutes % 60 else f"{minutes // 60}h"
    return f"{format_number(value, 0 if float(value).is_integer() else 1, lang)}h"


def _report_card(server_id: int, kind: str, start, tz: str, lang: str) -> str:
    from app.reports import compute_report

    server = Servers.get_or_none(Servers.server_id == server_id)
    if not server:
        raise CardNotFound("server")
    r = compute_report(server_id, kind, start, tz)
    name = _name(server.servername, tr("Serveur {id}", "Server {id}", lang, id=server_id))
    accent = d.SERVER
    title = {"daily": tr("Rapport du jour", "Daily report", lang), "weekly": tr("Rapport de la semaine", "Weekly report", lang),
             "monthly": tr("Rapport du mois", "Monthly report", lang)}[kind]
    h = 1060
    top = 150

    # Header: the server, the report and its period
    body = d.server_icon(M + 6, top - 80, 160, d.remote_square(get_server_avatar_url(server_id), 160), name, accent, "srv")
    name_x = M + 6 + 160 + 44
    body += d.caption(name_x, top - 50, title.upper(), 26, accent)
    shown, size = d.fit_text(name.upper(), W - M - name_x, 58, 700, 34, spacing=1)
    body += d.text(name_x, top + 8, shown, size, 700, d.TEXT, spacing=1)
    body += _meta(name_x, top + 58, [(_period_text(kind, r["first"], r["last"], lang), d.SOFT, 700)], 28, W - M - name_x)

    # Key figures, with the change since the period before (grey text, coloured arrow)
    tiles_y = top + 124
    since = {"daily": tr("vs la veille", "vs the day before", lang), "weekly": tr("vs semaine passée", "vs last week", lang),
             "monthly": tr("vs mois dernier", "vs last month", lang)}[kind]

    figures, fig_h = _figures(M, tiles_y, INNER, [
        (tr("En vocal", "In voice", lang), d.fmt_hours(int(r["seconds"]), lang), d.VOICE, _delta_note(r["delta_seconds"], since)),
        (tr("Messages", "Messages", lang), d.fmt_int(r["messages"], lang), d.MESSAGES, _delta_note(r["delta_messages"], since)),
        (tr("Membres actifs", "Active members", lang), d.fmt_int(r["active"], lang), d.MEMBER, _delta_note(r["delta_active"], since)),
        (tr("Nouveaux", "New", lang), d.fmt_int(r["new_members"], lang), d.XP, (tr("arrivés sur la période", "joined in the period", lang), d.DIM)),
    ], 58)
    body += figures

    # Top 5 (left) and activity over the period (right)
    block_y, block_h = tiles_y + fig_h + 24, 440
    h = block_y + block_h + 96
    left_w = 520
    body += d.panel(M, block_y, left_w, block_h)
    body += _title(M + 28, block_y + 48, tr("Top 5 · vocal", "Top 5 · voice", lang), 23)
    if r["top"]:
        _prefetch([(m["avatar"], 56) for m in r["top"]])
        for i, m in enumerate(r["top"]):
            y = block_y + 84 + i * 70
            if i:
                body += f'<line x1="{M + 28}" y1="{y - 4}" x2="{M + left_w - 28}" y2="{y - 4}" stroke="{d.LINE}" stroke-width="2"/>'
            rank_color = (d.GOLD, d.SILVER, d.BRONZE)[i] if i < 3 else d.MUTED
            body += d.text(M + 28, y + 40, f"{i + 1}", 34, 700, rank_color, italic=True)
            body += d.avatar(M + 100, y + 28, 26, d.remote_square(m["avatar"], 56), m["name"], rank_color, f"r{i}", ring_width=3)
            who, wsize = d.fit_text(_name(m["name"], "?"), left_w - 300, 28, 700, 20)
            body += d.text(M + 142, y + 38, who, wsize, 700, d.TEXT)
            body += d.text(M + left_w - 28, y + 30, d.fmt_hours(int(m["seconds"]), lang), 26, 700, d.VOICE, "end", italic=True)
            body += d.text(M + left_w - 28, y + 56, tr("{n} messages", "{n} messages", lang, n=d.fmt_int(m["messages"], lang)),
                           19, 600, d.DIM, "end", font="body")
    else:
        body += d.text(M + left_w / 2, block_y + block_h / 2, tr("Aucune activité", "No activity", lang), 28, 600, d.MUTED, "middle", font="body")

    cx, cw = M + left_w + 20, INNER - left_w - 20
    body += d.panel(cx, block_y, cw, block_h)
    chart_title = tr("Vocal par heure", "Voice per hour", lang) if kind == "daily" else tr("Vocal par jour", "Voice per day", lang)
    body += _title(cx + 28, block_y + 48, chart_title, 23)
    if r["peak_hour"] is not None:
        peak = tr("Heure de pointe : {h}", "Peak hour: {h}", lang, h=(f"{r['peak_hour']}h" if lang == "fr" else f"{r['peak_hour']}:00"))
        body += d.text(cx + cw - 28, block_y + 48, peak, 23, 700, d.XP, "end")
    values = [x["hours"] for x in r["series"]]
    x0, x1, y0, y1 = cx + 28 + 70, cx + cw - 28, block_y + 96, block_y + block_h - 56
    if values and max(values) > 0:
        n = len(values)
        gap = 4 if n > 20 else 8
        bw = max(3.0, (x1 - x0 - gap * (n - 1)) / n)
        peak_v = max(values)
        # Scale on the left: 3 to 5 round steps (minutes under an hour), thin lines behind the bars
        step, top_v = _nice_scale(peak_v)
        k = 0
        while k * step <= top_v + 1e-9:
            gy = y1 - (k * step / top_v) * (y1 - y0)
            body += f'<line x1="{x0:.1f}" y1="{gy:.1f}" x2="{x1:.1f}" y2="{gy:.1f}" stroke="{d.LINE}" stroke-width="{2 if k == 0 else 1}"/>'
            body += d.text(x0 - 14, gy + 7, _axis_hours(k * step, step, lang), 19, 600, d.DIM, "end", font="body")
            k += 1
        for i, v in enumerate(values):
            bh = (v / top_v) * (y1 - y0)
            bx = x0 + i * (bw + gap)
            if bh > 0:
                body += f'<rect x="{bx:.1f}" y="{y1 - bh:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="{min(4, bw / 2, bh / 2):.1f}" fill="{d.VOICE}" fill-opacity="{1 if v == peak_v else 0.75}"/>'
        # A few labels under the bars
        if kind == "daily":
            marks = [(i, f"{i}h" if lang == "fr" else f"{i}:00") for i in (0, 6, 12, 18, 23)]
        else:
            step = 1 if n <= 7 else 7
            marks = [(i, f"{r['series'][i]['key'].day}") for i in range(0, n, step)]
        for i, label in marks:
            body += d.text(x0 + i * (bw + gap) + bw / 2, y1 + 34, label, 20, 600, d.DIM, "middle", font="body")
    else:
        body += d.text(cx + cw / 2, block_y + block_h / 2, tr("Aucune activité vocale", "No voice activity", lang), 28, 600, d.MUTED, "middle", font="body")

    body += _footer(h, accent)
    return d.document(W, h, body, accent, halo=d.VOICE)


# ---------------------------------------------------------------------------
# 5. Help and error cards (embeddable SVG only; the bot answers /help with text)
# ---------------------------------------------------------------------------
def _help_commands(lang: str) -> list[tuple[str, str]]:
    return [
        ("/stats [user]", tr("Tes statistiques sur ce serveur", "Your stats on this server", lang)),
        ("/allstats [user]", tr("Tes statistiques sur tous les serveurs", "Your stats across every server", lang)),
        ("/top [type] [period] [scope]", tr("Top 10 de ce serveur", "Top 10 of this server", lang)),
        ("/alltop", tr("Top 10 de tous les serveurs", "Top 10 of every server", lang)),
        ("/versus <p1> <p2> [scope]", tr("Duel entre deux membres", "Head-to-head duel between two members", lang)),
        ("/server", tr("Statistiques de ce serveur", "Statistics of this server", lang)),
        ("/help", tr("Toutes les commandes", "Every command", lang)),
    ]


def help_card(lang: str = "en") -> str:
    lang = card_lang(lang)
    commands = _help_commands(lang)
    h = 150 + len(commands) * 76 + 78
    body = d.pixel("hourglass", M, 52, 48, d.ACCENT)
    body += d.text(M + 70, 94, tr("Commandes Hourglass", "Hourglass commands", lang).upper(), 50, 700, d.TEXT, spacing=2)
    for i, (cmd, desc) in enumerate(commands):
        y = 150 + i * 76
        body += f'<line x1="{M}" y1="{y - 6}" x2="{W - M}" y2="{y - 6}" stroke="{d.LINE}" stroke-width="2"/>'
        body += d.text(M + 26, y + 43, cmd, 30, 700, d.ACCENT)
        desc, size = d.fit_text(desc, INNER - 520, 28, 400, 22, font="body")
        body += d.text(W - M - 26, y + 43, desc, size, 400, d.SOFT, "end", font="body")
    body += _footer(h, d.ACCENT)
    return d.document(W, h, body, d.ACCENT)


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


# ---------------------------------------------------------------------------
# 9. Wrapped: a member's year (routes/wrapped.py), the recap as an image to share
# ---------------------------------------------------------------------------
def wrapped_card(w: dict, member: dict, lang: str, styles: dict) -> str:
    lang = card_lang(lang)
    accent = d.MEMBER
    h = 760
    top = 150
    name = _name(member.get("name"), "?")
    body = d.avatar(M + 86, top - 2, 80, d.remote_square(member.get("avatar"), 160), name, accent, "me")
    name_x = M + 86 + 80 + 40
    body += d.text(name_x, top - 46, f"WRAPPED {w['year']}", 26, 700, accent, spacing=4)
    shown, size = d.fit_text(name.upper(), W - M - name_x, 58, 700, 34, spacing=1)
    body += d.text(name_x, top + 14, shown, size, 700, d.TEXT, spacing=1)
    title, line, _icon = styles.get(w.get("style") or "chill", styles["chill"])
    body += _meta(name_x, top + 60, [(title, d.GOLD, 700), (line, d.MUTED, 600)], 25, W - M - name_x)

    def top_note(pct):
        return (tr("Top {n} %", "Top {n}%", lang, n=pct), d.GOLD) if pct and pct <= 50 else None

    figures, fig_h = _figures(M, top + 110, INNER, [
        (tr("En vocal", "In voice", lang), d.fmt_hours(w["voice"], lang), d.VOICE, top_note(w.get("top_voice"))),
        (tr("Messages", "Messages", lang), d.fmt_int(w["messages"], lang), d.MESSAGES, top_note(w.get("top_messages"))),
        (tr("Jours actifs", "Active days", lang), f"{w['active_days']}", d.XP, top_note(w.get("top_days"))),
        (tr("Série record", "Best streak", lang), tr("{n} j", "{n} d", lang, n=w.get("streak", 0)), d.SERVER),
    ], 58)
    body += figures

    rows_y = top + 110 + fig_h + 36
    items = []
    if w.get("servers"):
        items.append((tr("Serveur préféré", "Favorite server", lang), w["servers"][0]["name"]))
    if w.get("friends"):
        items.append((tr("Meilleur ami", "Best friend", lang), "@" + w["friends"][0]["name"]))
    if w.get("best_day"):
        from datetime import date as _date
        items.append((tr("Meilleur jour", "Best day", lang), d.fmt_date(_date.fromisoformat(w["best_day"]["date"]), lang)))
    if items:
        cw = INNER / len(items)
        body += d.panel(M, rows_y, INNER, 124)
        for i, (cap, value) in enumerate(items):
            x = M + 28 + i * cw
            body += d.caption(x, rows_y + 46, cap.upper(), 20, d.DIM)
            shown, size = d.fit_text(value, cw - 48, 34, 700, 22, font="body")
            body += d.text(x, rows_y + 92, shown, size, 700, d.TEXT, font="body")
    body += _footer(h, accent)
    return d.document(W, h, body, accent, halo=d.VOICE)
