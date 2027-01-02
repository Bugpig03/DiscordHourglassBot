"""Member card (/stats on a server, /allstats everywhere)."""

from app.events.badges import event_badges
from app.cards import design as d
from app.database import Servers, Stats, Users
from app.stats.totals import (
    get_activity_sum_last_X_days, get_user_avatar_url, get_user_count_by_server_id, get_user_rank_in_server,
    get_user_raw_join_date,
)
from app.profile.gamification import calculate_user_badges, calculate_user_xp_and_level, member_votes
from app.i18n import format_number, tr
from app.profile.records import featured_badges
from app.profile.settings import get_profile_settings, resolve_layout
from app.cards.builders.common import (
    W, M, INNER, CARD_CACHE_SECONDS, card_cache, BADGE_ICONS, PIXEL_FOR, card_lang, CardNotFound, _theme, _name,
    _footer, _meta, _figures, _rank_block, _int_rank, _tier_paint,
)


# ---------------------------------------------------------------------------
# 1. Member card (/stats on a server, /allstats everywhere)
# ---------------------------------------------------------------------------
def member_card(user_id: int, server_id: int | None = None, lang: str = "en", public: bool = False) -> str:
    """Member card; public=True (website embeds and link previews) follows the profile's privacy settings."""
    lang = card_lang(lang)
    key = ("card_member", int(user_id), server_id, lang, public)
    return card_cache.get_or_set(key, CARD_CACHE_SECONDS, lambda: _member_card(int(user_id), server_id, lang, public))


def _member_card(user_id: int, server_id: int | None, lang: str, public: bool = False) -> str:
    from app.pages.profile import load_user_profile_stats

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
    showcase = featured_badges(calculate_user_badges(profile, lang=lang) + event_badges(user_id, lang), theme["featured"])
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
            body += d.pixel(badge.get("pixel") or PIXEL_FOR.get(BADGE_ICONS.get(badge.get("id")), "star"), x + 34, badges_y + 34, 36, paint)
            title_txt, tsize = d.fit_text(badge.get("name", ""), bw - 124, 29, 700, 21)
            body += d.text(x + 104, badges_y + 48, title_txt, tsize, 700, d.TEXT)
            tier, tier_size = d.fit_text((badge.get("tier_label") or "").upper(), bw - 120, 21, 700, 15, spacing=2)
            body += d.text(x + 104, badges_y + 82, tier, tier_size, 700, paint, spacing=2)

    body += _footer(h, accent)
    return d.document(W, h, body, accent, theme["bg"])
