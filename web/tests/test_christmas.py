"""Christmas 2026 clicker: the server keeps the game (click budget, prices, production), the ranking and the badges."""

import os
import unittest
from datetime import timedelta
from unittest import mock

from tests.support import ADMIN_ID, MEMBER_ID, UNKNOWN_ID, get_app, login


class Christmas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = get_app()

    def setUp(self):
        from app.database import db, utc_now

        now = utc_now()
        self.env = mock.patch.dict(os.environ, {"EVENT_SABLIER_START": (now - timedelta(hours=1)).isoformat(),
                                                "EVENT_SABLIER_END": (now + timedelta(hours=1)).isoformat()})
        self.env.start()
        db.execute_sql("DELETE FROM event_players")
        db.execute_sql("DELETE FROM event_badges")

    def tearDown(self):
        self.env.stop()

    def test_build_given_to_open_pages(self):
        """A game page left open learns that a new version is online: the page and every answer carry the build."""
        client = self.app.test_client()
        page = client.get("/sablier-enneige")
        build = page.headers["X-Build"]
        self.assertTrue(build)
        self.assertIn(f'data-build="{build}"', page.get_data(as_text=True))
        self.assertEqual(client.get("/sablier-enneige/ranking").headers["X-Build"], build)
        with mock.patch.dict(os.environ, {"WEB_VERSION": "9.9.9"}):
            self.assertEqual(client.get("/sablier-enneige/ranking").headers["X-Build"], "9.9.9")
        self.assertNotIn("X-Build", client.get("/").headers)  # the other pages do not carry it

    def test_rates_and_prices(self):
        from app.events.christmas import cost, rates

        self.assertEqual(rates({}), (1.0, 0.0))
        self.assertAlmostEqual(rates({"mittens": 2, "hot_chocolate": 1})[0], (1 + 2 * 2 ** (2 / 25)) * 2)
        per_click, per_second = rates({"snowman": 5, "bells": 1, "frost_gloves": 1})
        self.assertAlmostEqual(per_second, 5 * 0.2 * 2 ** (5 / 25) * 2)
        self.assertAlmostEqual(per_click, 1 + 0.01 * per_second)
        self.assertEqual(cost("snowman", 0), 15)
        self.assertEqual(cost("snowman", 1), 18)  # 15 x 1.1375, rounded up
        self.assertIsNone(cost("bells", 1))       # bought once
        self.assertIsNone(cost("snowman", 100))   # level 100 is the max
        # The comet (added during the event) climbs much faster; the others keep their prices
        self.assertEqual(cost("comet", 0), 3_000_000_000)
        self.assertAlmostEqual(cost("comet", 2), 5_070_000_000, delta=1)  # x 1.3 per level
        self.assertEqual(cost("north_star", 1), 22_750_000)
        # The comet produces, but the frost gloves leave it out: it never raises the clicks
        self.assertEqual(rates({"comet": 1, "sky_hourglass": 1, "frost_gloves": 1})[0], 1.0)
        self.assertEqual(cost("sky_hourglass", 0), 2_000_000_000_000)
        # x2 every 25 levels, spread over the levels (never less than the old x2 steps at 25, 50, 75 and 100)
        self.assertAlmostEqual(rates({"snowman": 24})[1], 24 * 0.2 * 2 ** (24 / 25))
        for level in range(1, 101):
            self.assertGreaterEqual(rates({"snowman": level})[1] + 1e-9, level * 0.2 * 2 ** (level // 25))
        self.assertAlmostEqual(rates({"snowman": 25})[1], 25 * 0.2 * 2)
        self.assertAlmostEqual(rates({"snowman": 100})[1], 100 * 0.2 * 16)
        self.assertEqual(rates({"mittens": 50})[0], 1 + 50 * 4)

    def test_snapshots(self):
        """Timeline: one row per ranked player and 10-minute slot, written once whatever the number of workers,
        with the clicks counted by the server; nothing outside the event."""
        from app.database import db, utc_now
        from app.events.christmas import end, snapshot, snapshot_slot, start, sync

        db.execute_sql("DELETE FROM event_snapshots")
        sync(ADMIN_ID, 20)
        sync(MEMBER_ID, 10)
        now = utc_now()
        self.assertEqual(snapshot(now), 2)
        self.assertEqual(snapshot(now), 0)  # the other workers: the slot is already written
        rows = db.execute_sql("SELECT user_id, at, score, clicks, upgrades FROM event_snapshots ORDER BY user_id").fetchall()
        self.assertEqual([(r[0], r[1]) for r in rows], [(ADMIN_ID, snapshot_slot(now)), (MEMBER_ID, snapshot_slot(now))])
        self.assertTrue(all(r[2] > 0 and r[3] > 0 for r in rows), rows)
        self.assertEqual(snapshot(start() - timedelta(minutes=1)), 0)
        self.assertEqual(snapshot(end() + timedelta(hours=1)), 0)
        # Just after the end: one last snapshot at the exact end, with the final figures
        self.assertEqual(snapshot(end() + timedelta(minutes=3)), 2)
        self.assertEqual(snapshot(end() + timedelta(minutes=4)), 0)
        last = db.execute_sql("SELECT MAX(at) FROM event_snapshots").fetchone()[0]
        self.assertEqual(last, end())
        db.execute_sql("DELETE FROM event_snapshots")

    def test_click_budget(self):
        from app.events.christmas import sync

        first = sync(ADMIN_ID, 10_000)
        self.assertLessEqual(first["accepted"], 15 * 3)  # a fresh game only has a couple of seconds of budget
        second = sync(ADMIN_ID, 500)
        self.assertLessEqual(second["accepted"], 5)  # the budget was used: almost nothing more right away

    def test_buy_and_production(self):
        from app.database import db
        from app.events.christmas import buy, state

        state(MEMBER_ID)
        db.execute_sql("UPDATE event_players SET flakes = 100, total = 100 WHERE user_id = %s", (MEMBER_ID,))
        game, error = buy(MEMBER_ID, "snowman")
        self.assertIsNone(error)
        self.assertEqual(game["levels"]["snowman"], 1)
        self.assertAlmostEqual(game["flakes"], 85, places=0)
        self.assertEqual(buy(MEMBER_ID, "north_star")[1], "price")
        self.assertEqual(buy(MEMBER_ID, "nope")[1], "unknown")
        # x10: all ten levels or nothing; max: as many as the snowflakes pay for
        from app.events.christmas import cost
        ten = sum(cost("elf", n) for n in range(10))
        db.execute_sql("UPDATE event_players SET flakes = %s WHERE user_id = %s", (ten - 1, MEMBER_ID))
        self.assertEqual(buy(MEMBER_ID, "elf", 10)[1], "price")
        game, error = buy(MEMBER_ID, "elf", "max")
        self.assertIsNone(error)
        self.assertEqual(game["levels"]["elf"], 9)
        db.execute_sql("UPDATE event_players SET flakes = 1e30, upgrades = '{\"elf\": 95}' WHERE user_id = %s", (MEMBER_ID,))
        self.assertEqual(buy(MEMBER_ID, "elf", 10)[0]["levels"]["elf"], 100)  # only 5 left before level 100
        db.execute_sql("UPDATE event_players SET flakes = 1e30, upgrades = '{\"snowman\": 100}' WHERE user_id = %s", (MEMBER_ID,))
        self.assertEqual(buy(MEMBER_ID, "snowman")[1], "owned")  # level 100: nothing more to buy
        db.execute_sql("UPDATE event_players SET flakes = 85, total = 100, upgrades = '{\"snowman\": 1}' WHERE user_id = %s", (MEMBER_ID,))
        # Ten minutes later (page closed), the snowman made 0.2 (x2^(1/25)) x 600 snowflakes, told on return
        db.execute_sql("UPDATE event_players SET last_tick = last_tick - INTERVAL '600 seconds' WHERE user_id = %s", (MEMBER_ID,))
        back = state(MEMBER_ID)
        made = 0.2 * 2 ** (1 / 25) * 600
        self.assertAlmostEqual(back["total"], 100 + made, delta=1)
        self.assertAlmostEqual(back["away"]["gained"], made, delta=1)
        self.assertAlmostEqual(back["away"]["seconds"], 600, delta=5)
        self.assertIsNone(state(MEMBER_ID)["away"])  # right after: nothing to tell

    def test_play_time(self):
        from app.database import db
        from app.events.christmas import standings, state

        self.assertEqual(state(MEMBER_ID)["play_seconds"], 0)
        # The page open: two syncs 30 seconds apart count 30 seconds of play
        db.execute_sql("UPDATE event_players SET last_tick = last_tick - INTERVAL '30 seconds' WHERE user_id = %s", (MEMBER_ID,))
        self.assertAlmostEqual(state(MEMBER_ID)["play_seconds"], 30, delta=2)
        # The page closed for ten minutes: the gap does not count
        db.execute_sql("UPDATE event_players SET last_tick = last_tick - INTERVAL '600 seconds' WHERE user_id = %s", (MEMBER_ID,))
        self.assertAlmostEqual(state(MEMBER_ID)["play_seconds"], 30, delta=2)
        db.execute_sql("UPDATE event_players SET total = 10 WHERE user_id = %s", (MEMBER_ID,))
        self.assertNotIn("play", standings(MEMBER_ID)["me"])  # private: never in the ranking

    def test_golden_snowflake(self):
        from app.database import db
        from app.events.christmas import GOLDEN_WINDOW, golden, state, sync

        view = state(MEMBER_ID)
        self.assertGreater(view["golden_in"], 50)  # the first one falls after a while
        self.assertEqual(golden(MEMBER_ID)[1], "early")  # not falling yet: nothing
        # Falling now: caught, everything x2 for a minute (10 snowmen: 2/s become 4/s, a click 1 becomes 2)
        db.execute_sql("UPDATE event_players SET upgrades = '{\"snowman\": 10}', per_second = 2, "
                       "golden_at = (NOW() AT TIME ZONE 'UTC') - INTERVAL '2 seconds' WHERE user_id = %s", (MEMBER_ID,))
        game, error = golden(MEMBER_ID)
        self.assertIsNone(error)
        self.assertAlmostEqual(game["boost_left"], 60, delta=1)
        rate = 10 * 0.2 * 2 ** (10 / 25)  # 10 snowmen
        self.assertAlmostEqual(game["per_second"], rate * 2)
        self.assertAlmostEqual(game["per_click"], 2)
        self.assertGreater(game["golden_in"], 230)  # the next one is 4 to 12 minutes away
        self.assertEqual(golden(MEMBER_ID)[1], "early")  # caught once only
        before = game["total"]
        db.execute_sql("UPDATE event_players SET click_budget_at = click_budget_at - INTERVAL '10 seconds' WHERE user_id = %s", (MEMBER_ID,))
        self.assertAlmostEqual(sync(MEMBER_ID, 5)["total"] - before, 5 * 2, delta=1)  # clicks count twice
        # The boost covered 20 of the last 100 seconds: 100 x 2 + 20 x 2 more
        db.execute_sql("UPDATE event_players SET last_tick = last_tick - INTERVAL '100 seconds', "
                       "boost_until = (NOW() AT TIME ZONE 'UTC') - INTERVAL '80 seconds' WHERE user_id = %s", (MEMBER_ID,))
        before = state(MEMBER_ID)["total"]
        db.execute_sql("UPDATE event_players SET last_tick = last_tick - INTERVAL '100 seconds', "
                       "boost_until = (NOW() AT TIME ZONE 'UTC') - INTERVAL '80 seconds' WHERE user_id = %s", (MEMBER_ID,))
        after = state(MEMBER_ID)
        self.assertAlmostEqual(after["total"] - before, 100 * rate + 20 * rate, delta=2)
        self.assertEqual(after["boost_left"], 0)
        # Missed (fell too long ago): a new one is planned, the old one can no longer be caught
        db.execute_sql("UPDATE event_players SET golden_at = (NOW() AT TIME ZONE 'UTC') - INTERVAL '%s seconds' "
                       "WHERE user_id = %s", (GOLDEN_WINDOW + 5, MEMBER_ID))
        self.assertEqual(golden(MEMBER_ID)[1], "early")
        self.assertGreater(state(MEMBER_ID)["golden_in"], 230)

    def test_ranking_and_badges(self):
        from app.database import db
        from app.events.badges import event_badges
        from app.events.christmas import award, rank_of, ranking, state

        for user_id, total in ((ADMIN_ID, 500), (MEMBER_ID, 150), (UNKNOWN_ID, 50)):
            state(user_id)
            db.execute_sql("UPDATE event_players SET total = %s WHERE user_id = %s", (total, user_id))
        self.assertEqual([p["user_id"] for p in ranking()], [str(ADMIN_ID), str(MEMBER_ID), str(UNKNOWN_ID)])
        self.assertEqual(rank_of(MEMBER_ID), (2, 3))
        # A closed page keeps producing: 10 snowmen (2/s) for 300 seconds put the member ahead without a visit
        from app.events.christmas import standings
        db.execute_sql("UPDATE event_players SET per_second = 2, last_tick = last_tick - INTERVAL '300 seconds' "
                       "WHERE user_id = %s", (MEMBER_ID,))
        view = standings(MEMBER_ID, 1)
        self.assertEqual([p["user_id"] for p in view["top"]], [str(MEMBER_ID)])
        # Online: the two others synced just now, the member's page has been away for 5 minutes
        self.assertFalse(view["me"]["online"])
        self.assertEqual(view["online"], 2)
        self.assertTrue(all(p["online"] for p in standings(UNKNOWN_ID, 1)["around"] if p["user_id"] != str(MEMBER_ID)))
        self.assertAlmostEqual(view["me"]["total"], 750, delta=5)
        self.assertEqual((view["place"], view["players"]), (1, 3))
        self.assertEqual(standings(UNKNOWN_ID, 1)["me"]["rank"], 3)  # own line even outside the top
        # A player the bot never met (no member record): the name of their site login, and no profile link
        db.execute_sql("INSERT INTO web_accounts (user_id, first_login_at, last_login_at, login_count, username, avatar) "
                       "VALUES (%s, NOW(), NOW(), 1, 'newcomer', 'https://cdn.example/a.png')", (UNKNOWN_ID,))
        try:
            me = standings(UNKNOWN_ID, 1)["me"]
            self.assertEqual((me["name"], me["avatar"], me["profile"]), ("newcomer", "https://cdn.example/a.png", False))
            self.assertTrue(view["me"]["profile"])
        finally:
            db.execute_sql("DELETE FROM web_accounts WHERE user_id = %s", (UNKNOWN_ID,))
        # Outside the top: the players just above and below are shown too
        self.assertEqual([p["rank"] for p in standings(UNKNOWN_ID, 1)["around"]], [2, 3])
        # Pages: the second page of 1 player holds place 2, without the near players; the member's place stays known
        second = standings(UNKNOWN_ID, 1, page=2)
        self.assertEqual(([p["rank"] for p in second["top"]], second["around"], second["place"], second["page"]), ([2], [], 3, 2))
        self.assertEqual(standings(UNKNOWN_ID, 1, page=9)["top"], [])  # beyond the last page: empty, no error
        # Sorted on the production of right now: the best producers first, places 1, 2, 3…
        from app.events.christmas import producers
        db.execute_sql("UPDATE event_players SET per_second = 5 WHERE user_id = %s", (MEMBER_ID,))
        db.execute_sql("UPDATE event_players SET per_second = 1 WHERE user_id = %s", (ADMIN_ID,))
        made = producers(None, 1)
        self.assertEqual([(p["user_id"], p["rank"], p["rate"]) for p in made["top"]], [(str(MEMBER_ID), 1, 5.0)])
        self.assertEqual(producers(ADMIN_ID, 1)["around"][0]["user_id"], str(ADMIN_ID))  # own line outside the top
        self.assertEqual(made["count"], 2)  # the players producing, for the pages
        self.assertEqual([p["user_id"] for p in producers(None, 1, page=2)["top"]], [str(ADMIN_ID)])
        db.execute_sql("UPDATE event_players SET per_second = 0, last_tick = last_tick + INTERVAL '300 seconds' "
                       "WHERE user_id = %s", (MEMBER_ID,))
        # Shared goal: everybody's snowflakes together
        from app.events import christmas
        self.assertAlmostEqual(christmas.community()["total"], 500 + 150 + 50, delta=5)
        self.assertFalse(award())  # not over yet
        with mock.patch.dict(os.environ, {"EVENT_SABLIER_END": "2000-01-01T00:00:00"}), mock.patch.object(christmas, "COMMUNITY_GOAL", 600):
            self.assertTrue(award())
            self.assertTrue(award())  # nothing given twice
        rows = db.execute_sql("SELECT user_id, badge FROM event_badges ORDER BY user_id, badge").fetchall()
        # Under 100 snowflakes: no badge at all, not even a top 5 place
        self.assertEqual(rows, [(ADMIN_ID, "participant"), (ADMIN_ID, "together"), (ADMIN_ID, "top1"),
                                (MEMBER_ID, "participant"), (MEMBER_ID, "together"), (MEMBER_ID, "top2")])
        with self.app.test_request_context():
            badges = event_badges(ADMIN_ID, "fr")
        self.assertEqual([b["tier_label"] for b in badges], ["Top 1 Neige 2026", "Tous ensemble Neige 2026", "Participant Neige 2026"])
        self.assertEqual(badges[0]["rarity"], "mythic")

    def test_page_and_calls(self):
        client = self.app.test_client()
        self.assertEqual(client.get("/sablier-enneige").status_code, 200)  # visitors see the page (login asked)
        self.assertEqual(client.post("/sablier-enneige/sync", json={"clicks": 1}).status_code, 401)
        login(client)
        page = client.get("/sablier-enneige")
        self.assertEqual(page.status_code, 200)
        self.assertIn(b"xmState", page.data)
        self.assertEqual(client.post("/sablier-enneige/sync", json={"clicks": 1}).status_code, 400)  # no CSRF token
        with client.session_transaction() as session:
            token = session["csrf_token"]
        answer = client.post("/sablier-enneige/sync", json={"clicks": 1}, headers={"X-CSRF-Token": token})
        self.assertEqual(answer.status_code, 200)
        self.assertIn("flakes", answer.get_json())
        self.assertEqual(client.get("/sablier-enneige/ranking").status_code, 200)
        self.assertEqual(client.get("/noel").headers["Location"], "/sablier-enneige")  # old address

    def test_page_before_and_after(self):
        client = self.app.test_client()
        login(client)
        with mock.patch.dict(os.environ, {"EVENT_SABLIER_START": "2099-01-01T00:00:00", "EVENT_SABLIER_END": "2099-01-02T00:00:00"}):
            page = client.get("/sablier-enneige")
            self.assertIn(b'data-countdown="start"', page.data)
            self.assertNotIn(b"xmState", page.data)
        with mock.patch.dict(os.environ, {"EVENT_SABLIER_START": "2000-01-01T00:00:00", "EVENT_SABLIER_END": "2000-01-02T00:00:00"}):
            page = client.get("/sablier-enneige")
            self.assertEqual(page.status_code, 200)
            self.assertNotIn(b"xmState", page.data)
            with client.session_transaction() as session:
                token = session["csrf_token"]
            self.assertEqual(client.post("/sablier-enneige/buy", json={"key": "snowman"}, headers={"X-CSRF-Token": token}).status_code, 409)


if __name__ == "__main__":
    unittest.main()
