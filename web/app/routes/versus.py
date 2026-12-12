"""Versus (Duel) comparison routes for users and servers."""

from flask import Blueprint, render_template, request
from peewee import fn

from app.database import Servers, Stats, Users
from app.i18n import current_lang, tr
from app.pages.versus import (
    build_versus_chart_json,
    compare_server_metrics,
    compare_user_metrics,
    get_common_servers,
    load_server_versus_data,
    load_user_versus_data,
    resolve_server,
    resolve_user,
)

versus_bp = Blueprint("versus", __name__)


@versus_bp.route("/versus", methods=["GET"])
def versus():
    """Render the Head-to-Head Versus page comparing either two users or two servers."""
    lang = current_lang()

    tab = request.args.get("tab", "users").strip().lower()
    if tab not in ("users", "servers"):
        tab = "users"

    all_users = [
        row.username for row in (
            Users.select(Users.username)
            .where(Users.username.is_null(False))
            .order_by(Users.username.asc())
            .limit(300)
        )
    ]
    from app.servers.management import hidden_servers
    hidden = hidden_servers()
    all_servers = [
        {"id": str(row.server_id), "name": row.servername or tr("Serveur {id}", "Server {id}", id=row.server_id)}
        for row in Servers.select().order_by(Servers.servername.asc()) if int(row.server_id) not in hidden
    ]

    if tab == "users":
        return render_users_versus(lang, all_users, all_servers)
    else:
        return render_servers_versus(lang, all_users, all_servers)


def render_users_versus(lang: str, all_users: list[str], all_servers: list[dict]):
    """Handle User vs User comparison with optional common-server scoping."""
    u1_query = request.args.get("u1", "").strip()
    u2_query = request.args.get("u2", "").strip()
    srv_query = request.args.get("srv", "").strip()

    top_two = list(
        Stats.select(Stats.user_id, fn.SUM(Stats.seconds).alias("tot"))
        .group_by(Stats.user_id)
        .order_by(fn.SUM(Stats.seconds).desc())
        .limit(2)
    )

    user1 = resolve_user(u1_query) if u1_query else (Users.get_or_none(Users.user_id == top_two[0].user_id) if top_two else None)

    if user1 and not u2_query:
        if top_two:
            if str(top_two[0].user_id) != str(user1.user_id):
                user2 = Users.get_or_none(Users.user_id == top_two[0].user_id)
            elif len(top_two) > 1:
                user2 = Users.get_or_none(Users.user_id == top_two[1].user_id)
            else:
                user2 = None
        else:
            user2 = None
    else:
        user2 = resolve_user(u2_query) if u2_query else None

    # Detect common servers between user1 and user2
    common_servers = []
    selected_server_obj = None
    selected_server_id = None

    if user1 and user2 and user1.user_id != user2.user_id:
        common_servers = get_common_servers(user1.user_id, user2.user_id)
        if srv_query:
            for cs in common_servers:
                if cs["id"] == srv_query:
                    selected_server_obj = cs
                    selected_server_id = int(cs["id"])
                    break

    data1 = load_user_versus_data(user1, lang, server_id=selected_server_id) if user1 else None
    data2 = load_user_versus_data(user2, lang, server_id=selected_server_id) if user2 else None

    comparison = None
    chart_json = "{}"
    if data1 and data2:
        comparison = compare_user_metrics(data1, data2)
        chart_json = build_versus_chart_json(
            data1["username"], data1["hours_curve"],
            data2["username"], data2["hours_curve"]
        )

    return render_template(
        "versus.html",
        tab="users",
        entity1=data1,
        entity2=data2,
        comparison=comparison,
        chart_json=chart_json,
        u1_val=(user1.username or str(user1.user_id)) if user1 else u1_query,
        u2_val=(user2.username or str(user2.user_id)) if user2 else u2_query,
        s1_val="",
        s2_val="",
        common_servers=common_servers,
        selected_server=selected_server_obj,
        srv_val=selected_server_obj["id"] if selected_server_obj else "",
        all_users=all_users,
        all_servers=all_servers,
    )


def render_servers_versus(lang: str, all_users: list[str], all_servers: list[dict]):
    """Handle Server vs Server comparison."""
    s1_query = request.args.get("s1", "").strip()
    s2_query = request.args.get("s2", "").strip()

    from app.servers.management import hidden_servers
    hidden = hidden_servers()
    top_two = [row for row in
               Stats.select(Stats.server_id, fn.SUM(Stats.seconds).alias("tot"))
               .group_by(Stats.server_id)
               .order_by(fn.SUM(Stats.seconds).desc())
               .limit(2 + len(hidden))
               if int(row.server_id) not in hidden][:2]

    server1 = resolve_server(s1_query) if s1_query else (Servers.get_or_none(Servers.server_id == top_two[0].server_id) if top_two else None)

    if server1 and not s2_query:
        if top_two:
            if str(top_two[0].server_id) != str(server1.server_id):
                server2 = Servers.get_or_none(Servers.server_id == top_two[0].server_id)
            elif len(top_two) > 1:
                server2 = Servers.get_or_none(Servers.server_id == top_two[1].server_id)
            else:
                server2 = None
        else:
            server2 = None
    else:
        server2 = resolve_server(s2_query) if s2_query else None

    data1 = load_server_versus_data(server1, lang) if server1 else None
    data2 = load_server_versus_data(server2, lang) if server2 else None

    comparison = None
    chart_json = "{}"
    if data1 and data2:
        comparison = compare_server_metrics(data1, data2)
        chart_json = build_versus_chart_json(
            data1["name"], data1["hours_curve"],
            data2["name"], data2["hours_curve"]
        )

    return render_template(
        "versus.html",
        tab="servers",
        entity1=data1,
        entity2=data2,
        comparison=comparison,
        chart_json=chart_json,
        u1_val="",
        u2_val="",
        s1_val=(server1.servername or str(server1.server_id)) if server1 else s1_query,
        s2_val=(server2.servername or str(server2.server_id)) if server2 else s2_query,
        common_servers=[],
        selected_server=None,
        srv_val="",
        all_users=all_users,
        all_servers=all_servers,
    )
