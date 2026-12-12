"""Automatic report card (server management > Reports: daily, weekly or monthly summary of a server)."""

from app.cards import design as d
from app.database import Servers
from app.stats.totals import get_server_avatar_url
from app.i18n import format_number, tr
from app.cards.builders.common import (
    W, M, INNER, CARD_CACHE_SECONDS, card_cache, card_lang, _prefetch, CardNotFound, _name, _footer, _meta, _title,
    _figures, _delta_note,
)


# ---------------------------------------------------------------------------
# 4b. Automatic report card (server management > Reports: daily, weekly or monthly summary of a server)
# ---------------------------------------------------------------------------
def report_card(server_id: int, kind: str, start, lang: str = "en") -> str:
    from app.servers.reports import KINDS, server_timezone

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

    if value == 0:
        return "0"
    if step < 1:
        minutes = round(value * 60)
        return f"{minutes}m" if minutes < 60 or minutes % 60 else f"{minutes // 60}h"
    return f"{format_number(value, 0 if float(value).is_integer() else 1, lang)}h"


def _report_card(server_id: int, kind: str, start, tz: str, lang: str) -> str:
    from app.servers.reports import compute_report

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
