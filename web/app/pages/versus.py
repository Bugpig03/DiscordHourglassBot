"""What the Versus pages compare: members and servers found from the search, their figures side by side and the charts."""

import json

from app.database import Servers, Stats, Users
from app.formatting import ConvertSecondsToTime
from app.profile.gamification import calculate_user_badges, calculate_user_xp_and_level, member_votes
from app.i18n import label, tr
from app.profile.settings import get_profile_settings, resolve_profile_theme
from app.pages.server import load_users_from_server
from app.stats.progression import get_first_of_month_hours_sum
from app.stats.totals import get_activity_sum_last_X_days, get_global_nb_server, get_global_nb_user, get_global_rank_by_user_id_seconds, get_server_activity_sum_last_X_days, get_server_avatar_url, get_server_join_date, get_server_rank, get_total_message_by_server_id, get_total_message_by_user_id, get_total_seconds_by_server_id, get_total_seconds_by_user_id, get_user_avatar_url, get_user_count_by_server_id, get_user_join_date, get_user_rank_in_server, get_user_raw_join_date, get_user_servers_stats


def get_common_servers(user_id1: int, user_id2: int) -> list[dict]:
    """Retrieve all Discord servers where both users have recorded stats."""
    s1 = {row.server_id for row in Stats.select(Stats.server_id).where(Stats.user_id == user_id1)}
    s2 = {row.server_id for row in Stats.select(Stats.server_id).where(Stats.user_id == user_id2)}
    common_ids = s1.intersection(s2)
    if not common_ids:
        return []

    from app.servers.management import hidden_servers
    common_ids = set(common_ids) - hidden_servers()  # private servers the visitor is not a member of
    if not common_ids:
        return []
    servers = (
        Servers
        .select(Servers.server_id, Servers.servername, Servers.avatar)
        .where(Servers.server_id.in_(list(common_ids)))
        .order_by(Servers.servername.asc())
    )
    return [
        {
            "id": str(srv.server_id),
            "name": srv.servername or tr("Serveur {id}", "Server {id}", id=srv.server_id),
            "avatar": srv.avatar,
        }
        for srv in servers
    ]


def resolve_user(query: str) -> Users | None:
    """Find a user record by exact Discord ID or case-insensitive username."""
    if not query:
        return None
    s = query.strip()
    if s.isdigit():
        u = Users.get_or_none(Users.user_id == int(s))
        if u:
            return u
    u = Users.get_or_none(Users.username ** s)
    if u:
        return u
    return Users.select().where(Users.username.contains(s)).first()


def resolve_server(query: str) -> Servers | None:
    """Find a server the visitor may compare: by exact server ID or name contains query (a private server only
    for its members)."""
    from app.servers.management import can_see_server

    srv = _find_server(query)
    return srv if srv and can_see_server(srv.server_id) else None


def _find_server(query: str) -> Servers | None:
    if not query:
        return None
    s = query.strip()
    if s.isdigit():
        srv = Servers.get_or_none(Servers.server_id == int(s))
        if srv:
            return srv
    srv = Servers.get_or_none(Servers.servername ** s)
    if srv:
        return srv
    return Servers.select().where(Servers.servername.contains(s)).first()


def load_user_versus_data(user: Users, lang: str = "fr", server_id: int | None = None) -> dict:
    """Compile comprehensive profile metrics for user comparison, globally or per server."""
    uid = user.user_id
    uname = user.username or tr("Membre {id}", "Member {id}", lang, id=uid)

    if server_id:
        stat = Stats.select().where(Stats.user_id == uid, Stats.server_id == server_id).first()
        tot_sec = (stat.seconds if stat else 0) or 0
        tot_msg = (stat.messages if stat else 0) or 0
        rank = get_user_rank_in_server(uid, server_id)
        total_scope_users = get_user_count_by_server_id(server_id)
        act_30d_raw = get_activity_sum_last_X_days(uid, 30, server_id=server_id)
        act_30d = act_30d_raw.get("seconds", 0) if isinstance(act_30d_raw, dict) else (act_30d_raw or 0)
        join_date = get_user_join_date(uid, server_id=server_id, lang=lang)
        hours_curve = get_first_of_month_hours_sum(server_id=server_id, user_id=uid)
        is_server_scoped = True
    else:
        tot_sec = get_total_seconds_by_user_id(uid) or 0
        tot_msg = get_total_message_by_user_id(uid) or 0
        rank = get_global_rank_by_user_id_seconds(uid)
        total_scope_users = get_global_nb_user()
        act_30d_raw = get_activity_sum_last_X_days(uid, 30)
        act_30d = act_30d_raw.get("seconds", 0) if isinstance(act_30d_raw, dict) else (act_30d_raw or 0)
        join_date = get_user_join_date(uid, lang=lang)
        hours_curve = get_first_of_month_hours_sum(user_id=uid)
        is_server_scoped = False

    servers_stats = get_user_servers_stats(uid) or []
    stats_dict = {
        "user_id": uid,
        "username": uname,
        "total_seconds": tot_sec,
        "total_message": tot_msg,
        "rank": rank,
        "user_servers_stats": servers_stats,
        "total_time_last_30d": act_30d,
        "join_date_raw": get_user_raw_join_date(uid),
    }

    badges = calculate_user_badges(stats_dict, lang=lang)
    unlocked_badges = sum(b["tier"] for b in badges)  # tiers reached, 7 per badge
    # The prestige is the member's own, whatever the scope: all their voice, messages and votes on every server
    if server_id:
        g_sec, g_msg = get_total_seconds_by_user_id(uid) or 0, get_total_message_by_user_id(uid) or 0
    else:
        g_sec, g_msg = tot_sec, tot_msg
    xp_info = calculate_user_xp_and_level(g_sec, g_msg, member_votes(uid))

    theme = resolve_profile_theme(uid, get_profile_settings(uid))
    return {
        "type": "user",
        "id": str(uid),
        "username": uname,
        "avatar": get_user_avatar_url(uid),
        "banner": theme["banner_url"],
        # Profile customization shown on the fighter card: banner (above), color and page background color
        "accent_hex": theme["accent_hex"],
        "accent_rgb": theme["accent_rgb"],
        "background_hex": theme["background_hex"],
        "title_group": xp_info["title_group"],
        "rank": rank,
        "total_user": total_scope_users,
        "seconds": tot_sec,
        "hours": round(tot_sec / 3600, 1),
        "formatted_time": ConvertSecondsToTime(tot_sec),
        "messages": tot_msg,
        "activity_30d_seconds": act_30d,
        "activity_30d_hours": round(act_30d / 3600, 1),
        "level": xp_info["level"],
        "total_xp": xp_info["total_xp"],
        "tier_name": tr(xp_info.get("title_fr", "Membre"), xp_info.get("title_en", "Member"), lang),
        "progress_percent": xp_info["progress_percent"],
        "unlocked_badges": unlocked_badges,
        "total_badges": len(badges),
        "servers_count": len(servers_stats),
        "join_date": join_date,
        "hours_curve": hours_curve,
        "is_server_scoped": is_server_scoped,
    }


def load_server_versus_data(server: Servers, lang: str = "fr") -> dict:
    """Compile comprehensive server metrics for server comparison."""
    sid = server.server_id
    sname = server.servername or tr("Serveur {id}", "Server {id}", lang, id=sid)
    rank = get_server_rank(sid)
    tot_sec = get_total_seconds_by_server_id(sid) or 0
    tot_msg = get_total_message_by_server_id(sid) or 0
    act_30d_raw = get_server_activity_sum_last_X_days(sid, 30)
    if isinstance(act_30d_raw, dict):
        act_30d_sec = act_30d_raw.get("seconds", 0) or 0
    elif hasattr(act_30d_raw, "seconds"):
        act_30d_sec = act_30d_raw.seconds or 0
    else:
        act_30d_sec = act_30d_raw or 0

    members = load_users_from_server(sid, lang=lang) or []

    return {
        "type": "server",
        "id": str(sid),
        "name": sname,
        "avatar": get_server_avatar_url(sid),
        "rank": rank,
        "total_server": get_global_nb_server(),
        "seconds": tot_sec,
        "hours": round(tot_sec / 3600, 1),
        "formatted_time": ConvertSecondsToTime(tot_sec),
        "messages": tot_msg,
        "activity_30d_seconds": act_30d_sec,
        "activity_30d_hours": round(act_30d_sec / 3600, 1),
        "members_count": len(members),
        "join_date": get_server_join_date(sid, lang=lang),
        "hours_curve": get_first_of_month_hours_sum(server_id=sid),
    }


def _compare(key: str, label: tuple[str, str], v1, v2, higher_is_better: bool = True, is_float: bool = False, unit: str = "") -> dict:
    """One category of the duel: winner, gap, and the share of the bar each side holds.

    For a rank (lower is better) the bar is shared in proportion to 1 / rank, so the better spot holds the
    larger part; a missing rank counts as last.
    """
    numeric = isinstance(v1, (int, float)) and isinstance(v2, (int, float))
    if higher_is_better:
        a, b = (v1 or 0), (v2 or 0)
        w = "1" if a > b else "2" if b > a else "tie"
        share_a, share_b = a, b
    else:
        a = v1 if isinstance(v1, int) and v1 > 0 else None
        b = v2 if isinstance(v2, int) and v2 > 0 else None
        if a and b:
            w = "1" if a < b else "2" if b < a else "tie"
        else:
            w = "1" if a else "2" if b else "tie"
        share_a, share_b = (1 / a if a else 0), (1 / b if b else 0)
    total = share_a + share_b
    pct1 = round(share_a / total * 100, 1) if total > 0 else 50.0
    diff = abs(v1 - v2) if numeric else 0
    return {
        "key": key,
        "label_fr": label[0],
        "label_en": label[1],
        "v1": v1,
        "v2": v2,
        "diff": round(diff, 1) if is_float else diff,
        "pct1": pct1,
        "pct2": round(100.0 - pct1, 1),
        "winner": w,
        "unit": unit,
        "lower_is_better": not higher_is_better,
    }


def _scoreboard(metrics: list[dict]) -> dict:
    score1 = sum(1 for m in metrics if m["winner"] == "1")
    score2 = sum(1 for m in metrics if m["winner"] == "2")
    return {
        "metrics": metrics,
        "score1": score1,
        "score2": score2,
        "ties": len(metrics) - score1 - score2,
        "total_categories": len(metrics),
        "overall_winner": "1" if score1 > score2 else "2" if score2 > score1 else "tie",
        # Share of the categories won, for the bar under the score (a tie leaves it in the middle)
        "share1": round(score1 / (score1 + score2) * 100, 1) if score1 + score2 else 50.0,
    }


def compare_user_metrics(u1: dict, u2: dict) -> dict:
    """Evaluate metric comparisons between two users and declare category winners."""
    is_server = u1.get("is_server_scoped", False)
    metrics = [
        _compare("hours", label("Temps vocal total", "Total Voice Time"), u1["hours"], u2["hours"], is_float=True, unit="h"),
        _compare("messages", label("Volume de messages", "Message Volume"), u1["messages"], u2["messages"]),
        _compare("level", label("Prestige & Expérience", "Prestige & Experience"), u1["level"], u2["level"]),
        _compare("activity_30d", label("Activité (30 derniers jours)", "Activity (last 30 days)"), u1["activity_30d_hours"], u2["activity_30d_hours"], is_float=True, unit="h"),
        _compare("rank", label("Rang sur ce serveur", "Rank on this server") if is_server else label("Classement global", "Global Rank"), u1["rank"], u2["rank"], higher_is_better=False),
    ]
    # Badges and servers belong to the member as a whole: compared only in the all-servers duel
    if not is_server:
        metrics.append(_compare("badges", label("Paliers de badges", "Badge tiers"), u1["unlocked_badges"], u2["unlocked_badges"]))
        metrics.append(_compare("servers", label("Nombre de serveurs", "Tracked Servers"), u1["servers_count"], u2["servers_count"]))
    return _scoreboard(metrics)


def compare_server_metrics(s1: dict, s2: dict) -> dict:
    """Evaluate metric comparisons between two servers and declare category winners."""
    return _scoreboard([
        _compare("hours", label("Temps vocal total", "Total Voice Time"), s1["hours"], s2["hours"], is_float=True, unit="h"),
        _compare("messages", label("Volume de messages", "Message Volume"), s1["messages"], s2["messages"]),
        _compare("activity_30d", label("Activité (30 derniers jours)", "Activity (last 30 days)"), s1["activity_30d_hours"], s2["activity_30d_hours"], is_float=True, unit="h"),
        _compare("members", label("Membres actifs", "Active Members"), s1["members_count"], s2["members_count"]),
        _compare("rank", label("Classement global", "Global Rank"), s1["rank"], s2["rank"], higher_is_better=False),
    ])


def build_versus_chart_json(name1: str, curve1: list[dict], name2: str, curve2: list[dict]) -> str:
    """Build Chart.js datasets superimposing two curves along a shared timeline."""
    data1_points = [{"x": row["month"], "y": row["total_hours"]} for row in curve1]
    data2_points = [{"x": row["month"], "y": row["total_hours"]} for row in curve2]

    return json.dumps({
        "name1": name1,
        "data1": data1_points,
        "name2": name2,
        "data2": data2_points,
    })
