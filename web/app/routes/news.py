"""News links (articles written in the admin, app/announcements/news.py). The news are read in the dialog of every page
(partials/news_dialog.html), there is no news page:

- /news               -> the home page with the dialog open on the news list (link of the Discord posts' footer)
- /news/<slug>        -> the home page with the dialog open on that article (link of the Discord posts)
- /news/<slug>/view   -> counts a reading (called by the dialog when an article is opened)
- /news/image/<id>    -> a cover or an image of an article (stored in the database)
"""

from flask import Blueprint, Response, abort, redirect, url_for

from app.announcements import news

news_bp = Blueprint("news", __name__)


@news_bp.route("/news")
def index():
    return redirect(url_for("home.home", news=""))


@news_bp.route("/news/<slug>")
def article(slug: str):
    return redirect(url_for("home.home", news=slug))


@news_bp.route("/news/<slug>/view", methods=["POST"])
def view(slug: str):
    a = news.get_by_slug(slug)
    if a and news.is_live(a):
        news.count_view(a["id"])
    return "", 204


@news_bp.route("/news/image/<int:image_id>")
def image(image_id: int):
    found = news.image(image_id)
    if not found:
        abort(404)
    data, mime = found
    resp = Response(data, mimetype=mime)
    resp.headers["Cache-Control"] = "public, max-age=604800, immutable"
    return resp
