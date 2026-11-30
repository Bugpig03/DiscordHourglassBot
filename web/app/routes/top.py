"""Members and servers pages (v3): one ranked, searchable list each, replacing the former directories."""

from datetime import datetime, timedelta
from flask import Blueprint, redirect, render_template, request, url_for
from peewee import fn, SQL, JOIN
from app.database import Users, Stats, Servers, VoiceSessions, MessageEvents
from app.cache import cache
from app.gamification import calculate_user_xp_and_level
from app.functions import get_bot_user_ids
from app.topgg_votes import CACHE_SECONDS as VOTES_CACHE_SECONDS, vote_counts

top_bp = Blueprint("top", __name__)

USERS_PER_PAGE = 20
SERVERS_PER_PAGE = 20

# Full rankings are recomputed at most once a minute per (period, server); search, sort and
# pagination then run in memory, so live search keystrokes and page changes cost no SQL.
RANKING_CACHE_SECONDS = 60

PERIOD_MAP = {
    "24h": 1,
    "7d": 7,
    "15d": 15,
    "1m": 30,
    "6m": 182,
    "1y": 365
}

# Rank movement (▲ / ▼ next to each row): the same ranking computed as it stood N days ago.
# A period window is shifted back by N days; the all-time totals lose the activity of the last N days.
MOVE_DAYS = {"24h": 1}
DEFAULT_MOVE_DAYS = 7

# Sort keys of each ranking, current and previous figures (the first value decides who is ranked at all)
USER_SORT_KEYS = {
    "hours": (("seconds", "messages"), ("prev_seconds", "prev_messages")),
    "messages": (("messages", "seconds"), ("prev_messages", "prev_seconds")),
    "xp": (("xp", "seconds", "messages"), ("prev_xp", "prev_seconds", "prev_messages")),
}
USER_SORT_KEYS["level"] = USER_SORT_KEYS["xp"]
# Votes for Hourglass on top.gg (in the chosen period); equal counts fall back to voice time then messages
USER_SORT_KEYS["votes"] = (("votes", "seconds", "messages"), ("prev_votes", "prev_seconds", "prev_messages"))
SERVER_SORT_KEYS = {
    "hours": (("seconds",), ("prev_seconds",)),
    "messages": (("messages",), ("prev_messages",)),
}

# Sort by arrival date (first activity seen by Hourglass): oldest first or newest first. No rank in this mode.
ARRIVAL_SORTS = {"arrival_old": False, "arrival_new": True}
# Arrival dates only move when someone new shows up: one batch query every 10 minutes is plenty
ARRIVAL_CACHE_SECONDS = 600
TRACKED_CACHE_SECONDS = 60


def without_bots(rows: list[dict]) -> list[dict]:
    """Ranking rows without the Discord bots and apps (users.is_bot)."""
    bots = get_bot_user_ids()
    return [r for r in rows if int(r["user_id"]) not in bots] if bots else rows


def _tracked_servers() -> set[int]:
    """Servers Hourglass is still on: the others (bot removed) leave the rankings unless "Not tracked" is shown."""
    def compute():
        from app.database import db
        return {int(r[0]) for r in db.execute_sql("SELECT server_id FROM servers WHERE is_bot_present").fetchall()}
    return cache.get_or_set(("tracked_servers",), TRACKED_CACHE_SECONDS, compute)


def _tracked_members(server_id: str = "all") -> set[int] | None:
    """Members still on a server Hourglass is on (on that server when one is chosen), from the bot's live member
    lists: someone who left every tracked server is "not tracked" and leaves the rankings unless shown.

    A tracked server whose member list never reached the database counts its members with stats there, so nobody
    is hidden for a missing list. None when the lists cannot be read (everybody counts as tracked).
    """
    def compute():
        from app.database import db
        try:
            if server_id == "all":
                where, args = "s.is_bot_present", ()
            else:
                where, args = "s.is_bot_present AND s.server_id = %s", (int(server_id),)
            members = {int(r[0]) for r in db.execute_sql(
                f"SELECT DISTINCT gm.user_id FROM guild_members gm JOIN servers s ON s.server_id = gm.server_id WHERE {where}",
                args).fetchall()}
            members |= {int(r[0]) for r in db.execute_sql(
                "SELECT DISTINCT st.user_id FROM stats st JOIN servers s ON s.server_id = st.server_id "
                f"LEFT JOIN guild_meta m ON m.server_id = s.server_id WHERE {where} AND m.members_synced_at IS NULL",
                args).fetchall()}
            return members
        except Exception:
            db.rollback()
            return None
    return cache.get_or_set(("tracked_members", server_id), TRACKED_CACHE_SECONDS, compute)


def _first_dates(query, key) -> dict:
    """{id: earliest date} from a (id, MIN(date)) grouped query."""
    return {getattr(row, key): row.first for row in query if row.first}


def _user_arrivals(server_id: str) -> dict:
    """First activity of every member (on one server when filtered), like "Member since" on the profile:
    the first stats row, else the first voice session, else the first message."""
    def compute():
        sources = [
            (Stats, Stats.date_creation, Stats.server_id),
            (VoiceSessions, VoiceSessions.joined_at, VoiceSessions.server_id),
            (MessageEvents, MessageEvents.created_at, MessageEvents.server_id),
        ]
        dates = {}
        for model, column, server_column in sources:
            query = model.select(model.user_id, fn.MIN(column).alias("first"))
            if server_id != "all":
                query = query.where(server_column == int(server_id))
            for user_id, first in _first_dates(query.group_by(model.user_id), "user_id").items():
                dates.setdefault(user_id, first)  # earlier sources win, as on the profile
        return dates
    return cache.get_or_set(("arrivals", "members", server_id), ARRIVAL_CACHE_SECONDS, compute)


def _server_member_counts() -> dict:
    """Members tracked on each server (the "Members" figure of the server page), refreshed every 10 minutes."""
    def compute():
        rows = (Stats.select(Stats.server_id, fn.COUNT(Stats.user_id.distinct()).alias("n")).group_by(Stats.server_id))
        return {row.server_id: int(row.n or 0) for row in rows}
    return cache.get_or_set(("server_member_counts",), ARRIVAL_CACHE_SECONDS, compute)


VOICE_NOW_CACHE_SECONDS = 20


def voice_now_by_server() -> dict:
    """{server_id: people in voice right now}, same rule as the "Members in voice" chart: an open session counts
    while the bot keeps its heartbeat (every 30 s). Refreshed every 20 seconds."""
    from app.database import db

    def compute():
        try:
            rows = db.execute_sql(
                "SELECT server_id, COUNT(DISTINCT user_id) FROM voice_sessions WHERE left_at IS NULL "
                "AND NOT COALESCE(is_legacy, FALSE) AND last_heartbeat >= NOW()::timestamp - INTERVAL '5 minutes' "
                "GROUP BY server_id").fetchall()
        except Exception:
            db.rollback()
            return {}
        return {int(sid): int(n) for sid, n in rows}
    return cache.get_or_set(("voice_now_by_server",), VOICE_NOW_CACHE_SECONDS, compute)


def sort_by_voice_now(results: list[dict]) -> list[dict]:
    """Servers with the most people in voice right now first (voice time of the period breaks ties), ranked."""
    live = voice_now_by_server()
    rows = [dict(r, voice_now=live.get(r["server_id"], 0)) for r in results]
    rows.sort(key=lambda r: (r["voice_now"], r.get("seconds") or 0), reverse=True)
    for i, row in enumerate(rows, 1):
        row["rank"], row["move"], row["is_new"] = i, 0, False
    return rows


def sort_by_members(results: list[dict]) -> list[dict]:
    """Servers with the most members first (voice time breaks ties), ranked, without movement (no history)."""
    counts = _server_member_counts()
    rows = [dict(r, members=counts.get(r["server_id"], 0)) for r in results]
    rows.sort(key=lambda r: (r["members"], r.get("seconds") or 0), reverse=True)
    for i, row in enumerate(rows, 1):
        row["rank"], row["move"], row["is_new"] = i, 0, False
    return rows


def _server_arrivals() -> dict:
    """Day Hourglass started tracking each server: first_tracked_at or its first stats row, whichever is older
    (same rule as the server page and the /server card), else its first voice session."""
    def compute():
        stats = _first_dates(
            Stats.select(Stats.server_id, fn.MIN(Stats.date_creation).alias("first")).group_by(Stats.server_id), "server_id")
        voice = _first_dates(
            VoiceSessions.select(VoiceSessions.server_id, fn.MIN(VoiceSessions.joined_at).alias("first"))
            .group_by(VoiceSessions.server_id), "server_id")
        dates = {}
        for server in Servers.select(Servers.server_id, Servers.first_tracked_at):
            known = [d for d in (server.first_tracked_at, stats.get(server.server_id)) if d]
            if not known and server.server_id in voice:
                known = [voice[server.server_id]]
            if known:
                dates[server.server_id] = min(known)
        return dates
    return cache.get_or_set(("arrivals", "servers"), ARRIVAL_CACHE_SECONDS, compute)


def _vote_counts(period: str) -> dict:
    """Votes of every member in the period, and in the same window N days earlier (rank movement)."""
    def compute():
        now = datetime.utcnow()
        days, shift = PERIOD_MAP.get(period), timedelta(days=move_days(period))
        start = now - timedelta(days=days) if days else None
        return vote_counts(start, start - shift if start else None, now - shift)
    # Short cache like the profile: a new vote reaches one worker only (webhook)
    return cache.get_or_set(("votes", period), VOTES_CACHE_SECONDS, compute)


def with_votes(results: list[dict], period: str) -> list[dict]:
    """Copies of the rows with their "votes" and "prev_votes" (the cached rows are shared between requests)."""
    counts = _vote_counts(period)
    return [{**r, "votes": counts.get(int(r["user_id"]), (0, 0))[0], "prev_votes": counts.get(int(r["user_id"]), (0, 0))[1]}
            for r in results]


def sort_by_arrival(results: list[dict], arrivals: dict, key: str, newest_first: bool) -> list[dict]:
    """Copies of the rows with their "arrival" date, oldest (or newest) first; unknown dates go last either way."""
    rows = [{**r, "arrival": arrivals.get(int(r[key]))} for r in results]
    dated = sorted((r for r in rows if r["arrival"]), key=lambda r: r["arrival"], reverse=newest_first)
    return dated + [r for r in rows if not r["arrival"]]


def move_days(period: str) -> int:
    return MOVE_DAYS.get(period, DEFAULT_MOVE_DAYS)


def _activity_maps(group_by: str, start: datetime, end: datetime | None, server_id: str = "all") -> tuple[dict, dict]:
    """Voice seconds and messages per user or server (group_by "user_id" / "server_id") between start and end."""
    v_key, m_key = getattr(VoiceSessions, group_by), getattr(MessageEvents, group_by)
    voice_q = VoiceSessions.select(v_key, fn.COALESCE(fn.SUM(VoiceSessions.duration_seconds), 0).alias("sec")).where(VoiceSessions.joined_at >= start)
    msg_q = MessageEvents.select(m_key, fn.COALESCE(fn.SUM(MessageEvents.count), 0).alias("msg")).where(MessageEvents.created_at >= start)
    if end is not None:
        voice_q = voice_q.where(VoiceSessions.joined_at < end)
        msg_q = msg_q.where(MessageEvents.created_at < end)
    if server_id != "all":
        voice_q = voice_q.where(VoiceSessions.server_id == int(server_id))
        msg_q = msg_q.where(MessageEvents.server_id == int(server_id))
    voice = {getattr(r, group_by): int(r.sec or 0) for r in voice_q.group_by(v_key)}
    msgs = {getattr(r, group_by): int(r.msg or 0) for r in msg_q.group_by(m_key)}
    return voice, msgs


def _add_previous(results: list[dict], key: str, period: str, server_id: str = "all") -> None:
    """Fill prev_seconds / prev_messages: the figures of each row move_days() ago."""
    search_day = PERIOD_MAP.get(period)
    shift = move_days(period)
    now = datetime.utcnow()
    group_by = "user_id" if key == "user_id" else "server_id"
    if search_day:
        voice, msgs = _activity_maps(group_by, now - timedelta(days=search_day + shift), now - timedelta(days=shift), server_id)
        for r in results:
            rid = int(r[key])
            r["prev_seconds"], r["prev_messages"] = voice.get(rid, 0), msgs.get(rid, 0)
    else:
        voice, msgs = _activity_maps(group_by, now - timedelta(days=shift), None, server_id)
        for r in results:
            rid = int(r[key])
            r["prev_seconds"] = max(0, (r["seconds"] or 0) - voice.get(rid, 0))
            r["prev_messages"] = max(0, (r["messages"] or 0) - msgs.get(rid, 0))


def rank_with_moves(results: list[dict], sort_keys: tuple) -> list[dict]:
    """Copies of the rows sorted by the current figures, with rank, move (places gained) and is_new.

    The cached rows are shared between requests, so they are never modified here.
    """
    cur_keys, prev_keys = sort_keys
    rows = sorted((dict(r) for r in results), key=lambda r: tuple(r.get(k) or 0 for k in cur_keys), reverse=True)
    prev_order = sorted(
        (r for r in rows if (r.get(prev_keys[0]) or 0) > 0),
        key=lambda r: tuple(r.get(k) or 0 for k in prev_keys), reverse=True,
    )
    prev_rank = {id(r): i for i, r in enumerate(prev_order, 1)}
    for i, r in enumerate(rows, 1):
        r["rank"] = i
        r["move"], r["is_new"] = 0, False
        if (r.get(cur_keys[0]) or 0) <= 0:
            continue
        if id(r) in prev_rank:
            r["move"] = prev_rank[id(r)] - i
        else:
            r["is_new"] = True
    return rows


@top_bp.route("/members", methods=["GET"])
def top_users():
    """Members page: ranking by voice/messages/XP/top.gg votes, A–Z or arrival date, with search, period and server filters."""
    from app.server_admin import hidden_servers

    users, total_pages = load_users()
    hidden = hidden_servers()
    show_gone = request.args.get("gone") == "1"
    servers = [s for s in Servers.select().order_by(Servers.servername) if int(s.server_id) not in hidden
               and (show_gone or s.is_bot_present is not False or str(s.server_id) == request.args.get("server_id"))]
    selected_server = None
    server_id = request.args.get("server_id", "all")
    if server_id and server_id != "all":
        try:
            selected_server = next((s for s in servers if str(s.server_id) == str(server_id)), None)
        except Exception:
            selected_server = None

    return render_template(
        "top_users.html",
        users=users,
        servers=servers,
        total_pages=total_pages,
        selected_server=selected_server,
        show_bots=request.args.get("bots") == "1",
        show_gone=show_gone,
    )


@top_bp.route("/servers", methods=["GET"])
def top_servers():
    """Servers page: ranking by voice/messages, A–Z or arrival date, with search and period filters."""
    servers, total_pages = load_servers()
    return render_template("top_servers.html", servers=servers, total_pages=total_pages, show_gone=request.args.get("gone") == "1")


@top_bp.route("/top", methods=["GET"])
@top_bp.route("/top/users", methods=["GET"])
def legacy_top_users():
    """Former leaderboard URL: permanent redirect keeping every filter."""
    return redirect(url_for("top.top_users", **request.args.to_dict()), code=301)


@top_bp.route("/top/servers", methods=["GET"])
def legacy_top_servers():
    """Former leaderboard URL: permanent redirect keeping every filter."""
    return redirect(url_for("top.top_servers", **request.args.to_dict()), code=301)


def _compute_user_ranking(period: str, server_id: str) -> list[dict]:
    """Every member with voice time, messages and XP for a period / server (cached by load_users)."""
    search_day = PERIOD_MAP.get(period)

    # Every known user (members without tracked activity rank last with 0)
    query = (
        Users
        .select(Users.user_id, Users.username, Users.avatar)
        .join(Stats, JOIN.LEFT_OUTER, on=(Users.user_id == Stats.user_id))
    )

    if server_id != "all":
        query = query.where(Stats.server_id == int(server_id))

    query = query.group_by(Users.user_id)

    # Fast batch aggregation when a period filter is requested
    if search_day:
        now = datetime.utcnow()
        since_days = now - timedelta(days=search_day)

        voice_q = (
            VoiceSessions
            .select(
                VoiceSessions.user_id,
                fn.COALESCE(fn.SUM(VoiceSessions.duration_seconds), 0).alias("delta_sec")
            )
            .where(VoiceSessions.joined_at >= since_days)
        )
        if server_id != "all":
            voice_q = voice_q.where(VoiceSessions.server_id == int(server_id))
        voice_map = {row.user_id: int(row.delta_sec or 0) for row in voice_q.group_by(VoiceSessions.user_id)}

        msg_q = (
            MessageEvents
            .select(
                MessageEvents.user_id,
                fn.COALESCE(fn.SUM(MessageEvents.count), 0).alias("delta_msg")
            )
            .where(MessageEvents.created_at >= since_days)
        )
        if server_id != "all":
            msg_q = msg_q.where(MessageEvents.server_id == int(server_id))
        msg_map = {row.user_id: int(row.delta_msg or 0) for row in msg_q.group_by(MessageEvents.user_id)}

        # Add active voice sessions in real time
        try:
            active_q = (
                VoiceSessions
                .select(
                    VoiceSessions.user_id,
                    fn.COALESCE(fn.SUM(SQL("GREATEST(0, EXTRACT(EPOCH FROM (NOW() - joined_at))::INT)")), 0).alias("active_sec")
                )
                .where(VoiceSessions.left_at.is_null(True))
            )
            if server_id != "all":
                active_q = active_q.where(VoiceSessions.server_id == int(server_id))
            for row in active_q.group_by(VoiceSessions.user_id):
                voice_map[row.user_id] = voice_map.get(row.user_id, 0) + int(row.active_sec or 0)
        except Exception:
            pass

        results = []
        for user in query:
            u_sec = voice_map.get(user.user_id, 0)
            u_msg = msg_map.get(user.user_id, 0)
            results.append({
                "user_id": str(user.user_id),
                "username": user.username,
                "avatar_url": user.avatar,
                "seconds": u_sec,
                "messages": u_msg
            })
    else:
        # All-time stats queried in bulk
        curr_cond = (Stats.server_id == int(server_id)) if server_id != "all" else None
        curr_query = (
            Stats
            .select(
                Stats.user_id,
                fn.SUM(Stats.seconds).alias("curr_sec"),
                fn.SUM(Stats.messages).alias("curr_msg")
            )
        )
        if curr_cond is not None:
            curr_query = curr_query.where(curr_cond)
        curr_data = curr_query.group_by(Stats.user_id)
        curr_map = {row.user_id: (row.curr_sec or 0, row.curr_msg or 0) for row in curr_data}

        results = [
            {
                "user_id": str(user.user_id),
                "username": user.username,
                "avatar_url": user.avatar,
                "seconds": curr_map.get(user.user_id, (0, 0))[0],
                "messages": curr_map.get(user.user_id, (0, 0))[1]
            }
            for user in query
        ]

    # The prestige is the member's own, whatever the filters: all their voice, messages and votes, on every
    # server since the start (the period and server filters only choose who is listed and the other figures)
    _add_previous(results, "user_id", period, server_id)
    prestige = _prestige_map()
    for r in results:
        xp, level, prev_xp = prestige.get(int(r["user_id"]), (0, 1, 0))
        r["xp"], r["level"], r["prev_xp"] = xp, level, prev_xp

    return results


PRESTIGE_CACHE_SECONDS = 60


def _prestige_map() -> dict:
    """{user_id: (prestige XP, prestige, prestige XP move_days ago)} of every member: all servers, all time, all votes."""
    def compute():
        from app.database import db
        from app.topgg_votes import vote_counts, vote_totals

        totals = {int(uid): (int(sec or 0), int(msg or 0)) for uid, sec, msg in
                  db.execute_sql("SELECT user_id, SUM(seconds), SUM(messages) FROM stats GROUP BY user_id").fetchall()}
        votes = vote_totals()
        # What was earned over the last move_days: removed to get the prestige XP back then (rank movement)
        now = datetime.utcnow()
        since = now - timedelta(days=move_days("all"))
        recent_voice, recent_msgs = _activity_maps("user_id", since, None, "all")
        recent_votes = vote_counts(since, None, now)
        out = {}
        for uid in set(totals) | set(votes):
            sec, msg = totals.get(uid, (0, 0))
            info = calculate_user_xp_and_level(sec, msg, votes.get(uid, 0))
            prev = calculate_user_xp_and_level(max(0, sec - recent_voice.get(uid, 0)), max(0, msg - recent_msgs.get(uid, 0)),
                                               max(0, votes.get(uid, 0) - recent_votes.get(uid, (0, 0))[0]))
            out[uid] = (info["total_xp"], info["level"], prev["total_xp"])
        return out

    return cache.get_or_set(("prestige_map",), PRESTIGE_CACHE_SECONDS, compute)


def load_users() -> tuple[list[dict], int]:
    """Load, filter, rank, and paginate users based on query parameters."""
    period = request.args.get("period", "all")
    sort_by = request.args.get("sort_by", "hours")
    server_id = request.args.get("server_id", "all")
    if not str(server_id).isdigit():
        server_id = "all"
    if server_id != "all":
        from app.server_admin import can_see_server
        if not can_see_server(server_id):
            server_id = "all"  # private server, visitor not a member: no ranking on it
    if period not in PERIOD_MAP:
        period = "all"
    page = request.args.get("page", 1, type=int)
    search_query = request.args.get("q", "").strip()

    results = cache.get_or_set(
        ("members", period, server_id), RANKING_CACHE_SECONDS, lambda: _compute_user_ranking(period, server_id)
    )
    # Discord bots and apps are left out unless the "Show bots" filter is on (?bots=1): the ranks are then
    # those of the real members only
    if request.args.get("bots") != "1":
        results = without_bots(results)
    # Members who left every server Hourglass is on (or the chosen server) are left out unless "Not tracked" is
    # shown (?gone=1): the ranks are those of the people still there
    if request.args.get("gone") != "1":
        tracked = _tracked_members(server_id)
        if tracked is not None:
            results = [r for r in results if int(r["user_id"]) in tracked]
    # Rank the whole list first, so a search still shows each member's real rank and movement
    if sort_by == "name":
        results = sorted(results, key=lambda x: (x["username"] or "").lower())
    elif sort_by in ARRIVAL_SORTS:
        results = sort_by_arrival(results, _user_arrivals(server_id), "user_id", ARRIVAL_SORTS[sort_by])
    elif sort_by == "votes":
        results = rank_with_moves(with_votes(results, period), USER_SORT_KEYS["votes"])
    else:
        results = rank_with_moves(results, USER_SORT_KEYS.get(sort_by, USER_SORT_KEYS["hours"]))
    if search_query:
        needle = search_query.lower()
        results = [r for r in results if needle in (r["username"] or "").lower()]

    # Compute pagination
    total_items = len(results)
    total_pages = max(1, (total_items + USERS_PER_PAGE - 1) // USERS_PER_PAGE)
    page = max(1, min(page, total_pages))

    paginated_results = results[(page - 1) * USERS_PER_PAGE: page * USERS_PER_PAGE]
    return paginated_results, total_pages


def _compute_server_ranking(period: str) -> list[dict]:
    """Every server with voice time and messages for a period (cached by load_servers)."""
    search_day = PERIOD_MAP.get(period)

    # Every known server, including those the bot has left (flagged in the list)
    query = (
        Servers
        .select(Servers.server_id, Servers.servername, Servers.avatar, Servers.is_bot_present)
        .join(Stats, JOIN.LEFT_OUTER, on=(Servers.server_id == Stats.server_id))
        .group_by(Servers.server_id)
    )

    if search_day:
        now = datetime.utcnow()
        since_days = now - timedelta(days=search_day)

        voice_q = (
            VoiceSessions
            .select(
                VoiceSessions.server_id,
                fn.COALESCE(fn.SUM(VoiceSessions.duration_seconds), 0).alias("delta_sec")
            )
            .where(VoiceSessions.joined_at >= since_days)
            .group_by(VoiceSessions.server_id)
        )
        voice_map = {row.server_id: int(row.delta_sec or 0) for row in voice_q}

        msg_q = (
            MessageEvents
            .select(
                MessageEvents.server_id,
                fn.COALESCE(fn.SUM(MessageEvents.count), 0).alias("delta_msg")
            )
            .where(MessageEvents.created_at >= since_days)
            .group_by(MessageEvents.server_id)
        )
        msg_map = {row.server_id: int(row.delta_msg or 0) for row in msg_q}

        # Add active voice sessions in real time
        try:
            active_q = (
                VoiceSessions
                .select(
                    VoiceSessions.server_id,
                    fn.COALESCE(fn.SUM(SQL("GREATEST(0, EXTRACT(EPOCH FROM (NOW() - joined_at))::INT)")), 0).alias("active_sec")
                )
                .where(VoiceSessions.left_at.is_null(True))
                .group_by(VoiceSessions.server_id)
            )
            for row in active_q:
                voice_map[row.server_id] = voice_map.get(row.server_id, 0) + int(row.active_sec or 0)
        except Exception:
            pass

        results = []
        for server in query:
            s_sec = voice_map.get(server.server_id, 0)
            s_msg = msg_map.get(server.server_id, 0)
            results.append({
                "server_id": server.server_id,
                "servername": server.servername,
                "avatar_url": server.avatar,
                "is_bot_present": server.is_bot_present,
                "seconds": s_sec,
                "messages": s_msg
            })
    else:
        curr_data = (
            Stats
            .select(
                Stats.server_id,
                fn.SUM(Stats.seconds).alias("curr_sec"),
                fn.SUM(Stats.messages).alias("curr_msg")
            )
            .group_by(Stats.server_id)
        )
        curr_map = {row.server_id: (row.curr_sec or 0, row.curr_msg or 0) for row in curr_data}

        results = [
            {
                "server_id": server.server_id,
                "servername": server.servername,
                "avatar_url": server.avatar,
                "is_bot_present": server.is_bot_present,
                "seconds": curr_map.get(server.server_id, (0, 0))[0],
                "messages": curr_map.get(server.server_id, (0, 0))[1]
            }
            for server in query
        ]

    _add_previous(results, "server_id", period)
    return results


def load_servers() -> tuple[list[dict], int]:
    """Load, filter, rank, and paginate servers based on query parameters."""
    period = request.args.get("period", "all")
    sort_by = request.args.get("sort_by", "hours")
    if period not in PERIOD_MAP:
        period = "all"
    page = request.args.get("page", 1, type=int)
    search_query = request.args.get("q", "").strip()

    from app.server_admin import hidden_servers

    results = cache.get_or_set(("servers", period), RANKING_CACHE_SECONDS, lambda: _compute_server_ranking(period))
    # Private servers the visitor may not see: listed with a padlock and their totals in the all-time list only;
    # left out of the period rankings, the "most members" and the "in voice now" sorts (details of the server)
    # Servers Hourglass was removed from are left out unless "Not tracked" is shown (?gone=1)
    if request.args.get("gone") != "1":
        tracked = _tracked_servers()
        results = [r for r in results if int(r["server_id"]) in tracked]
    hidden = hidden_servers()
    if hidden and (period != "all" or sort_by in ("members", "voice_now")):
        results = [r for r in results if int(r["server_id"]) not in hidden]
    # Rank the whole list first, so a search still shows each server's real rank and movement
    if sort_by == "name":
        results = sorted(results, key=lambda x: (x["servername"] or "").lower())
    elif sort_by in ARRIVAL_SORTS:
        results = sort_by_arrival(results, _server_arrivals(), "server_id", ARRIVAL_SORTS[sort_by])
    elif sort_by == "members":
        results = sort_by_members(results)
    elif sort_by == "voice_now":
        results = sort_by_voice_now(results)
    else:
        results = rank_with_moves(results, SERVER_SORT_KEYS.get(sort_by, SERVER_SORT_KEYS["hours"]))
    if hidden:
        results = [dict(r, locked=True, move=0, is_new=False) if int(r["server_id"]) in hidden else r for r in results]
    if search_query:
        needle = search_query.lower()
        results = [r for r in results if needle in (r["servername"] or "").lower()]

    # Compute pagination
    total_items = len(results)
    total_pages = max(1, (total_items + SERVERS_PER_PAGE - 1) // SERVERS_PER_PAGE)
    page = max(1, min(page, total_pages))

    paginated_results = results[(page - 1) * SERVERS_PER_PAGE: page * SERVERS_PER_PAGE]
    return paginated_results, total_pages
