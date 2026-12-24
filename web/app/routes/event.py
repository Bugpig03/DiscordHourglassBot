"""Le sablier enneigé (Christmas 2026 event): the clicker page and its JSON calls (members only, see app/events/christmas.py)."""

import os

from flask import Blueprint, jsonify, redirect, render_template, request

from app.auth import get_current_user
from app.admin.access import is_admin
from app.admin.audience import on_mobile
from app.events import chat
from app.events import christmas as game
from app.events.badges import badge_icon
from app.i18n import current_lang, tr
from app.security import valid_csrf

event_bp = Blueprint("event", __name__)

# Files of the game page: their change means a new version of the game (local run, without an image version)
_GAME_FILES = ("static/js/pages/event_christmas.js", "static/css/pages/event_christmas.css", "templates/event_christmas.html")


def build() -> str:
    """Version of the game this server gives: the version of the running image, else the last change of the files of
    the game page. A page left open compares it with its own (X-Build) and reloads to get the new one."""
    from app.config import running_version
    running = running_version()
    if running:
        return running[0]
    app_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    try:
        return str(int(max(os.path.getmtime(os.path.join(app_dir, f)) for f in _GAME_FILES)))
    except OSError:
        return ""


@event_bp.after_request
def _say_build(response):
    if request.path.startswith("/sablier-enneige"):
        response.headers["X-Build"] = build()
    return response


def _member() -> int | None:
    user = get_current_user()
    return int(user["id"]) if user else None


RANK_PAGE = 10  # players per page of the ranking


def _community() -> dict:
    """The shared goal. The texts of a secret step (2 and 3) only leave the server once the one before is
    reached: secret holds those revealed, the current one last."""
    goal = game.community()
    goal["secret"] = []
    lang, year = current_lang(), game.KEY.rsplit("-", 1)[-1]
    if goal["step"] >= 2:
        title = tr("Tous ensemble II Neige {y}", "All together II Snow {y}", lang, y=year)
        goal["secret"].append({
            "step": 2,
            "title": tr("Objectif commun · étape 2", "Shared goal · step 2", lang),
            "info": tr("La première étape est réussie : chaque participant a gagné son badge. Si vous atteignez aussi celle-ci avant la fin, il devient « {badge} », en version mythique.",
                       "The first step is done: every participant has earned their badge. If you also reach this one before the end, it becomes « {badge} », in a mythic version.", lang, badge=title),
            "toast": tr("Objectif commun atteint ! Une deuxième étape se dévoile…", "Shared goal reached! A second step is revealed…", lang),
            "badge": {"title": title, "text": tr("Si l’étape 2 est atteinte : remplace le précédent", "If step 2 is reached: replaces the previous one", lang),
                      "icon": str(badge_icon(None, 40, step=2))},
        })
    if goal["step"] >= 3:
        title = tr("Tous ensemble III Neige {y}", "All together III Snow {y}", lang, y=year)
        goal["secret"].append({
            "step": 3,
            "title": tr("Objectif commun · étape 3", "Shared goal · step 3", lang),
            "info": tr("Les deux premières étapes sont réussies. Si vous atteignez aussi la dernière avant la fin, le badge de chaque participant devient « {badge} ».",
                       "The first two steps are done. If you also reach the last one before the end, the badge of every participant becomes « {badge} ».", lang, badge=title),
            "toast": tr("Étape 2 atteinte ! Une troisième étape se dévoile…", "Step 2 reached! A third step is revealed…", lang),
            "badge": {"title": title, "text": tr("Si l’étape 3 est atteinte : remplace le précédent", "If step 3 is reached: replaces the previous one", lang),
                      "icon": str(badge_icon(None, 40, step=3))},
        })
    return goal


def _ranking_payload(user_id: int | None, page: int = 1) -> dict:
    return {**game.standings(user_id, RANK_PAGE, page), "community": _community(),
            "producers": game.producers(user_id, RANK_PAGE, page), "per_page": RANK_PAGE}


@event_bp.route("/sablier-enneige", methods=["GET"])
def christmas():
    lang = current_lang()
    user_id = _member()
    status = game.status()
    upgrades = [{"key": u[0], "name": tr(u[1], u[2], lang), "what": tr(u[3], u[4], lang), "icon": u[5], "kind": u[6], "value": u[8], "base": u[7], "growth": game.GROWTH_OF.get(u[0], game.GROWTH), "soft": game.SOFT_OF.get(u[0]),
                 "max": game.max_level(u[0]), "need": game.NEEDS.get(u[0]),
                 "shared": u[0] not in game.NO_CLICK_SHARE, "rated": u[0] == game.CLICK_RATE_OF,
                 "step": game.ADD_STEP if u[6] == "auto_add" else None,
                 "once": u[6] in game.ONCE} for u in game.UPGRADES]
    me = None
    if user_id and status == "open":
        me = _play(game.state(user_id))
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
        badge_icons={"participant": badge_icon(None, 40), "together": badge_icon(None, 40), **{f"top{n}": badge_icon(n, 40) for n in range(1, 6)}},
        season=game.KEY.rsplit("-", 1)[-1],
        build=build(),
    )


def _play(view: dict) -> dict:
    """The member's game for the page, with the secret duos in their language."""
    view["duos"] = game.duos(view["levels"], current_lang())
    return view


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
    potato = body.get("potato")
    view = game.sync(user_id, clicks, on_mobile(), potato if isinstance(potato, bool) else None)
    view["place"], view["players"] = game.rank_of(user_id)
    return jsonify(_play(view))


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
    return jsonify(_play(view)), (200 if not error else 409)


@event_bp.route("/sablier-enneige/golden", methods=["POST"])
def christmas_golden():
    refused = _guard()
    if refused:
        return refused
    view, error = game.golden(_member())
    view["error"] = error
    return jsonify(_play(view)), (200 if not error else 409)


@event_bp.route("/sablier-enneige/bear", methods=["POST"])
def christmas_bear():
    refused = _guard()
    if refused:
        return refused
    view, error = game.wake_bear(_member())
    view["error"] = error
    return jsonify(_play(view)), (200 if not error else 409)


@event_bp.route("/sablier-enneige/gift", methods=["POST"])
def christmas_gift():
    refused = _guard()
    if refused:
        return refused
    view, error = game.open_gift(_member())
    view["error"] = error
    return jsonify(_play(view)), (200 if not error else 409)


@event_bp.route("/sablier-enneige/tree", methods=["POST"])
def christmas_tree():
    """The next gift at the foot of the big tree (25 December)."""
    refused = _guard()
    if refused:
        return refused
    view, error = game.open_tree(_member())
    view["error"] = error
    return jsonify(_play(view)), (200 if not error else 409)


@event_bp.route("/sablier-enneige/ranking", methods=["GET"])
def christmas_ranking():
    page = min(max(1, request.args.get("page", 1, type=int)), 10_000)
    return jsonify(_ranking_payload(_member(), page))


@event_bp.route("/sablier-enneige/chat", methods=["GET"])
def christmas_chat():
    """Messages after ?after= (the latest ones when 0), the ids removed lately, and the member's pixel emoji."""
    user_id = _member()
    if not user_id:
        return jsonify({"error": "login"}), 401
    try:
        after = int(request.args.get("after") or 0)
    except ValueError:
        after = 0
    data = chat.messages(user_id, after)
    if not after:
        data["emoji"] = chat.emoji_of(chat.levels_of(user_id))
        data["admin"] = is_admin()
    return jsonify(data)


@event_bp.route("/sablier-enneige/chat", methods=["POST"])
def christmas_chat_post():
    refused = _guard()
    if refused:
        return refused
    body = request.get_json(silent=True) or {}
    message, error = chat.post(_member(), str(body.get("text") or "")[:2000])
    if error:
        return jsonify({"error": error}), 409
    return jsonify({"message": message})


@event_bp.route("/sablier-enneige/chat/emoji", methods=["GET"])
def christmas_chat_emoji():
    """The member's pixel emoji again (after a purchase unlocked some)."""
    user_id = _member()
    if not user_id:
        return jsonify({"error": "login"}), 401
    return jsonify({"emoji": chat.emoji_of(chat.levels_of(user_id))})


@event_bp.route("/sablier-enneige/chat/<int:message_id>/delete", methods=["POST"])
def christmas_chat_delete(message_id: int):
    refused = _guard()
    if refused:
        return refused
    return jsonify({"removed": chat.delete(message_id, _member(), is_admin())})


@event_bp.route("/noel", methods=["GET"])
def christmas_old_address():
    """First address of the event: kept so old links still work."""
    return redirect("/sablier-enneige", code=301)
