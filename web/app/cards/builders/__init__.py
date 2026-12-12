"""Stat cards: data (reusing the website's own computations) and layout, in the language of the Discord member who
asked (French, English, Spanish, Portuguese, Italian, German, Polish, Turkish or Russian; the other site languages
fall back to English until the cards have fonts for their scripts).

Canvas sizes are 2x (1200 px wide); see app.cards.design for the readability rules.
"""

from app.cards.builders.common import CARD_LANGS, CardNotFound, card_cache, card_lang, error_card, not_found_card, resolve_user_id
from app.cards.builders.help import help_card
from app.cards.builders.levelup import levelup_card
from app.cards.builders.member import member_card
from app.cards.builders.report import report_card
from app.cards.builders.server import server_card
from app.cards.builders.top import top_card
from app.cards.builders.versus import versus_card
from app.cards.builders.wrapped import wrapped_card

__all__ = [
    "CARD_LANGS", "CardNotFound", "card_cache", "card_lang", "error_card", "help_card", "levelup_card", "member_card",
    "not_found_card", "report_card", "resolve_user_id", "server_card", "top_card", "versus_card", "wrapped_card",
]
