"""Profile customization page (owner only): color, banner and background color, favorite server, showcase, records and layout."""

from flask import Blueprint, abort, redirect, render_template, request, url_for

from app.auth import get_current_user
from app.events.badges import event_badges
from app.database import Users
from app.profile.gamification import calculate_user_xp_and_level, calculate_user_badges, member_votes
from app.profile.records import (
    MAX_FEATURED_BADGES,
    MAX_PINNED_RECORDS,
    RECORD_CATALOG,
    auto_record_order,
)
from app.profile.gallery import BANNER_GROUPS, gallery, owned_banners
from app.pages.profile import load_profile_extras, load_user_charts_data, load_user_profile_stats
from app.profile.settings import (
    BACKGROUND_COLORS,
    BACKGROUND_HEX,
    DISCORD_ACCENT,
    HIDEABLE_BLOCKS,
    PALETTE,
    PALETTE_HEX,
    discord_accent_hex,
    get_profile_settings,
    resolve_layout,
    resolve_profile_theme,
    save_profile_settings,
)
from app.security import valid_csrf
from app.admin.security_log import record as security_event
from app.i18n import current_lang, tr

customize_bp = Blueprint("customize", __name__)


@customize_bp.route("/me/profile", methods=["GET", "POST"])
def customize_profile():
    user = get_current_user()
    if not user:
        return redirect(url_for("auth.login", next=request.path))
    user_id = int(user["id"])
    member = Users.get_or_none(Users.user_id == user_id)
    settings = get_profile_settings(user_id)
    lang = current_lang()
    stats = load_user_profile_stats(user_id, member.username or user["username"], can_view_presence=False) if member else None
    servers = stats["user_servers_stats"] if stats else []
    badges = (calculate_user_badges(stats, lang=lang) + event_badges(user_id, lang)) if stats else []

    if request.method == "POST":
        if not valid_csrf(request.form.get("csrf_token")):
            security_event("csrf_fail", "personnalisation du profil", user_id=user_id)
            abort(400)
        if not member:
            return redirect(url_for("customize.customize_profile"))
        values = _validated_form(settings, servers, badges, owned_banners(user_id))
        saved = save_profile_settings(user_id, values)
        return redirect(url_for("customize.customize_profile", saved=1 if saved else 0))

    xp = calculate_user_xp_and_level(stats["total_seconds"], stats["total_message"], member_votes(user_id)) if stats else None
    records = {}
    if stats:
        charts = load_user_charts_data(user_id, servers, lang=lang)
        records = load_profile_extras(user_id, stats, charts, lang)["records"]
    favorite_server = next((s for s in servers if s["server_id"] == settings["favorite_server_id"]), None)
    theme = resolve_profile_theme(user_id, settings)
    label = (lambda fr, en: tr(fr, en, lang))
    palette = [{"key": k, "hex": h, "label": label(fr, en)} for k, h, fr, en in PALETTE]
    background_colors = [{"key": k, "hex": h, "label": label(fr, en)} for k, h, fr, en in BACKGROUND_COLORS]
    banner_gallery = gallery(owned_banners(user_id), lang)
    banner_groups = [{"key": k, "label": tr(fr, en, lang, y=k[-4:]), "count": n} for k, (fr, en) in BANNER_GROUPS.items()
                     if (n := sum(1 for b in banner_gallery if b["group"] == k))]
    # Highest tiers first: the badges worth showing off fill the empty slots and lead the picker
    unlocked_badges = sorted((b for b in badges if b["unlocked"]), key=lambda b: b["tier"], reverse=True)
    unlocked_ids = {b["id"] for b in unlocked_badges}
    badge_groups = [(title, group) for title, group in (
        (label("Général", "General"), [b for b in unlocked_badges if not b.get("event")]),
        (label("Événements", "Events"), [b for b in badges if b.get("event")]),
    ) if group]
    # Names shown next to each setting ("current choice")
    current_accent = next((c["label"] for c in palette if c["key"] == theme["accent_key"]), label("Couleur Discord", "Discord color"))
    current_banner = (next((b["label"] for b in banner_gallery if b["key"] == theme["banner_image"]), "")
                      if theme["banner_mode"] == "image" else label("Aucune", "None"))
    current_background = next((c["label"] for c in background_colors if c["key"] == theme["background_color"]), label("Aucun", "None"))
    return render_template(
        "customize_profile.html",
        member=member,
        settings=settings,
        theme=theme,
        palette=palette,
        current_accent=current_accent,
        current_banner=current_banner,
        current_background=current_background,
        discord_accent=discord_accent_hex(settings),
        banner_gallery=banner_gallery,
        banner_groups=banner_groups,
        background_colors=background_colors,
        servers=servers,
        favorite_server=favorite_server,
        xp=xp,
        badges=unlocked_badges,
        badge_groups=badge_groups,
        # Explicit choices only: the empty slots are filled on the page (and on the profile) with the best ones
        chosen_badges=[i for i in settings["featured_badges"] if i in unlocked_ids][:MAX_FEATURED_BADGES],
        records=records,
        record_order=auto_record_order(records),
        chosen_records=[k for k in settings["pinned_records"] if k in records][:MAX_PINNED_RECORDS],
        layout=resolve_layout(settings, is_owner=True),
        block_labels={k: tr(fr, en, lang) for k, (fr, en) in HIDEABLE_BLOCKS.items()},
        max_badges=MAX_FEATURED_BADGES,
        max_records=MAX_PINNED_RECORDS,
        saved=request.args.get("saved"),
    )


def _validated_form(settings: dict, servers: list[dict], badges: list[dict], banners: set[str]) -> dict:
    """Keep only values the form is allowed to send; anything unexpected falls back to the current choice."""
    accent = request.form.get("accent_color", "")
    if accent not in PALETTE_HEX and not (accent == DISCORD_ACCENT and discord_accent_hex(settings)):
        accent = settings["accent_color"]

    # The gallery starts with a "None" tile (empty value): a known picture means "image", anything else "none".
    # Pages opened before v3.27.0 still send banner_mode (none + a picture means "none").
    banner_image = request.form.get("banner_image") or None
    if banner_image not in banners:  # not owned (locked in the picker): the current one stays
        banner_image = settings["banner_image"] if banner_image and settings["banner_mode"] == "image" else None
    banner_mode = "image" if banner_image and request.form.get("banner_mode") != "none" else "none"
    background_color = request.form.get("background_color") or None
    if background_color not in BACKGROUND_HEX:
        background_color = None

    favorite = request.form.get("favorite_server_id", "")
    allowed_servers = {str(s["server_id"]) for s in servers}
    favorite_server_id = int(favorite) if favorite in allowed_servers else None

    # Order of the form is kept; unknown or locked ids are dropped. An empty list means "automatic".
    unlocked = {b["id"] for b in badges if b["unlocked"]}
    featured = list(dict.fromkeys(i for i in request.form.getlist("featured_badges") if i in unlocked))[:MAX_FEATURED_BADGES]
    pinned = list(dict.fromkeys(k for k in request.form.getlist("pinned_records") if k in RECORD_CATALOG))[:MAX_PINNED_RECORDS]

    visible = set(request.form.getlist("layout_visible"))
    layout = {
        "hidden": [k for k in HIDEABLE_BLOCKS if k not in visible],
        "private": request.form.get("layout_private") == "1",
    }

    return {
        "layout": layout,
        "featured_badges": featured,
        "pinned_records": pinned,
        "accent_color": accent,
        "banner_mode": banner_mode,
        "banner_image": banner_image,
        "background_color": background_color,
        "favorite_server_id": favorite_server_id,
    }
