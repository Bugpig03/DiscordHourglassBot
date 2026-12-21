"""Server profile routes and member list loading."""

from datetime import datetime

from flask import Blueprint, abort, g, make_response, redirect, render_template, request, url_for
from peewee import fn

from app.auth import can_view_server_private_data, get_current_user
from app.cache import cache
from app.database import Stats
from app.formatting import get_user_timezone
from app.i18n import current_lang, day_month
from app.servers.management import can_see_server, is_private, server_role
from app.stats.activity import get_hourly_punchcard_data
from app.stats.totals import get_server_activity_sum_last_X_days, get_server_avatar_url, get_servername_by_server_id, get_total_message_by_server_id, get_total_seconds_by_server_id
from app.pages.server import (
    MEMBER_SORTS,
    SERVER_CACHE_SECONDS,
    load_server_charts_data,
    load_server_profile_stats,
    load_users_from_server,
    server_presence_counts,
)

server_profile_bp = Blueprint("server_profile", __name__)

# Members rendered with the page; the rest is loaded on demand ("Voir plus") to keep big servers light
MEMBERS_PAGE_SIZE = 50


@server_profile_bp.route("/server/<server_id>", methods=["GET"])
def server(server_id: str):
    """Display the profile page, statistics, ranked member directory, and analytics charts for a server."""
    servername = get_servername_by_server_id(server_id)
    if servername is None:
        # Server not found or invalid ID; redirect to homepage
        return redirect(url_for("home.home"))

    g.tracked_entity = ("server", str(int(server_id)))
    lang = current_lang()
    manage_role = server_role((get_current_user() or {}).get("id"), int(server_id))
    private = is_private(server_id)
    if private and not can_see_server(server_id):
        # Private server, visitor not a member: name, icon, padlock and totals only
        response = make_response(render_template("server_private.html", manage_role=manage_role, server={
            "server_id": str(int(server_id)),
            "servername": servername,
            "avatar_url": get_server_avatar_url(server_id),
            "total_hours": round((get_total_seconds_by_server_id(server_id) or 0) / 3600, 1),
            "total_messages": get_total_message_by_server_id(server_id) or 0,
        }))
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Robots-Tag"] = "noindex"
        return response
    search_query = request.args.get("q", "").strip()
    has_server_access = can_view_server_private_data(server_id)

    stats = load_server_profile_stats(server_id, lang=lang, has_server_access=has_server_access)
    # Members tab: its own list, with the search and the filters (period, sort, bots) of the request
    filters = member_filters()
    members = load_users_from_server(server_id, search_query, lang=lang, has_server_access=has_server_access, **filters)
    # The doughnut needs the unfiltered ranking: the all-time list of the overview
    all_members = stats["users"]
    charts = load_server_charts_data(server_id, lang=lang, has_server_access=has_server_access, all_members=all_members)
    punchcard = cache.get_or_set(
        ("punchcard", int(server_id), lang, get_user_timezone()), SERVER_CACHE_SECONDS, lambda: get_hourly_punchcard_data(server_id)
    )

    from app.servers.reports import latest_starts, server_timezone
    report_links = {kind: url_for("server_profile.report", server_id=int(server_id), kind=kind, period=start.isoformat())
                    for kind, start in latest_starts(int(server_id), server_timezone(int(server_id))).items()}

    response = make_response(render_template(
        "server_profile.html",
        report_links=report_links,
        server_owner_id=_owner_id(server_id),
        stats=stats,
        members=members,
        member_filter=filters,
        charts=charts,
        punchcard=punchcard,
        can_view_sessions=has_server_access,
        can_view_presence=True,
        members_page_size=MEMBERS_PAGE_SIZE,
        show_all_members=request.args.get("all") == "1",
        # "Manage" button: the owner of the server and the managers they chose (checked live, never cached)
        manage_role=manage_role,
        is_private=private,
    ))
    if private:
        # A member's view of a private server: never stored by a shared cache, never indexed
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Robots-Tag"] = "noindex"
    return response


@server_profile_bp.route("/api/live/server/<int:server_id>", methods=["GET"])
def api_live_server(server_id: int):
    """The live figures of a server page (app/live.py): voice time, messages, voice of the last 30 days and the
    presence breakdown. A private server shows its totals only to a visitor who is not one of its members."""
    from app.live import member_key, open_sessions, open_sessions_by_user, respond
    if get_servername_by_server_id(server_id) is None:
        abort(404)
    details = can_see_server(server_id)
    # who is in voice right now stays for the members of the server (same rule as the green rings of the list)
    members_live = details and can_view_server_private_data(server_id)

    def compute() -> dict:
        open_secs, open_count = open_sessions(server_id=server_id)
        base = Stats.select(fn.SUM(Stats.seconds)).where(Stats.server_id == server_id).scalar() or 0
        out = {"voice_secs": int(base) + open_secs, "in_voice_sessions": open_count,
               "messages": int(get_total_message_by_server_id(server_id) or 0)}
        if details:
            out["voice_30d_secs"] = int(get_server_activity_sum_last_X_days(server_id, 30)["seconds"])
            counts, _ = server_presence_counts(server_id)
            out.update({f"p_{k}": int(v or 0) for k, v in counts.items()})
        if members_live:
            # each member in voice: their all-time voice here, open session included, and their open sessions
            live = open_sessions_by_user(server_id)
            done = dict(Stats.select(Stats.user_id, Stats.seconds)
                        .where((Stats.server_id == server_id) & Stats.user_id.in_(list(live))).tuples()) if live else {}
            for uid, (secs, n) in live.items():
                key = member_key(uid)
                out[key] = int(done.get(uid) or 0) + secs
                out[key[:-5] + "_n"] = n
        return out

    return respond(("server", server_id, details, members_live), compute)


REPORT_PAGE_CACHE_SECONDS = 600


def _owner_id(server_id) -> int:
    """Owner of the server as Discord reports it to the bot (0 when the bot never copied the server)."""
    from app.servers.management import guild_meta
    meta = guild_meta(int(server_id))
    return meta["owner_id"] if meta else 0


@server_profile_bp.route("/server/<server_id>/report/<kind>/<period>", methods=["GET"])
def report(server_id: str, kind: str, period: str):
    """Web page of an automatic report: the same period as the card the bot posted (its title links here), with the
    top 10 and an interactive chart. A private server follows the rules of its server page."""
    from datetime import date as _date
    from zoneinfo import ZoneInfo
    from app.cards.builders.report import _period_text
    from app.servers.reports import KINDS, compute_report, period_bounds, previous_start, server_timezone

    if kind not in KINDS:
        abort(404)
    try:
        start = _date.fromisoformat(period)
        sid = int(server_id)
    except ValueError:
        abort(404)
    servername = get_servername_by_server_id(sid)
    if servername is None:
        abort(404)
    if kind == "monthly" and start.day != 1:
        return redirect(url_for("server_profile.report", server_id=sid, kind=kind, period=start.replace(day=1).isoformat()))
    tz = server_timezone(sid)
    today = datetime.now(ZoneInfo(tz)).date()
    if start > today or start < _date(2024, 1, 1):
        abort(404)
    if is_private(sid) and not can_see_server(sid):
        return redirect(url_for("server_profile.server", server_id=sid))

    lang = current_lang()
    r = cache.get_or_set(("report_page", sid, kind, start.isoformat(), tz), REPORT_PAGE_CACHE_SECONDS,
                         lambda: compute_report(sid, kind, start, tz, top_size=10))
    first, end = period_bounds(kind, start)
    nxt = end
    if kind == "daily":
        labels = [f"{h}h" if lang == "fr" else f"{h}:00" for h in range(24)]
    else:
        labels = [day_month(k["key"].day, k["key"].month, lang) for k in r["series"]]
    page = {
        "server_id": str(sid),
        "servername": servername,
        "avatar_url": get_server_avatar_url(sid),
        "kind": kind,
        "period": _period_text(kind, r["first"], r["last"], lang),
        "running": end > today,  # the period is not over yet: its figures still grow
        "prev": url_for("server_profile.report", server_id=sid, kind=kind, period=previous_start(kind, first).isoformat()),
        "next": url_for("server_profile.report", server_id=sid, kind=kind, period=nxt.isoformat()) if nxt <= today else None,
        "chart": {"labels": labels, "hours": [round(x["hours"], 2) for x in r["series"]], "messages": [x["messages"] for x in r["series"]]},
    }
    response = make_response(render_template("report.html", r=r, page=page))
    # One page per server and period: kept out of search engines
    response.headers["X-Robots-Tag"] = "noindex"
    if is_private(sid):
        response.headers["Cache-Control"] = "private, no-store"
    return response


@server_profile_bp.route("/server/<server_id>/members", methods=["GET"])
def server_members_page(server_id: str):
    """Return the next slice of the ranked member list as HTML rows (used by the "Voir plus" button)."""
    if not str(server_id).isdigit() or get_servername_by_server_id(server_id) is None or not can_see_server(server_id):
        abort(404)

    offset = max(0, request.args.get("offset", 0, type=int))
    search_query = request.args.get("q", "").strip()
    lang = current_lang()
    members = load_users_from_server(
        server_id, search_query, lang=lang, has_server_access=can_view_server_private_data(server_id), **member_filters()
    )
    page = members[offset:offset + MEMBERS_PAGE_SIZE]

    response = make_response(render_template("partials/server_member_rows.html", users=page, server_owner_id=_owner_id(server_id)))
    response.headers["X-Remaining"] = str(max(0, len(members) - offset - len(page)))
    response.headers["Cache-Control"] = "private, no-store"
    return response


def member_filters() -> dict:
    """Filters of the members tab, read from the request: period (same choices as the Members page), sort, bots."""
    from app.stats.rankings import PERIOD_MAP
    period = request.args.get("period", "all")
    sort_by = request.args.get("sort_by", "hours")
    return {
        "period": period if period in PERIOD_MAP else "all",
        "sort_by": sort_by if sort_by in MEMBER_SORTS else "hours",
        "show_bots": request.args.get("bots") == "1",
    }
