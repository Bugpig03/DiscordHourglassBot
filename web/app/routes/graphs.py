"""Data visualization and analytics graph routes."""

from datetime import datetime, timedelta, timezone

from flask import Blueprint, jsonify, render_template

from app.formatting import get_user_timezone
from app.i18n import current_lang
from app.stats.presence import LIVE_VOICE_CACHE_SECONDS, live_voice_count
from app.pages.analytics import get_cached_graphs_data, warm_graphs_cache, window_activity

graphs_bp = Blueprint("graphs", __name__)

graphs_bp.record_once(lambda state: warm_graphs_cache(state.app))


def _visitor_lang() -> str:
    return current_lang()


@graphs_bp.route("/graphs", methods=["GET"])
def graphs():
    """Analytics page. When the data is already cached it is inlined in the page (no second request);
    otherwise the page renders immediately and the charts load from /api/graphs/data."""
    return render_template("graphs.html", initial_data=get_cached_graphs_data(_visitor_lang(), get_user_timezone(), wait=False))


@graphs_bp.route("/api/live/voice", methods=["GET"])
def api_live_voice():
    """Members in voice right now, seen by the bot (the live point of the "Members in voice" chart, polled every minute).

    Same rule as the chart: an open session counts while the bot keeps its heartbeat (every 30 s).
    """
    response = jsonify({"in_voice": live_voice_count()})
    response.headers["Cache-Control"] = f"public, max-age={LIVE_VOICE_CACHE_SECONDS}"
    return response


@graphs_bp.route("/api/live/graphs", methods=["GET"])
def api_live_graphs():
    """The live figures of the Analyses header (app/live.py): the all-time line (same as the home page) and the last
    30 days, with the 30 days before for the trends."""
    from app.live import respond
    from app.stats.totals import site_totals

    def compute() -> dict:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        cur = window_activity(now - timedelta(days=30))
        prev = window_activity(now - timedelta(days=60), now - timedelta(days=30))
        return dict(site_totals(), voice_30d_secs=cur["seconds"], in_voice_30d_sessions=cur["sessions"],
                    messages_30d=cur["messages"], members_30d=cur["members"], servers_30d=cur["servers"],
                    previous={k: prev[k] for k in ("hours", "messages", "members", "servers")})

    return respond(("graphs",), compute)


@graphs_bp.route("/api/graphs/data", methods=["GET"])
def api_graphs_data():
    """Asynchronous JSON endpoint returning analytical metrics for background loading."""
    return jsonify(get_cached_graphs_data(_visitor_lang(), get_user_timezone()))
