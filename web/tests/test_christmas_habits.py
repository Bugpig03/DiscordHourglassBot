"""How the players of the Christmas game play: what is recorded, and the clues of the admin page (section "Automation")."""

import unittest
from datetime import timedelta
from unittest import mock

from tests.support import ADMIN_ID, MEMBER_ID, get_app, login


class ChristmasHabits(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = get_app()

    def setUp(self):
        import os

        from app.database import db, utc_now

        self.now = utc_now()
        self.env = mock.patch.dict(os.environ, {"EVENT_SABLIER_START": (self.now - timedelta(hours=48)).isoformat(),
                                                "EVENT_SABLIER_END": (self.now + timedelta(hours=48)).isoformat()})
        self.env.start()
        self.addCleanup(self.env.stop)
        for table in ("event_players", "event_habits", "event_catches", "event_buys", "event_snapshots"):
            db.execute_sql("DELETE FROM " + table)
        self.addCleanup(lambda: [db.execute_sql("DELETE FROM " + t) for t in ("event_players", "event_habits", "event_catches", "event_buys", "event_snapshots")])

    def _habits(self, user_id=MEMBER_ID) -> dict:
        from app.database import db
        from app.events.habits import SUMS

        row = db.execute_sql(f"SELECT {', '.join(SUMS)} FROM event_habits WHERE user_id = %s", (user_id,)).fetchone()
        return dict(zip(SUMS, row)) if row else {}

    def _catches(self):
        from app.database import db
        return db.execute_sql("SELECT kind, how, server_ms, page_ms FROM event_catches WHERE user_id = %s ORDER BY at, kind", (MEMBER_ID,)).fetchall()

    def _set(self, sql: str, *values):
        from app.database import db
        db.execute_sql("UPDATE event_players SET " + sql + " WHERE user_id = %s", (*values, MEMBER_ID))

    def test_sources_add_up(self):
        """Every snowflake collected has a source, whatever the bonuses running."""
        from app.database import db, utc_now
        from app.events.christmas import golden, open_gift, state, sync

        state(MEMBER_ID)
        now = utc_now()
        self._set("upgrades = %s, total = 0, flakes = 0, last_tick = %s, click_budget_at = %s, bear_until = %s, golden_at = %s, gift_at = %s, click_until = %s",
                  '{"snowman": 100, "mittens": 100, "sleigh": 30, "bear": 1, "divine_elf": 5, "divine_snowman": 5}', now - timedelta(seconds=40), now - timedelta(seconds=40),
                  now + timedelta(hours=1), now - timedelta(seconds=3), now - timedelta(seconds=5), now + timedelta(seconds=40))
        self.assertIsNone(golden(MEMBER_ID, {"ms": 900, "by": "hand"})[1])
        self._set("last_tick = last_tick - INTERVAL '10 seconds', click_budget_at = click_budget_at - INTERVAL '10 seconds'")
        sync(MEMBER_ID, 60, hand={"n": 60, "fake": 0, "keys": 0, "still": 10, "gaps": 59, "sum": 5900, "sq": 5900 * 100})
        self.assertIsNone(open_gift(MEMBER_ID, {"ms": 1500, "by": "hand"})[1])
        sums = self._habits()
        total = db.execute_sql("SELECT total FROM event_players WHERE user_id = %s", (MEMBER_ID,)).fetchone()[0]
        made = sum(v for k, v in sums.items() if k.startswith("made_"))
        self.assertGreater(total, 0)
        self.assertAlmostEqual(made / total, 1, places=6)
        for source in ("made_alone", "made_golden", "made_bear", "made_clicks"):
            self.assertGreater(sums[source], 0, source)
        self.assertEqual((sums["clicks"], sums["batches"], sums["regular"]), (60, 1, 1))
        self.assertEqual([(k, h, p) for k, h, _s, p in self._catches()], [("golden", "hand", 900), ("gift", "hand", 1500)])

    def test_catches(self):
        """Told by the page or not, missed with the page open; nothing when the page was closed."""
        from app.database import utc_now
        from app.events.christmas import golden, state

        state(MEMBER_ID)
        now = utc_now()
        self._set("golden_at = %s, last_tick = %s", now - timedelta(seconds=2), now)
        golden(MEMBER_ID)
        self._set("golden_at = %s, last_tick = %s", now - timedelta(seconds=20), now - timedelta(seconds=30))
        state(MEMBER_ID)
        self._set("golden_at = %s, last_tick = %s", now - timedelta(seconds=600), now - timedelta(seconds=900))
        state(MEMBER_ID)
        self.assertEqual([(h, p) for _k, h, _s, p in self._catches()], [("bare", None), ("missed", None)])

    def test_anything_told(self):
        """Nonsense told by the page changes nothing for the game."""
        client = self.app.test_client()
        login(client, MEMBER_ID)
        with client.session_transaction() as session:
            session["csrf_token"] = "t"
        for hand in ("x", [1], {"n": "abc"}, {"n": -5}, {"n": 1e30}, {"n": 5, "gaps": "nan", "sum": "inf"}, {"n": 10, "gaps": 9, "sum": 0}, None):
            with self.subTest(hand=hand), mock.patch("app.routes.event.valid_csrf", return_value=True):
                answer = client.post("/sablier-enneige/sync", json={"clicks": 1, "hand": hand})
                self.assertEqual(answer.status_code, 200)
        for body in ("x", {"ms": "a", "by": 3}, {"ms": 1e400, "by": "hand"}):
            with mock.patch("app.routes.event.valid_csrf", return_value=True):
                self.assertIn(client.post("/sablier-enneige/golden", json=body).status_code, (200, 409))

    def test_never_stops_the_game(self):
        """The table of the habits missing: the clicks still count."""
        from app.events import habits
        from app.events.christmas import state, sync

        state(MEMBER_ID)
        with mock.patch.object(habits, "SUMS", ("no_such_column",)), self.assertLogs("app.events.habits", "ERROR"):
            self._set("last_tick = last_tick - INTERVAL '5 seconds', click_budget_at = click_budget_at - INTERVAL '5 seconds'")
            self.assertEqual(sync(MEMBER_ID, 10, hand={"n": 10})["accepted"], 10)
        self.assertGreater(state(MEMBER_ID)["total"], 0)

    def _verdict(self, times, how="hand", sums=None):
        """Verdict on a player who took these times (ms, None: missed) to catch golden snowflakes, one every 8 minutes."""
        from app.admin.automation import _level, _signs, _speed, _streak
        from app.events.habits import SUMS

        rows = [(self.now + timedelta(minutes=8 * i), "golden", "missed" if ms is None else how, ms, ms) for i, ms in enumerate(times)]
        golden = _speed(rows, "golden")
        signs = _signs({**dict.fromkeys(SUMS, 0.0), **(sums or {})}, rows, golden, _speed(rows, "gift"), _streak(rows), "fr")
        return _level(signs, golden["caught"] >= 20)

    def test_verdicts(self):
        human = [2100, 1300, 4800, None, 900, 3200, 1700, 2600, None, 7100, 1500, 2300] * 3
        self.assertEqual(self._verdict(human), "fine")
        self.assertEqual(self._verdict(human[:8]), "wait")
        self.assertEqual(self._verdict([300, 550, 120, 420] * 6), "doubt")           # always quick
        self.assertEqual(self._verdict([400, 700, 900, 1100, 650, 800] * 5), "look")  # a focused player
        self.assertEqual(self._verdict([2000, 2050, 1960, 2020] * 6), "doubt")       # always the same delay
        self.assertEqual(self._verdict([500, 700, 650, 2400, 600, None] * 5), "look")  # very quick, not always
        self.assertEqual(self._verdict(human[:3], how="script"), "script")
        self.assertEqual(self._verdict(human[:3], how="bare"), "wait")
        self.assertEqual(self._verdict([700] + [None] * 3 + human[:3] * 2, how="bare"), "look")  # maybe an old page
        self.assertEqual(self._verdict(human[:3] * 40), "fine")                      # 16 hours without a miss, but a hand
        self.assertEqual(self._verdict([400, 700, 900, 1100, 650, 800] * 20), "doubt")  # the same, very quick
        # An auto-clicker is allowed: the clicks alone never make a player suspicious
        clicks = {"batches": 100.0, "regular": 100.0, "clicks": 90000.0, "fake": 90000.0, "keyed": 90000.0, "still": 90000.0, "pace": 10000.0}
        self.assertEqual(self._verdict(human, sums=clicks), "fine")
        self.assertEqual(self._verdict(human[:3], sums=clicks), "wait")

    def test_clicking_run(self):
        """Longest time clicking, stopped by ten minutes of rest."""
        from app.admin.automation import _clicking
        from app.database import db

        clicks, at = 0, self.now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=20)
        for slot in range(60):
            clicks += 0 if slot in (0, 20) else 3000
            db.execute_sql("INSERT INTO event_snapshots (event_key, at, user_id, score, flakes, per_second, clicks, upgrades) "
                           "VALUES (%s, %s, %s, 1, 1, 1, %s, '{}')", ("sablier-enneige-2026", at + timedelta(minutes=10 * slot), MEMBER_ID, clicks))
        run = _clicking()[MEMBER_ID]
        self.assertEqual((run["seconds"], run["cps"]), (39 * 600, 5))

    def test_purchases(self):
        """Every purchase is written once, with what the page tells of it; a refused one is only counted."""
        from app.database import db
        from app.events.christmas import buy, state

        state(MEMBER_ID)
        self._set("flakes = 1000, total = 1000")
        self.assertIsNone(buy(MEMBER_ID, "mittens", 10, {"by": "hand", "ms": 640})[1])
        self.assertIsNone(buy(MEMBER_ID, "mittens", 1, {"by": "hand", "ms": None})[1])
        self.assertIsNone(buy(MEMBER_ID, "mittens", 1)[1])
        self._set("flakes = 0")
        self.assertEqual(buy(MEMBER_ID, "mittens", 10, {"by": "script", "ms": 1})[1], "price")
        rows = db.execute_sql("SELECT upgrade, levels, how, page_ms FROM event_buys WHERE user_id = %s", (MEMBER_ID,)).fetchall()
        self.assertCountEqual(rows, [("mittens", 10, "hand", 640), ("mittens", 1, "hand", None), ("mittens", 1, "bare", None)])
        self.assertEqual(self._habits()["refused"], 1)

    def _buyer(self, times, how="hand", buying=None, **sums):
        from app.admin.automation import _level, _signs, _speed, _streak
        from app.events.habits import SUMS

        buys = [(self.now + timedelta(minutes=i), "buy", how, None, ms) for i, ms in enumerate(times)]
        nothing = _speed([], "golden")
        return _level(_signs({**dict.fromkeys(SUMS, 0.0), **sums}, [], nothing, nothing, _streak([]), "fr", buys, buying), True)

    def test_buying_verdicts(self):
        human = [2100, 900, 6800, 15000, 400, 3200, 1700, 42000, 600, 7100] * 5
        self.assertEqual(self._buyer(human), "fine")
        self.assertEqual(self._buyer([None] * 300), "fine")                      # one after the other: no reaction to judge
        self.assertEqual(self._buyer([120, 300, 50, 210] * 3), "fine")           # too few
        self.assertEqual(self._buyer([120, 300, 50, 210] * 12), "fine")          # an auto-clicker or the mouse waiting on the button
        self.assertEqual(self._buyer([5000, 5040, 4980, 5100] * 6), "doubt")     # always the same delay
        self.assertEqual(self._buyer(human[:4], how="script"), "script")
        self.assertEqual(self._buyer([None] * 30, how="bare"), "look")           # maybe an old page
        self.assertEqual(self._buyer(human, refused=400.0), "look")
        self.assertEqual(self._buyer(human, buying={"seconds": 8 * 3600, "levels": 90}), "fine")
        self.assertEqual(self._buyer(human, buying={"seconds": 12 * 3600, "levels": 90}), "look")
        self.assertEqual(self._buyer(human, buying={"seconds": 40 * 3600, "levels": 90}), "look")

    def test_buying_run(self):
        """Longest time buying: a short rest goes on, an hour of rest or a hole in the snapshots stops it."""
        from app.admin.automation import _buying
        from app.database import db

        at, level = self.now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=20), 0
        for slot in range(70):
            if 41 <= slot <= 50:  # no snapshot
                level += 1
                continue
            level += 0 if slot in (0, 5, 6) or 13 <= slot <= 20 else 2
            db.execute_sql("INSERT INTO event_snapshots (event_key, at, user_id, score, flakes, per_second, clicks, upgrades) "
                           "VALUES (%s, %s, %s, 1, 1, 1, 0, %s)", ("sablier-enneige-2026", at + timedelta(minutes=10 * slot), MEMBER_ID,
                                                                    f'{{"mittens": {level}, "potato": {slot}}}'))
        run = _buying()[MEMBER_ID]
        self.assertEqual((run["seconds"], run["levels"]), (20 * 600, 40))

    def test_page(self):
        from app.admin.automation import compute_automation
        from app.database import db
        from app.events.christmas import state, sync

        for user_id in (ADMIN_ID, MEMBER_ID):
            state(user_id)
            db.execute_sql("UPDATE event_players SET total = 500, last_tick = last_tick - INTERVAL '5 seconds' WHERE user_id = %s", (user_id,))
            sync(user_id, 10, hand={"n": 10, "fake": 30})
        client = self.app.test_client()
        login(client)
        with self.app.test_request_context():
            self.assertEqual([p["level"] for p in compute_automation("fr")["players"]], ["wait", "wait"])
        self.assertEqual(client.get("/admin/game/automation").headers["Cache-Control"], "no-store")
