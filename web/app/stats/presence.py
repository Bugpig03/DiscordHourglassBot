"""Presence and voice right now, and their history (presence snapshots of the bot, members in voice)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.database import Channels, LiveServerStatus, Servers, UserPresence, VoiceSessions
from app.i18n import day_month
from app.formatting import get_user_timezone, sql_timezone, to_user_timezone


def get_user_presence(user_id: int) -> dict:
    """Retrieve real-time presence status (online, idle, dnd, offline) for a user."""
    p = UserPresence.select().where(UserPresence.user_id == user_id).first()
    return format_presence(p.status if p else None)


def format_presence(status: str | None) -> dict:
    """Build the display labels and colors for a raw Discord presence status."""
    status = status or "offline"
    labels = {
        "online": {"fr": "En ligne", "en": "Online", "color": "#10b981", "bg": "rgba(16, 185, 129, 0.15)", "border": "#10b981"},
        "idle": {"fr": "Absent", "en": "Idle", "color": "#f59e0b", "bg": "rgba(245, 158, 11, 0.15)", "border": "#f59e0b"},
        "dnd": {"fr": "Ne pas déranger", "en": "Do Not Disturb", "color": "#ef4444", "bg": "rgba(239, 68, 68, 0.15)", "border": "#ef4444"},
        "offline": {"fr": "Hors ligne", "en": "Offline", "color": "#64748b", "bg": "rgba(100, 116, 139, 0.15)", "border": "#64748b"}
    }
    info = labels.get(status, labels["offline"])
    return {
        "status": status,
        "label_fr": info["fr"],
        "label_en": info["en"],
        "color": info["color"],
        "bg": info["bg"],
        "border": info["border"]
    }


def get_user_active_voice(user_id: int) -> dict | None:
    """Check if a user is currently in a live voice session and return channel/server details."""
    session = (
        VoiceSessions
        .select()
        .where((VoiceSessions.user_id == user_id) & (VoiceSessions.left_at.is_null(True)))
        .order_by(VoiceSessions.joined_at.desc())
        .first()
    )
    if not session:
        return None

    channel_name = None
    if session.channel_id:
        ch = Channels.select().where(Channels.channel_id == session.channel_id).first()
        if ch:
            channel_name = ch.name

    server_name = None
    if session.server_id:
        srv = Servers.select().where(Servers.server_id == session.server_id).first()
        if srv:
            server_name = srv.servername

    now_utc = datetime.now(ZoneInfo("UTC"))
    if session.joined_at:
        joined_utc = session.joined_at.replace(tzinfo=ZoneInfo("UTC")) if session.joined_at.tzinfo is None else session.joined_at
        elapsed_seconds = max(0, int((now_utc - joined_utc).total_seconds()))
    else:
        elapsed_seconds = 0

    local_joined = to_user_timezone(session.joined_at)

    return {
        "channel_id": session.channel_id,
        "channel_name": channel_name or "Salon Vocal",
        "server_id": session.server_id,
        "server_name": server_name or str(session.server_id),
        "elapsed_seconds": elapsed_seconds,
        "elapsed_minutes": elapsed_seconds // 60,
        "joined_at": local_joined,
        "joined_at_str": local_joined.strftime("%H:%M") if local_joined else "-",
        "is_streaming": bool(session.is_streaming),
        "is_camera_on": bool(session.is_camera_on)
    }


def get_server_live_status(server_id: int) -> dict:
    """Retrieve real-time presence counts and active voice members on a server."""
    s = LiveServerStatus.select().where(LiveServerStatus.server_id == server_id).first()
    if s:
        return {
            "online_count": s.online_count,
            "idle_count": s.idle_count,
            "dnd_count": s.dnd_count,
            "offline_count": s.offline_count,
            "voice_count": s.voice_count,
            "updated_at": s.updated_at
        }
    return {
        "online_count": 0,
        "idle_count": 0,
        "dnd_count": 0,
        "offline_count": 0,
        "voice_count": 0,
        "updated_at": None
    }


def get_presence_history_48h(server_id: int | str | None = None, lang: str = "fr", hours: int = 48) -> dict:
    """Retrieve presence history points (last 48 h by default, up to the 30 days kept by the bot), one per hour."""
    cutoff = datetime.now() - timedelta(hours=hours)
    from app.database import db
    clean_tz = sql_timezone(get_user_timezone())
    local_hour = f"date_trunc('hour', recorded_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}')"

    # One point per local hour (the last snapshot of the hour), computed by PostgreSQL: the bot may have
    # stored a snapshot every few seconds, which used to mean tens of thousands of rows sent to Python.
    def last_per_hour(source_sql: str, params: list) -> list:
        sql = (
            "SELECT DISTINCT ON (h) h, online_count, idle_count, dnd_count, offline_count "
            f"FROM (SELECT {local_hour} AS h, recorded_at, online_count, idle_count, dnd_count, offline_count FROM ({source_sql}) src) t "
            "ORDER BY h, recorded_at DESC"
        )
        cols = ("hour", "online_count", "idle_count", "dnd_count", "offline_count")
        return [dict(zip(cols, row)) for row in db.execute_sql(sql, params).fetchall()]

    snapshot = "SELECT recorded_at, online_count, idle_count, dnd_count, offline_count FROM presence_history WHERE recorded_at >= %s"
    if server_id is not None:
        rows = last_per_hour(snapshot + " AND server_id = %s", [cutoff, int(server_id)])
    else:
        # 1. Global snapshots (server_id IS NULL), each server's members added up. Bot v3.7.1 to v3.7.5 counted each
        #    person once instead (about a third lower): those snapshots are left out so the chart has no hole
        start, end = _unique_presence_window()
        if start is None:
            rows = last_per_hour(snapshot + " AND server_id IS NULL", [cutoff])
        elif end is None:
            rows = last_per_hour(snapshot + " AND server_id IS NULL AND recorded_at < %s", [cutoff, start])
        else:
            rows = last_per_hour(snapshot + " AND server_id IS NULL AND (recorded_at < %s OR recorded_at >= %s)", [cutoff, start, end])
        # 2. No global snapshot: sum the servers' snapshots taken at the same moment
        if not rows:
            rows = last_per_hour(
                "SELECT recorded_at, SUM(online_count) AS online_count, SUM(idle_count) AS idle_count, "
                "SUM(dnd_count) AS dnd_count, SUM(offline_count) AS offline_count "
                "FROM presence_history WHERE recorded_at >= %s GROUP BY recorded_at",
                [cutoff],
            )
        # No fabricated points: a period without snapshots (bot offline) stays empty on the chart

    hourly_dict = {r["hour"].strftime("%Y-%m-%d %H:00:00"): (r, r["hour"]) for r in rows}

    labels = []
    times = []  # local time of each point, for the time axis of the charts
    online = []
    idle = []
    dnd = []
    offline = []
    ratio_connected = []

    for hour_key in sorted(hourly_dict.keys()):
        r, local_dt = hourly_dict[hour_key]
        lbl = local_dt.strftime("%d/%m %Hh") if lang == "fr" else local_dt.strftime("%b %d %I%p") if lang == "en" else f"{day_month(local_dt.day, local_dt.month, lang)} {local_dt.hour}:00"
        labels.append(lbl)
        times.append(local_dt.strftime("%Y-%m-%dT%H:%M"))
        on = int(r.get("online_count") or 0)
        id_cnt = int(r.get("idle_count") or 0)
        dnd_cnt = int(r.get("dnd_count") or 0)
        off = int(r.get("offline_count") or 0)
        tot = on + id_cnt + dnd_cnt + off
        ratio = round(((on + id_cnt + dnd_cnt) / tot * 100), 1) if tot > 0 else 0.0

        online.append(on)
        idle.append(id_cnt)
        dnd.append(dnd_cnt)
        offline.append(off)
        ratio_connected.append(ratio)

    avg_ratio = round(sum(ratio_connected) / len(ratio_connected), 1) if ratio_connected else 0.0

    return {
        "labels": labels,
        "times": times,
        "online": online,
        "idle": idle,
        "dnd": dnd,
        "offline": offline,
        "ratio_connected": ratio_connected,
        "avg_ratio": avg_ratio,
        "has_data": len(labels) > 0
    }


def voice_steps(sessions: list[tuple], start: float, end: float) -> tuple[list[int], list[int]]:
    """Members in voice between two moments: (times, counts), a point each time the number changes.

    sessions: (user_id, joined, left) in seconds. Somebody with two sessions at once counts once; a change of channel
    (leaves and joins at the same second) is not a change. The first point is the start of the period.
    """
    moves: dict[int, list[tuple[int, int]]] = {}
    for user, joined, left in sessions:
        joined, left = int(max(joined, start)), int(left)
        if left <= joined:
            continue
        moves.setdefault(joined, []).append((user, 1))
        if left <= end:
            moves.setdefault(left, []).append((user, -1))
    here: dict[int, int] = {}
    times, counts = [int(start)], [0]
    for at in sorted(moves):
        for user, move in moves[at]:
            here[user] = here.get(user, 0) + move
            if not here[user]:
                del here[user]
        if at == times[0]:
            counts[0] = len(here)
        elif len(here) != counts[-1]:
            times.append(at)
            counts.append(len(here))
    return times, counts


def get_voice_history(hours: int = 24 * 30) -> dict:
    """Members in voice over the last `hours`, a point at every arrival and departure, from the voice sessions.

    {"start": local time of the first point, "steps": seconds between each point and the one before, "voice": counts}
    A session still open counts until now while the bot keeps its heartbeat (every 30 s), and only until its last
    heartbeat once that is more than 5 min old (bot offline, session left open). Archive sessions are left out.
    """
    from app.database import db
    sql = """
        WITH bounds AS (SELECT NOW() AT TIME ZONE 'UTC' AS now_at),
        s AS (
            SELECT v.user_id, v.joined_at,
                   COALESCE(v.left_at, CASE WHEN v.last_heartbeat < b.now_at - INTERVAL '5 minutes'
                                            THEN v.last_heartbeat ELSE b.now_at + INTERVAL '1 minute' END) AS end_at
            FROM voice_sessions v, bounds b
            WHERE NOT COALESCE(v.is_legacy, FALSE) AND v.joined_at <= b.now_at
              AND (v.left_at IS NULL OR v.left_at >= b.now_at - %s * INTERVAL '1 hour')
        )
        SELECT user_id, EXTRACT(EPOCH FROM joined_at)::float8, EXTRACT(EPOCH FROM end_at)::float8 FROM s
    """
    end = datetime.now(ZoneInfo("UTC")).timestamp()
    start = int(end) - hours * 3600
    try:
        rows = db.execute_sql(sql, [hours]).fetchall()
    except Exception:
        db.rollback()
        rows = []
    times, counts = voice_steps(rows, start, end)
    local = datetime.fromtimestamp(start, ZoneInfo(sql_timezone(get_user_timezone())))
    return {"start": local.strftime("%Y-%m-%dT%H:%M:%S"), "voice": counts, "has_data": any(counts),
            "steps": [0] + [b - a for a, b in zip(times, times[1:], strict=False)]}


def get_voice_record() -> dict | None:
    """Most members in voice at the same moment since the bot logs sessions precisely (archive sessions left out).

    A sweep over every join (+1) and leave (-1), leaves first at the same instant. A session still open ends now,
    or at its last heartbeat when the bot went offline without closing it.
    """
    from app.database import db
    clean_tz = sql_timezone(get_user_timezone())
    sql = f"""
        WITH ev AS (
            SELECT joined_at AS t, 1 AS d FROM voice_sessions WHERE NOT COALESCE(is_legacy, FALSE)
            UNION ALL
            SELECT COALESCE(left_at, CASE WHEN last_heartbeat < NOW()::timestamp - INTERVAL '5 minutes'
                                          THEN last_heartbeat ELSE NOW()::timestamp END), -1
            FROM voice_sessions WHERE NOT COALESCE(is_legacy, FALSE)
        )
        SELECT n, t AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}'
        FROM (SELECT t, SUM(d) OVER (ORDER BY t, d ROWS UNBOUNDED PRECEDING) AS n FROM ev WHERE t IS NOT NULL) r
        ORDER BY n DESC, t LIMIT 1
    """
    try:
        row = db.execute_sql(sql).fetchone()
    except Exception:
        db.rollback()
        return None
    if not row or not row[0]:
        return None
    return {"count": int(row[0]), "at": row[1].strftime("%Y-%m-%dT%H:%M")}


def _unique_presence_window() -> tuple[datetime | None, datetime | None]:
    """Global presence snapshots that counted each person once (bot v3.7.1 to v3.7.5, 5 to 6 Nov 2026).

    The bot otherwise adds up every server's members: the total (online + idle + dnd + offline) drops by about a
    third when the per-person count starts (977 to 684) and climbs back when the sums return. Returns (first
    snapshot of the low period, first snapshot after it), the end None while the sums have not returned, and
    (None, None) when the history holds no such drop (the bot purges snapshots after 30 days).
    """
    from app.cache import cache
    from app.database import db

    def find():
        rows = db.execute_sql(
            "SELECT recorded_at, online_count + idle_count + dnd_count + offline_count FROM presence_history "
            "WHERE server_id IS NULL AND recorded_at BETWEEN '2026-11-05' AND '2026-11-10' ORDER BY recorded_at").fetchall()
        start = None
        for (_, before), (at, after) in zip(rows, rows[1:]):
            if start is None and before and after < 0.85 * before:
                start = at
            elif start is not None and after and before < 0.85 * after:
                return start, at
        return start, None

    found = cache.get_or_set(("unique_presence_window",), 3600, find)
    if found[0] is not None and found[1] is None:
        # Sums not back yet in the cached answer: look again soon instead of hiding new snapshots for an hour
        found = cache.get_or_set(("unique_presence_window", int(datetime.now().timestamp()) // 300), 300, find)
    return found


LIVE_VOICE_CACHE_SECONDS = 20


def live_voice_count() -> int | None:
    """Members in voice right now (an open session counts while the bot keeps its heartbeat), cached 20 seconds."""
    from app.cache import cache
    from app.database import db

    def count():
        try:
            row = db.execute_sql(
                "SELECT COUNT(DISTINCT user_id) FROM voice_sessions WHERE left_at IS NULL AND NOT COALESCE(is_legacy, FALSE) "
                "AND last_heartbeat >= NOW()::timestamp - INTERVAL '5 minutes'").fetchone()
            return int(row[0] or 0)
        except Exception:
            db.rollback()
            return None

    return cache.get_or_set(("live_voice",), LIVE_VOICE_CACHE_SECONDS, count)
