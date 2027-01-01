"""Admin page: audience, Discord-linked accounts, profile customization, bot/database health, security journal
(admins only). The figures are computed in app/admin/dashboard.py."""

from flask import Blueprint, jsonify, render_template, request

from app.admin import security_log
from app.admin.access import admin_required, game_admin_required, is_game_admin
from app.admin.audience import flush as flush_audience
from app.admin.dashboard import ADMIN_PERIODS, DEFAULT_PERIOD, compute_admin_data, compute_security
from app.auth import get_current_user
from app.cache import cache
from app.database import db
from app.i18n import current_lang

admin_bp = Blueprint("admin", __name__)

ADMIN_CACHE_SECONDS = 60
GAME_CACHE_SECONDS = 20
# Bot log lines shown in the "Logs du bot" section (bot v3.14.2 keeps the last 20000 in bot_logs)
BOT_LOG_LINES = 2000
# Kinds of log lines the section can hide, found by their text (the bot's lines have no type field)
BOT_LOG_KINDS = {
    "heartbeat": ["%Heartbeat%"],
    "messages": ["%[MESSAGE]%"],
    "voice": ["%[VOCAL]%", "%[SYNC]%"],
    "snapshots": ["%[PRESENCE]%", "%[MEMBRES]%", "%top.gg :%"],
    "servers": ["%[GUILD]%", "%[GESTION]%", "%[BOTS]%"],
    "features": ["%[NIVEAUX]%", "%[RÔLES]%", "%[RAPPORTS]%", "%[PATCH NOTES]%"],
}


@admin_bp.route("/admin", methods=["GET"])
@admin_required
def admin_page():
    from app.admin.game import wiki_groups

    show_game = is_game_admin()
    return render_template("admin.html", show_game=show_game, wiki_groups=wiki_groups(current_lang()) if show_game else [])


@admin_bp.route("/admin/data", methods=["GET"])
@admin_required
def admin_data():
    lang = current_lang()
    flush_audience(settle_all=False)  # include the last minute of this worker
    security_log.flush()
    days = request.args.get("days", type=int)
    days = days if days in ADMIN_PERIODS else DEFAULT_PERIOD
    data = dict(cache.get_or_set(("admin", lang, days), ADMIN_CACHE_SECONDS, lambda: compute_admin_data(lang, days)))
    # Security: never cached, and the configuration check-up reads this very request (proxy headers, HTTPS)
    data["security"] = compute_security(lang, days)
    return jsonify(data)


@admin_bp.route("/admin/game", methods=["GET"])
@admin_required
@game_admin_required
def admin_game():
    """Christmas game: figures of every player, play time included (private, hence no-store)."""
    from app.admin.game import compute_game

    lang = current_lang()
    response = jsonify(cache.get_or_set(("admin_game", lang), GAME_CACHE_SECONDS, lambda: compute_game(lang)))
    response.headers["Cache-Control"] = "no-store"
    return response


@admin_bp.route("/admin/game/automation", methods=["GET"])
@admin_required
@game_admin_required
def admin_game_automation():
    """Christmas game: who may play with a tool, why, and where the snowflakes of each player come from."""
    from app.admin.automation import compute_automation
    from app.events import elves

    lang = current_lang()
    data = cache.get_or_set(("admin_game_automation", lang), GAME_CACHE_SECONDS, lambda: compute_automation(lang))
    response = jsonify({**data, "elves": elves.view()})  # the marks are never cached
    response.headers["Cache-Control"] = "no-store"
    return response


@admin_bp.route("/admin/game/elf", methods=["POST"])
@admin_required
@game_admin_required
def admin_game_elf():
    """Mark a player (level: 1 to 3), take the mark back (0), tell that they started again after the pact (broken), or forgive who signed
    it (forgive; undo: back to the pact)."""
    from app.events import elves

    _admin_csrf()
    player = request.form.get("player", "")
    level = request.form.get("level", "")
    ok = player.isdigit() and len(player) <= 19 and (
        elves.break_pact(int(player)) if level == "broken" else elves.forgive(int(player), level == "forgive") if level in ("forgive", "undo") else level in ("0", "1", "2", "3") and elves.mark(int(player), int(level)))
    return jsonify({"ok": ok, "elves": elves.view()})


@admin_bp.route("/admin/game/malus", methods=["POST"])
@admin_required
@game_admin_required
def admin_game_malus():
    """Set the production cut of a marked player (percent)."""
    from app.events import elves

    _admin_csrf()
    player, malus = request.form.get("player", ""), request.form.get("malus", "")
    ok = player.isdigit() and len(player) <= 19 and malus.isascii() and malus.isdigit() and len(malus) <= 2 and elves.set_malus(int(player), int(malus))
    return jsonify({"ok": ok, "elves": elves.view()})


@admin_bp.route("/admin/game/badges", methods=["GET"])
@admin_required
@game_admin_required
def admin_game_badges_view():
    """Who gets which badge, and who has it already."""
    from app.admin.badges import compute_badges

    response = jsonify(compute_badges(current_lang()))  # never cached: it follows the marks
    response.headers["Cache-Control"] = "no-store"
    return response


@admin_bp.route("/admin/game/badges", methods=["POST"])
@admin_required
@game_admin_required
def admin_game_badges():
    """Hand out the badges of the event once it is over, or work them out again after a change of the marks."""
    from app.admin.badges import compute_badges
    from app.events import christmas

    _admin_csrf()
    ok = christmas.settled() and christmas.award(again=True)
    return jsonify({"ok": ok, "badges": compute_badges(current_lang())})


@admin_bp.route("/admin/game/wiki", methods=["GET"])
@admin_required
@game_admin_required
def admin_game_wiki():
    """Christmas game: every upgrade level by level, the duos and the events, in the village of ?player= (left out: the admin's own one)."""
    from app.admin.game import compute_wiki

    lang = current_lang()
    player = request.args.get("player", str(get_current_user()["id"]))
    player = player if player.isdigit() and len(player) <= 20 else ""
    response = jsonify(cache.get_or_set(("admin_game_wiki", lang, player), GAME_CACHE_SECONDS, lambda: compute_wiki(lang, player)))
    response.headers["Cache-Control"] = "no-store"
    return response


# ------------------------------------------------------------------------------
# Patch notes on the official Discord server
# ------------------------------------------------------------------------------
def _guild_choices(server_id: str | None) -> dict:
    """Text channels (with what the bot may do there) and roles of a server, for the patch notes form."""
    from app.servers import management as sa

    if not server_id or not str(server_id).isdigit():
        return {"channels": [], "roles": []}
    sid = int(server_id)
    return {
        "channels": [{"id": c["id"], "name": c["name"], "kind": c["kind"], "can_send": c["can_send"] and c["can_embed"]}
                     for c in sa.channels(sid)],
        "roles": [{"id": r["id"], "name": r["name"]} for r in sa.roles(sid) if not r["managed"]],
    }


@admin_bp.route("/admin/patchnotes", methods=["GET"])
@admin_required
def admin_patchnotes():
    from app.announcements import patchnotes as pn

    settings = pn.get_settings()
    data = {
        "settings": {k: v for k, v in settings.items() if k not in ("since", "updated_at")},
        "since": settings["since"].isoformat(timespec="seconds") if settings["since"] else None,
        "servers": pn.servers(),
        "latest": pn.latest_versions(),
        "history": pn.history(),
        **_guild_choices(settings["server_id"]),
    }
    response = jsonify(data)
    response.headers["Cache-Control"] = "no-store"
    return response


@admin_bp.route("/admin/patchnotes/guild", methods=["GET"])
@admin_required
def admin_patchnotes_guild():
    response = jsonify(_guild_choices(request.args.get("server")))
    response.headers["Cache-Control"] = "no-store"
    return response


def _admin_csrf() -> None:
    from flask import abort
    from app.auth import get_current_user
    from app.security import valid_csrf

    if not valid_csrf(request.form.get("csrf_token")):
        security_log.record("csrf_fail", "admin (patch notes)", user_id=int((get_current_user() or {}).get("id") or 0) or None)
        abort(400)


@admin_bp.route("/admin/patchnotes", methods=["POST"])
@admin_required
def admin_patchnotes_save():
    from app.announcements import patchnotes as pn
    from app.auth import get_current_user

    _admin_csrf()
    error = pn.save_settings(request.form, int(get_current_user()["id"]))
    return jsonify({"ok": error is None, "error": error})


@admin_bp.route("/admin/patchnotes/test", methods=["POST"])
@admin_required
def admin_patchnotes_test():
    from app.announcements import patchnotes as pn

    _admin_csrf()
    error = pn.request_post(request.form.get("component", ""))
    return jsonify({"ok": error is None, "error": error})


# ------------------------------------------------------------------------------
# News articles ("Actus"): list, editor, cover upload, Discord channel and posts
# ------------------------------------------------------------------------------
def _forget_home_articles() -> None:
    """Every page shows a saved or deleted article at once (the news dialog is cached for a minute)."""
    from app.announcements.news import forget_panel
    forget_panel()


@admin_bp.route("/admin/news", methods=["GET"])
@admin_required
def admin_news():
    from app.announcements import news
    from app.announcements import patchnotes as pn

    settings = news.get_settings()
    response = jsonify({"articles": news.all_articles(), "settings": settings, "servers": pn.servers(),
                        "tags": list(news.TAGS), **_guild_choices(settings["server_id"])})
    response.headers["Cache-Control"] = "no-store"
    return response


@admin_bp.route("/admin/news", methods=["POST"])
@admin_required
def admin_news_save():
    from app.announcements import news
    from app.auth import get_current_user

    _admin_csrf()
    article_id, error = news.save(request.form, int(get_current_user()["id"]))
    _forget_home_articles()
    article = news.get(article_id) if article_id else None
    return jsonify({"ok": error is None, "error": error, "article": article})


@admin_bp.route("/admin/news/<int:article_id>/delete", methods=["POST"])
@admin_required
def admin_news_delete(article_id: int):
    from app.announcements import news

    _admin_csrf()
    ok = news.delete(article_id)
    _forget_home_articles()
    return jsonify({"ok": ok})


@admin_bp.route("/admin/news/image", methods=["POST"])
@admin_required
def admin_news_image():
    from app.announcements import news

    # The site refuses bodies above 256 KB: a cover may weigh up to 3 MB, for this admin form only
    request.max_content_length = news.MAX_IMAGE_BYTES + 64 * 1024
    _admin_csrf()
    upload = request.files.get("image")
    if not upload:
        return jsonify({"ok": False, "error": "type"})
    image_id, error = news.store_image(upload.read(news.MAX_IMAGE_BYTES + 1), upload.mimetype or "")
    return jsonify({"ok": error is None, "error": error, "id": image_id, "url": f"/news/image/{image_id}" if image_id else None})


@admin_bp.route("/admin/news/settings", methods=["POST"])
@admin_required
def admin_news_settings():
    from app.announcements import news
    from app.auth import get_current_user

    _admin_csrf()
    error = news.save_settings(request.form, int(get_current_user()["id"]))
    return jsonify({"ok": error is None, "error": error})


@admin_bp.route("/admin/news/preview", methods=["POST"])
@admin_required
def admin_news_preview():
    from app.announcements import news

    _admin_csrf()
    return jsonify({"html": news.render(request.form.get("text") or "")})


@admin_bp.route("/admin/news/<int:article_id>/discord", methods=["POST"])
@admin_required
def admin_news_discord(article_id: int):
    from app.announcements import news

    _admin_csrf()
    error = news.request_post(article_id)
    return jsonify({"ok": error is None, "error": error})


@admin_bp.route("/admin/logs", methods=["GET"])
@admin_required
def admin_logs():
    """Last lines logged by the bot, oldest first as in Portainer. Never cached; ?after=<id> returns only newer lines,
    ?hide=heartbeat,messages leaves those kinds out before the limit (the 2000 lines are all useful ones)."""
    after = request.args.get("after", 0, type=int)
    patterns = [pat for key in request.args.get("hide", "").split(",") for pat in BOT_LOG_KINDS.get(key.strip(), [])]
    where = "id > %s" + "".join(" AND line NOT LIKE %s" for _ in patterns)
    try:
        rows = db.execute_sql(f"SELECT id, created_at, line FROM bot_logs WHERE {where} ORDER BY id DESC LIMIT %s",
                              (after, *patterns, BOT_LOG_LINES)).fetchall()
    except Exception:
        db.rollback()
        return jsonify({"available": False, "lines": []})
    return jsonify({"available": True, "lines": [
        {"id": int(i), "at": at.isoformat(timespec="seconds"), "line": line} for i, at, line in reversed(rows)]})
