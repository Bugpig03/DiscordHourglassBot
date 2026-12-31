"""Le sablier enneigé (Christmas 2026 event): the clicker page and its JSON calls (members only, see app/events/christmas.py)."""

import os
from datetime import timedelta

from flask import Blueprint, abort, jsonify, make_response, redirect, render_template, request

from app.auth import get_current_user
from app.admin.access import is_admin, is_game_admin
from app.admin.audience import on_mobile
from app.database import utc_now
from app.events import chat
from app.events import christmas as game
from app.events import elves
from app.events import recap
from app.events import stats
from app.events.badges import _short, badge_icon, elf_face, reformed_face, snowman
from app.i18n import current_lang, tr
from app.security import valid_csrf

event_bp = Blueprint("event", __name__)

# Files of the game page: their change means a new version of the game (local run, without an image version)
_GAME_FILES = ("static/js/pages/event_christmas.js", "static/js/pages/event_honey.js", "static/js/pages/event_sled.js", "static/js/pages/event_shine.js", "static/css/pages/event_christmas.css", "templates/event_christmas.html",
               "static/js/story.js", "static/js/story_sound.js", "static/css/pages/event_end.css", "templates/event_slides.html")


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
    """The shared goal. The texts of a secret step (2 to 4) only leave the server once the one before is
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
        })
    if goal["step"] >= 3:
        title = tr("Tous ensemble III Neige {y}", "All together III Snow {y}", lang, y=year)
        goal["secret"].append({
            "step": 3,
            "title": tr("Objectif commun · étape 3", "Shared goal · step 3", lang),
            "info": tr("Les deux premières étapes sont réussies. Si vous atteignez aussi la dernière avant la fin, le badge de chaque participant devient « {badge} ».",
                       "The first two steps are done. If you also reach the last one before the end, the badge of every participant becomes « {badge} ».", lang, badge=title),
            "toast": tr("Étape 2 atteinte ! Une troisième étape se dévoile…", "Step 2 reached! A third step is revealed…", lang),
        })
    if goal["step"] >= 4:
        title = tr("Tous ensemble IV Neige {y}", "All together IV Snow {y}", lang, y=year)
        goal["secret"].append({
            "step": 4,
            "title": tr("Objectif commun · étape 4", "Shared goal · step 4", lang),
            "info": tr("Les trois premières étapes sont réussies. Si vous atteignez aussi celle-ci avant la fin, le badge de chaque participant devient « {badge} ». Sinon, chacun garde celui de l’étape 3.",
                       "The first three steps are done. If you also reach this one before the end, the badge of every participant becomes « {badge} ». If not, everyone keeps the one of step 3.", lang, badge=title),
            "toast": tr("Étape 3 atteinte ! Une quatrième étape se dévoile…", "Step 3 reached! A fourth step is revealed…", lang),
        })
    # One badge only: the best step reached
    best = goal.pop("reached")
    goal["badge"] = {
        "step": best, "icon": str(badge_icon(None, 40, step=max(1, best))),
        "title": [tr("Tous ensemble Neige {y}", "All together Snow {y}", lang, y=year), tr("Tous ensemble II Neige {y}", "All together II Snow {y}", lang, y=year),
                  tr("Tous ensemble III Neige {y}", "All together III Snow {y}", lang, y=year), tr("Tous ensemble IV Neige {y}", "All together IV Snow {y}", lang, y=year)][max(0, best - 1)],
        "text": tr("Objectif commun atteint : seul le palier le plus haut donne son badge", "Shared goal reached: only the highest step gives its badge", lang) if best
        else tr("Si l’objectif commun est atteint", "If the shared goal is reached", lang),
    }
    return goal


def _ranking_payload(user_id: int | None, page: int = 1, final: bool | None = None, group: str = "all") -> dict:
    ranking, producers = game.standings(user_id, RANK_PAGE, page, final, group), game.producers(user_id, RANK_PAGE, page, group)
    shown = {int(p["user_id"]) for view in (ranking, producers) for p in view["top"] + view["around"]}
    return {**ranking, "letters": game.letters_out(), "community": _community(), "producers": producers, "making": {} if final else game.making(shown), "per_page": RANK_PAGE}


def _preview() -> bool:
    """?preview=1: the end of the event as it would be right now, before it comes (the game's admin only)."""
    return request.args.get("preview") == "1" and is_game_admin() and game.status() == "open"


@event_bp.route("/sablier-enneige", methods=["GET"])
def christmas():
    lang = current_lang()
    user_id = _member()
    preview = _preview()
    status = "closed" if preview else game.status()
    upgrades = [{"key": u[0], "name": tr(u[1], u[2], lang), "what": tr(u[3], u[4], lang), "icon": u[5], "kind": u[6], "value": u[8], "base": u[7], "growth": game.GROWTH_OF.get(u[0], game.GROWTH), "soft": game.SOFT_OF.get(u[0]),
                 "max": game.max_level(u[0]), "need": game.NEEDS.get(u[0]),
                 "shared": u[0] not in game.NO_CLICK_SHARE, "rated": u[0] == game.CLICK_RATE_OF,
                 "step": game.ADD_STEP if u[6] == "auto_add" else None,
                 "once": u[6] in game.ONCE} for u in game.UPGRADES]
    me = None
    if user_id and status == "open":
        me = _play(game.state(user_id))
    elif user_id and status == "closed":
        me = game.frozen(user_id)
        me = _play(me) if me else None
    return render_template(
        "event_christmas.html",
        status=status,
        start_iso=game.start().isoformat() + "Z",
        end_iso=game.end().isoformat() + "Z",
        upgrades=upgrades,
        me=me,
        ranking=_ranking_payload(user_id, final=True if preview else None),
        participant_min=game.PARTICIPANT_MIN,
        growth=game.GROWTH,
        max_level=game.MAX_LEVEL,
        sprite=game.sprite_svg(12),
        letters_out=game.letters_out(),
        party=game.party(),
        bells_out=game.bells_out(),
        eve=game.eve(),
        year_percent=round(game.year_bonus(utc_now()) * 100) or round(game.PARTY_BONUS * 100),
        goal_text=_short(game.goal_steps()[-1], lang).replace(" ", "\u00a0"),
        badge_icons={"participant": badge_icon(None, 40), "nice": elf_face(False), "naughty": elf_face(True), "reformed": reformed_face(), "owner": snowman(), "nice_big": elf_face(False, 36), "naughty_big": elf_face(True, 36), **{f"top{n}": badge_icon(n, 40) for n in range(1, game.TOP + 1)}},
        season=game.KEY.rsplit("-", 1)[-1],
        build=build(),
        preview=preview,
        chat_open=chat.is_open(),
        chat_until=(game.end() + timedelta(days=chat.DAYS_AFTER)).isoformat() + "Z",
    )


def _story(name: str, **data):
    """The slides of a story, asked by the page when its button is pressed."""
    response = make_response(render_template("event_story.html", story=name, sprite=game.sprite_svg(6), start_iso=game.start().isoformat() + "Z",
                                             end_iso=game.end().isoformat() + "Z", season=game.KEY.rsplit("-", 1)[-1], top_badge=badge_icon, **data))
    response.headers["Cache-Control"] = "private, no-store"
    return response


@event_bp.route("/sablier-enneige/recap", methods=["GET"])
def christmas_recap():
    """The member's own recap, once the event is over."""
    if game.status() != "closed" and not _preview():
        abort(404)
    user_id = _member()
    data = recap.mine(user_id, current_lang(), utc_now() if _preview() else None) if user_id else None
    if not data:
        abort(404)
    return _story("recap", r=data)


@event_bp.route("/sablier-enneige/results", methods=["GET"])
def christmas_results():
    """The results of everybody, once the event is over."""
    if game.status() != "closed" and not _preview():
        abort(404)
    data = recap.results(utc_now() if _preview() else None)
    if not data:
        abort(404)
    return _story("results", res=data)


@event_bp.route("/sablier-enneige/stats", methods=["GET"])
def christmas_stats():
    """Every figure of the event, in charts and tables, once it is over (it names what was secret)."""
    if game.status() != "closed" and not _preview():
        abort(404)
    lang = current_lang()
    # Only what at least one player found: the rest stays a secret
    levels = [p["raw"] for p in recap._players(utc_now() if _preview() else game.end())]
    owned = {key for held in levels for key in held}
    found = {key for held in levels for key in game.duos_found(held)}
    return render_template(
        "event_stats.html", preview=_preview(), user_id=str(_member() or ""), season=game.KEY.rsplit("-", 1)[-1],
        # None: nobody has it, the page shows nothing about it
        upgrades=[{"key": u[0], "name": tr(u[1], u[2], lang), "icon": u[5], "max": 1 if u[6] in game.ONCE else game.max_level(u[0])} if u[0] in owned else None
                  for u in game.UPGRADES],
        duos=[{"key": d[0], "name": tr(d[1], d[2], lang)} for d in game.DUOS if d[0] in found],
    )


@event_bp.route("/sablier-enneige/stats/data", methods=["GET"])
def christmas_stats_data():
    if game.status() != "closed" and not _preview():
        abort(404)
    step = request.args.get("step", stats.STEPS[0], type=int)
    if step not in stats.STEPS:
        abort(404)
    response = make_response(stats.payload(step, utc_now() if _preview() else None))
    response.headers.update({"Content-Type": "application/json", "Content-Encoding": "gzip", "Cache-Control": "private, no-store"})
    return response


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
    view = game.sync(user_id, clicks, on_mobile(), potato if isinstance(potato, bool) else None, body.get("hand"))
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
    view, error = game.buy(_member(), str(body.get("key") or ""), amount, body)
    view["error"] = error
    return jsonify(_play(view)), (200 if not error else 409)


@event_bp.route("/sablier-enneige/golden", methods=["POST"])
def christmas_golden():
    refused = _guard()
    if refused:
        return refused
    view, error = game.golden(_member(), request.get_json(silent=True))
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


def _free_game(kind: str, body: dict):
    """{"free": true}: the same game for the record only (the last day of the event)."""
    score = body.get("score")
    out = game.free_game(kind, _member(), None if score is None else int(score) if isinstance(score, (int, float)) and abs(score) < 1e9 else 0)
    return jsonify(out), (200 if not out["error"] else 409)


@event_bp.route("/sablier-enneige/honey", methods=["POST"])
def christmas_honey():
    """The honey rush, once an hour: {} starts a game, {"score": n} ends it."""
    refused = _guard()
    if refused:
        return refused
    body = request.get_json(silent=True) or {}
    if body.get("free"):
        return _free_game("honey", body)
    score = body.get("score")
    view, error = game.honey_start(_member()) if score is None else game.honey_end(_member(), int(score) if isinstance(score, (int, float)) and abs(score) < 1e9 else 0)
    view["error"] = error
    return jsonify(_play(view)), (200 if not error else 409)


@event_bp.route("/sablier-enneige/honey", methods=["GET"])
def christmas_honey_top():
    """The best pots of the honey rush."""
    user_id = _member()
    if not user_id:
        return jsonify({"error": "login"}), 401
    return jsonify({"top": game.honey_top(user_id)})


@event_bp.route("/sablier-enneige/sled", methods=["POST"])
def christmas_sled():
    """The New Year sled, every 75 minutes: {} starts a game, {"score": n} ends it."""
    refused = _guard()
    if refused:
        return refused
    body = request.get_json(silent=True) or {}
    if body.get("free"):
        return _free_game("sled", body)
    score = body.get("score")
    view, error = game.sled_start(_member()) if score is None else game.sled_end(_member(), int(score) if isinstance(score, (int, float)) and abs(score) < 1e9 else 0)
    view["error"] = error
    return jsonify(_play(view)), (200 if not error else 409)


@event_bp.route("/sablier-enneige/sled", methods=["GET"])
def christmas_sled_top():
    """The most fireworks brought back by each player."""
    user_id = _member()
    if not user_id:
        return jsonify({"error": "login"}), 401
    return jsonify({"top": game.sled_top(user_id)})


@event_bp.route("/sablier-enneige/parcel", methods=["POST"])
def christmas_parcel():
    """The parcel from Santa is opened: its divine bell rings for everybody."""
    refused = _guard()
    if refused:
        return refused
    view, error = game.open_parcel(_member())
    view["error"] = error
    return jsonify(_play(view)), (200 if not error else 409)


@event_bp.route("/sablier-enneige/year-letter", methods=["POST"])
def christmas_year_letter():
    """The letter of the last day was opened."""
    refused = _guard()
    if refused:
        return refused
    view, error = game.read_year_letter(_member())
    view["error"] = error
    return jsonify(_play(view)), (200 if not error else 409)


@event_bp.route("/sablier-enneige/bells", methods=["GET"])
def christmas_bells():
    """The divine bells around the village, in the order the parcels were opened."""
    user_id = _member()
    if not user_id:
        return jsonify({"error": "login"}), 401
    return jsonify({"bells": game.bells(user_id) if game.bells_out() else []})


@event_bp.route("/sablier-enneige/clean", methods=["POST"])
def christmas_clean():
    """A treasure of the chest was rubbed: {"code": its emoji, "left": dirt left on it, 0 to 1}."""
    refused = _guard()
    if refused:
        return refused
    body = request.get_json(silent=True) or {}
    left = body.get("left")
    view, error = game.clean(_member(), str(body.get("code") or "")[:40], float(left) if isinstance(left, (int, float)) and 0 <= left <= 1 else 1.0)
    view["error"] = error
    return jsonify(_play(view)), (200 if not error else 409)


@event_bp.route("/sablier-enneige/pact", methods=["POST"])
def christmas_pact():
    """The answer to the letter from Santa: read (closed: the village starts again), sign the pact, or say that they did not cheat."""
    refused = _guard()
    if refused:
        return refused
    user_id, answer = _member(), (request.get_json(silent=True) or {}).get("answer")
    error = elves.sign(user_id) if answer == "sign" else None if {"deny": elves.deny, "read": elves.read}.get(answer, lambda _: False)(user_id) else "none"
    view = game.state(user_id)
    view["place"], view["players"] = game.rank_of(user_id)
    view["error"] = error
    return jsonify(_play(view)), (200 if not error else 409)


@event_bp.route("/sablier-enneige/gift", methods=["POST"])
def christmas_gift():
    refused = _guard()
    if refused:
        return refused
    view, error = game.open_gift(_member(), request.get_json(silent=True))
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
    group = request.args.get("group")
    return jsonify(_ranking_payload(_member(), page, group=group if group in game.GROUPS else "all"))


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
        data["dirt"] = game.dirt_of(user_id)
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
    return jsonify({"emoji": chat.emoji_of(chat.levels_of(user_id)), "dirt": game.dirt_of(user_id)})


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
