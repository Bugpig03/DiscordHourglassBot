"""Versus card (/versus, on this server or everywhere)."""

from app.cards import design as d
from app.database import Servers, Users
from app.i18n import tr
from app.cards.builders.common import (
    W, M, INNER, CARD_CACHE_SECONDS, card_cache, card_lang, _prefetch, CardNotFound, _theme, _name, _footer, _meta,
    _int_rank,
)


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
    from app.pages.versus import compare_user_metrics, load_user_versus_data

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
