"""User profile routes and statistics loading."""

from flask import Blueprint, g, redirect, render_template, request, url_for
from peewee import JOIN, fn

from app.auth import can_view_user_presence
from app.database import Stats, Users
from app.events.badges import by_event, event_badges
from app.profile.gamification import build_badge_overview, calculate_user_badges, calculate_user_xp_and_level
from app.i18n import current_lang, tr
from app.profile.records import featured_badges, pinned_records
from app.profile.settings import get_profile_settings, resolve_layout, resolve_profile_theme
from app.stats.totals import get_activity_sum_last_X_days, get_total_message_by_user_id
from app.topgg_votes import user_votes, vote_totals
from app.pages.profile import load_profile_extras, load_user_charts_data, load_user_profile_stats

user_profile_bp = Blueprint("user_profile", __name__)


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

    events = event_badges(user_id, lang)
    gamification = {
        "xp_info": xp_info,
        "badges": badges,
        "unlocked_count": unlocked_count,
        "total_badges": len(badges),
        "overview": build_badge_overview(badges),
        # Event badges (Christmas 2026…): their own category, and they can be pinned in the showcase
        "events": events,
        "event_groups": by_event(events),
    }

    # Données Heatmap GitHub-style, Compagnons vocaux et records personnels
    extras = load_profile_extras(user_id, stats, charts, lang)

    # Private servers the visitor is not a member of: name, icon and padlock only, at the end of the list; the
    # member's own totals, level and badges above do not change
    from app.servers.management import hidden_servers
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

    layout = resolve_layout(settings, is_owner=charts["can_view_sessions"])

    # Nothing twice on the overview: the favorite server and the voice companions are shown there next to the records
    records = dict(extras["records"])
    public = [s for s in stats["user_servers_stats"] if not s.get("locked")]
    if favorite_server and public and public[0]["server_id"] == favorite_server["server_id"]:
        records.pop("top_server", None)
    if extras["voice_companions"] and layout["visible"]["companions"] and not layout["private_view"]:
        records.pop("top_companion", None)

    return render_template(
        "user_profile.html",
        stats=stats,
        charts=charts,
        gamification=gamification,
        heatmap_annual=extras["heatmap_annual"],
        heatmap_monthly=extras["heatmap_monthly"],
        voice_companions=extras["voice_companions"],
        companions_since=extras["companions_since"],
        records=pinned_records(records, settings["pinned_records"]),
        showcase=featured_badges(badges + gamification["events"], settings["featured_badges"]),
        can_view_presence=can_view_presence,
        has_homonyms=(homonyms_count > 0),
        homonyms_count=homonyms_count,
        theme=resolve_profile_theme(user_id, settings),
        favorite_server=favorite_server,
        is_owner=charts["can_view_sessions"],
        layout=layout,
        votes=user_votes(user_id),
    )
