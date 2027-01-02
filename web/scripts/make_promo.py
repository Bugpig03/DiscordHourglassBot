"""Pictures of the top.gg page (docs/topgg), drawn with the code of the bot's cards: banner, features, example cards.

    python scripts/make_promo.py [user id of the example card]      -> app/static/promo/*.png

The example cards read the database of web/.env. After a change, raise the ?v= of the addresses in docs/topgg: top.gg
keeps a copy of every picture it has shown.
"""

import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import resvg_py  # noqa: E402

from app import create_app  # noqa: E402
from app.cards import builders, design as d  # noqa: E402
from app.cards.builders import common, levelup, member  # noqa: E402
from app.profile.badges import BADGE_DEFS  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "static", "promo")
W = 1200
TIERS = 7
LAST_30 = int(33.4 * 3600)  # voice of the last 30 days on the example card (2 January 2027): a local copy of the database has none


def save(name: str, svg: str) -> None:
    with open(os.path.join(OUT, f"{name}.png"), "wb") as f:
        # Twice as fine as the bot's cards: the page shows them wide
        f.write(bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=4, font_dirs=[d.FONT_DIR], skip_system_fonts=True,
                                            font_family="Chakra Petch", sans_serif_family="HG Sans")))
    print(name)


def banner() -> str:
    h = 400
    body = d.pixel("hourglass", 760, -40, 480, "#14151f")
    body += d.shape(72, 94, 120, 120, d.ACCENT) + d.pixel("hourglass", 96, 118, 72, d.BG)
    body += d.text(222, 158, "HOURGLASS", 92, 700, spacing=4)
    body += d.text(226, 210, "Voice & message stats for your Discord server", 31, 600, d.MUTED, font="body")
    x = 72
    for label, color in (("Leaderboards", d.VOICE), ("Stat cards", d.MESSAGES), ("XP & levels", d.XP),
                         (f"{len(BADGE_DEFS) * TIERS} badge tiers", d.MEMBER), ("Auto roles", d.SERVER), ("Reports", d.GOLD)):
        w = d.text_width(label, 23, 700) + 36
        body += d.shape(x, 258, w, 46, color, 0.16) + d.text(x + 18, 289, label, 23, 700, color)
        x += w + 12
    body += d.text(72, 358, "/stats · /top · /versus · /server", 25, 600, d.SOFT)
    body += d.text(W - 72, 358, d.SITE, 27, 700, d.ACCENT, "end")
    return d.document(W, h, body)


def features() -> str:
    tiles = (
        ("mic", "Voice tracking", ("Every minute in voice,", "every message sent"), d.VOICE),
        ("trophy", "Leaderboards", ("All time, 30 or 7 days,", "server or global"), d.XP),
        ("chart", "Stat cards", ("/stats, /top, /versus,", "drawn as images"), d.MESSAGES),
        ("star", "XP & badges", (f"Levels, {len(BADGE_DEFS)} badges,", f"{TIERS} tiers to Mythic"), d.MEMBER),
        ("megaphone", "Level-ups", ("Announced in the", "channel you choose"), d.SERVER),
        ("calendar", "Reports", ("Daily, weekly, monthly,", "posted for you"), d.GOLD),
        ("shield", "Auto roles", ("Earned with voice,", "messages or level"), d.MESSAGES),
        ("globe", "Web dashboard", ("Profiles, analytics,", "yearly Wrapped"), d.VOICE),
    )
    pad, gap, tile_h = 24, 16, 232
    w = (W - 2 * pad - 3 * gap) / 4
    body = ""
    for i, (icon, title, lines, color) in enumerate(tiles):
        x, y = pad + (i % 4) * (w + gap), pad + (i // 4) * (tile_h + gap)
        body += d.panel(x, y, w, tile_h)
        body += d.shape(x + 24, y + 24, 56, 56, color, 0.16) + d.pixel(icon, x + 36, y + 36, 32, color)
        body += d.text(x + 24, y + 126, title, 29, 700)
        for k, line in enumerate(lines):
            body += d.text(x + 24, y + 164 + k * 30, line, 21, 400, d.MUTED, font="body")
    return d.document(W, 2 * pad + 2 * tile_h + gap, body)


def main() -> None:
    from app.pages.profile import load_user_profile_stats as load

    user = int(sys.argv[1]) if len(sys.argv) > 1 else 301727996392505346
    save("banner", banner())
    save("features", features())
    theme = {"accent": d.ACCENT, "bg": d.BG, "banner": os.path.join(common.BANNER_DIR, "plain_waves.webp"), "featured": ["voice", "loyalty", "hybrid"]}
    with create_app().test_request_context("/"), patch.object(member, "_theme", lambda _: theme), patch.object(levelup, "_theme", lambda _: theme), \
            patch("app.pages.profile.load_user_profile_stats", lambda *a, **k: {**load(*a, **k), "total_time_last_30d": LAST_30}):
        save("card-stats", builders.member_card(user, lang="en"))
        save("card-levelup", builders.levelup_card(user, 301728749475594240, 30, "en"))


if __name__ == "__main__":
    main()
