"""Admin access: Discord user IDs listed in ADMIN_USER_IDS. Anyone else gets a 404 (the page does not appear to exist)."""

from functools import wraps

from flask import abort

from app.auth import get_current_user
from app.config import Config


def is_admin() -> bool:
    user = get_current_user()
    return bool(user and str(user.get("id")) in Config.ADMIN_USER_IDS)


def is_game_admin() -> bool:
    """The only admin allowed to see the figures of the Christmas game (Config.GAME_ADMIN_USER_ID)."""
    user = get_current_user()
    return is_admin() and str(user.get("id")) == Config.GAME_ADMIN_USER_ID


def game_admin_required(view):
    """Goes under admin_required: another admin gets a 404, as if the address did not exist."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not is_game_admin():
            abort(404)
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        from flask import request
        from app.admin.security_log import record
        user = get_current_user()
        if not is_admin():
            record("admin_denied", "connecté" if user else "visiteur", user_id=user.get("id") if user else None)
            abort(404)
        if request.endpoint == "admin.admin_page":  # the page itself, not each data call it makes
            record("admin_access", user_id=user.get("id"))
        return view(*args, **kwargs)
    return wrapper
