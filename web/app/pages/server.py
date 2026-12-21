"""What a server page shows: figures, presences right now, members list and charts."""

import json
from datetime import datetime

from peewee import JOIN, fn

from app.cache import cache
from app.database import Servers, Stats, UserPresence, Users, VoiceSessions
from app.formatting import ConvertSecondsToTime, get_user_timezone
from app.profile.gamification import calculate_user_xp_and_level
from app.i18n import day_month, month_year, tr
from app.stats.activity import get_hourly_activity_distribution, get_recent_voice_sessions, get_server_channels_messages_breakdown, get_server_channels_voice_breakdown
from app.stats.presence import format_presence, get_server_live_status
from app.stats.progression import estimated_months, get_daily_hours_diff, get_daily_hours_progression, get_daily_messages_diff, get_daily_messages_progression, get_first_of_month_hours_sum, get_first_of_month_messages_sum, get_monthly_hours_diff, get_monthly_messages_diff, get_partial_period
from app.stats.totals import get_bot_user_ids, get_global_nb_server, get_server_activity_sum_last_X_days, get_server_avatar_url, get_server_join_date, get_server_rank, get_servername_by_server_id, get_total_message_by_server_id, get_total_seconds_by_server_id
from app.topgg_votes import vote_totals


# User ID of the Hourglass bot used to track server join dates
HOURGLASS_BOT_ID = 1210665993328926750

# Public server blocks (charts, punchcard) are recomputed at most every 2 minutes
SERVER_CACHE_SECONDS = 120


def server_presence_counts(int_server_id: int) -> tuple[dict, dict]:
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

    presence_counts, live_status = server_presence_counts(int_server_id)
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
    # The voice sessions still open count right away, like in the server total: a member in voice for the first time
    # here is listed at once, the others with the time already spent in the session
    from app.live import open_sessions_by_user
    live = {uid: v for uid, v in open_sessions_by_user(int(server_id)).items() if uid != HOURGLASS_BOT_ID}
    known = {int(row["user_id"]) for row in all_members}
    newcomers = [uid for uid in live if uid not in known]
    if newcomers:
        names = {u.user_id: (u.username, u.avatar) for u in
                 Users.select(Users.user_id, Users.username, Users.avatar).where(Users.user_id.in_(newcomers))}
        all_members += [{"user_id": uid, "seconds": 0, "messages": 0, "username": names.get(uid, (None, None))[0],
                         "avatar": names.get(uid, (None, None))[1]} for uid in newcomers]
    for row in all_members:
        row["seconds"] = (row["seconds"] or 0) + live.get(int(row["user_id"]), (0, 0))[0]
    # Level on the server: always from the all-time figures, whatever the period shown
    alltime = {row["user_id"]: (row["seconds"] or 0, row["messages"] or 0) for row in all_members}
    if period != "all":
        from app.stats.rankings import RANKING_CACHE_SECONDS, compute_user_ranking
        ranking = cache.get_or_set(("members", period, str(int(server_id))), RANKING_CACHE_SECONDS,
                                   lambda: compute_user_ranking(period, str(int(server_id))))
        # the ranking rows carry the ids as text, the stats rows as numbers
        by_id = {int(row["user_id"]): row for row in all_members}
        all_members = [
            {**by_id[int(r["user_id"])], "seconds": r["seconds"] or 0, "messages": r["messages"] or 0}
            for r in ranking
            if int(r["user_id"]) in by_id and ((r["seconds"] or 0) or (r["messages"] or 0))
        ]
        # the ranking only knows the members with figures here: the newcomers in voice come with their session
        all_members += [{**by_id[uid], "seconds": live[uid][0], "messages": 0} for uid in newcomers]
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

    active_voice_ids = set(live)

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
            # the voice hours shown grow while the member is in voice (static/js/live-figures.js): all-time figures only
            "live_sessions": live.get(int(row["user_id"]), (0, 0))[1] if has_server_access and period == "all" else 0,
            "seconds": seconds,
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
