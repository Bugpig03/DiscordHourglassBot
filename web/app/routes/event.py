"""Le sablier enneigé (Christmas 2026 event): the clicker page and its JSON calls (members only, see app/events/christmas.py)."""

from flask import Blueprint, jsonify, redirect, render_template, request

from app.auth import get_current_user
from app.events import christmas as game
from app.events.badges import badge_icon
from app.i18n import current_lang, tr
from app.security import valid_csrf

event_bp = Blueprint("event", __name__)


def _member() -> int | None:
    user = get_current_user()
    return int(user["id"]) if user else None


def _ranking_payload(user_id: int | None) -> dict:
    return {**game.standings(user_id, 10), "community": game.community()}


@event_bp.route("/sablier-enneige", methods=["GET"])
def christmas():
    lang = current_lang()
    user_id = _member()
    status = game.status()
    upgrades = [{"key": u[0], "name": tr(u[1], u[2], lang), "what": tr(u[3], u[4], lang), "icon": u[5], "kind": u[6], "value": u[8], "base": u[7], "growth": game.GROWTH_OF.get(u[0], game.GROWTH),
                 "shared": u[0] not in game.NO_CLICK_SHARE,
                 "once": u[6] in game.ONCE} for u in game.UPGRADES]
    me = None
    if user_id and status == "open":
        me = game.state(user_id)
    elif user_id and status == "closed":
        place, _players = game.rank_of(user_id)
        me = {"place": place}
    return render_template(
        "event_christmas.html",
        status=status,
        start_iso=game.start().isoformat() + "Z",
        end_iso=game.end().isoformat() + "Z",
        upgrades=upgrades,
        me=me,
        ranking=_ranking_payload(user_id),
        participant_min=game.PARTICIPANT_MIN,
        growth=game.GROWTH,
        max_level=game.MAX_LEVEL,
        sprite=game.sprite_svg(12),
        badge_icons={"participant": badge_icon(None, 40), **{f"top{n}": badge_icon(n, 40) for n in range(1, 6)}},
    )


def _guard():
    """JSON calls: a signed-in member and the page's CSRF token. None when allowed, else the error response."""
    if not _member():
        return jsonify({"error": "login"}), 401
    if not valid_csrf(request.headers.get("X-CSRF-Token")):
        return jsonify({"error": "csrf"}), 400
    return None


@event_bp.route("/sablier-enneige/sync", methods=["POST"])
def christmas_sync():
    refused = _guard()
    if refused:
        return refused
    body = request.get_json(silent=True) or {}
    try:
        clicks = int(body.get("clicks") or 0)
    except (TypeError, ValueError):
        clicks = 0
    user_id = _member()
    view = game.sync(user_id, clicks)
    view["place"], view["players"] = game.rank_of(user_id)
    return jsonify(view)


@event_bp.route("/sablier-enneige/buy", methods=["POST"])
def christmas_buy():
    refused = _guard()
    if refused:
        return refused
    body = request.get_json(silent=True) or {}
    amount = body.get("amount")
    amount = "max" if amount == "max" else 10 if amount == 10 else 1
    view, error = game.buy(_member(), str(body.get("key") or ""), amount)
    view["error"] = error
    return jsonify(view), (200 if not error else 409)


@event_bp.route("/sablier-enneige/golden", methods=["POST"])
def christmas_golden():
    refused = _guard()
    if refused:
        return refused
    view, error = game.golden(_member())
    view["error"] = error
    return jsonify(view), (200 if not error else 409)


@event_bp.route("/sablier-enneige/ranking", methods=["GET"])
def christmas_ranking():
    return jsonify(_ranking_payload(_member()))


@event_bp.route("/noel", methods=["GET"])
def christmas_old_address():
    """First address of the event: kept so old links still work."""
    return redirect("/sablier-enneige", code=301)
