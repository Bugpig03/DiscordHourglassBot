"""News articles (the "Actus" of the home page panel and of the admin page).

An article is written in French and English (English empty: the French text is shown), with a cover image uploaded
from the admin (stored in the database, so a redeploy never loses it), a tag, an optional button, pinned or not,
shown in the home page bar or not, and a status: draft, or published from publish_at until expire_at (both
optional). Its text uses a small Markdown: **bold**, *italics*, [link](https://…), ![image](url), "- " lists, blank
lines between paragraphs. Nothing else is interpreted: the text is escaped first.

The bot can post an article in a Discord channel chosen in the admin (news_settings, its own channel, apart from the
patch notes): "Post on Discord" sets discord_requested_at, the bot posts it within the minute and fills
discord_posted_at, discord_ok and discord_detail (bot/handlers/news.go).
"""

import html
import re
import unicodedata
from datetime import datetime, timedelta, timezone

from app.database import db

TAGS = ("announce", "event", "feature", "maintenance")
STATUSES = ("draft", "published")
MAX_IMAGE_BYTES = 3 * 1024 * 1024
IMAGE_TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "image/gif": "gif"}
POST_COOLDOWN_SECONDS = 60

TABLES = [
    """CREATE TABLE IF NOT EXISTS news_images (
        id SERIAL PRIMARY KEY,
        mime VARCHAR(32) NOT NULL,
        data BYTEA NOT NULL,
        width INTEGER,
        height INTEGER,
        created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW()
    )""",
    """CREATE TABLE IF NOT EXISTS news_articles (
        id SERIAL PRIMARY KEY,
        slug VARCHAR(80) NOT NULL UNIQUE,
        tag VARCHAR(16) NOT NULL DEFAULT 'announce',
        title_fr TEXT NOT NULL DEFAULT '',
        title_en TEXT NOT NULL DEFAULT '',
        summary_fr TEXT NOT NULL DEFAULT '',
        summary_en TEXT NOT NULL DEFAULT '',
        body_fr TEXT NOT NULL DEFAULT '',
        body_en TEXT NOT NULL DEFAULT '',
        cover_id INTEGER,
        button_fr VARCHAR(60) NOT NULL DEFAULT '',
        button_en VARCHAR(60) NOT NULL DEFAULT '',
        button_url TEXT NOT NULL DEFAULT '',
        pinned BOOLEAN NOT NULL DEFAULT FALSE,
        in_bar BOOLEAN NOT NULL DEFAULT TRUE,
        status VARCHAR(12) NOT NULL DEFAULT 'draft',
        publish_at TIMESTAMP WITHOUT TIME ZONE,
        expire_at TIMESTAMP WITHOUT TIME ZONE,
        views INTEGER NOT NULL DEFAULT 0,
        created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
        updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
        updated_by BIGINT,
        discord_requested_at TIMESTAMP WITHOUT TIME ZONE,
        discord_posted_at TIMESTAMP WITHOUT TIME ZONE,
        discord_ok BOOLEAN,
        discord_detail TEXT
    )""",
    # Also created by the bot (same definition)
    """CREATE TABLE IF NOT EXISTS news_settings (
        id SMALLINT PRIMARY KEY DEFAULT 1,
        server_id BIGINT,
        channel_id BIGINT,
        mention_role_id BIGINT,
        updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
        updated_by BIGINT
    )""",
]

COLUMNS = ("id", "slug", "tag", "title_fr", "title_en", "summary_fr", "summary_en", "body_fr", "body_en", "cover_id",
           "button_fr", "button_en", "button_url", "pinned", "in_bar", "status", "publish_at", "expire_at", "views",
           "created_at", "updated_at", "discord_requested_at", "discord_posted_at", "discord_ok", "discord_detail")


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _rows(sql: str, params=()) -> list[tuple]:
    try:
        return db.execute_sql(sql, params).fetchall()
    except Exception:
        db.rollback()
        return []


def ensure_tables() -> None:
    for sql in TABLES:
        try:
            db.execute_sql(sql)
        except Exception:
            db.rollback()
    _seed()


SEEDS = [
    # (slug, tag, pinned, minutes before now, title fr/en, summary fr/en, body fr/en, button fr/en, button url)
    ("wrapped-2026", "event", True, 1,
     "Le Wrapped 2026 arrive le 1er janvier", "Wrapped 2026 is coming on January 1",
     "Ton année sur Discord en quelques écrans animés, à partager : à découvrir le 1er janvier à 10 h.",
     "Your year on Discord in a few animated screens to share: out on January 1 at 10:00 am.",
     "Le **1er janvier 2027 à 10 h** (heure de Paris), découvre ton **Wrapped 2026** : ton année sur Discord, du 1er janvier "
     "au 31 décembre 2026.\n\n- Tes heures en vocal et tes messages, avec ton classement\n- Ton meilleur jour et ta plus longue série\n"
     "- Ton serveur préféré, tes salons et tes meilleurs amis\n- Ton style de l’année\n\nÀ la fin, un récap et une image à partager.",
     "On **January 1, 2027 at 10:00 am** (Paris time), discover your **Wrapped 2026**: your year on Discord, from January 1 "
     "to December 31, 2026.\n\n- Your voice hours and messages, with your ranking\n- Your best day and longest streak\n"
     "- Your favorite server, channels and best friends\n- Your style of the year\n\nAt the end, a recap and an image to share.",
     "Voir le Wrapped", "See the Wrapped", "/wrapped/2026"),
    ("les-actus-arrivent", "announce", False, 0,
     "Les actus arrivent sur Hourglass", "News are here on Hourglass",
     "Annonces, événements et nouveautés : tout ce qui se passe sur Hourglass, réuni au même endroit.",
     "Announcements, events and new features: everything happening on Hourglass, in one place.",
     "Hourglass a maintenant ses **actus** : les annonces, les événements et les nouveautés du bot et du site, au même endroit."
     "\n\n- Elles s’ouvrent avec l’icône **Actus et mises à jour** en haut de chaque page\n"
     "- Les **mises à jour** du site et du bot sont dans l’onglet d’à côté, avec leurs patch notes\n"
     "- L’actu épinglée est aussi sur l’accueil, au-dessus de « En direct »\n\nLa première est juste après : le **Wrapped 2026**.",
     "Hourglass now has its **news**: announcements, events and new features of the bot and the website, in one place."
     "\n\n- They open with the **News and updates** icon at the top of every page\n"
     "- The **updates** of the website and the bot are in the next tab, with their patch notes\n"
     "- The pinned news item is also on the home page, above “Live”\n\nThe first one is right after: **Wrapped 2026**.",
     "", "", ""),
]
SEEDS_EXPIRE = datetime(2027, 1, 31, 23, 0)


def _seed() -> None:
    """The first articles (only when there is none yet): the news announced (pinned), then the Wrapped 2026."""
    if _rows("SELECT 1 FROM news_articles LIMIT 1"):
        return
    for seed in SEEDS:
        _insert_seed(seed)


def _insert_seed(seed: tuple) -> None:
    slug, tag, pinned, minutes, *texts, url = seed
    try:
        db.execute_sql(
            "INSERT INTO news_articles (slug, tag, pinned, publish_at, title_fr, title_en, summary_fr, summary_en, body_fr, body_en, "
            "button_fr, button_en, button_url, in_bar, status, expire_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, "
            "FALSE, 'published', %s) ON CONFLICT (slug) DO NOTHING",
            (slug, tag, pinned, _now() - timedelta(minutes=minutes), *texts, url, SEEDS_EXPIRE))
    except Exception:
        db.rollback()


# ------------------------------------------------------------------------------------------------ text
INLINE = [
    (re.compile(r"!\[([^\]]*)\]\(((?:https://|/news/image/)[^\s)]+)\)"), lambda m: f'<img src="{m.group(2)}" alt="{m.group(1)}" loading="lazy">'),
    (re.compile(r"\[([^\]]+)\]\(((?:https?://|/)[^\s)]+)\)"),
     lambda m: f'<a href="{m.group(2)}"{" target=\"_blank\" rel=\"noopener noreferrer\"" if m.group(2).startswith("http") else ""}>{m.group(1)}</a>'),
    (re.compile(r"\*\*(.+?)\*\*"), lambda m: f"<b>{m.group(1)}</b>"),
    (re.compile(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?![*\w])"), lambda m: f"<i>{m.group(1)}</i>"),
]


def _inline(text: str) -> str:
    out = html.escape(text, quote=True)
    for pattern, repl in INLINE:
        out = pattern.sub(repl, out)
    return out


def render(text: str) -> str:
    """The article's small Markdown as safe HTML (the text is escaped before anything is interpreted)."""
    blocks, para, items = [], [], []

    def flush():
        if para:
            blocks.append("<p>" + "<br>".join(_inline(l) for l in para) + "</p>")
            para.clear()
        if items:
            blocks.append("<ul>" + "".join(f"<li>{_inline(i)}</li>" for i in items) + "</ul>")
            items.clear()

    for raw in (text or "").replace("\r", "").split("\n"):
        line = raw.strip()
        if not line:
            flush()
        elif line.startswith(("- ", "• ")):
            if para:
                flush()
            items.append(line[2:].strip())
        elif line.startswith("## "):
            flush()
            blocks.append(f"<h3>{_inline(line[3:])}</h3>")
        else:
            if items:
                flush()
            para.append(line)
    flush()
    return "\n".join(blocks)


def slugify(value: str) -> str:
    value = unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode()
    value = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()
    return value[:70] or "article"


# ------------------------------------------------------------------------------------------------ reading
def _row(r) -> dict:
    a = dict(zip(COLUMNS, r))
    for key in ("publish_at", "expire_at", "created_at", "updated_at", "discord_requested_at", "discord_posted_at"):
        a[key] = a[key].isoformat(timespec="minutes") if a[key] else None
    return a


def all_articles() -> list[dict]:
    """Every article, for the admin: newest first."""
    return [_row(r) for r in _rows(f"SELECT {', '.join(COLUMNS)} FROM news_articles ORDER BY pinned DESC, COALESCE(publish_at, created_at) DESC, id DESC")]


def get(article_id: int) -> dict | None:
    rows = _rows(f"SELECT {', '.join(COLUMNS)} FROM news_articles WHERE id = %s", (int(article_id),))
    return _row(rows[0]) if rows else None


def get_by_slug(slug: str) -> dict | None:
    rows = _rows(f"SELECT {', '.join(COLUMNS)} FROM news_articles WHERE slug = %s", (slug,))
    return _row(rows[0]) if rows else None


def is_live(a: dict, now: datetime | None = None) -> bool:
    now = now or _now()
    if a["status"] != "published":
        return False
    if a["publish_at"] and datetime.fromisoformat(a["publish_at"]) > now:
        return False
    return not (a["expire_at"] and datetime.fromisoformat(a["expire_at"]) <= now)


def localized(a: dict, english: bool) -> dict:
    """The article in the visitor's language (French when the English is empty), with its HTML text."""
    pick = lambda key: (a.get(f"{key}_en") if english and a.get(f"{key}_en") else a.get(f"{key}_fr")) or ""
    return dict(a, title=pick("title"), summary=pick("summary"), body_html=render(pick("body")), button=pick("button"),
                cover_url=f"/news/image/{a['cover_id']}" if a.get("cover_id") else None)


def live(english: bool, limit: int = 10) -> list[dict]:
    """Published articles shown now, pinned first, newest first (the home page panel)."""
    now = _now()
    out = [localized(a, english) for a in all_articles() if is_live(a, now)]
    return out[:limit]


def _day(a: dict, english: bool) -> str:
    """The publication day of an article, in the visitor's language (Paris time: the panel is shared by everyone)."""
    from app.functions import format_date_localized
    when = a.get("publish_at") or a.get("created_at")
    if not when:
        return ""
    return format_date_localized(when if isinstance(when, datetime) else datetime.fromisoformat(when), "en" if english else "fr", "Europe/Paris")


def panel(english: bool) -> dict:
    """What the news dialog shows on every page (header icon, home page card): the articles shown now, the latest
    versions of the site and the bot, and a key that changes with the newest of them (the "something new" dot).
    Kept a minute; forgotten at once when an article is saved or deleted."""
    from app.cache import cache
    from app.patchnotes import recent

    def build() -> dict:
        try:
            articles = [dict(a, day=_day(a, english)) for a in live(english, limit=8)]
        except Exception:
            articles = []
        try:
            versions = recent(6, english)
        except Exception:
            versions = []
        newest = max((a["updated_at"] or "" for a in articles), default="")
        key = f"{len(articles)}-{newest}|{versions[0]['component'] + versions[0]['version'] if versions else ''}"
        pinned = next((a for a in articles if a["pinned"]), None)
        return {"articles": articles, "versions": versions, "key": key, "pinned": pinned}

    return cache.get_or_set(("news_panel", english), 60, build)


def forget_panel() -> None:
    from app.cache import cache
    for english in (False, True):
        cache.delete(("news_panel", english))


def count_view(article_id: int) -> None:
    try:
        db.execute_sql("UPDATE news_articles SET views = views + 1 WHERE id = %s", (int(article_id),))
    except Exception:
        db.rollback()


# ------------------------------------------------------------------------------------------------ writing
def _parse_dt(value: str) -> datetime | None:
    """A datetime-local value of the form, given in Paris time, as naive UTC."""
    from zoneinfo import ZoneInfo
    value = (value or "").strip()
    if not value:
        return None
    try:
        local = datetime.fromisoformat(value).replace(tzinfo=ZoneInfo("Europe/Paris"))
    except ValueError:
        return None
    return local.astimezone(timezone.utc).replace(tzinfo=None)


def save(form: dict, by: int) -> tuple[int | None, str | None]:
    """Creates (no id) or updates an article. (id, None) when saved, else (None, error key)."""
    title_fr = (form.get("title_fr") or "").strip()[:160]
    if not title_fr:
        return None, "title"
    tag = form.get("tag") if form.get("tag") in TAGS else "announce"
    status = form.get("status") if form.get("status") in STATUSES else "draft"
    url = (form.get("button_url") or "").strip()[:500]
    if url and not (url.startswith("https://") or url.startswith("/")):
        return None, "url"
    cover = form.get("cover_id") or ""
    cover_id = int(cover) if str(cover).isdigit() and _rows("SELECT 1 FROM news_images WHERE id = %s", (int(cover),)) else None
    publish_at, expire_at = _parse_dt(form.get("publish_at")), _parse_dt(form.get("expire_at"))
    if publish_at and expire_at and expire_at <= publish_at:
        return None, "dates"
    if status == "published" and not publish_at:
        publish_at = _now()
    values = {
        "tag": tag, "title_fr": title_fr, "title_en": (form.get("title_en") or "").strip()[:160],
        "summary_fr": (form.get("summary_fr") or "").strip()[:300], "summary_en": (form.get("summary_en") or "").strip()[:300],
        "body_fr": (form.get("body_fr") or "").strip()[:20000], "body_en": (form.get("body_en") or "").strip()[:20000],
        "cover_id": cover_id, "button_fr": (form.get("button_fr") or "").strip()[:60], "button_en": (form.get("button_en") or "").strip()[:60],
        "button_url": url, "pinned": form.get("pinned") == "1", "status": status,
        "publish_at": publish_at, "expire_at": expire_at, "updated_at": _now(), "updated_by": int(by),
    }
    article_id = form.get("id")
    try:
        if article_id and str(article_id).isdigit():
            sets = ", ".join(f"{k} = %s" for k in values)
            db.execute_sql(f"UPDATE news_articles SET {sets} WHERE id = %s", (*values.values(), int(article_id)))
            saved = int(article_id)
        else:
            base = slugify(form.get("slug") or title_fr)
            slug, n = base, 2
            while _rows("SELECT 1 FROM news_articles WHERE slug = %s", (slug,)):
                slug, n = f"{base}-{n}", n + 1
            cols = ", ".join(["slug", *values])
            marks = ", ".join(["%s"] * (len(values) + 1))
            rows = db.execute_sql(f"INSERT INTO news_articles ({cols}) VALUES ({marks}) RETURNING id", (slug, *values.values())).fetchall()
            saved = int(rows[0][0])
        # One pinned article at a time (shown under "Live" on the home page): pinning one unpins the others
        if values["pinned"]:
            db.execute_sql("UPDATE news_articles SET pinned = FALSE WHERE pinned AND id <> %s", (saved,))
        return saved, None
    except Exception:
        db.rollback()
        return None, "error"


def delete(article_id: int) -> bool:
    try:
        db.execute_sql("DELETE FROM news_articles WHERE id = %s", (int(article_id),))
        return True
    except Exception:
        db.rollback()
        return False


def store_image(data: bytes, mime: str) -> tuple[int | None, str | None]:
    """Keeps an uploaded cover (PNG, JPEG, WebP or GIF, 3 MB at most). (id, None), else (None, error)."""
    if mime not in IMAGE_TYPES:
        return None, "type"
    if not data or len(data) > MAX_IMAGE_BYTES:
        return None, "size"
    width = height = None
    try:
        from io import BytesIO

        from PIL import Image
        with Image.open(BytesIO(data)) as img:
            width, height = img.size
            img.verify()
    except Exception:
        return None, "type"
    try:
        rows = db.execute_sql("INSERT INTO news_images (mime, data, width, height) VALUES (%s, %s, %s, %s) RETURNING id",
                              (mime, data, width, height)).fetchall()
        return int(rows[0][0]), None
    except Exception:
        db.rollback()
        return None, "error"


def image(image_id: int) -> tuple[bytes, str] | None:
    rows = _rows("SELECT data, mime FROM news_images WHERE id = %s", (int(image_id),))
    return (bytes(rows[0][0]), rows[0][1]) if rows else None


# ------------------------------------------------------------------------------------------------ Discord
def get_settings() -> dict:
    rows = _rows("SELECT server_id, channel_id, mention_role_id FROM news_settings WHERE id = 1")
    server, channel, role = rows[0] if rows else (None, None, None)
    return {"server_id": str(server) if server else None, "channel_id": str(channel) if channel else None,
            "mention_role_id": str(role) if role else None}


def save_settings(form: dict, by: int) -> str | None:
    """The channel where the bot posts the articles. None when saved, else "server", "channel" or "error"."""
    from app import patchnotes as pn
    from app import server_admin as sa

    server = form.get("server_id") or ""
    channel = form.get("channel_id") or ""
    role = form.get("mention_role_id") or ""
    if server:
        if server not in {s["server_id"] for s in pn.servers()}:
            return "server"
        if channel and channel not in {c["id"] for c in sa.channels(int(server))}:
            return "channel"
        role = role if role in {r["id"] for r in sa.roles(int(server)) if not r["managed"]} else ""
    else:
        channel = role = ""
    try:
        db.execute_sql(
            "INSERT INTO news_settings (id, server_id, channel_id, mention_role_id, updated_at, updated_by) VALUES (1, %s, %s, %s, %s, %s) "
            "ON CONFLICT (id) DO UPDATE SET server_id = EXCLUDED.server_id, channel_id = EXCLUDED.channel_id, "
            "mention_role_id = EXCLUDED.mention_role_id, updated_at = EXCLUDED.updated_at, updated_by = EXCLUDED.updated_by",
            (int(server) if server else None, int(channel) if channel else None, int(role) if role else None, _now(), int(by)))
    except Exception:
        db.rollback()
        return "error"
    return None


def request_post(article_id: int) -> str | None:
    """Asks the bot to post an article on Discord. None when asked, else "settings", "draft", "wait" or "error"."""
    settings = get_settings()
    if not (settings["server_id"] and settings["channel_id"]):
        return "settings"
    a = get(article_id)
    if not a:
        return "error"
    if a["status"] != "published":
        return "draft"
    if _rows("SELECT 1 FROM news_articles WHERE discord_requested_at > %s", (_now() - timedelta(seconds=POST_COOLDOWN_SECONDS),)):
        return "wait"
    try:
        db.execute_sql("UPDATE news_articles SET discord_requested_at = %s, discord_posted_at = NULL, discord_ok = NULL, "
                       "discord_detail = NULL WHERE id = %s", (_now(), int(article_id)))
    except Exception:
        db.rollback()
        return "error"
    return None
