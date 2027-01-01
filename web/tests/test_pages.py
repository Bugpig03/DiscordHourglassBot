"""Smoke tests of the website: every page answers, every data address gives valid JSON, unknown members and servers
give 404, the admin is closed to visitors. Run from web/:  python -m unittest discover -s tests -t .
"""

import json
import re
import unittest
from unittest import mock

from tests.support import ADMIN_ID, MEMBER_ID, PRIVATE_SERVER, PUBLIC_SERVER, UNKNOWN_ID, get_app, login

# Pages a visitor opens: each must answer 200
PUBLIC_PAGES = [
    "/", "/members", "/servers", "/graphs", "/timeline", "/versus", "/supports", "/wrapped/2026",
    "/privacy", "/terms",
    "/profile/alice", "/profile/bob",
    f"/server/{PUBLIC_SERVER}", f"/server/{PUBLIC_SERVER}/members",
    f"/server/{PRIVATE_SERVER}",  # a private server shows its locked page, not an error
]

# Data addresses read by the pages: each must answer 200 with JSON
JSON_ADDRESSES = [
    "/api/live/home", "/api/live/graphs", "/api/live/voice",
    f"/api/live/server/{PUBLIC_SERVER}", f"/api/live/server/{PRIVATE_SERVER}", f"/api/live/user/{ADMIN_ID}",
    "/api/graphs/data", "/api/search?q=al", "/api/stats", f"/api/stats/{ADMIN_ID}", f"/api/stats/{ADMIN_ID}/{PUBLIC_SERVER}",
    "/api/servers", "/api/users", f"/api/user/{ADMIN_ID}", f"/api/server/{PUBLIC_SERVER}",
    f"/api/hover/user/{ADMIN_ID}", f"/api/hover/server/{PUBLIC_SERVER}",
    "/api/timeline", "/api/timeline/members",
]

# Unknown members and servers: 404 for the data addresses (the pages send back to the home page, see REDIRECTS)
NOT_FOUND = [f"/api/live/server/{UNKNOWN_ID}", f"/api/live/user/{UNKNOWN_ID}"]

# Addresses that lead elsewhere, and where
REDIRECTS = {
    "/profile/nobody-here": "/",
    f"/server/{UNKNOWN_ID}": "/",
    "/users": "/members?sort_by=name",
    "/top": "/members",
    "/news": "/",
}

ADMIN_PAGES = ["/admin", "/admin/data", "/admin/game", "/admin/game/automation", "/admin/game/wiki", "/admin/logs", "/admin/news", "/admin/patchnotes"]

# Addresses the sweep leaves alone: they leave the site (Discord sign-in), change the session or need a secret
SWEEP_SKIP = re.compile(r"^/(auth/|login$|set_language|internal/|static/|webhooks/|csp-report)")


class Pages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = get_app()

    def setUp(self):
        self.client = self.app.test_client()

    def test_wrapped_visitor(self):
        """A visitor who is not signed in can sign in or type a name, before the opening (countdown) and after it."""
        for is_open in (False, True):
            with mock.patch("app.tools.wrapped.is_open", return_value=is_open):
                for url in ("/wrapped/2026", "/wrapped/2026?q=nobody-has-this-name"):
                    with self.subTest(url=url, is_open=is_open):
                        r = self.client.get(url)
                        page = r.get_data(as_text=True)
                        self.assertEqual(r.status_code, 200)
                        self.assertIn("wr-login", page)
                        self.assertIn('name="q"', page)
                        self.assertEqual("wr-count" in page, not is_open)

    def test_public_pages(self):
        for url in PUBLIC_PAGES:
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 200, f"{url} -> {r.status_code}")
                self.assertIn("text/html", r.content_type)

    def test_pages_in_english(self):
        self.client.get("/set_language/en")
        for url in ("/", "/graphs", "/profile/alice", f"/server/{PUBLIC_SERVER}"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_json_addresses(self):
        for url in JSON_ADDRESSES:
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 200, f"{url} -> {r.status_code}")
                self.assertIsNotNone(json.loads(r.get_data(as_text=True)))

    def test_not_found(self):
        for url in NOT_FOUND:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404, url)

    def test_redirects(self):
        for url, target in REDIRECTS.items():
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertIn(r.status_code, (301, 302, 308), f"{url} -> {r.status_code}")
                self.assertTrue(r.headers["Location"].startswith(target), f"{url} -> {r.headers['Location']}")

    def test_footer_version(self):
        """The footer shows the version of the running image (Dockerfile arguments), else the CHANGELOG's latest."""
        import os
        from app.config import load_app_version
        changelog_version = load_app_version()[0]
        self.assertIn(f"version {changelog_version}", self.client.get("/").get_data(as_text=True))
        os.environ.update(WEB_VERSION="9.8.7", WEB_BUILD_DATE="2026-12-12T23:30:00.000Z")
        try:
            self.assertIn("version 9.8.7 - 13/12/2026", self.client.get("/").get_data(as_text=True))  # Paris time
        finally:
            os.environ.pop("WEB_VERSION")
            os.environ.pop("WEB_BUILD_DATE")

    def test_live_figures(self):
        d = self.client.get("/api/live/home").get_json()
        for key in ("voice_secs", "in_voice_sessions", "messages", "users", "servers"):
            self.assertIsInstance(d[key], int, key)
        self.assertEqual(d["users"], 3)
        self.assertEqual(d["servers"], 2)
        self.assertEqual(d["in_voice_sessions"], 1)  # the session still open of the seed

        g = self.client.get("/api/live/graphs").get_json()
        self.assertEqual(g["messages_30d"], 12)  # 10 + 2 in the last 30 days, the 4 of 35 days ago left out
        self.assertEqual(g["previous"]["messages"], 4)

    def test_private_server_details(self):
        # A visitor gets the totals of a private server, not its presences
        d = self.client.get(f"/api/live/server/{PRIVATE_SERVER}").get_json()
        self.assertIn("voice_secs", d)
        self.assertFalse(any(k.startswith("p_") for k in d), d)
        d = self.client.get(f"/api/live/server/{PUBLIC_SERVER}").get_json()
        self.assertTrue(any(k.startswith("p_") for k in d), d)

    def test_members_in_voice_counted_at_once(self):
        """The open voice sessions count in the members list right away, like in the server total: a member in voice
        for the first time on the server is listed, and the members' hours grow in the live figures."""
        from app.database import db
        from app.pages.server import load_users_from_server
        db.execute_sql("INSERT INTO users (user_id, username) VALUES (1004, 'dave')")
        db.execute_sql("INSERT INTO voice_sessions (user_id, server_id, channel_id, joined_at, duration_seconds, "
                       "last_heartbeat) VALUES (1004, %s, 3002, NOW() - INTERVAL '1 hour', 0, NOW())", (PUBLIC_SERVER,))
        try:
            for period in ("all", "7d"):
                with self.subTest(period=period):
                    rows = {int(r["user_id"]): r for r in load_users_from_server(PUBLIC_SERVER, period=period,
                                                                                    has_server_access=True)}
                    self.assertIn(1004, rows)
                    self.assertGreaterEqual(rows[1004]["seconds"], 3600)
                    self.assertTrue(rows[1004]["is_in_voice"])
            rows = {int(r["user_id"]): r for r in load_users_from_server(PUBLIC_SERVER, has_server_access=True)}
            self.assertEqual(rows[ADMIN_ID]["live_sessions"], 1)  # the open session of the seed

            # a visitor does not learn who is in voice
            d = self.client.get(f"/api/live/server/{PUBLIC_SERVER}").get_json()
            self.assertFalse(any(k.startswith("m") and k.endswith("_secs") for k in d), d)
            login(self.client)
            with self.client.session_transaction() as session:
                session["guild_ids"] = [str(PUBLIC_SERVER)]  # a member of the server
            d = self.client.get(f"/api/live/server/{PUBLIC_SERVER}").get_json()
            self.assertGreaterEqual(d["m1004_secs"], 3600)
            self.assertEqual(d["m1004_n"], 1)
            self.assertGreaterEqual(d[f"m{ADMIN_ID}_secs"], 36000)
            page = self.client.get(f"/server/{PUBLIC_SERVER}").get_data(as_text=True)
            self.assertIn('data-live-hours="m1004_secs"', page)  # the row of the newcomer grows on the page
        finally:
            db.execute_sql("DELETE FROM voice_sessions WHERE user_id = 1004")
            db.execute_sql("DELETE FROM users WHERE user_id = 1004")

    def test_admin_closed_to_visitors(self):
        for url in ADMIN_PAGES:
            with self.subTest(url=url):
                self.assertNotEqual(self.client.get(url).status_code, 200, url)
        login(self.client, MEMBER_ID, "bob")
        for url in ADMIN_PAGES:
            with self.subTest(url=url, as_member=True):
                self.assertNotEqual(self.client.get(url).status_code, 200, url)

    def test_admin_pages(self):
        login(self.client)
        for url in ADMIN_PAGES:
            with self.subTest(url=url):
                r = self.client.get(url)
                self.assertEqual(r.status_code, 200, f"{url} -> {r.status_code}")

    def test_game_figures_for_the_owner_only(self):
        """Christmas game section: its owner sees it; another admin gets the rest of the admin without a trace of it."""
        from app.config import Config

        login(self.client)
        self.assertIn('id="tab-game"', self.client.get("/admin").get_data(as_text=True))
        login(self.client, MEMBER_ID, "bob")
        with mock.patch.object(Config, "ADMIN_USER_IDS", frozenset({str(ADMIN_ID), str(MEMBER_ID)})):
            page = self.client.get("/admin")
            self.assertEqual(page.status_code, 200)
            for trace in ("tab-game", "tab-wiki", "tab-watch", "tab-badges", "Neige 2026", "admin_game", "Jeu de Noël", "Wiki du jeu", "Automatisation"):
                self.assertNotIn(trace, page.get_data(as_text=True))
            self.assertEqual(self.client.get("/admin/game").status_code, 404)
            self.assertEqual(self.client.get("/admin/game/wiki").status_code, 404)
            self.assertEqual(self.client.get("/admin/game/automation").status_code, 404)
        # The owner taken out of the admins loses it too
        with mock.patch.object(Config, "GAME_ADMIN_USER_ID", str(MEMBER_ID)):
            self.assertEqual(self.client.get("/admin/game").status_code, 404)

    def test_signed_in_pages(self):
        login(self.client, MEMBER_ID, "bob")
        for url in ("/me/profile", "/me/servers", "/", f"/server/{PRIVATE_SERVER}"):
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_no_server_error_anywhere(self):
        """Every GET address without a parameter, as a visitor and as the admin: never a server error (5xx)."""
        rules = [r.rule for r in self.app.url_map.iter_rules()
                 if "GET" in r.methods and not r.arguments and not SWEEP_SKIP.match(r.rule)]
        for who in ("visitor", "admin"):
            client = self.app.test_client()
            if who == "admin":
                login(client)
            for url in rules:
                with self.subTest(url=url, who=who):
                    r = client.get(url)
                    r.close()
                    self.assertLess(r.status_code, 500, f"{url} ({who})")


if __name__ == "__main__":
    unittest.main()
