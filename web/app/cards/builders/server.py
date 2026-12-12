"""Server card (/server)."""

from app.cards import design as d
from app.database import Servers
from app.stats.presence import get_server_live_status
from app.stats.progression import get_daily_hours_diff
from app.stats.totals import (
    get_global_nb_server, get_server_avatar_url, get_server_rank, get_server_raw_join_date,
    get_total_message_by_server_id, get_total_seconds_by_server_id, get_user_count_by_server_id,
)
from app.i18n import tr
from app.cards.builders.common import (
    W, M, INNER, CARD_CACHE_SECONDS, card_cache, card_lang, CardNotFound, _name, _footer, _meta, _title, _figures,
    _rank_block,
)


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
