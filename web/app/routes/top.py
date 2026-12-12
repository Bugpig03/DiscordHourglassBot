"""Members and servers pages (v3): one ranked, searchable list each, replacing the former directories."""

from flask import Blueprint, redirect, render_template, request, url_for

from app.cache import cache
from app.database import Servers
from app.stats.rankings import (
    ARRIVAL_SORTS,
    PERIOD_MAP,
    RANKING_CACHE_SECONDS,
    SERVER_SORT_KEYS,
    USER_SORT_KEYS,
    compute_server_ranking,
    compute_user_ranking,
    rank_with_moves,
    server_arrivals,
    sort_by_arrival,
    sort_by_members,
    sort_by_voice_now,
    tracked_members,
    tracked_servers,
    user_arrivals,
    with_votes,
    without_bots,
)

top_bp = Blueprint("top", __name__)

USERS_PER_PAGE = 20
SERVERS_PER_PAGE = 20


@top_bp.route("/members", methods=["GET"])
def top_users():
    """Members page: ranking by voice/messages/XP/top.gg votes, A–Z or arrival date, with search, period and server filters."""
    from app.servers.management import hidden_servers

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


def load_users() -> tuple[list[dict], int]:
    """Load, filter, rank, and paginate users based on query parameters."""
    period = request.args.get("period", "all")
    sort_by = request.args.get("sort_by", "hours")
    server_id = request.args.get("server_id", "all")
    if not str(server_id).isdigit():
        server_id = "all"
    if server_id != "all":
        from app.servers.management import can_see_server
        if not can_see_server(server_id):
            server_id = "all"  # private server, visitor not a member: no ranking on it
    if period not in PERIOD_MAP:
        period = "all"
    page = request.args.get("page", 1, type=int)
    search_query = request.args.get("q", "").strip()

    results = cache.get_or_set(
        ("members", period, server_id), RANKING_CACHE_SECONDS, lambda: compute_user_ranking(period, server_id)
    )
    # Discord bots and apps are left out unless the "Show bots" filter is on (?bots=1): the ranks are then
    # those of the real members only
    if request.args.get("bots") != "1":
        results = without_bots(results)
    # Members who left every server Hourglass is on (or the chosen server) are left out unless "Not tracked" is
    # shown (?gone=1): the ranks are those of the people still there
    if request.args.get("gone") != "1":
        tracked = tracked_members(server_id)
        if tracked is not None:
            results = [r for r in results if int(r["user_id"]) in tracked]
    # Rank the whole list first, so a search still shows each member's real rank and movement
    if sort_by == "name":
        results = sorted(results, key=lambda x: (x["username"] or "").lower())
    elif sort_by in ARRIVAL_SORTS:
        results = sort_by_arrival(results, user_arrivals(server_id), "user_id", ARRIVAL_SORTS[sort_by])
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


def load_servers() -> tuple[list[dict], int]:
    """Load, filter, rank, and paginate servers based on query parameters."""
    period = request.args.get("period", "all")
    sort_by = request.args.get("sort_by", "hours")
    if period not in PERIOD_MAP:
        period = "all"
    page = request.args.get("page", 1, type=int)
    search_query = request.args.get("q", "").strip()

    from app.servers.management import hidden_servers

    results = cache.get_or_set(("servers", period), RANKING_CACHE_SECONDS, lambda: compute_server_ranking(period))
    # Private servers the visitor may not see: listed with a padlock and their totals in the all-time list only;
    # left out of the period rankings, the "most members" and the "in voice now" sorts (details of the server)
    # Servers Hourglass was removed from are left out unless "Not tracked" is shown (?gone=1)
    if request.args.get("gone") != "1":
        tracked = tracked_servers()
        results = [r for r in results if int(r["server_id"]) in tracked]
    hidden = hidden_servers()
    if hidden and (period != "all" or sort_by in ("members", "voice_now")):
        results = [r for r in results if int(r["server_id"]) not in hidden]
    # Rank the whole list first, so a search still shows each server's real rank and movement
    if sort_by == "name":
        results = sorted(results, key=lambda x: (x["servername"] or "").lower())
    elif sort_by in ARRIVAL_SORTS:
        results = sort_by_arrival(results, server_arrivals(), "server_id", ARRIVAL_SORTS[sort_by])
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
