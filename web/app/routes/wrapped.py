"""Hourglass Wrapped pages (computation in app/tools/wrapped.py).

- /wrapped                      -> the latest year: the signed-in member's own Wrapped, or the year's page
- /wrapped/<year>               -> the signed-in member's Wrapped, or a page to sign in (countdown before it opens)
- /wrapped/<year>/<member>      -> a member's Wrapped (id or name): animated slides, then the recap; public, except a
                                   private profile (its owner only). Before the opening: a countdown, nothing else
                                   (site admins: ?preview=1).
- /og/wrapped/<year>/<id>.png   -> the recap as an image (link previews, download)
"""

from datetime import datetime

from flask import Blueprint, abort, redirect, render_template, request, url_for

from app.tools import wrapped as wr
from app.auth import get_current_user
from app.database import Channels, Servers, Users
from app.i18n import current_lang, tr

wrapped_bp = Blueprint("wrapped", __name__)

LATEST = max(wr.OPEN_AT)


def _admin(user) -> bool:
    from app.config import Config
    return bool(user) and str(user.get("id")) in Config.ADMIN_USER_IDS


def _preview(user) -> bool:
    return request.args.get("preview") == "1" and _admin(user)


def _resolve(identifier: str) -> int | None:
    from app.cards.builders import resolve_user_id
    return resolve_user_id(identifier)


def view(w: dict, viewer_id: int | None, lang: str | None = None) -> dict:
    """Names, avatars and privacy applied to a stored Wrapped (servers, channels and friends are kept as ids)."""
    from app.servers.management import hidden_servers
    from app.tools.timeline import hidden_user_ids

    lang = lang or current_lang()
    hidden_srv = hidden_servers()
    hidden_users = hidden_user_ids()

    def server(sid):
        sid = int(sid)
        s = Servers.get_or_none(Servers.server_id == sid)
        if sid in hidden_srv:
            return {"id": None, "name": tr("Serveur privé", "Private server", lang), "avatar": None, "private": True}
        return {"id": str(sid), "name": (s.servername if s else None) or f"#{sid}", "avatar": s.avatar if s else None, "private": False}

    def channel(pair):
        if not pair:
            return None
        cid, amount = int(pair[0]), pair[1]
        c = Channels.get_or_none(Channels.channel_id == cid)
        if not c or int(c.server_id) in hidden_srv:
            return None
        return {"name": c.name, "server": server(c.server_id)["name"], "amount": amount}

    servers = []
    for s in w.get("servers") or []:
        info = server(s["id"])
        info.update(voice=s["voice"], messages=s["messages"])
        servers.append(info)
    friends = []
    for uid, sec in w.get("friends") or []:
        if int(uid) in hidden_users:
            continue
        u = Users.get_or_none(Users.user_id == int(uid))
        friends.append({"id": str(uid), "name": (u.username if u else None) or f"#{uid}", "avatar": u.avatar if u else None, "seconds": sec})
        if len(friends) >= wr.FRIENDS:
            break
    longest = dict(w["longest"]) if w.get("longest") else None
    if longest:
        longest["server"] = server(longest["server"])["name"]
    from datetime import date as _date

    from app.formatting import format_date_localized, get_month_abbr
    label = lambda iso: format_date_localized(datetime.combine(_date.fromisoformat(iso), datetime.min.time()), lang)
    best_day = dict(w["best_day"], label=label(w["best_day"]["date"])) if w.get("best_day") else None
    if longest:
        longest["label"] = label(longest["date"])
    best_month = dict(w["best_month"], label=get_month_abbr(w["best_month"]["month"], lang)) if w.get("best_month") else None
    month_names = [get_month_abbr(m, lang) for m in range(1, 13)]
    return dict(w, servers=servers, friends=friends, voice_channel=channel(w.get("voice_channel")),
                text_channel=channel(w.get("text_channel")), longest=longest, style=wr.personality(w),
                best_day=best_day, best_month=best_month, month_names=month_names,
                exact_label=label(w["exact_from"]) if w.get("exact_from") else None)


def _event_recap(user_id: int, year: int, lang: str) -> tuple[dict | None, dict]:
    """The snowy hourglass in the Wrapped of its year: the recap of a member who played, once the event is over
    (before: only for the admin of the game, in the preview)."""
    from app.admin.access import is_game_admin
    from app.events import christmas, recap
    from app.events.badges import badge_icon

    if str(year) != christmas.KEY.rsplit("-", 1)[-1] or not (christmas.status() == "closed" or is_game_admin()):
        return None, {}
    found = recap.mine(user_id, lang)
    return found, {"sprite": christmas.sprite_svg(6), "top_badge": badge_icon, "start_iso": christmas.start().isoformat() + "Z", "end_iso": christmas.end().isoformat() + "Z"} if found else {}


@wrapped_bp.route("/wrapped")
def latest():
    return redirect(url_for("wrapped.year_page", year=LATEST))


@wrapped_bp.route("/wrapped/<int:year>")
def year_page(year: int):
    if year not in wr.OPEN_AT:
        abort(404)
    args = {"preview": "1"} if request.args.get("preview") == "1" else {}
    # A Discord name typed in the field of the page: that member's Wrapped (no sign-in needed, it is public)
    query = (request.args.get("q") or "").strip().lstrip("@")
    if query:
        user_id = _resolve(query)
        if user_id:
            return redirect(url_for("wrapped.member", year=year, identifier=user_id, **args))
        return render_template("wrapped.html", year=year, member=None, opens_at=wr.OPEN_AT[year], open=wr.is_open(year), w=None,
                               query=query, not_found=True)
    user = get_current_user()
    if user:
        return redirect(url_for("wrapped.member", year=year, identifier=user["id"], **args))
    return render_template("wrapped.html", year=year, member=None, opens_at=wr.OPEN_AT[year], open=wr.is_open(year), w=None)


@wrapped_bp.route("/wrapped/<int:year>/<identifier>")
def member(year: int, identifier: str):
    if year not in wr.OPEN_AT:
        abort(404)
    user_id = _resolve(identifier)
    if not user_id:
        abort(404)
    target = Users.get_or_none(Users.user_id == user_id)
    from app.stats.totals import get_bot_user_ids
    if not target or str(user_id) in {str(b) for b in get_bot_user_ids()}:
        abort(404)   # bots have no Wrapped
    viewer = get_current_user()
    viewer_id = int(viewer["id"]) if viewer else None
    is_owner = viewer_id == user_id
    member_info = {"id": str(user_id), "name": target.username or f"#{user_id}", "avatar": target.avatar}
    preview = _preview(viewer)
    if not wr.is_open(year) and not preview:
        return render_template("wrapped.html", year=year, member=member_info, opens_at=wr.OPEN_AT[year], open=False, w=None, is_owner=is_owner)
    from app.tools.timeline import private_user_ids
    if user_id in private_user_ids() and not is_owner:
        return render_template("wrapped.html", year=year, member=member_info, open=True, w=None, private=True, is_owner=False), 403
    w = view(wr.get(user_id, year), viewer_id)
    lang = current_lang()
    event, extra = _event_recap(user_id, year, lang)
    return render_template("wrapped.html", year=year, member=member_info, open=True, w=w, is_owner=is_owner, preview=preview, event=event, **extra,
                           styles=wr.personalities(lang), opens_at=wr.OPEN_AT[year],
                           share_url=url_for("wrapped.member", year=year, identifier=target.username or user_id, _external=True),
                           og_image=url_for("wrapped.og", year=year, user_id=user_id, lang=lang, v=2, _external=True,  # v: a new drawing, so that no cache keeps the former one
                                            **({"preview": "1"} if preview else {})))


@wrapped_bp.route("/og/wrapped/<int:year>/<int:user_id>.png")
def og(year: int, user_id: int):
    """The recap as an image: link previews and the download button. Only once the year is open (admins: ?preview=1)."""
    from app.cards import builders
    from app.cards.http import og_png, request_lang
    from app.tools.timeline import private_user_ids

    if year not in wr.OPEN_AT or (not wr.is_open(year) and not _preview(get_current_user())):
        abort(404)
    if user_id in private_user_ids():
        abort(404)
    if not Users.get_or_none(Users.user_id == user_id):
        abort(404)
    lang = request_lang()
    styles = wr.personalities(lang)
    target = Users.get_or_none(Users.user_id == user_id)
    member_info = {"name": target.username or f"#{user_id}", "avatar": target.avatar}
    return og_png(("wrapped", year, user_id, lang),
                   lambda: builders.wrapped_card(view(wr.get(user_id, year), None, lang), member_info, lang, styles, _event_recap(user_id, year, lang)[0]))
