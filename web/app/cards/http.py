"""HTTP side of the card images, shared by the card routes and the Wrapped: the card language asked in the address
(?lang=) and the PNG answer of the link previews (og:image)."""

from flask import Response, abort, request

from app.cards import builders
from app.cards.design import to_png

OG_CACHE_SECONDS = 600


def request_lang() -> str:
    return builders.card_lang(request.args.get("lang"))


def og_png(key: tuple, build) -> Response:
    """A card as PNG for link previews, cached 10 minutes (404 when what it shows does not exist)."""
    try:
        png = builders.card_cache.get_or_set(("og_png",) + key, OG_CACHE_SECONDS, lambda: to_png(build()))
    except builders.CardNotFound:
        abort(404)
    resp = Response(png, mimetype="image/png")
    resp.headers["Cache-Control"] = f"public, max-age={OG_CACHE_SECONDS}"
    return resp
