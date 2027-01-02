"""Day by day and month by month figures of the charts (hours and messages, per period and cumulative),
with the October 2024 import of the old bot spread over the months before it."""

import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from peewee import SQL, fn

from app.database import MessageEvents, Stats, VoiceSessions
from app.formatting import get_user_timezone, sql_timezone, to_user_timezone


def interpolate_pre_routine_progression(result: list[dict], value_key: str = "total_hours") -> list[dict]:
    """Interpolate monthly progression points linearly prior to 2024-10-12 (launch of daily snapshot routine).

    Bridges the gap between the entity's start date (< 2024-10-12) and the first reliable routine snapshot (2024-11-01),
    eliminating the artificial flat-zero plateau and vertical cliff.
    """
    if not result:
        return result

    start_pt = result[0]
    try:
        start_dt = datetime.strptime(start_pt["month"], "%Y-%m-%d")
    except Exception:
        return result

    # Only apply if the entity existed before the routine launch (2024-10-12)
    if start_dt >= datetime(2024, 10, 12):
        return result

    target_dt = datetime(2024, 11, 1)
    target_date_str = "2024-11-01"

    target_val = None
    for pt in result:
        if pt["month"] >= target_date_str:
            target_val = pt.get(value_key, 0.0)
            break

    if target_val is None or target_val <= 0:
        return result

    months_by_date = {r["month"]: r for r in result}

    curr = datetime(start_dt.year, start_dt.month, 1)
    if curr < start_dt:
        if curr.month == 12:
            curr = datetime(curr.year + 1, 1, 1)
        else:
            curr = datetime(curr.year, curr.month + 1, 1)

    while curr < target_dt:
        m_str = curr.strftime("%Y-%m-%d")
        if m_str not in months_by_date:
            new_pt = {"month": m_str, value_key: 0.0 if value_key == "total_hours" else 0}
            result.append(new_pt)
            months_by_date[m_str] = new_pt

        if curr.month == 12:
            curr = datetime(curr.year + 1, 1, 1)
        else:
            curr = datetime(curr.year, curr.month + 1, 1)

    result.sort(key=lambda x: x["month"])

    total_span_seconds = (target_dt - start_dt).total_seconds()
    if total_span_seconds <= 0:
        return result

    for pt in result:
        try:
            pt_dt = datetime.strptime(pt["month"], "%Y-%m-%d")
        except Exception:
            continue

        if start_dt < pt_dt < target_dt:
            progress = (pt_dt - start_dt).total_seconds() / total_span_seconds
            if value_key == "total_hours":
                interp_val = round(progress * target_val, 1)
            else:
                interp_val = int(round(progress * target_val))
            pt[value_key] = max(pt.get(value_key, 0), interp_val)

    return result


def get_partial_period(rows: list[dict], kind: str) -> str | None:
    """Return 'month' or 'day' when the last point of a chronological series is the still-running period.

    Charts use it to fade/dash the current month or today instead of showing it as a sudden drop.
    Daily series always end on today; monthly series only when the current month already has activity.
    """
    if not rows:
        return None
    if kind == "day":
        return "day"
    return "month" if rows[-1].get("month") == datetime.now().strftime("%Y-%m-01") else None


def get_first_of_month_hours_sum(server_id: int | None = None, user_id: int | None = None) -> list[dict]:
    """Sum voice hours by month directly from VoiceSessions for cumulative trend charting."""
    query = _voice_seconds_by_month(server_id, user_id)

    running_seconds = 0
    result = []
    for row in query:
        result.append({
            "month": row.month_start.strftime("%Y-%m-%d"),
            "total_hours": round(running_seconds / 3600.0, 1)
        })
        running_seconds += row.month_seconds

    today_str = datetime.now().strftime("%Y-%m-%d")
    cur_month_str = datetime.now().strftime("%Y-%m-01")

    # If current month start isn't in result yet (no sessions recorded yet this month)
    if not any(r["month"] == cur_month_str for r in result):
        result.append({
            "month": cur_month_str,
            "total_hours": round(running_seconds / 3600.0, 1)
        })

    # Add baseline according to entity scope (user, server, or global bot)
    if user_id:
        start_date = Stats.select(fn.MIN(Stats.date_creation)).where(Stats.user_id == user_id).scalar()
        if start_date:
            start_date_str = start_date.strftime("%Y-%m-%d")
            result = [r for r in result if r["month"] >= start_date_str]
            if start_date_str < today_str and not any(r["month"] == start_date_str for r in result):
                result.append({"month": start_date_str, "total_hours": 0.0})
    elif server_id:
        server_min = Stats.select(fn.MIN(Stats.date_creation)).where(Stats.server_id == server_id).scalar()
        if server_min:
            start_date_str = server_min.strftime("%Y-%m-%d")
            result = [r for r in result if r["month"] >= start_date_str]
            if start_date_str < today_str and not any(r["month"] == start_date_str for r in result):
                result.append({"month": start_date_str, "total_hours": 0.0})
    else:
        # Add bot origin baseline if not already present
        result = [r for r in result if r["month"] >= "2024-04-28"]
        if not any(r["month"] == "2024-04-28" for r in result):
            result.append({"month": "2024-04-28", "total_hours": 0.0})

    # Add latest current total value
    curr_query = Stats.select(fn.SUM(Stats.seconds))
    if server_id:
        curr_query = curr_query.where(Stats.server_id == server_id)
    if user_id:
        curr_query = curr_query.where(Stats.user_id == user_id)
    current_total = curr_query.scalar() or 0

    try:
        active_q = VoiceSessions.select(
            fn.COALESCE(fn.SUM(SQL("GREATEST(0, EXTRACT(EPOCH FROM (NOW() - joined_at))::INT)")), 0)
        ).where(VoiceSessions.left_at.is_null(True))
        if user_id is not None:
            active_q = active_q.where(VoiceSessions.user_id == user_id)
        if server_id is not None:
            active_q = active_q.where(VoiceSessions.server_id == server_id)
        current_total += int(active_q.scalar() or 0)
    except Exception:
        pass

    if any(r["month"] == today_str for r in result):
        for r in result:
            if r["month"] == today_str:
                r["total_hours"] = round(current_total / 3600.0, 1)
                break
    else:
        result.append({
            "month": today_str,
            "total_hours": round(current_total / 3600.0, 1)
        })

    sorted_res = sorted(result, key=lambda x: x["month"])
    return interpolate_pre_routine_progression(sorted_res, "total_hours")


def get_first_of_month_messages_sum(server_id: int | None = None, user_id: int | None = None) -> list[dict]:
    """Sum total message count by month directly from MessageEvents for cumulative trend charting."""
    query = _messages_by_month(server_id, user_id)

    running_messages = 0
    result = []
    for row in query:
        result.append({
            "month": row.month_start.strftime("%Y-%m-%d"),
            "total_messages": running_messages
        })
        running_messages += int(row.month_messages or 0)

    today_str = datetime.now().strftime("%Y-%m-%d")
    cur_month_str = datetime.now().strftime("%Y-%m-01")

    # If current month start isn't in result yet (no messages recorded yet this month)
    if not any(r["month"] == cur_month_str for r in result):
        result.append({
            "month": cur_month_str,
            "total_messages": running_messages
        })

    # Add baseline according to entity scope (user, server, or global bot)
    if user_id:
        start_date = Stats.select(fn.MIN(Stats.date_creation)).where(Stats.user_id == user_id).scalar()
        if start_date:
            start_date_str = start_date.strftime("%Y-%m-%d")
            result = [r for r in result if r["month"] >= start_date_str]
            if start_date_str < today_str and not any(r["month"] == start_date_str for r in result):
                result.append({"month": start_date_str, "total_messages": 0})
    elif server_id:
        server_min = Stats.select(fn.MIN(Stats.date_creation)).where(Stats.server_id == server_id).scalar()
        if server_min:
            start_date_str = server_min.strftime("%Y-%m-%d")
            result = [r for r in result if r["month"] >= start_date_str]
            if start_date_str < today_str and not any(r["month"] == start_date_str for r in result):
                result.append({"month": start_date_str, "total_messages": 0})
    else:
        # Add bot origin baseline if not already present
        result = [r for r in result if r["month"] >= "2024-04-28"]
        if not any(r["month"] == "2024-04-28" for r in result):
            result.append({"month": "2024-04-28", "total_messages": 0})

    # Add latest current total value from Stats table
    curr_query = Stats.select(fn.SUM(Stats.messages))
    if server_id:
        curr_query = curr_query.where(Stats.server_id == server_id)
    if user_id:
        curr_query = curr_query.where(Stats.user_id == user_id)
    current_total = curr_query.scalar() or 0

    if any(r["month"] == today_str for r in result):
        for r in result:
            if r["month"] == today_str:
                r["total_messages"] = int(current_total)
                break
    else:
        result.append({
            "month": today_str,
            "total_messages": int(current_total)
        })

    sorted_res = sorted(result, key=lambda x: x["month"])
    return interpolate_pre_routine_progression(sorted_res, "total_messages")


def get_daily_hours_progression(server_id: int | None = None, user_id: int | None = None, days: int = 30) -> list[dict]:
    """Calculate daily cumulative voice hours progression over the last X days directly from VoiceSessions."""
    user_tz = get_user_timezone()
    clean_tz = sql_timezone(user_tz)

    user_now = to_user_timezone(datetime.now(ZoneInfo("UTC")))
    today = user_now.date() if user_now else datetime.now().date()
    cutoff = today - timedelta(days=days - 1)

    daily_map = {day.strftime("%Y-%m-%d"): seconds
                 for day, seconds in voice_seconds_by_period("day", clean_tz, cutoff, server_id, user_id).items()}

    curr_query = Stats.select(fn.SUM(Stats.seconds))
    if server_id:
        curr_query = curr_query.where(Stats.server_id == int(server_id))
    if user_id:
        curr_query = curr_query.where(Stats.user_id == int(user_id))
    current_total = int(curr_query.scalar() or 0)

    try:
        active_q = VoiceSessions.select(
            fn.COALESCE(fn.SUM(SQL("GREATEST(0, EXTRACT(EPOCH FROM (NOW() - joined_at))::INT)")), 0)
        ).where(VoiceSessions.left_at.is_null(True))
        if user_id is not None:
            active_q = active_q.where(VoiceSessions.user_id == int(user_id))
        if server_id is not None:
            active_q = active_q.where(VoiceSessions.server_id == int(server_id))
        current_total += int(active_q.scalar() or 0)
    except Exception:
        pass

    total_window_seconds = sum(daily_map.values())
    starting_seconds = max(0, current_total - total_window_seconds)

    result = []
    running_seconds = starting_seconds
    for i in range(days - 1, -1, -1):
        d_str = (today - timedelta(days=i)).strftime("%Y-%m-%d")
        running_seconds += daily_map.get(d_str, 0)
        result.append({
            "date": d_str,
            "total_hours": round(running_seconds / 3600.0, 1)
        })
    return result


def get_daily_messages_progression(server_id: int | None = None, user_id: int | None = None, days: int = 30) -> list[dict]:
    """Calculate daily cumulative messages progression over the last X days directly from MessageEvents."""
    user_tz = get_user_timezone()
    clean_tz = sql_timezone(user_tz)

    user_now = to_user_timezone(datetime.now(ZoneInfo("UTC")))
    today = user_now.date() if user_now else datetime.now().date()
    cutoff = today - timedelta(days=days - 1)

    tz_date = SQL(f"DATE(created_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}')")

    query = (
        MessageEvents
        .select(
            tz_date.alias("day_date"),
            fn.SUM(MessageEvents.count).alias("day_messages")
        )
        .where(MessageEvents.created_at >= cutoff)
    )
    if server_id:
        query = query.where(MessageEvents.server_id == int(server_id))
    if user_id:
        query = query.where(MessageEvents.user_id == int(user_id))

    query = query.group_by(tz_date)
    daily_map = {row.day_date.strftime("%Y-%m-%d"): int(row.day_messages or 0) for row in query}

    curr_query = Stats.select(fn.SUM(Stats.messages))
    if server_id:
        curr_query = curr_query.where(Stats.server_id == int(server_id))
    if user_id:
        curr_query = curr_query.where(Stats.user_id == int(user_id))
    current_total = int(curr_query.scalar() or 0)

    total_window_messages = sum(daily_map.values())
    starting_messages = max(0, current_total - total_window_messages)

    result = []
    running_messages = starting_messages
    for i in range(days - 1, -1, -1):
        d_str = (today - timedelta(days=i)).strftime("%Y-%m-%d")
        running_messages += daily_map.get(d_str, 0)
        result.append({
            "date": d_str,
            "total_messages": running_messages
        })
    return result


def get_daily_hours_diff(server_id: int | None = None, user_id: int | None = None, days: int = 30) -> list[dict]:
    """Calculate incremental hours spent each day over the last X days directly from VoiceSessions."""
    user_tz = get_user_timezone()
    clean_tz = sql_timezone(user_tz)

    user_now = to_user_timezone(datetime.now(ZoneInfo("UTC")))
    today = user_now.date() if user_now else datetime.now().date()
    cutoff = today - timedelta(days=days - 1)

    daily_map = {day.strftime("%Y-%m-%d"): round(seconds / 3600.0, 1)
                 for day, seconds in voice_seconds_by_period("day", clean_tz, cutoff, server_id, user_id).items()}

    result = []
    for i in range(days - 1, -1, -1):
        d_str = (today - timedelta(days=i)).strftime("%Y-%m-%d")
        result.append({
            "date": d_str,
            "hours_this_day": daily_map.get(d_str, 0.0)
        })
    return result


def get_daily_messages_diff(server_id: int | None = None, user_id: int | None = None, days: int = 30) -> list[dict]:
    """Calculate incremental messages sent each day over the last X days directly from MessageEvents."""
    user_tz = get_user_timezone()
    clean_tz = sql_timezone(user_tz)

    user_now = to_user_timezone(datetime.now(ZoneInfo("UTC")))
    today = user_now.date() if user_now else datetime.now().date()
    cutoff = today - timedelta(days=days - 1)

    tz_date = SQL(f"DATE(created_at AT TIME ZONE 'UTC' AT TIME ZONE '{clean_tz}')")

    query = (
        MessageEvents
        .select(
            tz_date.alias("day_date"),
            fn.SUM(MessageEvents.count).alias("day_messages")
        )
        .where(MessageEvents.created_at >= cutoff)
    )
    if server_id:
        query = query.where(MessageEvents.server_id == int(server_id))
    if user_id:
        query = query.where(MessageEvents.user_id == int(user_id))
    query = query.group_by(tz_date)

    daily_map = {row.day_date.strftime("%Y-%m-%d"): int(row.day_messages or 0) for row in query}

    result = []
    for i in range(days - 1, -1, -1):
        d_str = (today - timedelta(days=i)).strftime("%Y-%m-%d")
        result.append({
            "date": d_str,
            "messages_this_day": daily_map.get(d_str, 0)
        })
    return result


# ------------------------------------------------------------------------------
# Per-month totals shared by the "per month" and "cumulative" charts
# ------------------------------------------------------------------------------
# get_monthly_*_diff and get_first_of_month_*_sum run the same full-table GROUP BY. Inside a
# shared_month_totals() block the result is computed once and reused (analytics page, profiles).
_month_totals_memo = threading.local()


@contextmanager
def shared_month_totals():
    outer = getattr(_month_totals_memo, "store", None)
    if outer is None:
        _month_totals_memo.store = {}
    try:
        yield
    finally:
        if outer is None:
            _month_totals_memo.store = None


def open_month_totals_scope() -> None:
    """Share the per-month totals for the rest of the current request (closed in teardown)."""
    _month_totals_memo.store = {}


def close_month_totals_scope() -> None:
    _month_totals_memo.store = None


def _memo_month_totals(key: tuple, compute):
    store = getattr(_month_totals_memo, "store", None)
    if store is not None and key in store:
        return store[key]
    rows = compute()
    if store is not None:
        store[key] = rows
    return rows


def _voice_parts_sql(unit: str, tz: str, where: str) -> str:
    """WITH ... parts(user_id, period, secs): the voice seconds of every session, cut by "day" or "month".

    A session that goes over midnight (or the end of a month) is shared between the periods it really covers: some
    members stay connected for days. Archives (is_legacy) keep their starting date: their duration is not their span.
    Running sessions are included.
    """
    if unit not in ("day", "month"):
        raise ValueError(unit)
    return f"""
        WITH sessions AS (
            SELECT user_id, joined_at AT TIME ZONE 'UTC' AT TIME ZONE '{tz}' AS s_start,
                   COALESCE(left_at AT TIME ZONE 'UTC', NOW()) AT TIME ZONE '{tz}' AS s_end,
                   CASE WHEN left_at IS NULL THEN GREATEST(0, EXTRACT(EPOCH FROM (NOW() - joined_at AT TIME ZONE 'UTC')))
                        ELSE COALESCE(duration_seconds, 0) END AS secs,
                   COALESCE(is_legacy, FALSE) AS whole
            FROM voice_sessions WHERE {where}
        ), parts AS (
            SELECT user_id, date_trunc('{unit}', s_start)::date AS period, secs FROM sessions
            WHERE whole OR s_end <= s_start OR date_trunc('{unit}', s_start) = date_trunc('{unit}', s_end)
            UNION ALL
            SELECT user_id, g::date, secs * EXTRACT(EPOCH FROM (LEAST(s_end, g + INTERVAL '1 {unit}') - GREATEST(s_start, g)))
                      / EXTRACT(EPOCH FROM (s_end - s_start))
            FROM sessions
            CROSS JOIN LATERAL generate_series(date_trunc('{unit}', s_start), date_trunc('{unit}', s_end), INTERVAL '1 {unit}') AS g
            WHERE NOT whole AND s_end > s_start AND date_trunc('{unit}', s_start) <> date_trunc('{unit}', s_end)
        )
    """


def voice_seconds_by_period(unit: str, tz: str = "UTC", since=None, server_id: int | None = None, user_id: int | None = None) -> dict:
    """Voice seconds of every "day" or "month" {first date of the period: seconds} (see _voice_parts_sql).

    tz comes from sql_timezone; since is the first date returned.
    """
    from app.database import db
    where, params = "TRUE", []
    if server_id:
        where += " AND server_id = %s"
        params.append(int(server_id))
    if user_id:
        where += " AND user_id = %s"
        params.append(int(user_id))
    if since:
        where += " AND (left_at IS NULL OR left_at >= %s::date - 1 OR joined_at >= %s::date - 1)"
        params += [since, since]
    sql = _voice_parts_sql(unit, tz, where) + "SELECT period, SUM(secs) FROM parts GROUP BY 1 ORDER BY 1"
    return {day: float(seconds or 0) for day, seconds in db.execute_sql(sql, params).fetchall() if not since or day >= since}


def voice_seconds_by_member_month(user_ids: list[int], server_id: int | None = None) -> list[tuple]:
    """(user_id, first day of the month, voice seconds) of some members, without the totals imported from the old bot."""
    from app.database import db
    where, params = "user_id = ANY(%s) AND NOT (joined_at = %s AND left_at IS NOT DISTINCT FROM joined_at)", [user_ids, LEGACY_IMPORT_AT]
    if server_id:
        where += " AND server_id = %s"
        params.append(int(server_id))
    return db.execute_sql(_voice_parts_sql("month", "UTC", where) + "SELECT user_id, period, SUM(secs) FROM parts GROUP BY 1, 2", params).fetchall()


def _voice_seconds_by_month(server_id: int | None = None, user_id: int | None = None) -> list:
    """Voice seconds per calendar month, running sessions included; rows expose month_start and month_seconds."""
    def compute():
        return [SimpleNamespace(month_start=month, month_seconds=seconds)
                for month, seconds in voice_seconds_by_period("month", server_id=server_id, user_id=user_id).items()]
    return _memo_month_totals(("voice", server_id, user_id), compute)


def _messages_by_month(server_id: int | None = None, user_id: int | None = None) -> list:
    """Messages per calendar month; rows expose month_start, total_messages and month_messages."""
    def compute():
        month = fn.DATE_TRUNC("month", MessageEvents.created_at)
        query = MessageEvents.select(month.alias("month_start"), fn.SUM(MessageEvents.count).alias("messages"))
        if server_id:
            query = query.where(MessageEvents.server_id == server_id)
        if user_id:
            query = query.where(MessageEvents.user_id == user_id)
        return [
            SimpleNamespace(month_start=r["month_start"], total_messages=r["messages"], month_messages=r["messages"])
            for r in query.group_by(month).order_by(month).dicts()
        ]
    return _memo_month_totals(("messages", server_id, user_id), compute)


# When voice_sessions and message_events were created (5 Oct 2024), the totals of the old bot were imported as
# one zero-length session and one message batch per member and server, all at this instant. The per-month charts
# spread them over the months before (from the member's first day on that server), as the cumulative curves do,
# instead of showing them as one huge October 2024.
LEGACY_IMPORT_AT = datetime(2024, 10, 5, 22, 57, 4, 176743)


def _legacy_import_rows(kind: str, server_id: int | None, user_id: int | None) -> list[tuple[int, datetime]]:
    """(amount, first day on the server) of every imported total in scope: seconds ("voice") or messages."""
    from app.database import db
    if kind == "voice":
        sql = ("SELECT v.duration_seconds, s.date_creation FROM voice_sessions v LEFT JOIN stats s "
               "ON s.user_id = v.user_id AND s.server_id = v.server_id "
               "WHERE v.joined_at = %s AND v.left_at = v.joined_at AND v.duration_seconds > 0")
        prefix = "v"
    else:
        sql = ("SELECT m.count, s.date_creation FROM message_events m LEFT JOIN stats s "
               "ON s.user_id = m.user_id AND s.server_id = m.server_id WHERE m.created_at = %s AND m.count > 0")
        prefix = "m"
    params: list = [LEGACY_IMPORT_AT]
    if server_id:
        sql += f" AND {prefix}.server_id = %s"
        params.append(int(server_id))
    if user_id:
        sql += f" AND {prefix}.user_id = %s"
        params.append(int(user_id))
    try:
        return [(int(amount), start) for amount, start in db.execute_sql(sql, params).fetchall()]
    except Exception:
        db.rollback()
        return []


def _spread_legacy_import(kind: str, server_id: int | None, user_id: int | None) -> dict[str, float]:
    """Imported totals spread over the months between each first day and the import, in proportion to time.

    Returns {month "YYYY-MM-01": amount}; empty when nothing was imported in this scope.
    """
    end = LEGACY_IMPORT_AT
    months: dict[str, float] = {}
    for amount, start in _legacy_import_rows(kind, server_id, user_id):
        if not start or start >= end:
            months[end.strftime("%Y-%m-01")] = months.get(end.strftime("%Y-%m-01"), 0) + amount
            continue
        span = (end - start).total_seconds()
        cursor = start
        while cursor < end:
            next_month = datetime(cursor.year + cursor.month // 12, cursor.month % 12 + 1, 1)
            part_end = min(next_month, end)
            key = cursor.strftime("%Y-%m-01")
            months[key] = months.get(key, 0) + amount * (part_end - cursor).total_seconds() / span
            cursor = part_end
    return months


def _with_legacy_spread(rows: list[dict], value_key: str, kind: str, server_id, user_id, scale: float, digits) -> list[dict]:
    """Per-month rows with the imported totals moved from October 2024 to the months they cover.

    Months holding a share of the import are flagged "estimated" (the old bot only kept totals).
    """
    spread = _spread_legacy_import(kind, server_id, user_id)
    if not spread:
        for row in rows:
            row[value_key] = round(row[value_key], digits) if digits else int(round(row[value_key]))
        return rows
    by_month = {r["month"]: r for r in rows}
    import_month = LEGACY_IMPORT_AT.strftime("%Y-%m-01")
    imported = sum(spread.values())
    if import_month in by_month:
        row = by_month[import_month]
        row[value_key] = max(0, row[value_key] - imported / scale)
    for month, amount in spread.items():
        row = by_month.setdefault(month, {"month": month, value_key: 0})
        row[value_key] += amount / scale
        row["estimated"] = True
    for row in by_month.values():
        row[value_key] = round(row[value_key], digits) if digits else int(round(row[value_key]))
    return sorted(by_month.values(), key=lambda r: r["month"])


def estimated_months(rows: list[dict]) -> int:
    """How many leading months of a per-month series are estimates (charts draw them apart)."""
    count = 0
    for row in rows:
        if not row.get("estimated"):
            break
        count += 1
    return count


def get_monthly_hours_diff(server_id: int | None = None, user_id: int | None = None) -> list[dict]:
    """Hours spent each month, sessions in progress included."""
    query = _voice_seconds_by_month(server_id, user_id)

    result = [
        {
            "month": row.month_start.strftime("%Y-%m-%d"),
            "hours_this_month": row.month_seconds / 3600.0
        }
        for row in query
    ]
    result = _with_legacy_spread(result, "hours_this_month", "voice", server_id, user_id, 3600.0, 1)
    return sorted(result, key=lambda x: x["month"])


def get_monthly_messages_diff(server_id: int | None = None, user_id: int | None = None) -> list[dict]:
    """Calculate incremental messages sent each month directly from MessageEvents."""
    query = _messages_by_month(server_id, user_id)

    result = [
        {
            "month": row.month_start.strftime("%Y-%m-%d"),
            "messages_this_month": int(row.total_messages or 0)
        }
        for row in query
    ]
    result = _with_legacy_spread(result, "messages_this_month", "messages", server_id, user_id, 1, 0)
    return sorted(result, key=lambda x: x["month"])
