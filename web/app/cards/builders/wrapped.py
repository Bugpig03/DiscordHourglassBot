"""Wrapped: a member's year (routes/wrapped.py), the recap as an image to share."""

from app.cards import design as d
from app.i18n import tr
from app.cards.builders.common import W, M, INNER, card_lang, _name, _footer, _meta, _figures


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
