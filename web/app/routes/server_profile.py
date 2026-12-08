"""Server profile routes and member list loading."""

import json
from datetime import datetime
from flask import Blueprint, abort, g, make_response, render_template, request, redirect, url_for
from peewee import JOIN, fn
from app.database import Users, Stats, VoiceSessions, Servers, UserPresence
from app.gamification import calculate_user_xp_and_level
from app.topgg_votes import vote_totals
from app.functions import (
    get_bot_user_ids,
    get_user_timezone,
    get_servername_by_server_id,
    get_server_avatar_url,
    get_server_rank,
    get_global_nb_server,
    ConvertSecondsToTime,
    get_total_seconds_by_server_id,
    get_total_message_by_server_id,
    get_server_activity_sum_last_X_days,
    get_server_join_date,
    get_first_of_month_hours_sum,
    get_first_of_month_messages_sum,
    get_monthly_hours_diff,
    get_monthly_messages_diff,
    estimated_months,
    get_daily_hours_progression,
    get_daily_messages_progression,
    get_daily_hours_diff,
    get_daily_messages_diff,
    get_partial_period,
    get_server_live_status,
    format_presence,
    get_server_channels_voice_breakdown,
    get_server_channels_messages_breakdown,
    get_hourly_activity_distribution,
    get_recent_voice_sessions,
    get_hourly_punchcard_data,
)
from app.cache import cache
from app.auth import can_view_server_private_data, get_current_user
from app.server_admin import can_see_server, is_private, server_role
from app.i18n import current_lang, tr, day_month, month_year

server_profile_bp = Blueprint("server_profile", __name__)

# User ID of the Hourglass bot used to track server join dates
HOURGLASS_BOT_ID = 1210665993328926750

# Members rendered with the page; the rest is loaded on demand ("Voir plus") to keep big servers light
MEMBERS_PAGE_SIZE = 50

# Public server blocks (charts, punchcard) are recomputed at most every 2 minutes
SERVER_CACHE_SECONDS = 120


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

    from app.reports import latest_starts, server_timezone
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
    from app.live import open_sessions, respond
    if get_servername_by_server_id(server_id) is None:
        abort(404)
    details = can_see_server(server_id)

    def compute() -> dict:
        open_secs, open_count = open_sessions(server_id=server_id)
        base = Stats.select(fn.SUM(Stats.seconds)).where(Stats.server_id == server_id).scalar() or 0
        out = {"voice_secs": int(base) + open_secs, "in_voice_sessions": open_count,
               "messages": int(get_total_message_by_server_id(server_id) or 0)}
        if details:
            out["voice_30d_secs"] = int(get_server_activity_sum_last_X_days(server_id, 30)["seconds"])
            counts, _ = _presence_counts(server_id)
            out.update({f"p_{k}": int(v or 0) for k, v in counts.items()})
        return out

    return respond(("server", server_id, details), compute)


REPORT_PAGE_CACHE_SECONDS = 600


def _owner_id(server_id) -> int:
    """Owner of the server as Discord reports it to the bot (0 when the bot never copied the server)."""
    from app.server_admin import guild_meta
    meta = guild_meta(int(server_id))
    return meta["owner_id"] if meta else 0


@server_profile_bp.route("/server/<server_id>/report/<kind>/<period>", methods=["GET"])
def report(server_id: str, kind: str, period: str):
    """Web page of an automatic report: the same period as the card the bot posted (its title links here), with the
    top 10 and an interactive chart. A private server follows the rules of its server page."""
    from datetime import date as _date, timedelta
    from zoneinfo import ZoneInfo
    from app.cards.builders import _period_text
    from app.reports import KINDS, compute_report, period_bounds, previous_start, server_timezone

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


def _presence_counts(int_server_id: int) -> tuple[dict, dict]:
    """Presence breakdown of the server (public for all viewers): the bot's latest live status, or else computed from
    the members' presences and the open voice sessions. Returns the counts and the raw live status."""
    live_status = get_server_live_status(int_server_id)
    has_live_data = bool(
        live_status
        and (
            live_status.get("online_count", 0) > 0
            or live_status.get("idle_count", 0) > 0
            or live_status.get("dnd_count", 0) > 0
            or live_status.get("offline_count", 0) > 0
        )
    )

    if has_live_data:
        presence_counts = {
            "online": live_status.get("online_count", 0),
            "idle": live_status.get("idle_count", 0),
            "dnd": live_status.get("dnd_count", 0),
            "offline": live_status.get("offline_count", 0),
            "voice": live_status.get("voice_count", 0),
            "total": (
                live_status.get("online_count", 0)
                + live_status.get("idle_count", 0)
                + live_status.get("dnd_count", 0)
                + live_status.get("offline_count", 0)
            ),
        }
    else:
        # Fallback to computing directly from UserPresence and Stats
        status_map = {
            r["status"]: r["count"]
            for r in (
                Stats
                .select(UserPresence.status, fn.COUNT(Stats.user_id).alias("count"))
                .join(UserPresence, on=(Stats.user_id == UserPresence.user_id))
                .where(Stats.server_id == int_server_id)
                .group_by(UserPresence.status)
                .dicts()
            )
        }
        online_count = status_map.get("online", 0)
        idle_count = status_map.get("idle", 0)
        dnd_count = status_map.get("dnd", 0)
        total_members = Stats.select(fn.COUNT(Stats.user_id)).where(Stats.server_id == int_server_id).scalar() or 0
        offline_count = max(0, total_members - (online_count + idle_count + dnd_count))
        voice_count = (
            VoiceSessions
            .select(fn.COUNT(fn.DISTINCT(VoiceSessions.user_id)))
            .where((VoiceSessions.server_id == int_server_id) & (VoiceSessions.left_at.is_null(True)))
            .scalar() or 0
        )
        presence_counts = {
            "online": online_count,
            "idle": idle_count,
            "dnd": dnd_count,
            "offline": offline_count,
            "voice": voice_count,
            "total": total_members,
        }

    return presence_counts, live_status


def load_server_profile_stats(server_id: str | int, search_query: str = "", lang: str = "fr", has_server_access: bool = True) -> dict:
    """Compile aggregated metrics and member leaderboard for a given server."""
    int_server_id = int(server_id)
    # Overview and charts: all-time ranking without the Discord bots and apps
    users = load_users_from_server(server_id, search_query, lang=lang, has_server_access=has_server_access, show_bots=False)

    presence_counts, live_status = _presence_counts(int_server_id)
    total_seconds = int(get_total_seconds_by_server_id(server_id) or 0)
    from app.live import open_sessions

    return {
        "server_id": str(server_id),
        "avatar_url": get_server_avatar_url(server_id),
        "servername": get_servername_by_server_id(server_id),
        "rank": get_server_rank(server_id),
        "total_server": get_global_nb_server(),
        "total_time": ConvertSecondsToTime(total_seconds),
        "total_time_hours": round(total_seconds / 3600, 1),
        "total_seconds": total_seconds,
        "live_sessions": open_sessions(server_id=int_server_id)[1],  # the voice hours grow with them (app/live.py)
        "total_message": get_total_message_by_server_id(server_id),
        "total_time_last_30d": get_server_activity_sum_last_X_days(server_id, 30),
        "users": users,
        "presence_counts": presence_counts,
        "join_date": get_server_join_date(server_id, lang=lang),
        "live_status": live_status,
        "is_bot_present": getattr(Servers.get_or_none(Servers.server_id == int_server_id), 'is_bot_present', True),
        "can_view_presence": True,
        "can_view_sessions": has_server_access,
    }


MEMBER_SORTS = ("hours", "messages", "level", "name")


def member_filters() -> dict:
    """Filters of the members tab, read from the request: period (same choices as the Members page), sort, bots."""
    from app.routes.top import PERIOD_MAP
    period = request.args.get("period", "all")
    sort_by = request.args.get("sort_by", "hours")
    return {
        "period": period if period in PERIOD_MAP else "all",
        "sort_by": sort_by if sort_by in MEMBER_SORTS else "hours",
        "show_bots": request.args.get("bots") == "1",
    }


def load_users_from_server(server_id: str | int, search_query: str = "", lang: str = "fr", has_server_access: bool = False,
                           period: str = "all", sort_by: str = "hours", show_bots: bool = True) -> list[dict]:
    """Members with activity on a server, ranked by voice time descending (or by the sort asked for).
    period: voice time and messages over the last days only (same figures as the Members page filtered on the server);
    the level on the server stays the all-time one. show_bots=False leaves the Discord bots and apps out."""
    query = (
        Stats
        .select(
            Stats.user_id,
            Stats.seconds,
            Stats.messages,
            Users.username,
            Users.avatar
        )
        .join(Users, JOIN.LEFT_OUTER, on=(Stats.user_id == Users.user_id))
        .where(
            (Stats.server_id == int(server_id)) &
            (Stats.user_id != HOURGLASS_BOT_ID)
        )
        .order_by(Stats.seconds.desc())
        .dicts()
    )

    all_members = list(query)
    # Level on the server: always from the all-time figures, whatever the period shown
    alltime = {row["user_id"]: (row["seconds"] or 0, row["messages"] or 0) for row in all_members}
    if period != "all":
        from app.routes.top import RANKING_CACHE_SECONDS, _compute_user_ranking
        ranking = cache.get_or_set(("members", period, str(int(server_id))), RANKING_CACHE_SECONDS,
                                   lambda: _compute_user_ranking(period, str(int(server_id))))
        # the ranking rows carry the ids as text, the stats rows as numbers
        by_id = {int(row["user_id"]): row for row in all_members}
        all_members = [
            {**by_id[int(r["user_id"])], "seconds": r["seconds"] or 0, "messages": r["messages"] or 0}
            for r in ranking
            if int(r["user_id"]) in by_id and ((r["seconds"] or 0) or (r["messages"] or 0))
        ]
    if not show_bots:
        bots = get_bot_user_ids()
        if bots:
            all_members = [row for row in all_members if int(row["user_id"]) not in bots]

    def level_of(row):
        sec, msg = alltime.get(row["user_id"], (0, 0))
        return (sec // 60 + msg, row["seconds"] or 0)

    order = {
        "messages": lambda r: (r["messages"] or 0, r["seconds"] or 0),
        "level": level_of,
    }.get(sort_by, lambda r: (r["seconds"] or 0, r["messages"] or 0))
    # Ranks follow the chosen figure; A-Z keeps the voice ranks and only changes the order
    all_members.sort(key=order if sort_by != "name" else (lambda r: (r["seconds"] or 0, r["messages"] or 0)), reverse=True)
    for i, row in enumerate(all_members, start=1):
        row["_rank"] = i
    if sort_by == "name":
        all_members.sort(key=lambda r: (r["username"] or "").lower())
    if search_query:
        query_lower = search_query.lower()
        filtered = [
            u for u in all_members
            if u["username"] and query_lower in u["username"].lower()
        ]
    else:
        filtered = all_members

    user_ids = [row["user_id"] for row in filtered if row.get("user_id")]
    global_map = {}
    if user_ids:
        global_stats = (
            Stats
            .select(
                Stats.user_id,
                fn.SUM(Stats.seconds).alias("tot_sec"),
                fn.SUM(Stats.messages).alias("tot_msg")
            )
            .where(Stats.user_id.in_(user_ids))
            .group_by(Stats.user_id)
        )
        global_map = {g.user_id: (g.tot_sec or 0, g.tot_msg or 0) for g in global_stats}

    active_voice_ids = set()
    try:
        active_voice_query = VoiceSessions.select(VoiceSessions.user_id).where(
            (VoiceSessions.server_id == int(server_id)) & (VoiceSessions.left_at.is_null(True))
        )
        active_voice_ids = {v.user_id for v in active_voice_query}
    except Exception:
        pass

    # Fetch all member presences in one query instead of one query per member
    presence_by_user = {}
    if has_server_access and user_ids:
        presence_by_user = {
            p.user_id: p.status
            for p in UserPresence.select(UserPresence.user_id, UserPresence.status).where(UserPresence.user_id.in_(user_ids))
        }

    votes = vote_totals()  # for the prestige (global), shown on hover
    result = []
    for row in filtered:
        rank = row["_rank"]
        default_username = tr("Membre {id}", "Member {id}", lang, id=row['user_id'])
        username = row["username"] if row["username"] else default_username
        seconds = row["seconds"] or 0
        messages = row["messages"] or 0
        g_sec, g_msg = global_map.get(row["user_id"], (seconds, messages))
        xp_info = calculate_user_xp_and_level(g_sec, g_msg, votes.get(int(row["user_id"]), 0))
        # The level shown on a server is the level ON this server (its voice and messages here, no votes)
        server_xp = calculate_user_xp_and_level(*alltime.get(row["user_id"], (seconds, messages)), 0)

        result.append({
            "rank": rank,
            "user_id": row["user_id"],
            "username": username,
            "avatar": row["avatar"],
            "time_spent": round(seconds / 3600, 1),
            "formatted_time": ConvertSecondsToTime(seconds),
            "messages_count": messages,
            "level": server_xp["level"],
            "prestige": xp_info["level"],
            "total_xp": xp_info["total_xp"],
            "presence": format_presence(presence_by_user.get(row["user_id"])) if has_server_access else None,
            "is_in_voice": (row["user_id"] in active_voice_ids) if has_server_access else False,
        })
    return result


def load_server_charts_data(server_id: str | int, lang: str = "fr", has_server_access: bool = False, all_members: list[dict] | None = None) -> dict:
    """Server charts: public series cached 2 minutes, member-only session log added for allowed viewers."""
    charts = dict(cache.get_or_set(
        ("server_charts", int(server_id), lang, get_user_timezone()),
        SERVER_CACHE_SECONDS,
        lambda: _build_public_server_charts(server_id, lang=lang, all_members=all_members),
    ))
    # Recent voice sessions log (Protected: Only server members can view) - never cached
    charts["recent_sessions"] = get_recent_voice_sessions(server_id=int(server_id), limit=12, lang=lang) if has_server_access else []
    charts["can_view_sessions"] = has_server_access
    return charts


def _build_public_server_charts(server_id: str | int, lang: str = "fr", all_members: list[dict] | None = None) -> dict:
    """Compile chart data for a specific server: cumulative curves, monthly deltas, and top members doughnut."""
    int_server_id = int(server_id)

    # 1. Cumulative voice hours progression (Monthly)
    hours_data = get_first_of_month_hours_sum(server_id=int_server_id)
    chart_data_json = json.dumps({
        "labels": [row["month"] for row in hours_data],
        "hours": [row["total_hours"] for row in hours_data]
    })

    # 1b. Cumulative voice hours progression (Daily - last 30 days)
    daily_hours_data = get_daily_hours_progression(server_id=int_server_id, days=30)
    daily_chart_data_json = json.dumps({
        "labels": [row["date"] for row in daily_hours_data],
        "hours": [row["total_hours"] for row in daily_hours_data]
    })

    # 2. Cumulative messages progression (Monthly)
    messages_data = get_first_of_month_messages_sum(server_id=int_server_id)
    messages_chart_data_json = json.dumps({
        "labels": [row["month"] for row in messages_data],
        "messages": [row["total_messages"] for row in messages_data]
    })

    # 2b. Cumulative messages progression (Daily - last 30 days)
    daily_messages_data = get_daily_messages_progression(server_id=int_server_id, days=30)
    daily_messages_chart_data_json = json.dumps({
        "labels": [row["date"] for row in daily_messages_data],
        "messages": [row["total_messages"] for row in daily_messages_data]
    })

    # 3. Monthly voice hours deltas
    monthly_diff_data = get_monthly_hours_diff(server_id=int_server_id)
    monthly_chart_data_json = json.dumps({
        "labels": [
            month_year(datetime.strptime(row['month'], '%Y-%m-%d').month, datetime.strptime(row['month'], '%Y-%m-%d').year, lang)
            for row in monthly_diff_data
        ],
        "hours": [row["hours_this_month"] for row in monthly_diff_data],
        "partial": get_partial_period(monthly_diff_data, "month"),
        "estimated": estimated_months(monthly_diff_data),
    })

    # 3b. Daily voice hours deltas (last 30 days)
    daily_hours_diff_data = get_daily_hours_diff(server_id=int_server_id, days=30)
    daily_hours_chart_data_json = json.dumps({
        "labels": [
            day_month(datetime.strptime(row['date'], '%Y-%m-%d').day, datetime.strptime(row['date'], '%Y-%m-%d').month, lang)
            for row in daily_hours_diff_data
        ],
        "hours": [row["hours_this_day"] for row in daily_hours_diff_data],
        "partial": get_partial_period(daily_hours_diff_data, "day"),
    })

    # 4. Monthly messages deltas
    monthly_messages_diff_data = get_monthly_messages_diff(server_id=int_server_id)
    monthly_messages_chart_data_json = json.dumps({
        "labels": [
            month_year(datetime.strptime(row['month'], '%Y-%m-%d').month, datetime.strptime(row['month'], '%Y-%m-%d').year, lang)
            for row in monthly_messages_diff_data
        ],
        "messages": [row["messages_this_month"] for row in monthly_messages_diff_data],
        "partial": get_partial_period(monthly_messages_diff_data, "month"),
    })

    # 4b. Daily messages deltas (last 30 days)
    daily_messages_diff_data = get_daily_messages_diff(server_id=int_server_id, days=30)
    daily_messages_chart_diff_data_json = json.dumps({
        "labels": [
            day_month(datetime.strptime(row['date'], '%Y-%m-%d').day, datetime.strptime(row['date'], '%Y-%m-%d').month, lang)
            for row in daily_messages_diff_data
        ],
        "messages": [row["messages_this_day"] for row in daily_messages_diff_data],
        "partial": get_partial_period(daily_messages_diff_data, "day"),
    })

    # 5. Top 10 members distribution doughnut
    if all_members is None:
        all_members = load_users_from_server(server_id, lang=lang)
    top_10 = all_members[:10]
    remaining = all_members[10:]

    member_labels = [m["username"] for m in top_10]
    member_hours = [m["time_spent"] for m in top_10]
    if remaining:
        other_hours = round(sum(m["time_spent"] for m in remaining), 1)
        other_text = tr("Autres ({n} membres)", "Others ({n} members)", lang, n=len(remaining))
        member_labels.append(other_text)
        member_hours.append(other_hours)

    top_members_pie_json = json.dumps({
        "labels": member_labels,
        "hours": member_hours
    })

    # Average monthly metrics
    full_hours = monthly_diff_data[:-1] if len(monthly_diff_data) > 1 else monthly_diff_data
    avg_hours = round(sum(r["hours_this_month"] for r in full_hours) / max(1, len(full_hours)), 1) if full_hours else 0

    full_msgs = monthly_messages_diff_data[:-1] if len(monthly_messages_diff_data) > 1 else monthly_messages_diff_data
    avg_msgs = int(sum(r["messages_this_month"] for r in full_msgs) / max(1, len(full_msgs))) if full_msgs else 0

    # Average daily metrics (last 30 days)
    full_daily_hours = daily_hours_diff_data[:-1] if len(daily_hours_diff_data) > 1 else daily_hours_diff_data
    avg_daily_hours = round(sum(r["hours_this_day"] for r in full_daily_hours) / max(1, len(full_daily_hours)), 1) if full_daily_hours else 0.0

    full_daily_msgs = daily_messages_diff_data[:-1] if len(daily_messages_diff_data) > 1 else daily_messages_diff_data
    avg_daily_msgs = int(sum(r["messages_this_day"] for r in full_daily_msgs) / max(1, len(full_daily_msgs))) if full_daily_msgs else 0

    # Default to daily view if monthly data has less than 3 points (e.g. newly registered server)
    default_granularity = "day" if len(hours_data) < 3 else "month"

    # 6. Channels voice breakdown
    voice_channels = get_server_channels_voice_breakdown(int_server_id, lang=lang)
    voice_channels_pie_json = json.dumps({
        "labels": voice_channels["labels"],
        "hours": voice_channels["hours"]
    })

    # 7. Channels messages breakdown
    text_channels = get_server_channels_messages_breakdown(int_server_id, lang=lang)
    text_channels_pie_json = json.dumps({
        "labels": text_channels["labels"],
        "messages": text_channels["messages"]
    })

    # 8. Hourly activity distribution (24h)
    hourly_activity = get_hourly_activity_distribution(server_id=int_server_id, lang=lang)
    hourly_activity_json = json.dumps({
        "labels": hourly_activity["labels"],
        "voice_hours": hourly_activity["voice_hours"],
        "messages_count": hourly_activity["messages_count"]
    })

    return {
        "chart_data_json": chart_data_json,
        "messages_chart_data_json": messages_chart_data_json,
        "monthly_chart_data_json": monthly_chart_data_json,
        "monthly_messages_chart_data_json": monthly_messages_chart_data_json,
        "daily_chart_data_json": daily_chart_data_json,
        "daily_messages_chart_data_json": daily_messages_chart_data_json,
        "daily_hours_chart_data_json": daily_hours_chart_data_json,
        "daily_messages_chart_diff_data_json": daily_messages_chart_diff_data_json,
        "top_members_pie_json": top_members_pie_json,
        "avg_hours": avg_hours,
        "avg_msgs": avg_msgs,
        "avg_daily_hours": avg_daily_hours,
        "avg_daily_msgs": avg_daily_msgs,
        "default_granularity": default_granularity,
        # New Session & Channel Analytics
        "voice_channels_pie_json": voice_channels_pie_json,
        "voice_channels_table": voice_channels["channels"],
        "has_voice_channels": voice_channels["has_data"],
        "text_channels_pie_json": text_channels_pie_json,
        "text_channels_table": text_channels["channels"],
        "has_text_channels": text_channels["has_data"],
        "hourly_activity_json": hourly_activity_json,
        "peak_voice_hour": hourly_activity["peak_voice_hour"],
        "has_hourly_data": hourly_activity["has_data"],
        "peak_messages_hour": hourly_activity["peak_messages_hour"],
    }
