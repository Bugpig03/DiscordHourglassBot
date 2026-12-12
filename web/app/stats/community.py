"""Figures of the whole community for the Analytics page: last 30 days, top 10, growth, voice against messages."""

from datetime import datetime, timedelta

from peewee import JOIN, SQL, fn

from app.database import MessageEvents, Stats, Users, VoiceSessions
from app.i18n import tr


def get_daily_activity_last_30_days() -> list[dict]:
    """Calculate day-by-day incremental voice hours and messages over the last 30 days directly from VoiceSessions and MessageEvents."""
    today = datetime.now().date()
    cutoff = today - timedelta(days=29)

    v_q = (
        VoiceSessions
        .select(
            fn.DATE(VoiceSessions.joined_at).alias("day_date"),
            fn.SUM(VoiceSessions.duration_seconds).alias("day_seconds")
        )
        .where(VoiceSessions.joined_at >= cutoff)
        .group_by(fn.DATE(VoiceSessions.joined_at))
    )
    m_q = (
        MessageEvents
        .select(
            fn.DATE(MessageEvents.created_at).alias("day_date"),
            fn.SUM(MessageEvents.count).alias("day_messages")
        )
        .where(MessageEvents.created_at >= cutoff)
        .group_by(fn.DATE(MessageEvents.created_at))
    )

    hours_map = {row.day_date.strftime("%Y-%m-%d"): round((row.day_seconds or 0) / 3600.0, 1) for row in v_q}
    msgs_map = {row.day_date.strftime("%Y-%m-%d"): int(row.day_messages or 0) for row in m_q}

    today_str = today.strftime("%Y-%m-%d")
    try:
        active_secs = int(
            VoiceSessions.select(
                fn.COALESCE(fn.SUM(SQL("GREATEST(0, EXTRACT(EPOCH FROM (NOW() - joined_at))::INT)")), 0)
            ).where(VoiceSessions.left_at.is_null(True)).scalar() or 0
        )
        if active_secs > 0:
            hours_map[today_str] = round(hours_map.get(today_str, 0.0) + (active_secs / 3600.0), 1)
    except Exception:
        pass

    result = []
    for i in range(29, -1, -1):
        d_str = (today - timedelta(days=i)).strftime("%Y-%m-%d")
        result.append({
            "date": d_str,
            "hours": hours_map.get(d_str, 0.0),
            "messages": msgs_map.get(d_str, 0)
        })
    return result


def get_top_10_users_by_hours() -> list[dict]:
    """Retrieve the top 10 most active members by total voice hours across all servers (excluding bot)."""
    HOURGLASS_BOT_ID = 1210665993328926750
    query = (
        Stats
        .select(
            Stats.user_id,
            Users.username,
            Users.avatar,
            fn.SUM(Stats.seconds).alias("total_seconds"),
            fn.SUM(Stats.messages).alias("total_messages")
        )
        .join(Users, JOIN.LEFT_OUTER, on=(Stats.user_id == Users.user_id))
        .where(Stats.user_id != HOURGLASS_BOT_ID)
        .group_by(Stats.user_id, Users.username, Users.avatar)
        .order_by(fn.SUM(Stats.seconds).desc())
        .limit(10)
        .dicts()
    )

    top_users = []
    for row in query:
        name = row["username"] if row["username"] else tr("Membre {id}", "Member {id}", id=row['user_id'])
        top_users.append({
            "user_id": row["user_id"],
            "username": name,
            "avatar": row["avatar"],
            "hours": round((row["total_seconds"] or 0) / 3600, 1),
            "messages": int(row["total_messages"] or 0)
        })
    return top_users


def get_top_10_users_by_messages() -> list[dict]:
    """Retrieve the top 10 most active members by total written messages across all servers (excluding bot)."""
    HOURGLASS_BOT_ID = 1210665993328926750
    query = (
        Stats
        .select(
            Stats.user_id,
            Users.username,
            Users.avatar,
            fn.SUM(Stats.seconds).alias("total_seconds"),
            fn.SUM(Stats.messages).alias("total_messages")
        )
        .join(Users, JOIN.LEFT_OUTER, on=(Stats.user_id == Users.user_id))
        .where(Stats.user_id != HOURGLASS_BOT_ID)
        .group_by(Stats.user_id, Users.username, Users.avatar)
        .order_by(fn.SUM(Stats.messages).desc())
        .limit(10)
        .dicts()
    )

    top_users = []
    for row in query:
        name = row["username"] if row["username"] else tr("Membre {id}", "Member {id}", id=row['user_id'])
        top_users.append({
            "user_id": row["user_id"],
            "username": name,
            "avatar": row["avatar"],
            "hours": round((row["total_seconds"] or 0) / 3600, 1),
            "messages": int(row["total_messages"] or 0)
        })
    return top_users


def get_vocal_vs_messages_scatter(limit: int = 40) -> list[dict]:
    """Retrieve top active members formatted as (x: vocal hours, y: messages) with archetypes for matrix analysis."""
    HOURGLASS_BOT_ID = 1210665993328926750
    query = (
        Stats
        .select(
            Stats.user_id,
            Users.username,
            fn.SUM(Stats.seconds).alias("total_seconds"),
            fn.SUM(Stats.messages).alias("total_messages")
        )
        .join(Users, JOIN.LEFT_OUTER, on=(Stats.user_id == Users.user_id))
        .where(Stats.user_id != HOURGLASS_BOT_ID)
        .group_by(Stats.user_id, Users.username)
        .order_by((fn.SUM(Stats.seconds) + fn.SUM(Stats.messages) * 60).desc())
        .limit(limit)
        .dicts()
    )

    scatter_data = []
    for row in query:
        name = row["username"] if row["username"] else tr("Membre {id}", "Member {id}", id=row['user_id'])
        hours = round((row["total_seconds"] or 0) / 3600, 1)
        msgs = int(row["total_messages"] or 0)

        # Relative engagement weights (1 hour vocal ~ 10 text messages in server activity)
        vocal_score = hours * 10
        text_score = msgs
        total_score = vocal_score + text_score
        vocal_ratio = (vocal_score / total_score * 100) if total_score > 0 else 50.0

        if vocal_ratio >= 70:
            archetype = "voice"       # Focus Vocal
        elif vocal_ratio <= 35:
            archetype = "text"        # Focus Écrit
        elif hours >= 200 and msgs >= 1500:
            archetype = "hybrid"      # Membres Hybrides (piliers complets)
        else:
            archetype = "balanced"    # Membres Polyvalents

        scatter_data.append({
            "username": name,
            "x": hours,
            "y": msgs,
            "vocal_ratio": round(vocal_ratio, 1),
            "archetype": archetype
        })
    return scatter_data


def get_monthly_new_users_growth() -> list[dict]:
    """Group users by the month of their earliest recorded activity to show community growth cohorts."""
    HOURGLASS_BOT_ID = 1210665993328926750
    user_first_seen = (
        Stats
        .select(
            Stats.user_id,
            fn.DATE_TRUNC("month", fn.MIN(Stats.date_creation)).alias("join_month")
        )
        .where(Stats.user_id != HOURGLASS_BOT_ID)
        .group_by(Stats.user_id)
        .alias("user_first_seen")
    )

    query = (
        Stats
        .select(
            user_first_seen.c.join_month,
            fn.COUNT(user_first_seen.c.user_id).alias("new_users")
        )
        .from_(user_first_seen)
        .group_by(user_first_seen.c.join_month)
        .order_by(user_first_seen.c.join_month)
    )

    cohorts = []
    for row in query:
        if row.join_month:
            cohorts.append({
                "month": row.join_month.strftime("%Y-%m-%d"),
                "new_users": int(row.new_users)
            })
    return cohorts
