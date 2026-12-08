"""User profile routes and statistics loading."""

import json
from datetime import datetime
from flask import Blueprint, g, render_template, redirect, url_for, request
from peewee import fn, JOIN
from app.database import Users, Stats
from app.functions import (
    get_user_timezone,
    get_user_id_by_username,
    get_user_avatar_url,
    get_global_rank_by_user_id_seconds,
    get_global_nb_user,
    ConvertSecondsToTime,
    get_total_seconds_by_user_id,
    get_total_message_by_user_id,
    get_user_join_date,
    get_user_raw_join_date,
    get_activity_sum_last_X_days,
    get_user_servers_stats,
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
    get_user_presence,
    get_user_active_voice,
    get_user_favorite_voice_channels,
    get_recent_voice_sessions,
    get_user_heatmap_data, get_user_best_streak,
    get_user_voice_companions,
    get_user_companions_since,
    format_date_localized,
)
from app.gamification import calculate_user_xp_and_level, calculate_user_badges, build_badge_overview
from app.cache import cache
from app.auth import can_view_user_sessions, can_view_user_presence
from app.topgg_votes import VOTE_URL, user_votes, vote_totals
from app.profile_settings import get_profile_settings, resolve_profile_theme, resolve_layout
from app.profile_records import query_record_sources, build_records, pinned_records, featured_badges
from app.i18n import current_lang, tr, day_month, month_year

user_profile_bp = Blueprint("user_profile", __name__)

# Public profile blocks (charts, calendar, companions) are recomputed at most every 2 minutes
PROFILE_CACHE_SECONDS = 120


@user_profile_bp.route("/api/live/user/<int:user_id>", methods=["GET"])
def api_live_user(user_id: int):
    """The live figures of a member's profile (app/live.py): voice time, messages and voice of the last 30 days,
    the same totals as the top of the profile (public)."""
    from flask import abort

    from app.live import open_sessions, respond
    if not Users.select().where(Users.user_id == user_id).exists():
        abort(404)

    def compute() -> dict:
        open_secs, open_count = open_sessions(user_id=user_id)
        base = Stats.select(fn.SUM(Stats.seconds)).where(Stats.user_id == user_id).scalar() or 0
        return {"voice_secs": int(base) + open_secs, "in_voice_sessions": open_count,
                "messages": int(get_total_message_by_user_id(user_id) or 0),
                "voice_30d_secs": int(get_activity_sum_last_X_days(user_id, 30)["seconds"])}

    return respond(("user", user_id), compute)


@user_profile_bp.route("/profile/<username>", methods=["GET"])
def profile(username: str):
    """Display the profile page, statistics, voice-sorted server list, and analytics charts for a user.
    
    Supports both Discord Snowflake ID (e.g. /profile/303525237012692994)
    and username (e.g. /profile/Kiro).
    If multiple users share the exact same username, renders a disambiguation selector page.
    """
    raw_identifier = str(username).strip()
    target_user = None

    # 1. Direct lookup by numeric Discord Snowflake ID
    if raw_identifier.isdigit():
        target_user = Users.select().where(Users.user_id == int(raw_identifier)).first()

    # 2. If not found by user_id or identifier is a string, search by username
    if target_user is None:
        matching_users = list(
            Users
            .select(
                Users.user_id,
                Users.username,
                Users.avatar,
                fn.COALESCE(fn.SUM(Stats.seconds), 0).alias("total_seconds"),
                fn.COALESCE(fn.SUM(Stats.messages), 0).alias("total_messages")
            )
            .join(Stats, JOIN.LEFT_OUTER, on=(Users.user_id == Stats.user_id))
            .where(Users.username == raw_identifier)
            .group_by(Users.user_id, Users.username, Users.avatar)
            .order_by(fn.COALESCE(fn.SUM(Stats.messages), 0).desc(), fn.COALESCE(fn.SUM(Stats.seconds), 0).desc())
        )

        if not matching_users:
            # Case-insensitive fallback
            matching_users = list(
                Users
                .select(
                    Users.user_id,
                    Users.username,
                    Users.avatar,
                    fn.COALESCE(fn.SUM(Stats.seconds), 0).alias("total_seconds"),
                    fn.COALESCE(fn.SUM(Stats.messages), 0).alias("total_messages")
                )
                .join(Stats, JOIN.LEFT_OUTER, on=(Users.user_id == Stats.user_id))
                .where(fn.LOWER(Users.username) == raw_identifier.lower())
                .group_by(Users.user_id, Users.username, Users.avatar)
                .order_by(fn.COALESCE(fn.SUM(Stats.messages), 0).desc(), fn.COALESCE(fn.SUM(Stats.seconds), 0).desc())
            )

        if len(matching_users) == 0:
            # User not found in database; redirect to homepage
            return redirect(url_for("home.home"))

        # If multiple users share this exact username, render the disambiguation page!
        if len(matching_users) > 1 and not request.args.get("user_id"):
            lang = current_lang()
            users_list = []
            votes = vote_totals()
            for u in matching_users:
                xp_info = calculate_user_xp_and_level(u.total_seconds, u.total_messages, votes.get(int(u.user_id), 0))
                users_list.append({
                    "user_id": str(u.user_id),
                    "username": u.username,
                    "avatar": u.avatar or url_for("static", filename="images/base_avatar_big.png"),
                    "total_messages": u.total_messages or 0,
                    "total_seconds": u.total_seconds or 0,
                    "total_hours": round((u.total_seconds or 0) / 3600, 1),
                    "level": xp_info["level"],
                    "title": tr(xp_info["title_fr"], xp_info["title_en"], lang)
                })
            return render_template(
                "user_disambiguation.html",
                username=raw_identifier,
                users=users_list
            )

        # Single user found
        target_user = matching_users[0]

    # Resolve target user properties
    user_id = int(target_user.user_id)
    g.tracked_entity = ("profile", str(user_id))  # audience stats count the member, whether reached by name or id
    display_username = target_user.username or tr("Membre {id}", "Member {id}", id=user_id)

    lang = current_lang()
    can_view_presence = can_view_user_presence(user_id)
    stats = load_user_profile_stats(user_id, display_username, can_view_presence=can_view_presence)
    charts = load_user_charts_data(user_id, stats["user_servers_stats"], lang=lang)

    # Check if there are other users with the same username
    homonyms_count = (
        Users
        .select()
        .where(
            (Users.username == display_username) &
            (Users.user_id != user_id)
        )
        .count()
    )

    # Real-time gamification: XP, level, and badges without DB writes
    xp_info = calculate_user_xp_and_level(stats["total_seconds"], stats["total_message"], user_votes(user_id)["total"])
    badges = calculate_user_badges(stats, lang=lang)
    unlocked_count = sum(1 for b in badges if b["unlocked"])

    gamification = {
        "xp_info": xp_info,
        "badges": badges,
        "unlocked_count": unlocked_count,
        "total_badges": len(badges),
        "overview": build_badge_overview(badges, lang=lang),
    }

    # Données Heatmap GitHub-style, Compagnons vocaux et records personnels
    extras = load_profile_extras(user_id, stats, charts, lang)

    # Private servers the visitor is not a member of: name, icon and padlock only, at the end of the list; the
    # member's own totals, level and badges above do not change
    from app.server_admin import hidden_servers
    hidden = hidden_servers()
    if hidden:
        shown, locked = [], []
        for s in stats["user_servers_stats"]:
            if int(s["server_id"]) in hidden:
                locked.append({"server_id": s["server_id"], "server_name": s["server_name"], "avatar": s["avatar"], "locked": True})
            else:
                shown.append(s)
        stats = dict(stats, user_servers_stats=shown + locked)
        voice = stats.get("active_voice")
        if voice and voice.get("server_id") and int(voice["server_id"]) in hidden:
            stats["active_voice"] = dict(voice, locked=True, channel_name=None, server_name=None)

    # Customization chosen by the member (read live: a saved change shows up immediately)
    settings = get_profile_settings(user_id)
    favorite_server = next(
        (s for s in stats["user_servers_stats"] if settings["favorite_server_id"] and s["server_id"] == settings["favorite_server_id"]),
        None,
    )

    return render_template(
        "user_profile.html",
        stats=stats,
        charts=charts,
        gamification=gamification,
        heatmap_annual=extras["heatmap_annual"],
        heatmap_monthly=extras["heatmap_monthly"],
        voice_companions=extras["voice_companions"],
        companions_since=extras["companions_since"],
        records=pinned_records(extras["records"], settings["pinned_records"]),
        showcase=featured_badges(badges, settings["featured_badges"]),
        can_view_presence=can_view_presence,
        has_homonyms=(homonyms_count > 0),
        homonyms_count=homonyms_count,
        theme=resolve_profile_theme(user_id, settings),
        favorite_server=favorite_server,
        is_owner=charts["can_view_sessions"],
        layout=resolve_layout(settings, is_owner=charts["can_view_sessions"]),
        votes=user_votes(user_id),
        vote_url=VOTE_URL,
    )


def load_profile_extras(user_id: int, stats: dict, charts: dict, lang: str = "fr") -> dict:
    """Calendar, voice companions and personal records.

    Public blocks, identical for every visitor with the same language and time zone: cached 2 minutes.
    """
    tz = get_user_timezone()
    heatmap_annual = cache.get_or_set(("heatmap", user_id, 365, lang, tz), PROFILE_CACHE_SECONDS, lambda: get_user_heatmap_data(user_id, days=365))
    # "Best streak" is the all-time record, the same figure as the Streak badge (the calendar only covers a year);
    # a copy, the cached calendar is shared between visitors
    heatmap_annual = {**heatmap_annual, "max_streak": get_user_best_streak(user_id)}
    heatmap_monthly = cache.get_or_set(("heatmap", user_id, 30, lang, tz), PROFILE_CACHE_SECONDS, lambda: get_user_heatmap_data(user_id, days=30))
    voice_companions = cache.get_or_set(("companions", user_id, lang), PROFILE_CACHE_SECONDS, lambda: get_user_voice_companions(user_id, limit=6))
    companions_since = cache.get_or_set(("companions_since", user_id), PROFILE_CACHE_SECONDS, lambda: get_user_companions_since(user_id))
    sources = cache.get_or_set(("record_sources", user_id), PROFILE_CACHE_SECONDS, lambda: query_record_sources(user_id))
    records = build_records(sources, stats, heatmap_annual, voice_companions, charts.get("peak_voice_hour"), lang)
    return {
        "heatmap_annual": heatmap_annual,
        "heatmap_monthly": heatmap_monthly,
        "voice_companions": voice_companions,
        "companions_since": format_date_localized(companions_since, lang=lang) if companions_since else None,
        "records": records,
    }


def load_user_profile_stats(user_id: int, username: str, can_view_presence: bool = True) -> dict:
    """Compile comprehensive profile data and voice-sorted server breakdown for a user."""
    avatar_url = get_user_avatar_url(user_id)
    rank = get_global_rank_by_user_id_seconds(user_id)
    total_user = get_global_nb_user()
    total_seconds = get_total_seconds_by_user_id(user_id)
    from app.live import open_sessions
    total_time = ConvertSecondsToTime(total_seconds)
    total_messages = get_total_message_by_user_id(user_id)
    join_date = get_user_join_date(user_id)

    activity_30d = get_activity_sum_last_X_days(user_id, 30)
    total_time_last_30d = activity_30d["seconds"]

    user_servers_stats = get_user_servers_stats(user_id)

    # Privacy protection: presence & active voice are only exposed if visitor shares a server
    presence = get_user_presence(user_id) if can_view_presence else None
    active_voice = get_user_active_voice(user_id) if can_view_presence else None

    return {
        "user_id": str(user_id),
        "avatar_url": avatar_url,
        "username": username,
        "rank": rank,
        "total_user": total_user,
        "total_time": total_time,
        "total_seconds": total_seconds or 0,
        "total_time_hours": round((total_seconds or 0) / 3600, 1),
        "live_sessions": open_sessions(user_id=user_id)[1],  # the voice hours grow with it (app/live.py)
        "total_message": total_messages,
        "total_time_last_30d": total_time_last_30d,
        "user_servers_stats": user_servers_stats,
        "join_date": join_date,
        "raw_join_date": get_user_raw_join_date(user_id),
        "presence": presence,
        "active_voice": active_voice,
        "can_view_presence": can_view_presence,
    }


def load_user_charts_data(user_id: int, user_servers_stats: list[dict], lang: str = "fr") -> dict:
    """Profile charts: public series cached 2 minutes, private session log added for the allowed viewer only."""
    charts = dict(cache.get_or_set(
        ("user_charts", user_id, lang, get_user_timezone()),
        PROFILE_CACHE_SECONDS,
        lambda: _build_public_user_charts(user_id, user_servers_stats, lang),
    ))
    # Recent voice sessions log (Protected: Only owner can view) - never cached
    can_view_sessions = can_view_user_sessions(user_id)
    charts["recent_sessions"] = get_recent_voice_sessions(user_id=user_id, limit=10, lang=lang) if can_view_sessions else []
    charts["can_view_sessions"] = can_view_sessions
    return charts


def _build_public_user_charts(user_id: int, user_servers_stats: list[dict], lang: str = "fr") -> dict:
    """Compile chart data for a specific user: cumulative curves, monthly activity, and server distribution."""
    # 1. Cumulative personal voice hours progression (Monthly)
    hours_data = get_first_of_month_hours_sum(user_id=user_id)
    chart_data_json = json.dumps({
        "labels": [row["month"] for row in hours_data],
        "hours": [row["total_hours"] for row in hours_data]
    })

    # 1b. Cumulative voice hours progression (Daily - last 30 days)
    daily_hours_data = get_daily_hours_progression(user_id=user_id, days=30)
    daily_chart_data_json = json.dumps({
        "labels": [row["date"] for row in daily_hours_data],
        "hours": [row["total_hours"] for row in daily_hours_data]
    })

    # 2. Cumulative personal messages progression (Monthly)
    messages_data = get_first_of_month_messages_sum(user_id=user_id)
    messages_chart_data_json = json.dumps({
        "labels": [row["month"] for row in messages_data],
        "messages": [row["total_messages"] for row in messages_data]
    })

    # 2b. Cumulative messages progression (Daily - last 30 days)
    daily_messages_data = get_daily_messages_progression(user_id=user_id, days=30)
    daily_messages_chart_data_json = json.dumps({
        "labels": [row["date"] for row in daily_messages_data],
        "messages": [row["total_messages"] for row in daily_messages_data]
    })

    # 3. Monthly voice hours deltas
    monthly_diff_data = get_monthly_hours_diff(user_id=user_id)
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
    daily_hours_diff_data = get_daily_hours_diff(user_id=user_id, days=30)
    daily_hours_chart_data_json = json.dumps({
        "labels": [
            day_month(datetime.strptime(row['date'], '%Y-%m-%d').day, datetime.strptime(row['date'], '%Y-%m-%d').month, lang)
            for row in daily_hours_diff_data
        ],
        "hours": [row["hours_this_day"] for row in daily_hours_diff_data],
        "partial": get_partial_period(daily_hours_diff_data, "day"),
    })

    # 4. Monthly messages deltas
    monthly_messages_diff_data = get_monthly_messages_diff(user_id=user_id)
    monthly_messages_chart_data_json = json.dumps({
        "labels": [
            month_year(datetime.strptime(row['month'], '%Y-%m-%d').month, datetime.strptime(row['month'], '%Y-%m-%d').year, lang)
            for row in monthly_messages_diff_data
        ],
        "messages": [row["messages_this_month"] for row in monthly_messages_diff_data],
        "partial": get_partial_period(monthly_messages_diff_data, "month"),
    })

    # 4b. Daily messages deltas (last 30 days)
    daily_messages_diff_data = get_daily_messages_diff(user_id=user_id, days=30)
    daily_messages_chart_diff_data_json = json.dumps({
        "labels": [
            day_month(datetime.strptime(row['date'], '%Y-%m-%d').day, datetime.strptime(row['date'], '%Y-%m-%d').month, lang)
            for row in daily_messages_diff_data
        ],
        "messages": [row["messages_this_day"] for row in daily_messages_diff_data],
        "partial": get_partial_period(daily_messages_diff_data, "day"),
    })

    # 5. User's servers distribution doughnut (Top 10 servers by time spent + Autres); private servers are one
    # "Private servers" slice, for every visitor (this chart is shared by all of them)
    from app.server_admin import private_server_ids
    private = private_server_ids()
    public_servers = [s for s in user_servers_stats if int(s["server_id"]) not in private]
    private_hours = round(sum(s["time_spent"] for s in user_servers_stats if int(s["server_id"]) in private), 1)
    top_servers = public_servers[:10]
    remaining_servers = public_servers[10:]

    server_labels = [s["server_name"] for s in top_servers]
    server_hours = [s["time_spent"] for s in top_servers]
    if private_hours > 0:
        server_labels.append(tr("Serveurs privés", "Private servers", lang))
        server_hours.append(private_hours)
    if remaining_servers:
        other_hours = round(sum(s["time_spent"] for s in remaining_servers), 1)
        other_text = tr("Autres ({n} serveurs)", "Others ({n} servers)", lang, n=len(remaining_servers))
        server_labels.append(other_text)
        server_hours.append(other_hours)

    user_servers_pie_json = json.dumps({
        "labels": server_labels,
        "hours": server_hours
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

    # Default to daily view if monthly data has less than 3 points (e.g. newly registered user)
    default_granularity = "day" if len(hours_data) < 3 else "month"

    # 6. User's favorite voice channels
    favorite_channels = get_user_favorite_voice_channels(user_id, limit=6, lang=lang)
    favorite_channels_pie_json = json.dumps({
        "labels": favorite_channels["labels"],
        "hours": favorite_channels["hours"]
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
        "user_servers_pie_json": user_servers_pie_json,
        "avg_hours": avg_hours,
        "avg_msgs": avg_msgs,
        "avg_daily_hours": avg_daily_hours,
        "avg_daily_msgs": avg_daily_msgs,
        "default_granularity": default_granularity,
        # New Session & Channel Analytics
        "favorite_channels_pie_json": favorite_channels_pie_json,
        "favorite_channels_table": favorite_channels["channels"],
        "has_favorite_channels": favorite_channels["has_data"],
    }