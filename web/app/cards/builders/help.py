"""Help and error cards (embeddable SVG only; the bot answers /help with text)."""

from app.cards import design as d
from app.i18n import tr
from app.cards.builders.common import W, M, INNER, card_lang, _footer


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
