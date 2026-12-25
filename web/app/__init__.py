"""Flask application factory and blueprint registration."""

import mimetypes
import os
import re
from flask import Flask, render_template, request, redirect, url_for, send_from_directory
from markupsafe import Markup
from werkzeug.middleware.proxy_fix import ProxyFix
from app.config import Config
from app.database import init_app
from app.security import init_security
from app.i18n import LANGUAGES, BY_CODE, WEEKDAYS_SHORT, current_lang, normalize_lang, tr, js_catalog, format_number as i18n_format_number
from app.icons.flags import flag_svg
from app.routes.home import home_bp
from app.routes.top import top_bp
from app.routes.users import users_bp
from app.routes.user_profile import user_profile_bp
from app.routes.server_profile import server_profile_bp
from app.routes.graphs import graphs_bp
from app.routes.api import api_bp
from app.routes.hovercard import hovercard_bp
from app.routes.cards import cards_bp
from app.routes.versus import versus_bp
from app.routes.timeline import timeline_bp
from app.routes.server_manage import server_manage_bp
from app.routes.badges import badges_bp
from app.routes.customize import customize_bp
from app.routes.admin import admin_bp
from app.routes.wrapped import wrapped_bp
from app.routes.news import news_bp
from app.routes.event import event_bp
from app.admin.audience import init_tracking
from app.admin.security_log import init_security_log
from app.profile.best_records import init_best_records
from app.profile.badges import init_badge_stats
from app.events.christmas import init_christmas
from app.topgg_votes import init_topgg_votes
from app.admin.access import is_admin
from app.servers.management import invite_url as bot_invite_url, managed_servers
from app.icons.pixel import pixel_svg
from app.auth import (
    auth_bp,
    get_current_user,
    is_authenticated,
    can_view_user_sessions,
    can_view_user_presence,
    can_view_server_private_data,
)


# The bot stores Discord avatars at 1024px while the site shows them at 32-160px:
# serve a 256px variant (sharp on retina, ~16x lighter) and let the browser load off-screen images lazily.
DISCORD_AVATAR_SIZE_RE = re.compile(r"(https://cdn\.discordapp\.com/(?:avatars|icons|embed/avatars)/[^\"'\s?]+)\?size=(?:512|1024|2048|4096)")
# Only remote Discord images are lazy-loaded: local icons are tiny, cached and often above the fold
IMG_WITHOUT_LOADING_RE = re.compile(r"<img(?=[^>]*\bsrc=[\"']https://cdn\.discordapp\.com/)(?![^>]*\bloading=)")


def optimize_response_images(body: str) -> str:
    """Downsize Discord CDN avatar URLs and add native lazy-loading to <img> tags."""
    body = DISCORD_AVATAR_SIZE_RE.sub(r"\1?size=256", body)
    return IMG_WITHOUT_LOADING_RE.sub('<img loading="lazy"', body)


# Gallery pictures are WebP: not every OS mime table knows it (served as octet-stream otherwise)
mimetypes.add_type("image/webp", ".webp")


def create_app():
    """Create, configure, and return the Flask application instance."""
    app = Flask(__name__)

    # Behind the openresty reverse proxy: honour X-Forwarded-Proto so absolute URLs (og:image, og:url) use https
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=0, x_proto=1, x_host=0, x_port=0, x_prefix=0)

    # Load configuration from Config class
    app.config.from_object(Config)

    # Initialize database connection hooks with Flask request lifecycle
    init_app(app)

    # CSP with nonces, security headers, rate limiting, CSRF helpers
    init_security(app)

    # Anonymous audience measurement for the admin page (no cookie, no IP stored)
    init_tracking(app)
    init_security_log(app)
    # Best rank and best 30 days of every member, so the Ranking and Activity badges never go down
    init_best_records(app)
    init_badge_stats(app)
    init_christmas(app)
    # top.gg votes: webhook /webhooks/topgg and hourly catch-up of the vote history
    init_topgg_votes(app)

    # The tables come from database/migrations, applied before the site starts (web/migrate.py)
    # News articles (home page panel, admin "Actus"): the first articles
    from app.announcements.news import init_news
    init_news()
    # Patch notes on the official Discord server: this version's CHANGELOG entries for the bot to post
    from app.announcements.patchnotes import init_patchnotes
    init_patchnotes()

    @app.before_request
    def _open_month_totals_scope():
        """One request computes each per-month total once (charts, cumulative curves and records share it)."""
        from app.stats.progression import open_month_totals_scope
        open_month_totals_scope()

    @app.teardown_request
    def _close_month_totals_scope(exc):
        from app.stats.progression import close_month_totals_scope
        close_month_totals_scope()

    @app.before_request
    def ensure_persistent_session():
        """Ensure authenticated user sessions stay persistent for 60 days across browser restarts."""
        from flask import session
        if session.get("user"):
            session.permanent = True
            # Sessions opened before v3.25.1 never stored the Discord name of the account: once per session
            if not session.get("identity_saved"):
                from app.admin.audience import remember_identity
                user = session["user"]
                remember_identity(user.get("id"), user.get("username"), user.get("avatar"))
                session["identity_saved"] = True

    @app.after_request
    def vary_on_language(response):
        """Without a saved choice the language comes from the browser: caches must keep one copy per language."""
        if response.mimetype == "text/html":
            response.vary.add("Accept-Language")
            response.vary.add("Cookie")
        return response

    @app.after_request
    def optimize_images(response):
        """Apply avatar downsizing and lazy-loading to HTML pages and JSON API payloads."""
        if response.direct_passthrough or response.status_code != 200 or response.content_encoding:
            return response
        if response.mimetype in ("text/html", "application/json"):
            body = response.get_data(as_text=True)
            optimized = optimize_response_images(body)
            if optimized != body:
                response.set_data(optimized)
        return response

    def page_url(page: int) -> str:
        """URL of the current page with another ?page=, keeping every active filter (period, sort, search...)."""
        args = request.args.to_dict(flat=True)
        args.pop("page", None)
        if page > 1:
            args["page"] = page
        return url_for(request.endpoint, **(request.view_args or {}), **args)

    def pagination_items(current: int, total: int) -> list[int | None]:
        """Page numbers to display: first, last and a window around the current page; None marks a gap (…)."""
        if total <= 7:
            return list(range(1, total + 1))
        left, right = max(2, current - 1), min(total - 1, current + 1)
        if current <= 3:
            left, right = 2, 4
        elif current >= total - 2:
            left, right = total - 3, total - 1
        items = [1]
        if left > 2:
            items.append(None)
        items.extend(range(left, right + 1))
        if right < total - 1:
            items.append(None)
        items.append(total)
        return items

    app.jinja_env.globals['pixel_icon'] = pixel_svg  # {{ pixel_icon('mic', 18) }}: pixel-art icon

    def news_panel():
        """The news dialog of every page (articles, latest versions), in the visitor's language."""
        from app.i18n import current_lang
        from app.announcements.news import panel
        return panel(current_lang() != "fr")
    app.jinja_env.globals['news_panel'] = news_panel  # {% set np = news_panel() %}

    def bot_tag(user_id) -> Markup:
        """{{ bot_tag(user.user_id) }} after a member name: a small "BOT" tag on Discord bots and apps."""
        from app.stats.totals import is_bot_user
        if not is_bot_user(user_id):
            return Markup("")
        return Markup('<span class="bot-tag" title="{}">BOT</span>').format(tr("Bot ou application Discord", "Discord bot or app"))

    app.jinja_env.globals['bot_tag'] = bot_tag

    def owner_tag(user_id, owner_id) -> Markup:
        """{{ owner_tag(user.user_id, server_owner_id) }} after a member name: a small crown on the owner of the server."""
        try:
            if not owner_id or int(user_id) != int(owner_id):
                return Markup("")
        except (TypeError, ValueError):
            return Markup("")
        label = tr("Propriétaire du serveur", "Server owner")
        return Markup('<span class="owner-tag" data-tip="{}" aria-label="{}">{}</span>').format(label, label, pixel_svg("crown", 14))

    app.jinja_env.globals['owner_tag'] = owner_tag

    def short_date(dt) -> str:
        """{{ short_date(date) }}: '28 avr. 2024' in the visitor's language."""
        from app.i18n import day_month_year
        return day_month_year(dt.day, dt.month, dt.year) if dt else ""

    app.jinja_env.globals['short_date'] = short_date

    # Wrapped: the latest year with one, and whether it is open (links of the account menu and the profiles)
    from app.tools import wrapped as _wrapped
    app.jinja_env.globals['wrapped_year'] = max(_wrapped.OPEN_AT)
    app.jinja_env.globals['wrapped_open'] = lambda: _wrapped.is_open(max(_wrapped.OPEN_AT))
    from app.events import christmas as _christmas
    app.jinja_env.globals['christmas_visible'] = _christmas.visible
    app.jinja_env.globals['christmas_season'] = _christmas.season

    def asset_version(filename: str) -> int:
        """Cache-busting token for a static file: changes whenever the file changes on disk."""
        try:
            return int(os.path.getmtime(os.path.join(app.static_folder, filename)))
        except OSError:
            return 0

    def app_version_label() -> str:
        """Footer: "version 3.57.5 - 12/12/2026", the version that runs (config.load_app_version), same in every language."""
        from app.config import load_app_version
        ver, date = load_app_version()
        return f"version {ver} - {date}" if date else f"version {ver}"

    @app.context_processor
    def inject_i18n():
        """Inject current language, detected timezone, and translation helper into all templates."""
        from app.formatting import get_user_timezone
        lang = current_lang()
        return {
            "current_lang": lang,
            "current_language": BY_CODE[lang],
            "languages": LANGUAGES,
            "flag_svg": flag_svg,
            "tr": lambda fr, en, **kwargs: tr(fr, en, lang, **kwargs),
            "js_i18n": js_catalog(lang),
            # Activity calendar rows (Monday first): only Monday, Wednesday and Friday are labelled
            "heatmap_weekdays": [day if i in (0, 2, 4) else "" for i, day in enumerate(WEEKDAYS_SHORT[lang])],
            "user_tz": get_user_timezone(),
            "app_version": Config.APP_VERSION,
            "asset_version": asset_version,
            "page_url": page_url,
            "pagination_items": pagination_items,
            "app_version_date": Config.APP_VERSION_DATE,
            "current_user": get_current_user(),
            "is_authenticated": is_authenticated(),
            "is_admin": is_admin(),
            # Servers the visitor owns or manages (account menu): a function, only run where a template calls it
            "my_managed_servers": lambda: managed_servers((get_current_user() or {}).get("id")),
            "bot_invite_url": bot_invite_url(),
            "can_view_user_sessions": can_view_user_sessions,
            "can_view_user_presence": can_view_user_presence,
            "can_view_server_private_data": can_view_server_private_data,
            "app_version_label": app_version_label,
        }

    @app.route("/favicon.ico")
    def favicon():
        """Serve the multi-size icon at the root URL requested by Google and legacy clients."""
        return send_from_directory(
            os.path.join(app.static_folder, "icons"), "favicon.ico", mimetype="image/vnd.microsoft.icon", max_age=7 * 24 * 3600
        )

    @app.route("/set_language/<lang>")
    def set_language(lang):
        """Save the chosen language in a cookie and go back to the previous page."""
        lang = normalize_lang(lang) or "fr"
        referrer = request.referrer or "/"
        response = redirect(referrer)
        response.set_cookie("lang", lang, max_age=365 * 24 * 3600, samesite="Lax")
        return response

    @app.route("/login")
    def login_shortcut():
        """Shortcut redirect to the unified auth.login page."""
        return redirect(url_for("auth.login", **request.args))

    @app.template_filter("safe_json")
    def safe_json(value):
        """Embed a pre-serialized JSON string in a <script type="application/json"> block.

        json.dumps leaves "<", ">" and "&" as-is, so a server, channel or member name containing
        "</script>" could close the block and inject markup; escaping them keeps the JSON identical once parsed.
        """
        text = str(value or "")
        for char, escaped in (("<", r"\u003c"), (">", r"\u003e"), ("&", r"\u0026"), ("\u2028", "\\u2028"), ("\u2029", "\\u2029")):
            text = text.replace(char, escaped)
        return Markup(text)

    @app.template_filter("exact_time")
    def exact_time(seconds):
        """Voice time to the second ("1 564 h 47 min 12 s"), shown on hover of the rounded hours."""
        from app.formatting import ConvertSecondsToTime
        return ConvertSecondsToTime(seconds or 0)

    @app.template_filter("num")
    def format_number(value, decimals: int = 0):
        """Locale-aware number: '1 826,8' in French, '1,826.8' in English, '1.826,8' in German (same output as HG.fmt in JS)."""
        try:
            number = float(value or 0)
        except (ValueError, TypeError):
            return str(value)
        # Same separators as Intl.NumberFormat in the browser, for every site language
        return i18n_format_number(number, decimals)

    @app.template_filter("thousands_fr")
    def thousands_fr(value):
        """Legacy alias of `num` that keeps the number of decimals of its input (e.g. 12345.6 -> '12 345,6' / '12,345.6')."""
        if value is None or value == "":
            return ""
        val_str = str(value).strip()
        sep = "." if "." in val_str else ("," if "," in val_str else None)
        decimals = len(val_str.split(sep, 1)[1]) if sep else 0
        try:
            float(val_str.replace(",", "."))
        except ValueError:
            return str(value)
        return format_number(val_str.replace(",", "."), decimals)

    @app.template_filter("date_localized")
    def filter_date_localized(dt):
        """Format a datetime into localized date based on current language cookie and user timezone."""
        from app.formatting import format_date_localized
        lang = current_lang()
        return format_date_localized(dt, lang=lang)

    @app.template_filter("date_heure_localized")
    def filter_date_heure_localized(dt):
        """Format a datetime into localized date and time based on current language cookie and user timezone."""
        from app.formatting import format_date_heure_localized
        lang = current_lang()
        return format_date_heure_localized(dt, lang=lang)

    @app.template_filter("date_fr")
    def filter_date_fr(dt):
        """Legacy filter alias redirecting to localized date formatter."""
        from app.formatting import format_date_localized
        lang = current_lang()
        return format_date_localized(dt, lang=lang)

    @app.template_filter("date_heure_fr")
    def filter_date_heure_fr(dt):
        """Legacy filter alias redirecting to localized datetime formatter."""
        from app.formatting import format_date_heure_localized
        lang = current_lang()
        return format_date_heure_localized(dt, lang=lang)

    @app.errorhandler(404)
    def page_not_found(e):
        """Render a custom 404 error page for unmatched routes."""
        return render_template("404.html"), 404

    # Register blueprints for modular routing
    app.register_blueprint(home_bp)
    app.register_blueprint(top_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(user_profile_bp)
    app.register_blueprint(server_profile_bp)
    app.register_blueprint(graphs_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(hovercard_bp)
    app.register_blueprint(cards_bp)
    app.register_blueprint(versus_bp)
    app.register_blueprint(timeline_bp)
    app.register_blueprint(server_manage_bp)
    app.register_blueprint(badges_bp)
    app.register_blueprint(customize_bp)
    app.register_blueprint(admin_bp)
    app.register_blueprint(wrapped_bp)
    app.register_blueprint(news_bp)
    app.register_blueprint(event_bp)
    app.register_blueprint(auth_bp)

    return app