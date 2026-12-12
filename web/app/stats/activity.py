"""Where and when members are active: channels, hours of the day, recent sessions, favourite channels,
best streak, yearly heatmap and voice companions."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from peewee import JOIN, SQL, fn

from app.database import Channels, MessageEvents, Servers, Users, VoiceSessions
from app.i18n import current_lang, day_month_year, tr
from app.formatting import ConvertSecondsToTime, get_month_abbr, get_user_timezone, sql_timezone, to_user_timezone


def get_server_channels_voice_breakdown(server_id: int, limit: int = 8, lang: str = "fr") -> dict:
    """Retrieve voice time distribution across voice channels on a specific server."""
    query = (
        VoiceSessions
        .select(
            VoiceSessions.channel_id,
            Channels.name.alias("channel_name"),
            fn.SUM(VoiceSessions.duration_seconds).alias("total_seconds"),
            fn.COUNT(VoiceSessions.session_id).alias("session_count")
        )
        .join(Channels, JOIN.LEFT_OUTER, on=(VoiceSessions.channel_id == Channels.channel_id))
        .where(VoiceSessions.server_id == int(server_id))
        .group_by(VoiceSessions.channel_id, Channels.name)
        .order_by(fn.SUM(VoiceSessions.duration_seconds).desc())
    )

    rows = list(query.dicts())
    total_seconds_sum = sum(r["total_seconds"] or 0 for r in rows) or 1

    channels_data = []
    labels = []
    hours = []

    for r in rows[:limit]:
        raw_name = r.get("channel_name")
        if not raw_name:
            name = tr("Historique / Non classé", "Legacy / Uncategorized", lang)
        else:
            name = raw_name
        sec = r["total_seconds"] or 0
        h = round(sec / 3600, 1)
        cnt = int(r["session_count"] or 0)
        pct = round((sec / total_seconds_sum) * 100, 1)

        labels.append(name)
        hours.append(h)
        channels_data.append({
            "name": name,
            "channel_id": r["channel_id"],
            "hours": h,
            "sessions": cnt,
            "percent": pct
        })

    remaining = rows[limit:]
    if remaining:
        rem_sec = sum(r["total_seconds"] or 0 for r in remaining)
        rem_h = round(rem_sec / 3600, 1)
        rem_cnt = sum(int(r["session_count"] or 0) for r in remaining)
        rem_pct = round((rem_sec / total_seconds_sum) * 100, 1)
        other_label = tr("Autres ({n} salons)", "Others ({n} channels)", lang, n=len(remaining))
        labels.append(other_label)
        hours.append(rem_h)
        channels_data.append({
            "name": other_label,
            "channel_id": None,
            "hours": rem_h,
            "sessions": rem_cnt,
            "percent": rem_pct
        })

    return {
        "labels": labels,
        "hours": hours,
        "channels": channels_data,
        "has_data": len(rows) > 0
    }


def get_server_channels_messages_breakdown(server_id: int, limit: int = 8, lang: str = "fr") -> dict:
    """Retrieve message volume distribution across text channels on a specific server."""
    query = (
        MessageEvents
        .select(
            MessageEvents.channel_id,
            Channels.name.alias("channel_name"),
            fn.SUM(MessageEvents.count).alias("total_messages")
        )
        .join(Channels, JOIN.LEFT_OUTER, on=(MessageEvents.channel_id == Channels.channel_id))
        .where(MessageEvents.server_id == int(server_id))
        .group_by(MessageEvents.channel_id, Channels.name)
        .order_by(fn.SUM(MessageEvents.count).desc())
    )

    rows = list(query.dicts())
    total_msgs_sum = sum(int(r["total_messages"] or 0) for r in rows) or 1

    channels_data = []
    labels = []
    msgs = []

    for r in rows[:limit]:
        raw_name = r.get("channel_name")
        if not raw_name:
            name = tr("#général (historique)", "#general (legacy)", lang)
        else:
            name = f"#{raw_name}" if not raw_name.startswith("#") else raw_name
        m_count = int(r["total_messages"] or 0)
        pct = round((m_count / total_msgs_sum) * 100, 1)

        labels.append(name)
        msgs.append(m_count)
        channels_data.append({
            "name": name,
            "channel_id": r["channel_id"],
            "messages": m_count,
            "percent": pct
        })

    remaining = rows[limit:]
    if remaining:
        rem_count = sum(int(r["total_messages"] or 0) for r in remaining)
        rem_pct = round((rem_count / total_msgs_sum) * 100, 1)
        other_label = tr("Autres ({n} salons)", "Others ({n} channels)", lang, n=len(remaining))
        labels.append(other_label)
        msgs.append(rem_count)
        channels_data.append({
            "name": other_label,
            "channel_id": None,
            "messages": rem_count,
            "percent": rem_pct
        })

    return {
        "labels": labels,
        "messages": msgs,
        "channels": channels_data,
        "has_data": len(rows) > 0
    }


def get_hourly_activity_distribution(server_id: int | None = None, user_id: int | None = None, lang: str = "fr", tz_name: str | None = None) -> dict:
    """Analyze activity by hour of day (0-23h) in user's timezone to detect peak activity windows (excludes legacy snapshots)."""
    user_tz = tz_name or get_user_timezone()
    clean_tz = sql_timezone(user_tz)

    from app.database import db

    # 1. Sessions vocales découpées tranche horaire par tranche horaire dans le fuseau du visiteur :
    # Une session de 21h06 à 23h55 contribuera ~54m à 21h, 60m à 22h et 55m à 23h (au lieu de 3h d'un coup à 21h)
    voice_filters = ["is_legacy = FALSE"]
    params_voice = []
    if server_id is not None:
        voice_filters.append("server_id = %s")
        params_voice.append(int(server_id))
    if user_id is not None:
        voice_filters.append("user_id = %s")
        params_voice.append(int(user_id))

    where_voice = " AND ".join(voice_filters)

    voice_sql = f"""
        WITH localized_sessions AS (
            SELECT 
                (joined_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}') AS s_start,
                LEAST(
                    COALESCE(left_at, (NOW() AT TIME ZONE 'UTC')) AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}',
                    (joined_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}') + INTERVAL '24 hours'
                ) AS s_end
            FROM voice_sessions
            WHERE {where_voice}
        ),
        hourly_slices AS (
            SELECT 
                EXTRACT(HOUR FROM gs)::INT AS h,
                GREATEST(0, EXTRACT(EPOCH FROM (
                    LEAST(s.s_end, gs + INTERVAL '1 hour') - GREATEST(s.s_start, gs)
                )))::INT AS slice_sec
            FROM localized_sessions s
            CROSS JOIN LATERAL generate_series(
                date_trunc('hour', s.s_start),
                date_trunc('hour', s.s_end),
                INTERVAL '1 hour'
            ) AS gs
        )
        SELECT h, SUM(slice_sec) AS sec
        FROM hourly_slices
        GROUP BY h
    """
    cursor_v = db.execute_sql(voice_sql, params_voice)
    voice_rows = cursor_v.fetchall()

    days_v_sql = f"SELECT COUNT(DISTINCT DATE(joined_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}')) FROM voice_sessions WHERE {where_voice}"
    cursor_v_days = db.execute_sql(days_v_sql, params_voice)
    voice_days = max(1, int(cursor_v_days.fetchone()[0] or 1))

    # 2. Messages par tranche horaire dans le fuseau du visiteur (exclut les lots d'archive historique)
    tz_msg_hour = SQL(f"EXTRACT(HOUR FROM (created_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}'))::INT")
    msg_q = (
        MessageEvents
        .select(
            tz_msg_hour.alias('h'),
            fn.SUM(MessageEvents.count).alias('cnt')
        )
        .where(MessageEvents.is_legacy == False)
    )
    if server_id:
        msg_q = msg_q.where(MessageEvents.server_id == int(server_id))
    if user_id:
        msg_q = msg_q.where(MessageEvents.user_id == int(user_id))
    msg_q = msg_q.group_by(tz_msg_hour)

    days_m_sql = f"SELECT COUNT(DISTINCT DATE(created_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}')) FROM message_events WHERE is_legacy = FALSE"
    params_msg = []
    if server_id is not None:
        days_m_sql += " AND server_id = %s"
        params_msg.append(int(server_id))
    if user_id is not None:
        days_m_sql += " AND user_id = %s"
        params_msg.append(int(user_id))
    cursor_m_days = db.execute_sql(days_m_sql, params_msg)
    msg_days = max(1, int(cursor_m_days.fetchone()[0] or 1))

    # Option B : Moyenne quotidienne par tranche horaire (ne dépasse jamais 1.0 h/jour par créneau)
    voice_by_hour = {int(row[0]): round(((row[1] or 0) / 3600.0) / voice_days, 2) for row in voice_rows}
    msg_by_hour = {int(r["h"]): round(float(r["cnt"] or 0) / msg_days, 1) for r in msg_q.dicts()}

    labels = [f"{h:02d}h" for h in range(24)]
    voice_hours = [voice_by_hour.get(h, 0.0) for h in range(24)]
    messages_count = [msg_by_hour.get(h, 0) for h in range(24)]

    peak_v_idx = voice_hours.index(max(voice_hours)) if any(voice_hours) else 21
    peak_m_idx = messages_count.index(max(messages_count)) if any(messages_count) else 18

    return {
        "labels": labels,
        "voice_hours": voice_hours,
        "messages_count": messages_count,
        "peak_voice_hour": labels[peak_v_idx] if any(voice_hours) else "-",
        "peak_messages_hour": labels[peak_m_idx] if any(messages_count) else "-",
        "has_data": any(voice_hours) or any(messages_count),
    }


def get_recent_voice_sessions(server_id: int | None = None, user_id: int | None = None, limit: int = 15, lang: str = "fr", tz_name: str | None = None) -> list[dict]:
    """Retrieve the most recent real-time voice sessions with user, channel, and server details in user timezone."""
    q = (
        VoiceSessions
        .select(
            VoiceSessions.session_id,
            VoiceSessions.user_id,
            VoiceSessions.server_id,
            VoiceSessions.channel_id,
            VoiceSessions.joined_at,
            VoiceSessions.left_at,
            VoiceSessions.duration_seconds,
            VoiceSessions.is_legacy,
            Users.username,
            Users.avatar.alias("user_avatar"),
            Servers.servername,
            Channels.name.alias("channel_name")
        )
        .join(Users, JOIN.LEFT_OUTER, on=(VoiceSessions.user_id == Users.user_id))
        .switch(VoiceSessions)
        .join(Servers, JOIN.LEFT_OUTER, on=(VoiceSessions.server_id == Servers.server_id))
        .switch(VoiceSessions)
        .join(Channels, JOIN.LEFT_OUTER, on=(VoiceSessions.channel_id == Channels.channel_id))
    )

    if server_id:
        q = q.where(VoiceSessions.server_id == int(server_id))
    if user_id:
        q = q.where(VoiceSessions.user_id == int(user_id))

    # Prioritize non-legacy sessions, then order by joined_at descending
    q = q.order_by(VoiceSessions.is_legacy.asc(), VoiceSessions.joined_at.desc()).limit(limit)

    results = []
    now_utc = datetime.now(ZoneInfo("UTC"))
    for row in q.dicts():
        is_active = (row["left_at"] is None)
        raw_joined = row.get("joined_at")
        if is_active and raw_joined:
            joined_utc = raw_joined.replace(tzinfo=ZoneInfo("UTC")) if raw_joined.tzinfo is None else raw_joined
            dur_sec = max(0, int((now_utc - joined_utc).total_seconds()))
        else:
            dur_sec = row["duration_seconds"] or 0

        is_legacy = bool(row.get("is_legacy", False))
        local_joined_dt = to_user_timezone(raw_joined, tz_name)

        if is_legacy:
            channel_display = tr("Historique (Non classé)", "Legacy (Unclassified)", lang)
            # Only display calendar date for legacy snapshot delta to avoid fake 03:00 hours
            joined_str = local_joined_dt.strftime("%d/%m/%Y") if local_joined_dt else "-"
        else:
            channel_display = row["channel_name"] if row.get("channel_name") else tr("Salon Vocal", "Voice Channel", lang)
            joined_str = local_joined_dt.strftime("%d/%m/%Y %H:%M") if local_joined_dt else "-"

        results.append({
            "session_id": row["session_id"],
            "user_id": row["user_id"],
            "username": row.get("username") or tr("Membre {id}", "Member {id}", id=row['user_id']),
            "avatar": row.get("user_avatar"),
            "server_id": row["server_id"],
            "servername": row.get("servername") or str(row["server_id"]),
            "channel_name": channel_display,
            "joined_at_str": joined_str,
            "duration_str": ConvertSecondsToTime(dur_sec),
            "duration_seconds": dur_sec,
            "is_active": is_active,
            "is_legacy": is_legacy
        })

    return results


def get_user_favorite_voice_channels(user_id: int, limit: int = 6, lang: str = "fr") -> dict:
    """Retrieve favorite voice channels for a specific user across servers."""
    query = (
        VoiceSessions
        .select(
            VoiceSessions.channel_id,
            Channels.name.alias("channel_name"),
            Servers.servername,
            fn.SUM(VoiceSessions.duration_seconds).alias("total_seconds"),
            fn.COUNT(VoiceSessions.session_id).alias("session_count")
        )
        .join(Channels, JOIN.LEFT_OUTER, on=(VoiceSessions.channel_id == Channels.channel_id))
        .switch(VoiceSessions)
        .join(Servers, JOIN.LEFT_OUTER, on=(VoiceSessions.server_id == Servers.server_id))
        .where(VoiceSessions.user_id == int(user_id))
        .group_by(VoiceSessions.channel_id, Channels.name, Servers.servername)
        .order_by(fn.SUM(VoiceSessions.duration_seconds).desc())
    )

    rows = list(query.dicts())
    total_seconds_sum = sum(r["total_seconds"] or 0 for r in rows) or 1

    channels_data = []
    labels = []
    hours = []

    for r in rows[:limit]:
        raw_name = r.get("channel_name")
        srv = r.get("servername") or ""
        base_name = raw_name if raw_name else tr("Vocal", "Voice", lang)
        display_name = f"{base_name} ({srv})" if srv else base_name
        sec = r["total_seconds"] or 0
        h = round(sec / 3600, 1)

        labels.append(display_name)
        hours.append(h)
        channels_data.append({
            "name": display_name,
            "hours": h,
            "sessions": int(r["session_count"] or 0),
            "percent": round((sec / total_seconds_sum) * 100, 1)
        })

    return {
        "labels": labels,
        "hours": hours,
        "channels": channels_data,
        "has_data": len(rows) > 0
    }


BEST_STREAK_CACHE_SECONDS = 600


def get_user_best_streak(user_id: int) -> int:
    """Longest run of consecutive active days (voice or messages) ever, in UTC days, for the Streak badge.

    Days are counted like the activity calendar: a live voice session counts on every day it covers, an
    archived one (is_legacy) only when it is a daily record of 36 h or less.
    """
    from app.cache import cache
    from app.database import db

    def compute() -> int:
        row = db.execute_sql("""
            WITH days AS (
                SELECT gs::date AS d
                FROM voice_sessions v
                CROSS JOIN LATERAL generate_series(date_trunc('day', v.joined_at),
                    date_trunc('day', COALESCE(v.left_at, NOW() AT TIME ZONE 'UTC')), INTERVAL '1 day') AS gs
                WHERE v.user_id = %s AND NOT v.is_legacy
                UNION
                SELECT v.joined_at::date
                FROM voice_sessions v
                WHERE v.user_id = %s AND v.is_legacy AND v.left_at - v.joined_at <= INTERVAL '36 hours'
                UNION
                SELECT m.created_at::date
                FROM message_events m
                WHERE m.user_id = %s AND m.count > 0
            ),
            runs AS (
                SELECT d - (ROW_NUMBER() OVER (ORDER BY d))::int AS run FROM days
            )
            SELECT COALESCE(MAX(n), 0) FROM (SELECT COUNT(*) AS n FROM runs GROUP BY run) AS lengths
        """, (user_id, user_id, user_id)).fetchone()
        return int(row[0] or 0) if row else 0

    return cache.get_or_set(("best_streak", int(user_id)), BEST_STREAK_CACHE_SECONDS, compute)


def get_user_heatmap_data(user_id: int | str, days: int = 365) -> dict:
    """
    Calcule l'activité quotidienne d'un utilisateur (vocal + messages) pour une Heatmap style GitHub.
    Retourne les données pour les X derniers jours avec calcul de streak (flammes).
    """
    import re
    lang = current_lang()
    user_tz = get_user_timezone()
    clean_tz = sql_timezone(user_tz)

    user_now = to_user_timezone(datetime.now(ZoneInfo("UTC")))
    today = user_now.date() if user_now else datetime.now().date()
    start_date = today - timedelta(days=days)

    from app.database import db

    # 1. Heures vocales par jour (localisé). Plafond de 24 h par jour.
    # - Sessions en direct : découpées à minuit selon le temps réellement passé de chaque côté.
    # - Sessions d'archive (is_legacy) : seuls les relevés quotidiens (3 h -> 3 h) ont une résolution journalière
    #   et sont imputés à leur jour. Les relevés couvrant plusieurs jours (mensuels, interruptions de la routine)
    #   n'ont pas de détail par jour : ils restent dans les totaux et graphiques mensuels mais pas dans le
    #   calendrier, la journée record ni les séries (ils produisaient des « journées » de plus de 300 h).
    voice_sql = f"""
        WITH sessions AS (
            SELECT (joined_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}') AS s_start,
                   (COALESCE(left_at, NOW() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}') AS s_end,
                   CASE WHEN left_at IS NOT NULL THEN duration_seconds
                        ELSE EXTRACT(EPOCH FROM (NOW() - joined_at))::INT END AS secs,
                   is_legacy
            FROM voice_sessions
            WHERE user_id = %s AND COALESCE(left_at, NOW() AT TIME ZONE 'UTC') >= %s
        ),
        daily_parts AS (
            SELECT gs::date AS day,
                   CASE WHEN s.s_end <= s.s_start THEN s.secs
                        ELSE s.secs * GREATEST(0, EXTRACT(EPOCH FROM (LEAST(s.s_end, gs + INTERVAL '1 day') - GREATEST(s.s_start, gs))))
                             / EXTRACT(EPOCH FROM (s.s_end - s.s_start))
                   END AS part
            FROM sessions s
            CROSS JOIN LATERAL generate_series(date_trunc('day', s.s_start), date_trunc('day', s.s_end), INTERVAL '1 day') AS gs
            WHERE NOT s.is_legacy
            UNION ALL
            SELECT s.s_start::date AS day, s.secs AS part
            FROM sessions s
            WHERE s.is_legacy AND s.s_end - s.s_start <= INTERVAL '36 hours'
        )
        SELECT day, LEAST(86400, ROUND(SUM(part)))::INT AS total_seconds
        FROM daily_parts
        GROUP BY day
    """
    voice_cursor = db.execute_sql(voice_sql, (user_id, start_date))
    voice_by_day = {row[0].strftime("%Y-%m-%d"): int(row[1]) for row in voice_cursor.fetchall()}

    # 2. Messages par jour depuis message_events (localisé)
    msg_sql = f"""
        SELECT DATE(created_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}') AS day,
               COALESCE(SUM(count), 0) AS total_messages
        FROM message_events
        WHERE user_id = %s AND created_at >= %s
        GROUP BY DATE(created_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}')
    """
    msg_cursor = db.execute_sql(msg_sql, (user_id, start_date))
    msg_by_day = {row[0].strftime("%Y-%m-%d"): int(row[1]) for row in msg_cursor.fetchall()}

    # 3. Assemblage jour par jour
    day_list = []
    total_active_days = 0
    current_streak = 0
    max_streak = 0
    temp_streak = 0
    best_day = None
    max_day_seconds = 0

    curr = start_date
    while curr <= today:
        date_str = curr.strftime("%Y-%m-%d")
        v_sec = voice_by_day.get(date_str, 0)
        m_cnt = msg_by_day.get(date_str, 0)
        v_hrs = round(v_sec / 3600.0, 1)

        # Calcul d'un niveau d'intensité (0 à 4 comme GitHub)
        # 0: rien, 1: <1h ou <20 msgs, 2: 1-3h ou 20-60 msgs, 3: 3-6h ou 60-150 msgs, 4: >6h ou >150 msgs
        level = 0
        if v_sec > 0 or m_cnt > 0:
            total_active_days += 1
            temp_streak += 1
            if temp_streak > max_streak:
                max_streak = temp_streak

            score = (v_sec / 3600.0) + (m_cnt / 30.0)
            if score > 6.0:
                level = 4
            elif score > 3.0:
                level = 3
            elif score > 1.0:
                level = 2
            else:
                level = 1
        else:
            temp_streak = 0

        if v_sec > max_day_seconds:
            max_day_seconds = v_sec
            best_day = {
                "date": date_str,
                "label": (f"{curr.day} {get_month_abbr(curr.month, lang).lower()} {curr.year}" if lang == "fr" else day_month_year(curr.day, curr.month, curr.year, lang)),
                "hours": v_hrs,
                "messages": m_cnt,
            }

        day_list.append({
            "date": date_str,
            "label": (f"{curr.day} {get_month_abbr(curr.month, lang).lower()} {curr.year}" if lang == "fr" else day_month_year(curr.day, curr.month, curr.year, lang)),
            "day_name": curr.strftime("%a"),
            "voice_seconds": v_sec,
            "voice_hours": v_hrs,
            "messages": m_cnt,
            "level": level,
            "formatted_time": ConvertSecondsToTime(v_sec)
        })

        curr += timedelta(days=1)

    # Calcul streak actuelle (en partant d'hier ou aujourd'hui)
    streak_count = 0
    check_day = today
    while check_day >= start_date:
        d_str = check_day.strftime("%Y-%m-%d")
        if voice_by_day.get(d_str, 0) > 0 or msg_by_day.get(d_str, 0) > 0:
            streak_count += 1
            check_day -= timedelta(days=1)
        elif check_day == today:
            # Si pas d'activité aujourd'hui, vérifier si actif hier
            check_day -= timedelta(days=1)
        else:
            break
    current_streak = streak_count

    # Calendar layout: columns are weeks starting on Monday, so pad the first week with blank cells
    leading_blanks = start_date.weekday()
    month_markers = []
    for idx in range(len(day_list)):
        day_date = start_date + timedelta(days=idx)
        column = (leading_blanks + idx) // 7
        if day_date.day == 1 or idx == 0:
            # Drop a marker too close to the next one (e.g. the partial first month)
            if month_markers and column - month_markers[-1]["column"] < 3:
                month_markers.pop()
            month_markers.append({"column": column, "label": get_month_abbr(day_date.month, lang)})

    return {
        "days": day_list,
        "leading_blanks": leading_blanks,
        "week_count": (leading_blanks + len(day_list) + 6) // 7,
        "month_markers": month_markers,
        "total_active_days": total_active_days,
        "current_streak": current_streak,
        "max_streak": max_streak,
        "best_day": best_day,
        "has_data": total_active_days > 0
    }


def get_user_companions_since(user_id: int | str):
    """Start of the data behind the voice companions: the member's first voice session recorded with its channel.

    Companions are found by matching sessions in the same channel at the same time; archived sessions (is_legacy)
    have no channel, so they never count.
    """
    return (VoiceSessions
            .select(fn.MIN(VoiceSessions.joined_at))
            .where((VoiceSessions.user_id == int(user_id)) & VoiceSessions.channel_id.is_null(False) & (VoiceSessions.is_legacy == False))
            .scalar())


def get_user_voice_companions(user_id: int | str, server_id: int | str | None = None, limit: int = 6) -> list[dict]:
    """
    Calcule avec quels membres l'utilisateur passe le plus de temps en vocal
    en croisant les sessions vocales simultanées dans les mêmes salons.
    """
    user_id = int(user_id)
    from app.database import db

    server_filter = ""
    params = [user_id]
    if server_id is not None:
        server_filter = "AND s1.server_id = %s"
        params.append(int(server_id))
    params.append(limit)

    sql = f"""
        SELECT 
            s2.user_id,
            COALESCE(u.username, 'Membre #' || s2.user_id) AS username,
            u.avatar,
            COALESCE(SUM(
                GREATEST(0, EXTRACT(EPOCH FROM (
                    LEAST(COALESCE(s1.left_at, NOW()), COALESCE(s2.left_at, NOW())) - 
                    GREATEST(s1.joined_at, s2.joined_at)
                )))::INT
            ), 0) AS shared_seconds,
            COUNT(DISTINCT s1.session_id) AS session_count
        FROM voice_sessions s1
        JOIN voice_sessions s2 
          ON s1.channel_id = s2.channel_id 
         AND s1.server_id = s2.server_id
         AND s1.user_id != s2.user_id
         AND s1.joined_at < COALESCE(s2.left_at, NOW())
         AND COALESCE(s1.left_at, NOW()) > s2.joined_at
        LEFT JOIN users u ON u.user_id = s2.user_id
        WHERE s1.user_id = %s {server_filter}
        GROUP BY s2.user_id, u.username, u.avatar
        HAVING SUM(
            GREATEST(0, EXTRACT(EPOCH FROM (
                LEAST(COALESCE(s1.left_at, NOW()), COALESCE(s2.left_at, NOW())) - 
                GREATEST(s1.joined_at, s2.joined_at)
            )))::INT
        ) >= 60
        ORDER BY shared_seconds DESC
        LIMIT %s
    """

    cursor = db.execute_sql(sql, params)
    companions = []
    for row in cursor.fetchall():
        u_id = row[0]
        u_name = row[1]
        avatar_raw = row[2]
        shared_sec = int(row[3])
        sess_cnt = int(row[4])

        avatar_url = "/static/images/base_avatar_big.png"
        if avatar_raw:
            avatar_url = avatar_raw

        companions.append({
            "user_id": str(u_id),
            "username": u_name,
            "avatar_url": avatar_url,
            "shared_seconds": shared_sec,
            "shared_hours": round(shared_sec / 3600.0, 1),
            "shared_time_formatted": ConvertSecondsToTime(shared_sec),
            "session_count": sess_cnt
        })

    return companions


def get_hourly_punchcard_data(server_id: int | str | None = None) -> dict:
    """
    Génère la matrice 7 jours × 24 heures (Punchcard) pour visualiser
    l'intensité de l'activité (heures vocales et messages) selon le jour et l'heure.
    """
    from app.database import db

    params_vs = []
    params_me = []

    if server_id is not None:
        params_vs.append(int(server_id))
        params_me.append(int(server_id))

    import re
    user_tz = get_user_timezone()
    clean_tz = sql_timezone(user_tz)

    # Matrice vide 7 jours x 24 heures
    # 0 = Lundi, 6 = Dimanche
    # PostgreSQL ISODOW : 1 = Lundi ... 7 = Dimanche
    grid = [[{"voice_sec": 0, "messages": 0, "voice_hours": 0.0} for _ in range(24)] for _ in range(7)]

    # 1. Sessions vocales découpées heure par heure et jour par jour dans le fuseau utilisateur
    vs_filters = ["is_legacy = FALSE"]
    if server_id is not None:
        vs_filters.append("server_id = %s")

    where_vs = " AND ".join(vs_filters)

    vs_sql = f"""
        WITH localized_sessions AS (
            SELECT 
                (joined_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}') AS s_start,
                LEAST(
                    COALESCE(left_at, (NOW() AT TIME ZONE 'UTC')) AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}',
                    (joined_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}') + INTERVAL '24 hours'
                ) AS s_end
            FROM voice_sessions
            WHERE {where_vs}
        ),
        hourly_slices AS (
            SELECT 
                EXTRACT(ISODOW FROM gs)::INT AS dow,
                EXTRACT(HOUR FROM gs)::INT AS hr,
                GREATEST(0, EXTRACT(EPOCH FROM (
                    LEAST(s.s_end, gs + INTERVAL '1 hour') - GREATEST(s.s_start, gs)
                )))::INT AS slice_sec
            FROM localized_sessions s
            CROSS JOIN LATERAL generate_series(
                date_trunc('hour', s.s_start),
                date_trunc('hour', s.s_end),
                INTERVAL '1 hour'
            ) AS gs
        )
        SELECT dow, hr, SUM(slice_sec) AS total_sec
        FROM hourly_slices
        GROUP BY dow, hr
    """
    cursor_vs = db.execute_sql(vs_sql, params_vs)
    for row in cursor_vs.fetchall():
        dow = int(row[0]) - 1  # 1..7 -> 0..6
        hr = int(row[1])
        sec = int(row[2])
        if 0 <= dow < 7 and 0 <= hr < 24:
            grid[dow][hr]["voice_sec"] = sec
            grid[dow][hr]["voice_hours"] = round(sec / 3600.0, 1)

    # 2. Messages par (ISODOW, HOUR) - converties au fuseau utilisateur (exclut les lots historiques)
    me_filters = ["is_legacy = FALSE"]
    if server_id is not None:
        me_filters.append("server_id = %s")

    where_me = "WHERE " + " AND ".join(me_filters)

    me_sql = f"""
        SELECT 
            EXTRACT(ISODOW FROM (created_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}'))::INT AS dow,
            EXTRACT(HOUR FROM (created_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}'))::INT AS hr,
            COALESCE(SUM(count), 0) AS total_msg
        FROM message_events
        {where_me}
        GROUP BY EXTRACT(ISODOW FROM (created_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}')), 
                 EXTRACT(HOUR FROM (created_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}'))
    """
    cursor_me = db.execute_sql(me_sql, params_me)
    for row in cursor_me.fetchall():
        dow = int(row[0]) - 1
        hr = int(row[1])
        msg = int(row[2])
        if 0 <= dow < 7 and 0 <= hr < 24:
            grid[dow][hr]["messages"] = msg

    # Calcul de l'intensité max (score combiné: heures + messages/15)
    max_score = 1.0
    for d in range(7):
        for h in range(24):
            score = (grid[d][h]["voice_sec"] / 3600.0) + (grid[d][h]["messages"] / 15.0)
            if score > max_score:
                max_score = score

    # Normalisation de l'intensité (0.0 à 1.0)
    days_fr = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]
    matrix = []
    for d in range(7):
        row_data = []
        for h in range(24):
            score = (grid[d][h]["voice_sec"] / 3600.0) + (grid[d][h]["messages"] / 15.0)
            intensity = round(score / max_score, 2) if max_score > 0 else 0.0
            row_data.append({
                "hour": h,
                "voice_hours": grid[d][h]["voice_hours"],
                "voice_sec": grid[d][h]["voice_sec"],
                "messages": grid[d][h]["messages"],
                "intensity": intensity,
            })
        matrix.append({
            "day_name": days_fr[d],
            "day_index": d,
            "hours": row_data
        })

    return {
        "days": matrix,
        "max_score": round(max_score, 1),
        "has_data": max_score > 1.0
    }
