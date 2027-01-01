"""Hourglass Wrapped: a member's year on Discord, shown as animated slides then a recap (routes/wrapped.py).

Opens on January 1st at 10:00 (Paris) of the next year, only for the years in OPEN_AT. Until then the page shows a
countdown; the site admins can look at it early with ?preview=1 (computed live, never stored). Once open, a member's
Wrapped is computed on its first visit and stored (wrapped_results): the year is over, so it never changes, and the
page stays fast. The figures of every member (for the "top %") are computed once too (wrapped_population).

Voice time: the exact sessions (since October 2026) by hour, and the sessions imported from the old bot (is_legacy,
one total per day or so, no exact hours) spread evenly over the span they cover. So the year's total, its days and
servers are complete, while the hours of the day, the channels, the longest session and the friends only come from
the exact sessions (since October 4, 2026 for 2026): the page says so.
"""

import json
import math
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.database import db, safe_rows
from app.i18n import tr
from app.stats.progression import LEGACY_IMPORT_AT

TZ_NAME = "Europe/Paris"
TZ = ZoneInfo(TZ_NAME)
# Years that have a Wrapped, and when each one opens (local time, Paris)
OPEN_AT = {2026: datetime(2027, 1, 1, 10, 0, tzinfo=TZ)}
# Start of the data with channels (exact sessions): before it, no channel, hour, friend or longest session
EXACT_SINCE = datetime(2026, 10, 4)
ACTIVE_MIN_SECONDS = 60   # a day with less voice than this and no message is not an "active day"
FRIENDS = 3


def _utc(dt: datetime) -> datetime:
    """Local time -> the naive UTC the database stores."""
    return dt.astimezone(timezone.utc).replace(tzinfo=None)


def year_bounds(year: int) -> tuple[datetime, datetime]:
    """January 1st 00:00 of the year and of the next one (Paris), as naive UTC."""
    return _utc(datetime(year, 1, 1, tzinfo=TZ)), _utc(datetime(year + 1, 1, 1, tzinfo=TZ))


def is_open(year: int, now: datetime | None = None) -> bool:
    opens = OPEN_AT.get(year)
    return bool(opens) and (now or datetime.now(TZ)) >= opens


# ------------------------------------------------------------------------------------------------ every member
def _population(year: int) -> dict[int, tuple[float, int, int]]:
    """{user_id: (voice seconds, messages, active days)} of every member over the year (bots left out)."""
    from app.stats.totals import get_bot_user_ids

    start, end = year_bounds(year)
    voice: dict[int, float] = defaultdict(float)
    for uid, sec in safe_rows(
            "SELECT user_id, SUM(GREATEST(0, EXTRACT(EPOCH FROM (LEAST(COALESCE(left_at, GREATEST(last_heartbeat, joined_at)), %s) "
            "- GREATEST(joined_at, %s))))) FROM voice_sessions WHERE NOT COALESCE(is_legacy, FALSE) AND joined_at < %s "
            "AND COALESCE(left_at, GREATEST(last_heartbeat, joined_at)) > %s GROUP BY user_id", (end, start, end, start)):
        voice[int(uid)] += float(sec or 0)
    for uid, sec in safe_rows(
            "SELECT user_id, SUM(CASE WHEN left_at > joined_at THEN duration_seconds * GREATEST(0, EXTRACT(EPOCH FROM "
            "(LEAST(left_at, %s) - GREATEST(joined_at, %s)))) / EXTRACT(EPOCH FROM (left_at - joined_at)) ELSE duration_seconds END) "
            "FROM voice_sessions WHERE is_legacy AND joined_at < %s AND (CASE WHEN left_at > joined_at THEN left_at > %s "
            "ELSE joined_at >= %s END) AND joined_at <> %s GROUP BY user_id", (end, start, end, start, start, LEGACY_IMPORT_AT)):
        voice[int(uid)] += float(sec or 0)
    messages = {int(uid): int(n or 0) for uid, n in safe_rows(
        "SELECT user_id, SUM(count) FROM message_events WHERE created_at >= %s AND created_at < %s AND created_at <> %s "
        "GROUP BY user_id", (start, end, LEGACY_IMPORT_AT))}
    days = {int(uid): int(n or 0) for uid, n in safe_rows(
        f"SELECT user_id, COUNT(DISTINCT d) FROM ("
        f" SELECT user_id, (created_at AT TIME ZONE 'UTC' AT TIME ZONE '{TZ_NAME}')::date AS d FROM message_events"
        f"  WHERE created_at >= %s AND created_at < %s AND created_at <> %s AND count > 0"
        f" UNION SELECT user_id, ((CASE WHEN is_legacy THEN left_at ELSE joined_at END) AT TIME ZONE 'UTC' AT TIME ZONE '{TZ_NAME}')::date"
        f"  FROM voice_sessions WHERE joined_at >= %s AND joined_at < %s AND joined_at <> %s AND duration_seconds >= {ACTIVE_MIN_SECONDS}"
        f") x GROUP BY user_id", (start, end, LEGACY_IMPORT_AT, start, end, LEGACY_IMPORT_AT))}
    bots = {int(b) for b in get_bot_user_ids()}
    out = {}
    for uid in set(voice) | set(messages) | set(days):
        if uid in bots:
            continue
        out[uid] = (round(voice.get(uid, 0.0)), messages.get(uid, 0), days.get(uid, 0))
    return out


def population(year: int, store: bool) -> dict[int, tuple[float, int, int]]:
    rows = safe_rows("SELECT data FROM wrapped_population WHERE year = %s", (year,))
    if rows:
        return {int(k): tuple(v) for k, v in json.loads(rows[0][0]).items()}
    pop = _population(year)
    if store:
        try:
            db.execute_sql("INSERT INTO wrapped_population (year, data) VALUES (%s, %s) ON CONFLICT (year) DO NOTHING",
                           (year, json.dumps({str(k): list(v) for k, v in pop.items()})))
        except Exception:
            db.rollback()
    return pop


def _top_percent(value: float, values: list[float]) -> int | None:
    """Share of the active members at or above this value, rounded up: 3 means "top 3 %". None without activity."""
    active = [v for v in values if v > 0]
    if value <= 0 or not active:
        return None
    above = sum(1 for v in active if v > value)
    return max(1, math.ceil(100 * (above + 1) / len(active)))


# ------------------------------------------------------------------------------------------------ one member
def _split_hours(a: datetime, b: datetime):
    """[a, b) (naive UTC) cut at every hour: (local datetime of the piece, seconds)."""
    cur = a
    while cur < b:
        nxt = min(b, cur.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1))
        yield cur.replace(tzinfo=timezone.utc).astimezone(TZ), (nxt - cur).total_seconds()
        cur = nxt


def _split_days(a: datetime, b: datetime, amount: float):
    """An amount spread evenly over [a, b) (naive UTC), cut at local midnights: (local date, share)."""
    if b <= a:
        yield a.replace(tzinfo=timezone.utc).astimezone(TZ).date(), amount
        return
    span = (b - a).total_seconds()
    cur = a
    while cur < b:
        local = cur.replace(tzinfo=timezone.utc).astimezone(TZ)
        next_midnight = _utc(datetime.combine(local.date() + timedelta(days=1), datetime.min.time(), TZ))
        nxt = min(b, next_midnight)
        yield local.date(), amount * (nxt - cur).total_seconds() / span
        cur = nxt


def _activity_before(user_id: int, moment: datetime) -> tuple[float, int]:
    """Voice seconds and messages of a member before a moment (all-time totals minus what came after)."""
    total = safe_rows("SELECT COALESCE(SUM(seconds), 0), COALESCE(SUM(messages), 0) FROM stats WHERE user_id = %s", (user_id,))
    sec, msg = (float(total[0][0]), int(total[0][1])) if total else (0.0, 0)
    after_voice = safe_rows(
        "SELECT COALESCE(SUM(CASE WHEN COALESCE(is_legacy, FALSE) AND left_at > joined_at THEN duration_seconds * "
        "GREATEST(0, EXTRACT(EPOCH FROM (left_at - GREATEST(joined_at, %s)))) / EXTRACT(EPOCH FROM (left_at - joined_at)) "
        "WHEN COALESCE(is_legacy, FALSE) THEN CASE WHEN joined_at >= %s THEN duration_seconds ELSE 0 END "
        "ELSE GREATEST(0, EXTRACT(EPOCH FROM (COALESCE(left_at, GREATEST(last_heartbeat, joined_at)) - GREATEST(joined_at, %s)))) END), 0) "
        "FROM voice_sessions WHERE user_id = %s AND COALESCE(left_at, GREATEST(last_heartbeat, joined_at), joined_at) > %s",
        (moment, moment, moment, user_id, moment))
    after_msg = safe_rows("SELECT COALESCE(SUM(count), 0) FROM message_events WHERE user_id = %s AND created_at >= %s", (user_id, moment))
    return max(0.0, sec - float(after_voice[0][0] if after_voice else 0)), max(0, msg - int(after_msg[0][0] if after_msg else 0))


def _prestige(user_id: int, year: int) -> tuple[int, int] | None:
    """Prestige at the start and at the end of the year (voice, messages and top.gg votes up to then)."""
    from app.profile.gamification import calculate_user_xp_and_level
    from app.topgg_votes import vote_counts

    start, end = year_bounds(year)
    epoch = datetime(1970, 1, 1)
    levels = []
    for moment in (start, end):
        sec, msg = _activity_before(user_id, moment)
        votes = vote_counts(None, epoch, moment).get(user_id, (0, 0))[1]
        levels.append(int(calculate_user_xp_and_level(int(sec), int(msg), votes)["level"]))
    return levels[0], levels[1]


def _friends(user_id: int, start: datetime, end: datetime, limit: int = 8) -> list[tuple[int, int]]:
    """[(member, seconds together)] in the same voice channel at the same time over the year (exact sessions)."""
    return [(int(uid), int(sec)) for uid, sec in safe_rows(
        "SELECT s2.user_id, SUM(GREATEST(0, EXTRACT(EPOCH FROM (LEAST(COALESCE(s1.left_at, s1.last_heartbeat), COALESCE(s2.left_at, s2.last_heartbeat), %s) "
        "- GREATEST(s1.joined_at, s2.joined_at, %s)))))::BIGINT AS together "
        "FROM voice_sessions s1 JOIN voice_sessions s2 ON s1.channel_id = s2.channel_id AND s1.server_id = s2.server_id "
        "AND s1.user_id <> s2.user_id AND s1.joined_at < COALESCE(s2.left_at, s2.last_heartbeat) "
        "AND COALESCE(s1.left_at, s1.last_heartbeat) > s2.joined_at AND NOT COALESCE(s2.is_legacy, FALSE) "
        "WHERE s1.user_id = %s AND NOT COALESCE(s1.is_legacy, FALSE) AND s1.channel_id IS NOT NULL "
        "AND s1.joined_at < %s AND COALESCE(s1.left_at, s1.last_heartbeat) > %s "
        "GROUP BY s2.user_id HAVING SUM(GREATEST(0, EXTRACT(EPOCH FROM (LEAST(COALESCE(s1.left_at, s1.last_heartbeat), "
        "COALESCE(s2.left_at, s2.last_heartbeat), %s) - GREATEST(s1.joined_at, s2.joined_at, %s))))) >= 600 "
        "ORDER BY together DESC LIMIT %s", (end, start, user_id, end, start, end, start, limit))]


def compute(user_id: int, year: int) -> dict:
    """Everything the Wrapped of a member shows (ids only for servers, channels and friends: named when drawn)."""
    start, end = year_bounds(year)
    by_day: dict[date, list[float]] = defaultdict(lambda: [0.0, 0])   # date -> [voice seconds, messages]
    by_hour = [0.0] * 24          # exact voice minutes + messages, by local hour
    by_weekday = [0.0] * 7        # voice minutes + messages, by local weekday (0 = Monday)
    servers: dict[int, list[float]] = defaultdict(lambda: [0.0, 0])
    voice_channels: dict[int, float] = defaultdict(float)
    text_channels: dict[int, int] = defaultdict(int)
    longest = None

    for server_id, channel_id, joined, left, heartbeat, duration, legacy in safe_rows(
            "SELECT server_id, channel_id, joined_at, left_at, last_heartbeat, duration_seconds, COALESCE(is_legacy, FALSE) "
            "FROM voice_sessions WHERE user_id = %s AND joined_at < %s AND COALESCE(left_at, GREATEST(last_heartbeat, joined_at), joined_at) >= %s "
            "AND joined_at <> %s", (user_id, end, start - timedelta(days=3), LEGACY_IMPORT_AT)):
        if legacy:
            a, b = joined, (left or joined)
            if b > a:
                a2, b2 = max(a, start), min(b, end)
                if b2 <= a2:
                    continue
                amount = float(duration or 0) * (b2 - a2).total_seconds() / (b - a).total_seconds()
                pieces = _split_days(a2, b2, amount)
            elif start <= a < end:
                pieces = _split_days(a, a, float(duration or 0))
            else:
                continue
            for day, share in pieces:
                by_day[day][0] += share
                by_weekday[day.weekday()] += share / 60
                servers[int(server_id)][0] += share
            continue
        stop = left or max(heartbeat or joined, joined)
        a, b = max(joined, start), min(stop, end)
        if b <= a:
            continue
        seconds = (b - a).total_seconds()
        servers[int(server_id)][0] += seconds
        if channel_id:
            voice_channels[int(channel_id)] += seconds
        for local, sec in _split_hours(a, b):
            by_day[local.date()][0] += sec
            by_hour[local.hour] += sec / 60
            by_weekday[local.weekday()] += sec / 60
        if longest is None or seconds > longest[0]:
            longest = (seconds, a, int(server_id))

    for server_id, channel_id, created, count in safe_rows(
            "SELECT server_id, channel_id, created_at, count FROM message_events WHERE user_id = %s AND created_at >= %s "
            "AND created_at < %s AND created_at <> %s AND count > 0", (user_id, start, end, LEGACY_IMPORT_AT)):
        local = created.replace(tzinfo=timezone.utc).astimezone(TZ)
        n = int(count or 0)
        by_day[local.date()][1] += n
        by_hour[local.hour] += n
        by_weekday[local.weekday()] += n
        servers[int(server_id)][1] += n
        if channel_id:
            text_channels[int(channel_id)] += n

    voice = sum(v[0] for v in by_day.values())
    messages = sum(int(v[1]) for v in by_day.values())
    active = sorted(d for d, (sec, msg) in by_day.items() if sec >= ACTIVE_MIN_SECONDS or msg > 0)
    # Longest run of active days in a row
    streak = run = 0
    prev = None
    for d in active:
        run = run + 1 if prev and (d - prev).days == 1 else 1
        streak, prev = max(streak, run), d
    score = lambda v: v[0] / 60 + v[1]
    best_day = max(by_day.items(), key=lambda kv: score(kv[1])) if by_day else None
    months: dict[int, list[float]] = defaultdict(lambda: [0.0, 0])
    for d, (sec, msg) in by_day.items():
        months[d.month][0] += sec
        months[d.month][1] += msg
    best_month = max(months.items(), key=lambda kv: score(kv[1])) if months else None

    pop = population(year, store=is_open(year))
    me = pop.get(user_id, (round(voice), messages, len(active)))
    previous = None
    if year - 1 >= 2024:
        p_start, p_end = year_bounds(year - 1)
        pv = safe_rows("SELECT COALESCE(SUM(GREATEST(0, EXTRACT(EPOCH FROM (LEAST(COALESCE(left_at, GREATEST(last_heartbeat, joined_at)), %s) "
                   "- GREATEST(joined_at, %s))))), 0) FROM voice_sessions WHERE user_id = %s AND NOT COALESCE(is_legacy, FALSE) "
                   "AND joined_at < %s AND COALESCE(left_at, GREATEST(last_heartbeat, joined_at)) > %s", (p_end, p_start, user_id, p_end, p_start))
        pl = safe_rows("SELECT COALESCE(SUM(CASE WHEN left_at > joined_at THEN duration_seconds * GREATEST(0, EXTRACT(EPOCH FROM "
                   "(LEAST(left_at, %s) - GREATEST(joined_at, %s)))) / EXTRACT(EPOCH FROM (left_at - joined_at)) ELSE duration_seconds END), 0) "
                   "FROM voice_sessions WHERE user_id = %s AND is_legacy AND joined_at < %s AND (CASE WHEN left_at > joined_at "
                   "THEN left_at > %s ELSE joined_at >= %s END) AND joined_at <> %s", (p_end, p_start, user_id, p_end, p_start, p_start, LEGACY_IMPORT_AT))
        pm = safe_rows("SELECT COALESCE(SUM(count), 0) FROM message_events WHERE user_id = %s AND created_at >= %s AND created_at < %s "
                   "AND created_at <> %s", (user_id, p_start, p_end, LEGACY_IMPORT_AT))
        prev_voice = float(pv[0][0] if pv else 0) + float(pl[0][0] if pl else 0)
        prev_msg = int(pm[0][0] if pm else 0)
        if prev_voice >= 3600 or prev_msg >= 50:
            previous = {"voice": round(prev_voice), "messages": prev_msg}

    top_servers = sorted(servers.items(), key=lambda kv: -score(kv[1]))[:3]
    exact_from = EXACT_SINCE if EXACT_SINCE.year == year else None
    hour = max(range(24), key=lambda h: by_hour[h]) if any(by_hour) else None
    return {
        "year": year,
        "user_id": user_id,
        "voice": round(voice),
        "messages": messages,
        "active_days": len(active),
        "days_in_year": (date(year + 1, 1, 1) - date(year, 1, 1)).days,
        "streak": streak,
        "top_voice": _top_percent(me[0], [v[0] for v in pop.values()]),
        "top_messages": _top_percent(me[1], [v[1] for v in pop.values()]),
        "top_days": _top_percent(me[2], [v[2] for v in pop.values()]),
        "members": len([v for v in pop.values() if v[0] > 0 or v[1] > 0]),
        "best_day": {"date": best_day[0].isoformat(), "voice": round(best_day[1][0]), "messages": int(best_day[1][1])} if best_day and score(best_day[1]) > 0 else None,
        "best_month": {"month": best_month[0], "voice": round(best_month[1][0]), "messages": int(best_month[1][1])} if best_month and score(best_month[1]) > 0 else None,
        "months": [[round(months[m][0]), int(months[m][1])] for m in range(1, 13)],
        "hour": hour,
        "weekday": max(range(7), key=lambda d: by_weekday[d]) if any(by_weekday) else None,
        "weekend_share": round(sum(by_weekday[5:]) / sum(by_weekday) * 100) if any(by_weekday) else 0,
        "night_share": round(sum(by_hour[h] for h in (22, 23, 0, 1, 2, 3, 4)) / sum(by_hour) * 100) if any(by_hour) else 0,
        "servers": [{"id": sid, "voice": round(v[0]), "messages": int(v[1])} for sid, v in top_servers],
        "servers_count": len([1 for v in servers.values() if score(v) > 0]),
        "voice_channel": max(voice_channels.items(), key=lambda kv: kv[1]) if voice_channels else None,
        "text_channel": max(text_channels.items(), key=lambda kv: kv[1]) if text_channels else None,
        "longest": {"seconds": round(longest[0]), "date": longest[1].replace(tzinfo=timezone.utc).astimezone(TZ).date().isoformat(),
                    "server": longest[2]} if longest else None,
        "friends": _friends(user_id, start, end),
        "prestige": _prestige(user_id, year),
        "previous": previous,
        "exact_from": exact_from.date().isoformat() if exact_from else None,
    }


def get(user_id: int, year: int) -> dict:
    """The member's Wrapped: stored once the year is open, computed live before (admin preview)."""
    if is_open(year):
        rows = safe_rows("SELECT data FROM wrapped_results WHERE year = %s AND user_id = %s", (year, user_id))
        if rows:
            return json.loads(rows[0][0])
    data = compute(user_id, year)
    if is_open(year):
        try:
            db.execute_sql("INSERT INTO wrapped_results (year, user_id, data) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                           (year, user_id, json.dumps(data, default=str)))
        except Exception:
            db.rollback()
    return json.loads(json.dumps(data, default=str))


# ------------------------------------------------------------------------------------------------ personality
def personality(w: dict) -> str:
    """The member's style of the year, from their figures: one key among PERSONALITIES (routes/wrapped.py)."""
    voice_h = w["voice"] / 3600
    candidates = []
    if w["hour"] is not None and (w["hour"] >= 22 or w["hour"] <= 4) or w.get("night_share", 0) >= 35:
        candidates.append(("night", 3))
    if w["hour"] is not None and 5 <= w["hour"] <= 9:
        candidates.append(("early", 3))
    if w["longest"] and w["longest"]["seconds"] >= 5 * 3600:
        candidates.append(("marathon", 2.5))
    if voice_h >= 1 and w["messages"] / max(voice_h, 1) >= 25 or (voice_h < 1 and w["messages"] >= 200):
        candidates.append(("talker", 2.6))
    if w["active_days"] >= 0.6 * w["days_in_year"]:
        candidates.append(("loyal", 2.8))
    if w.get("weekend_share", 0) >= 45:
        candidates.append(("weekend", 2.2))
    if w["servers_count"] >= 4:
        candidates.append(("explorer", 2))
    if voice_h >= 300:
        candidates.append(("voice", 2.4))
    if not candidates:
        return "chill"
    return max(candidates, key=lambda c: c[1])[0]


def personalities(lang: str) -> dict:
    """Title, line and icon of each style of the year (personality)."""
    return {
        "night": (tr("Noctambule", "Night Owl", lang), tr("Le plus actif bien après 22 h, quand les autres dorment.", "Most active well after 10 pm, while the others sleep.", lang), "moon"),
        "early": (tr("Lève-tôt", "Early Bird", lang), tr("Déjà en ligne au petit matin.", "Already online early in the morning.", lang), "sunrise"),
        "marathon": (tr("Marathonien", "Marathoner", lang), tr("Des sessions vocales qui n’en finissent plus.", "Voice sessions that never end.", lang), "clock"),
        "talker": (tr("Bavard", "Chatterbox", lang), tr("Les messages avant tout : le clavier chauffe.", "Messages first: the keyboard is on fire.", lang), "chat"),
        "loyal": (tr("Pilier", "Pillar", lang), tr("Présent presque tous les jours de l’année.", "There almost every day of the year.", lang), "calendar_check"),
        "weekend": (tr("Guerrier du week-end", "Weekend Warrior", lang), tr("Le samedi et le dimanche, c’est sacré.", "Saturdays and Sundays are sacred.", lang), "flame"),
        "explorer": (tr("Explorateur", "Explorer", lang), tr("Actif sur de nombreux serveurs.", "Active on many servers.", lang), "compass"),
        "voice": (tr("Accro au vocal", "Voice Addict", lang), tr("Des centaines d’heures passées en vocal.", "Hundreds of hours spent in voice.", lang), "headphones"),
        "chill": (tr("Tranquille", "Easygoing", lang), tr("Une année à son rythme, sans se presser.", "A year at their own pace, no rush.", lang), "star"),
    }


# ------------------------------------------------------------------------------------------------ badge of the profile
_stored: dict[int, dict[int, tuple]] = {}   # the stored population never changes: read once


def figures(user_id: int, year: int) -> dict | None:
    """What the Wrapped badge of a profile says (events/badges.py), without computing anything: the member's year in the
    stored population, and their style once their Wrapped was opened. None before the opening, or without activity."""
    if not is_open(year):
        return None
    pop = _stored.get(year)
    if pop is None:
        rows = safe_rows("SELECT data FROM wrapped_population WHERE year = %s", (year,))
        if not rows:   # stored at the first visit of a Wrapped
            return None
        pop = _stored[year] = {int(k): tuple(v) for k, v in json.loads(rows[0][0]).items()}
    voice, messages, _days = pop.get(int(user_id), (0, 0, 0))
    if voice < ACTIVE_MIN_SECONDS and not messages:
        return None
    rows = safe_rows("SELECT data FROM wrapped_results WHERE year = %s AND user_id = %s", (year, int(user_id)))
    if rows:
        w = json.loads(rows[0][0])
        return {"voice": w["voice"], "messages": w["messages"], "days": w["active_days"], "style": personality(w)}
    return {"voice": voice, "messages": messages, "days": None, "style": None}   # the days of the population are counted more roughly
