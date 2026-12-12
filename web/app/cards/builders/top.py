"""Leaderboard card (/top on a server, /alltop everywhere)."""

from app.cache import cache
from app.cards import design as d
from app.database import Servers
from app.i18n import tr
from app.cards.builders.common import (
    W, M, INNER, CARD_CACHE_SECONDS, card_cache, PERIODS, card_lang, _prefetch, _name, _footer, _meta,
)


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
    from app.stats.rankings import RANKING_CACHE_SECONDS, compute_user_ranking, without_bots

    site_period = PERIODS[period]
    scope_key = str(server_id) if server_id else "all"
    rows = cache.get_or_set(("members", site_period, scope_key), RANKING_CACHE_SECONDS,
                            lambda: compute_user_ranking(site_period, scope_key))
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
