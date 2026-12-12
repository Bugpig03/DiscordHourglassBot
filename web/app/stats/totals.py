"""Totals, ranks and dates of a member or a server, names and avatars, and the Discord bot accounts."""

from datetime import datetime, timedelta

from peewee import SQL, fn

from app.database import MessageEvents, Servers, Stats, Users, VoiceSessions
from app.formatting import format_date_localized


def get_user_id_by_username(username: str) -> int | None:
    """Retrieve a user ID by exact username lookup."""
    user = Users.select(Users.user_id).where(Users.username == username).first()
    return user.user_id if user else None


def get_servername_by_server_id(server_id: int | str) -> str | None:
    """Retrieve a server name by its Discord server ID."""
    if isinstance(server_id, str):
        if not server_id.isdigit():
            return None
        server_id = int(server_id)
    elif not isinstance(server_id, int):
        return None

    server = Servers.select(Servers.servername).where(Servers.server_id == server_id).first()
    return server.servername if server else None


# Alias for backward compatibility
get_server_name_by_id = get_servername_by_server_id


def get_total_seconds_by_user_id(user_id: int) -> int:
    """Compute the cumulative voice seconds for a specific user across all servers, including active live session."""
    base_secs = Stats.select(fn.SUM(Stats.seconds)).where(Stats.user_id == user_id).scalar() or 0
    active_secs = (
        VoiceSessions
        .select(fn.COALESCE(fn.SUM(SQL("GREATEST(0, EXTRACT(EPOCH FROM (NOW() - joined_at))::INT)")), 0))
        .where((VoiceSessions.user_id == user_id) & (VoiceSessions.left_at.is_null(True)))
        .scalar() or 0
    )
    return int(base_secs + active_secs)


def get_total_seconds_by_server_id(server_id: int) -> int:
    """Compute the cumulative voice seconds for a specific server across all users, including active live sessions."""
    base_secs = Stats.select(fn.SUM(Stats.seconds)).where(Stats.server_id == server_id).scalar() or 0
    active_secs = (
        VoiceSessions
        .select(fn.COALESCE(fn.SUM(SQL("GREATEST(0, EXTRACT(EPOCH FROM (NOW() - joined_at))::INT)")), 0))
        .where((VoiceSessions.server_id == server_id) & (VoiceSessions.left_at.is_null(True)))
        .scalar() or 0
    )
    return int(base_secs + active_secs)


def get_total_message_by_user_id(user_id: int) -> int:
    """Compute the cumulative message count for a specific user across all servers."""
    result = Stats.select(fn.SUM(Stats.messages)).where(Stats.user_id == user_id).scalar()
    return result or 0


def get_total_message_by_server_id(server_id: int) -> int:
    """Compute the cumulative message count for a specific server across all users."""
    result = Stats.select(fn.SUM(Stats.messages)).where(Stats.server_id == server_id).scalar()
    return result or 0


def get_global_rank_by_user_id_seconds(user_id: int) -> int | str:
    """Global rank of a user by total voice seconds across all servers, among real members: Discord bots and
    apps are left out (v3.30.0), as on the Members page."""
    user_total = Stats.select(fn.SUM(Stats.seconds)).where(Stats.user_id == user_id).scalar() or 0
    if user_total == 0:
        return "Non classé"

    # Count how many members have more total seconds than the target user
    query = Stats.select(Stats.user_id)
    bots = get_bot_user_ids()
    if bots:
        query = query.where(Stats.user_id.not_in(list(bots)))
    higher_count = query.group_by(Stats.user_id).having(fn.SUM(Stats.seconds) > user_total).count()
    return higher_count + 1


def get_global_nb_user() -> int:
    """Count the total number of registered users."""
    return Users.select(fn.COUNT(Users.user_id)).scalar() or 0


def get_global_nb_server() -> int:
    """Count the total number of registered servers."""
    return Servers.select(fn.COUNT(Servers.server_id)).scalar() or 0


def get_activity_delta(days: int, user_id: int | None = None, server_id: int | None = None) -> dict[str, int]:
    """Calculate the activity delta (seconds and messages) over the last X days.

    Queries granular voice_sessions and message_events directly (schema v3),
    providing real-time accuracy without dependency on historical routine snapshots.
    """
    now = datetime.utcnow()
    since_days = now - timedelta(days=days)

    try:
        v_q = VoiceSessions.select(fn.COALESCE(fn.SUM(VoiceSessions.duration_seconds), 0)).where(VoiceSessions.joined_at >= since_days)
        m_q = MessageEvents.select(fn.COALESCE(fn.SUM(MessageEvents.count), 0)).where(MessageEvents.created_at >= since_days)

        if user_id is not None:
            v_q = v_q.where(VoiceSessions.user_id == user_id)
            m_q = m_q.where(MessageEvents.user_id == user_id)
        if server_id is not None:
            v_q = v_q.where(VoiceSessions.server_id == server_id)
            m_q = m_q.where(MessageEvents.server_id == server_id)

        total_seconds = int(v_q.scalar() or 0)
        total_messages = int(m_q.scalar() or 0)

        # Add ongoing active voice sessions if currently in voice
        active_q = VoiceSessions.select(
            fn.COALESCE(fn.SUM(SQL("GREATEST(0, EXTRACT(EPOCH FROM (NOW() - joined_at))::INT)")), 0)
        ).where(VoiceSessions.left_at.is_null(True))
        if user_id is not None:
            active_q = active_q.where(VoiceSessions.user_id == user_id)
        if server_id is not None:
            active_q = active_q.where(VoiceSessions.server_id == server_id)
        total_seconds += int(active_q.scalar() or 0)

        return {
            "seconds": total_seconds,
            "messages": total_messages
        }
    except Exception:
        return {"seconds": 0, "messages": 0}


def get_activity_sum_last_X_days(user_id: int, days: int, server_id: int | None = None) -> dict[str, int]:
    """Calculate user activity delta over the last X days, optionally restricted to a specific server."""
    return get_activity_delta(days=days, user_id=user_id, server_id=server_id)


def get_server_activity_sum_last_X_days(server_id: int, days: int) -> dict[str, int]:
    """Calculate server-wide activity delta over the last X days."""
    return get_activity_delta(days=days, server_id=server_id)


def get_user_avatar_url(user_id: int) -> str | None:
    """Fetch avatar URL for a given user ID."""
    user = Users.select(Users.avatar).where(Users.user_id == user_id).first()
    return user.avatar if user else None


def get_server_avatar_url(server_id: int) -> str | None:
    """Fetch avatar icon URL for a given server ID."""
    server = Servers.select(Servers.avatar).where(Servers.server_id == server_id).first()
    return server.avatar if server else None


def get_user_count_by_server_id(server_id: int) -> int:
    """Return the number of unique active users tracked on a server."""
    return Stats.select(Stats.user_id).where(Stats.server_id == server_id).distinct().count()


def get_user_rank_in_server(user_id: int, server_id: int) -> int | None:
    """Calculate a user's voice activity rank on a specific server using SQL window functions."""
    ranked_stats = (
        Stats
        .select(
            Stats.user_id,
            Stats.server_id,
            fn.RANK().over(
                partition_by=[Stats.server_id],
                order_by=[Stats.seconds.desc()]
            ).alias("rank")
        )
        .where(Stats.server_id == server_id)
        .alias("ranked_stats")
    )

    query = (
        Stats
        .select(ranked_stats.c.rank)
        .from_(ranked_stats)
        .where(ranked_stats.c.user_id == user_id)
    )
    return query.scalar()


def get_server_rank(server_id: int) -> int | None:
    """Calculate a server's rank based on aggregate voice seconds across all servers."""
    query = (
        Stats
        .select(Stats.server_id, fn.SUM(Stats.seconds).alias("total_seconds"))
        .group_by(Stats.server_id)
        .order_by(fn.SUM(Stats.seconds).desc())
    )
    for idx, row in enumerate(query, start=1):
        if int(row.server_id) == int(server_id):
            return idx
    return None


def get_user_servers_stats(user_id: int) -> list[dict]:
    """Retrieve activity stats and ranking for a user on every server they belong to."""
    query = (
        Stats
        .select(
            Stats.server_id,
            Servers.servername,
            Servers.avatar,
            Stats.seconds,
            Stats.messages,
            Stats.date_creation
        )
        .join(Servers, on=(Stats.server_id == Servers.server_id))
        .where(Stats.user_id == user_id)
        .order_by(Stats.seconds.desc())
    )

    return [
        {
            "server_id": stat.server_id,
            "server_name": stat.servers.servername if (hasattr(stat, 'servers') and stat.servers and stat.servers.servername) else str(stat.server_id),
            "avatar": stat.servers.avatar if (hasattr(stat, 'servers') and stat.servers) else None,
            "nb_user": get_user_count_by_server_id(stat.server_id),
            "time_spent": round((stat.seconds or 0) / 3600, 1),
            "seconds": int(stat.seconds or 0),
            "messages_count": stat.messages,
            "rank": get_user_rank_in_server(user_id, stat.server_id),
            # Level on this server: same formula as the prestige, on this server's activity only (no votes)
            "level": int((((stat.seconds or 0) // 60 + (stat.messages or 0)) / 100) ** 0.5) + 1,
            "joined_at": format_date_localized(stat.date_creation)
        }
        for stat in query
    ]


def get_user_join_date(user_id: int, server_id: int | None = None, lang: str | None = None) -> str:
    """Return the earliest recorded activity date for a user (overall or on a specific server)."""
    min_date = get_user_raw_join_date(user_id, server_id)
    return format_date_localized(min_date, lang=lang)


def get_user_raw_join_date(user_id: int, server_id: int | None = None):
    """Return the raw earliest recorded activity datetime for a user."""
    query = Stats.select(fn.MIN(Stats.date_creation)).where(Stats.user_id == user_id)
    if server_id:
        query = query.where(Stats.server_id == server_id)
    min_date = query.scalar()
    if not min_date:
        v_q = VoiceSessions.select(fn.MIN(VoiceSessions.joined_at)).where(VoiceSessions.user_id == user_id)
        if server_id:
            v_q = v_q.where(VoiceSessions.server_id == server_id)
        min_date = v_q.scalar()
    if not min_date:
        m_q = MessageEvents.select(fn.MIN(MessageEvents.created_at)).where(MessageEvents.user_id == user_id)
        if server_id:
            m_q = m_q.where(MessageEvents.server_id == server_id)
        min_date = m_q.scalar()
    return min_date


def get_server_raw_join_date(server_id: int | str):
    """Earliest date Hourglass knew the server: first_tracked_at or its first activity, whichever is older.

    first_tracked_at was added in October 2026 with DEFAULT CURRENT_TIMESTAMP, so every server known before
    that day carries the migration date: its first stats row tells when the bot really started tracking it.
    """
    int_server_id = int(server_id)
    server = Servers.select(Servers.first_tracked_at).where(Servers.server_id == int_server_id).first()
    candidates = [server.first_tracked_at] if server and server.first_tracked_at else []
    candidates.append(Stats.select(fn.MIN(Stats.date_creation)).where(Stats.server_id == int_server_id).scalar())
    if not any(candidates):
        candidates.append(VoiceSessions.select(fn.MIN(VoiceSessions.joined_at)).where(VoiceSessions.server_id == int_server_id).scalar())
    known = [d for d in candidates if d]
    return min(known) if known else None


def get_server_join_date(server_id: int | str, lang: str | None = None) -> str:
    """Return the formatted localized earliest activity date for a server."""
    min_date = get_server_raw_join_date(server_id)
    if not min_date:
        return ""
    return format_date_localized(min_date, lang=lang)


BOT_IDS_CACHE_SECONDS = 300


def get_bot_user_ids() -> frozenset[int]:
    """Discord bots and apps among the recorded members (users.is_bot, set by the bot since v3.4.0).

    Empty while the bot has not added the column yet: the site then shows no BOT tag and hides nobody.
    """
    from app.cache import cache
    from app.database import db

    def compute() -> frozenset[int]:
        try:
            with db.atomic():
                return frozenset(row[0] for row in db.execute_sql("SELECT user_id FROM users WHERE is_bot").fetchall())
        except Exception:
            return frozenset()

    return cache.get_or_set(("bot_user_ids",), BOT_IDS_CACHE_SECONDS, compute)


def is_bot_user(user_id) -> bool:
    try:
        return int(user_id) in get_bot_user_ids()
    except (TypeError, ValueError):
        return False


def site_totals() -> dict:
    """The all-time figures of the home page and of the Analyses page: voice time (sessions still open included, and
    how many there are, so the page can make it grow until the next reading), messages, members and servers."""
    from app.live import open_sessions
    open_secs, open_count = open_sessions()
    return {
        "voice_secs": int(Stats.select(fn.SUM(Stats.seconds)).scalar() or 0) + open_secs,
        "in_voice_sessions": open_count,
        "messages": int(Stats.select(fn.SUM(Stats.messages)).scalar() or 0),
        "users": Users.select().count(),
        "servers": Servers.select().count(),  # every server Hourglass has ever tracked
    }
