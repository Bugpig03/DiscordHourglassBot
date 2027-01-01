"""Christmas 2026 clicker: the server keeps the game (click budget, prices, production), the ranking and the badges."""

import os
import unittest
from datetime import datetime, timedelta
from unittest import mock

from tests.support import ADMIN_ID, MEMBER_ID, UNKNOWN_ID, get_app, login


class Christmas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = get_app()

    def setUp(self):
        from app.database import db, utc_now
        from app.events import christmas

        now = utc_now()
        self.env = mock.patch.dict(os.environ, {"EVENT_SABLIER_START": (now - timedelta(hours=1)).isoformat(),
                                                "EVENT_SABLIER_END": (now + timedelta(hours=1)).isoformat(),
                                                "EVENT_LETTERS_AT": (now - timedelta(minutes=1)).isoformat()})
        self.env.start()
        # The admin of the game is off the podium (test_christmas_end.py): here, a player like the others
        real = christmas._params
        patch = mock.patch.object(christmas, "_params", lambda *a, **k: {**real(*a, **k), "owner": 0})
        patch.start()
        self.addCleanup(patch.stop)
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
        from app.events.christmas import cost, rates, tier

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
        self.assertEqual((cost("sky_hourglass", 14) is None, cost("sky_hourglass", 15)), (False, None))  # stops at level 15
        self.assertEqual([n for n in range(1, 16) if tier(n, "sky_hourglass") > tier(n - 1, "sky_hourglass")], [4, 8, 12, 15])
        # x2 every 25 levels, spread over the levels (never less than the old x2 steps at 25, 50, 75 and 100)
        self.assertAlmostEqual(rates({"snowman": 24})[1], 24 * 0.2 * 2 ** (24 / 25))
        for level in range(1, 101):
            self.assertGreaterEqual(rates({"snowman": level})[1] + 1e-9, level * 0.2 * 2 ** (level // 25))
        self.assertAlmostEqual(rates({"snowman": 25})[1], 25 * 0.2 * 2)
        self.assertAlmostEqual(rates({"snowman": 100})[1], 100 * 0.2 * 16)
        self.assertEqual(rates({"mittens": 50})[0], 1 + 50 * 4)

    def test_end_game_upgrades(self):
        """Santa's gloves and the cosmic hourglass: opened by the celestial hourglass only, fewer levels, and a click
        bonus that follows the production of the celestial hourglass alone."""
        import json

        from app.database import db
        from app.events.christmas import MAX_CLICKS_PER_SECOND, added, buy, cost, is_open, rates, state, tier

        self.assertEqual((cost("santa_gloves", 0), cost("cosmic_hourglass", 0)), (2.5e12, 6e12))
        self.assertGreater(cost("santa_gloves", 0), cost("sky_hourglass", 0))
        self.assertIsNone(cost("santa_gloves", 10))
        self.assertIsNone(cost("cosmic_hourglass", 5))
        self.assertEqual([tier(n, "santa_gloves") for n in (2, 3, 5, 8, 10)], [0, 1, 2, 3, 4])
        village = {"snowman": 10, "comet": 3, "sky_hourglass": 8}
        click, second = rates(village)
        gloves = rates({**village, "santa_gloves": 10})
        sky = second - rates({**village, "sky_hourglass": 0})[1]
        self.assertAlmostEqual((gloves[0] - click) * MAX_CLICKS_PER_SECOND / sky, 0.14)
        # Another producer changes nothing to what they give
        more = {**village, "comet": 60}
        self.assertAlmostEqual((rates({**more, "santa_gloves": 10})[0] - rates(more)[0]) / (gloves[0] - click), 1)
        self.assertEqual(gloves[1], second)  # nothing without clicking
        # The last upgrades: a fixed production whatever the village, each level 25 % more than the one before
        for start in ({}, village, {**village, "bells": 1, "garlands": 1}):
            made = [rates({**start, "cosmic_hourglass": n})[1] - rates(start)[1] for n in range(4)]
            for got, wanted in zip(made, (0, 55e6, 123.75e6, 209.6875e6)):
                self.assertAlmostEqual(got, wanted, delta=1)

        # They raise the production alone: the clicks stay the same, with both pairs of gloves
        late = {"cosmic_hourglass": 5, "winter_heart": 5, "divine_elf": 5, "divine_snowman": 5, "reindeer": 5, "ice_queen": 5, "ice_king": 5}
        clicker = {**village, "mittens": 20, "frost_gloves": 1, "bells": 1, "santa_gloves": 3}
        self.assertAlmostEqual(rates({**clicker, **late})[0], rates(clicker)[0])

        # Each level adds 25 % more than the one before and costs 28 % more, the first level of an upgrade
        # adds 3 times what the last one of the upgrade before adds, for 3 times its price
        steps = [(cost(key, n), added(key, n + 1) - added(key, n), n == 0) for key in late for n in range(5)]
        for (price, more, _), (next_price, next_more, first) in zip(steps, steps[1:]):
            self.assertAlmostEqual(next_price / price, 3 if first else 1.28, delta=0.01)
            self.assertAlmostEqual(next_more / more, 3 if first else 1.25, delta=0.01)

        # The heart of winter opens with the cosmic hourglass, and both add up
        self.assertEqual((cost("winter_heart", 0), cost("winter_heart", 5)), (4.83e13, None))
        self.assertAlmostEqual(rates({**village, "cosmic_hourglass": 5, "winter_heart": 5})[1], second + added("cosmic_hourglass", 5) + added("winter_heart", 5))
        self.assertEqual([is_open("winter_heart", {"sky_hourglass": 20, "cosmic_hourglass": n}) for n in (1, 2)], [False, True])
        # The divine elf: five levels, opened by the heart of winter
        self.assertEqual((cost("divine_elf", 0), cost("divine_elf", 1), cost("divine_elf", 5)), (3.89e14, 4.9792e14, None))
        self.assertEqual([is_open("divine_elf", {"winter_heart": n}) for n in (1, 2)], [False, True])
        self.assertEqual([tier(n, "divine_elf") for n in (1, 2, 3, 4, 5)], [0, 1, 2, 3, 4])
        # The divine snowman, the reindeer, the ice queen, then the ice king: each one opens with the first level of the one before
        for key, before, price in (("divine_snowman", "divine_elf", 3.13e15), ("reindeer", "divine_snowman", 2.52e16),
                                   ("ice_queen", "reindeer", 2.03e17), ("ice_king", "ice_queen", 1.63e18)):
            with self.subTest(key=key):
                self.assertEqual((cost(key, 0), cost(key, 5)), (price, None))
                self.assertEqual([is_open(key, {before: n}) for n in (0, 1)], [False, True])

        state(ADMIN_ID)
        for sky, gloves_error, cosmic_error in ((2, "locked", "locked"), (3, None, "locked"), (4, None, "locked"), (5, None, None)):
            with self.subTest(sky=sky):
                db.execute_sql("UPDATE event_players SET flakes = 1e17, upgrades = %s WHERE user_id = %s",
                               (json.dumps({"sky_hourglass": sky}), ADMIN_ID))
                self.assertEqual(buy(ADMIN_ID, "santa_gloves")[1], gloves_error)
                self.assertEqual(buy(ADMIN_ID, "cosmic_hourglass", "max")[1], cosmic_error)
        self.assertEqual(state(ADMIN_ID)["levels"]["cosmic_hourglass"], 5)  # "max" stops at its own top

    def test_secret_duos(self):
        """A duo is only told to who found it, and each one has its effect."""
        import json

        from app.database import db
        from app.events.chat import emoji_of
        from app.events.christmas import duos, duos_found, golden, rates, state, sync

        half, both = {"elf": 100}, {"elf": 100, "workshop": 100}
        self.assertEqual([d["have"] for d in duos({}, "fr")], [[]] * 5)
        self.assertNotIn("Fabrique", json.dumps(duos(half, "fr"), ensure_ascii=False))
        self.assertEqual((duos(half, "fr")[1]["have"], duos(both, "fr")[1]["name"]), (["elf"], "La Fabrique"))
        self.assertEqual({e["code"] for e in emoji_of(both) if e["open"] and "duo" in e["code"]}, {":duo_factory:"})
        self.assertAlmostEqual(rates(both)[1], (rates(half)[1] + rates({"workshop": 100})[1]) * 1.03, delta=1)
        self.assertEqual(duos_found({"sleigh": 100, "north_star": 75}), {"duo_star"})
        # The duos of the end of the game: both at their highest level, and not even counted before both are open
        from app.events import christmas as game
        for key, *_text, pair in game.DUOS[5:]:
            self.assertEqual([level for _k, level in pair], [game.max_level(k) for k, _level in pair], key)
        end = {"sky_hourglass": 15, "cosmic_hourglass": 2}
        self.assertEqual([len(duos(x, "fr")) for x in ({"sky_hourglass": 4}, end, {**end, "divine_elf": 1}, {**end, "divine_elf": 1, "ice_queen": 1})], [5, 6, 7, 8])
        self.assertEqual(duos(end, "fr")[5]["have"], ["sky_hourglass"])

        def play(levels, more=""):
            state(MEMBER_ID)
            db.execute_sql("UPDATE event_players SET upgrades = %s, last_tick = NOW() AT TIME ZONE 'UTC', click_budget_at = "
                           f"(NOW() AT TIME ZONE 'UTC') - INTERVAL '10 seconds'{more} WHERE user_id = %s", (json.dumps(levels), MEMBER_ID))

        # A giant snowball: 2 s of production with the clicks, then nothing for 30 s; never without a click
        fight = {"mittens": 100, "snowman": 100}
        play(fight)
        self.assertEqual(sync(MEMBER_ID, 0)["snowball"], 0)
        self.assertAlmostEqual(sync(MEMBER_ID, 3)["snowball"], rates(fight)[1] * 2)
        self.assertEqual(sync(MEMBER_ID, 3)["snowball"], 0)
        # The two hourglasses: every temporary effect lasts 25 % longer, and gives exactly that much
        time = {"bear": 1, "sky_hourglass": 15, "cosmic_hourglass": 5}
        play(time, ", golden_at = (NOW() AT TIME ZONE 'UTC') - INTERVAL '2 seconds'")
        self.assertAlmostEqual(golden(MEMBER_ID)[0]["boost_left"], 75, delta=1)
        self.assertAlmostEqual(game.wake_bear(MEMBER_ID)[0]["bear_left"], 8 * 3600 * 1.25, delta=5)
        now = game.utc_now()
        self.assertAlmostEqual(game.bonus_seconds({"upgrades": time, "boost_until": now, "click_until": None}, now - timedelta(seconds=500), now), 75)
        # The halo: planned with the duo, then one upgrade makes twice as much, exactly while it shines; nothing without the duo
        guards = {"divine_elf": 5, "divine_snowman": 5, "snowman": 50, "elf": 50, "mittens": 9}
        play(guards)
        view = state(MEMBER_ID)
        self.assertEqual((view["halo"], view["halo_left"], view["halo_in"] > 15), (None, 0, True))
        clock = round(game._clock(game.utc_now()))
        for key, at, seconds in (("elf", clock - 10, 5), ("divine_elf", clock - 63, 2), ("snowman", clock + 50, 0)):
            with self.subTest(halo=key):
                levels = {**guards, game.HALO_AT: at, game.HALO_KEY: key}
                play(levels, ", total = 0, boost_until = NULL, click_until = NULL")
                db.execute_sql("UPDATE event_players SET last_tick = last_tick - INTERVAL '5 seconds' WHERE user_id = %s", (MEMBER_ID,))
                view, second = state(MEMBER_ID), rates(guards)[1]
                share = second - rates({**guards, key: 0})[1]
                self.assertAlmostEqual(view["total"], second * 5 + share * seconds, delta=(second + share) * 1.2)
                self.assertEqual(view["halo"], key if key == "elf" else None)
                self.assertAlmostEqual(view["per_second"], second + (share if key == "elf" else 0))
                self.assertGreaterEqual(view["halo_in"], 0 if key == "elf" else 40)
        chosen = set()
        for _ in range(200):
            levels = dict(guards)
            game._plan_halo(levels, game.utc_now())
            chosen.add(levels[game.HALO_KEY])
        self.assertEqual(chosen, {"divine_elf", "divine_snowman", "snowman", "elf"})
        play({"snowman": 50, game.HALO_AT: clock - 5, game.HALO_KEY: "snowman"})
        self.assertEqual((state(MEMBER_ID)["halo"], state(MEMBER_ID)["halo_in"]), (None, None))
        # The ice ball: 10 s every 2 min of the clock (12.5 with the two hourglasses), counted to the second
        ball, at = {"ice_queen": 5, "ice_king": 5}, datetime(2026, 12, 28, 12, 0, 0)
        for start, end_, seconds in ((0, 120, 10), (0, 5, 5), (8, 125, 7), (20, 110, 0), (0, 600, 50)):
            self.assertAlmostEqual(game.ball_seconds(ball, at + timedelta(seconds=start), at + timedelta(seconds=end_)), seconds)
        self.assertAlmostEqual(game.ball_seconds({**ball, **time}, at, at + timedelta(seconds=120)), 12.5)
        self.assertEqual((game.ball_left(ball, at + timedelta(seconds=4)), game.ball_left(ball, at + timedelta(seconds=11)), game.ball_left({}, at)), (6, 0, 0))
        # The magic forest: x4 instead of x2
        play({"fir_tree": 100, "aurora": 100}, ", golden_at = (NOW() AT TIME ZONE 'UTC') - INTERVAL '2 seconds'")
        self.assertEqual(golden(MEMBER_ID)[0]["boost_x"], 5)

    def test_evening_of_the_stars(self):
        """Stardust duo: +20 % from 20:00 to midnight in Paris, only for the time spent with the page open."""
        import json
        from datetime import datetime, timedelta

        from app.database import db
        from app.events import christmas as game

        duo = {"comet": 75, "north_star": 100}
        self.assertEqual(game.duos_found(duo), {"duo_stardust"})
        for utc, left in ((datetime(2026, 12, 25, 18, 59, 50), 0), (datetime(2026, 12, 25, 19), 4 * 3600),
                          (datetime(2026, 12, 25, 22, 59), 60), (datetime(2026, 12, 25, 23), 0)):
            self.assertEqual(game.star_left(duo, utc), left)
            self.assertEqual(game.star_left({"comet": 75}, utc), 0)

        per_second = game.rates(duo)[1]

        def made(now, gap, levels=duo):
            with mock.patch.object(game, "utc_now", lambda: now):  # during the event, whatever today is
                game.state(MEMBER_ID)
            db.execute_sql("UPDATE event_players SET flakes = 0, upgrades = %s, last_tick = %s, boost_until = NULL WHERE user_id = %s",
                           (json.dumps(levels), now - timedelta(seconds=gap), MEMBER_ID))
            with db.atomic():
                return game._load(MEMBER_ID, now, lock=True)["flakes"] / per_second

        old = game.start, game.end
        game.start, game.end = lambda: datetime(2026, 12, 20, 23), lambda: datetime(2026, 12, 31, 22, 59, 59)
        try:
            self.assertAlmostEqual(made(datetime(2026, 12, 25, 21), 30), 36)
            self.assertAlmostEqual(made(datetime(2026, 12, 25, 19, 0, 10), 30), 32)  # 10 s of it under the stars
            self.assertAlmostEqual(made(datetime(2026, 12, 25, 23, 0, 10), 30), 34)    # 20 s before midnight
            self.assertAlmostEqual(made(datetime(2026, 12, 25, 15), 30), 30)
            self.assertAlmostEqual(made(datetime(2026, 12, 25, 21), 600), 600)         # page closed
        finally:
            game.start, game.end = old

    def test_comet_price(self):
        """The price of the comet climbs by 30 % a level up to level 25, then by 5 %."""
        from app.events.christmas import cost

        self.assertAlmostEqual(cost("comet", 24), 3e9 * 1.3 ** 24, delta=1)
        self.assertAlmostEqual(cost("comet", 25) / cost("comet", 24), 1.05, places=6)
        self.assertAlmostEqual(cost("comet", 74), 3e9 * 1.3 ** 24 * 1.05 ** 50, delta=1e3)
        self.assertIsNone(cost("comet", 100))

    def test_bear(self):
        """The bear clicks 10 times a second until it falls asleep, page closed included; it fills
        the limit of clicks alone, except during a bonus; the ranking follows it."""
        import json

        from app.database import db
        from app.events.christmas import buy, cost, rates, standings, state, sync, wake_bear

        self.assertEqual((cost("bear", 0), cost("bear", 1)), (1e7, None))
        state(MEMBER_ID)
        self.assertEqual(wake_bear(MEMBER_ID)[1], "none")
        db.execute_sql("UPDATE event_players SET flakes = 1e7 WHERE user_id = %s", (MEMBER_ID,))
        game, error = buy(MEMBER_ID, "bear")
        self.assertIsNone(error)
        self.assertAlmostEqual(game["bear_left"], 8 * 3600, delta=2)

        levels = {"bear": 1, "mittens": 10, "hot_chocolate": 1}
        click = rates(levels)[0]

        def play(closed, awake_until, more=""):
            db.execute_sql("UPDATE event_players SET upgrades = %s, flakes = 0, total = 0, boost_until = NULL, click_until = NULL, "
                           f"last_tick = NOW() AT TIME ZONE 'UTC' - INTERVAL '{closed} seconds', click_budget_at = NOW() AT TIME ZONE 'UTC' - INTERVAL '{closed} seconds', "
                           f"bear_until = NOW() AT TIME ZONE 'UTC' + INTERVAL '{awake_until} seconds'{more} WHERE user_id = %s", (json.dumps(levels), MEMBER_ID))

        play(1000, 500)
        game = state(MEMBER_ID)
        self.assertAlmostEqual(game["total"] / click, 10_000, delta=30)
        self.assertAlmostEqual(game["per_second"], 10 * click)  # shown with the production
        play(1000, -400)  # fell asleep 400 s ago
        game = state(MEMBER_ID)
        self.assertAlmostEqual(game["total"] / click, 6000, delta=30)
        self.assertEqual((game["bear_left"], game["per_second"]), (0, 0))
        self.assertAlmostEqual(wake_bear(MEMBER_ID)[0]["bear_left"], 8 * 3600, delta=2)

        # Ranking of a closed page: the same total before the member comes back
        play(1000, -400, ", bear_rate = " + str(10 * click))
        self.assertAlmostEqual(standings(MEMBER_ID)["me"]["total"] / click, 6000, delta=30)

        # 10 seconds: 100 clicks of the bear, nothing more for the member's; the clicks made are still counted
        ahead = ", click_until = NOW() AT TIME ZONE 'UTC' + INTERVAL '30 seconds'"
        for clicks, together in ((0, 100), (40, 100), (150, 100)):
            with self.subTest(clicks=clicks):
                play(10, 500, ", clicks = 0")
                game = sync(MEMBER_ID, clicks)
                self.assertAlmostEqual(game["total"] / click, together, delta=2)
                self.assertEqual((game["accepted"], game["click_room"]), (0, 0))
                self.assertEqual(db.execute_sql("SELECT clicks FROM event_players WHERE user_id = %s", (MEMBER_ID,)).fetchone()[0], clicks)
        # With the duo, the bear throws the giant snowball (2 s of production) without any click, every 30 s
        db.execute_sql("UPDATE event_players SET upgrades = %s, snowball_at = NULL, click_until = NULL, bear_until = NOW() AT TIME ZONE 'UTC' + INTERVAL '1 hour' "
                       "WHERE user_id = %s", (json.dumps({"bear": 1, "mittens": 100, "snowman": 100}), MEMBER_ID))
        game = sync(MEMBER_ID, 0)
        self.assertAlmostEqual(game["snowball"], 2 * rates({"mittens": 100, "snowman": 100})[1], places=3)
        self.assertGreater(game["snowball_in"], 28)
        self.assertEqual(sync(MEMBER_ID, 0)["snowball"], 0)
        db.execute_sql("UPDATE event_players SET snowball_at = NULL, bear_until = NULL WHERE user_id = %s", (MEMBER_ID,))
        self.assertEqual(sync(MEMBER_ID, 0)["snowball"], 0)  # no bear awake: a click is needed

        # Page closed: the bear's snowballs count while it is awake, the same in the ranking, and none more on coming back
        both = {"bear": 1, "mittens": 100, "snowman": 100}
        per_click, per_second = rates(both)
        for awake_until, awake in ((500, 3000), (-1500, 1500), (-3100, 0)):
            with self.subTest(awake=awake):
                levels = both
                play(3000, awake_until, f", snowball_at = NULL, per_second = {per_second}, bear_rate = {10 * per_click}")
                due = per_second * 3000 + (10 * per_click + per_second * 2 / 30) * awake
                self.assertAlmostEqual(standings(MEMBER_ID)["me"]["total"] / due, 1, places=3)
                shown = standings(MEMBER_ID)["me"]["rate"]
                game = sync(MEMBER_ID, 0)
                self.assertAlmostEqual(shown / game["per_second"], 1, places=6)  # the same figure page open or closed
                self.assertAlmostEqual(game["total"] / due, 1, places=3)
                self.assertEqual(game["snowball"], 0)
        play(20, 500, ", snowball_at = NOW() AT TIME ZONE 'UTC'")  # page open: only the ones thrown
        self.assertAlmostEqual(state(MEMBER_ID)["total"] / (20 * (per_second + 10 * per_click)), 1, places=2)
        levels = {"bear": 1, "mittens": 10, "hot_chocolate": 1}

        # Clicks x5: up to 100 of the member's on top, each one five times; asleep, 200
        for awake, clicks, together in ((500, 40, 300), (500, 150, 600), (-60, 300, 1000)):
            with self.subTest(awake=awake, clicks=clicks):
                play(10, awake)
                db.execute_sql("UPDATE event_players SET clicks = 0" + ahead + " WHERE user_id = %s", (MEMBER_ID,))
                self.assertAlmostEqual(sync(MEMBER_ID, clicks)["total"] / click, together, delta=12)

    def test_clicks_beside_the_bear(self):
        """A minute as the page plays it (a sync every 3 s): beside the bear awake, clicking by hand brings nothing, bonus aside."""
        import json

        from app.database import db
        from app.events import christmas as game

        levels = {"bear": 1, "mittens": 10, "snowman": 10}
        click, second = game.rates(levels)
        moment = game.utc_now()

        def minute(a_second, awake=3600, bonus=0):
            """Snowflakes made in 60 s with this many clicks a second, and the clicks counted for the figures."""
            clock = [moment]
            with mock.patch.object(game, "utc_now", lambda: clock[0]):
                game.state(MEMBER_ID)
                db.execute_sql("UPDATE event_players SET upgrades = %s, flakes = 0, total = 0, clicks = 0, boost_until = NULL, last_tick = %s, click_budget_at = %s, "
                               "golden_at = %s, gift_at = %s, bear_until = %s, click_until = %s WHERE user_id = %s",
                               (json.dumps(levels), moment, moment, moment + timedelta(hours=1), moment + timedelta(hours=1), moment + timedelta(seconds=awake),
                                moment + timedelta(seconds=bonus) if bonus else None, MEMBER_ID))
                for _ in range(20):
                    clock[0] += timedelta(seconds=3)
                    out = game.sync(MEMBER_ID, a_second * 3)
            return (out["total"] - 60 * second) / click, out["clicks"]

        for a_second in (0, 5, 12, 20):
            with self.subTest(a_second=a_second):
                made, counted = minute(a_second)
                self.assertAlmostEqual(made, 600, delta=0.01)  # the bear alone: 10 a second
                self.assertEqual(counted, a_second * 60)
        self.assertAlmostEqual(minute(5, awake=-1)[0], 300, delta=0.01)  # asleep: the member's own
        self.assertAlmostEqual(minute(20, awake=-1)[0], 600, delta=0.01)
        # 30 s of clicks x5, each with a little of the production: 10 a second more for the member (those sent once it is over count once), then nothing
        self.assertAlmostEqual(minute(10, bonus=30)[0], 600 + 270 * (5 + game.FRENZY_WORTH * second / click) + 30, delta=0.01)

    def test_tree(self):
        """25 December, from 9:00 to midnight in Paris: five gifts one after the other: bonuses until midnight, the Santa emoji, a joke."""
        import json

        from app.database import db
        from app.events import chat
        from app.events import christmas as game

        self.assertEqual((game.TREE_START, game.TREE_END), (datetime(2026, 12, 25, 8), datetime(2026, 12, 25, 23)))  # UTC
        levels = {"snowman": 10}
        codes = [":santa:", ":kiss:"]

        def won():
            """The emoji of the tree the member has; the others are never listed."""
            both = [e for e in chat.emoji_of(chat.levels_of(MEMBER_ID)) if e["code"] in codes]
            self.assertEqual([e["open"] for e in both], [not e["hidden"] for e in both])
            return [e["code"] for e in both if e["open"]]

        def at(moment):
            return mock.patch.object(game, "utc_now", lambda: moment)

        dates = mock.patch.dict(os.environ, {"EVENT_SABLIER_START": game.START.isoformat(), "EVENT_SABLIER_END": game.END.isoformat()})
        dates.start()
        self.addCleanup(dates.stop)
        with at(game.TREE_START - timedelta(seconds=1)):
            game.state(MEMBER_ID)
        db.execute_sql("UPDATE event_players SET upgrades = %s, last_tick = %s WHERE user_id = %s", (json.dumps(levels), game.TREE_START, MEMBER_ID))
        with at(game.TREE_START - timedelta(seconds=1)):
            self.assertIsNone(game.state(MEMBER_ID)["tree"])
            self.assertEqual(game.open_tree(MEMBER_ID)[1], "closed")
        with at(game.TREE_START):
            self.assertEqual(game.state(MEMBER_ID)["tree"], {"opened": 0, "total": 5, "left": 15 * 3600})
            for number, kind in enumerate(game.TREE_GIFTS, start=1):
                self.assertEqual(won(), codes[:max(0, number - 4)])
                before = game.state(MEMBER_ID)
                view, error = game.open_tree(MEMBER_ID)
                self.assertIsNone(error)
                self.assertEqual((view["gift"]["number"], view["gift"]["kind"], view["tree"]["opened"]), (number, kind, number))
                self.assertEqual(view["total"], before["total"])
                for wait, sooner in (("gift_in", "more_gifts"), ("golden_in", "more_golden")):  # the one planned comes sooner
                    self.assertAlmostEqual(view[wait], before[wait] / (1.5 if kind == sooner else 1), places=3)
            total = view["total"]
            self.assertEqual(game.open_tree(MEMBER_ID)[1], "empty")
            self.assertEqual(game.state(MEMBER_ID)["total"], total)
            self.assertEqual(won(), codes)
            self.assertEqual(game.rates(chat.levels_of(MEMBER_ID)), game.rates(levels))  # kept with the levels, changes no figure
            # The golden snowflake lasts 90 s, and is paid 90 s even when the page only syncs at the end
            db.execute_sql("UPDATE event_players SET golden_at = %s, total = 0, flakes = 0 WHERE user_id = %s", (game.TREE_START, MEMBER_ID))
            with mock.patch.object(game.random, "uniform", lambda low, high: high):
                view, error = game.golden(MEMBER_ID)
                self.assertIsNone(error)
            self.assertEqual((view["boost_left"], view["golden_in"]), (90, game.GOLDEN_EVERY[1] / 1.5))
            self.assertEqual(view["bonus_seconds"], 60)  # a Frenzy keeps its time
            db.execute_sql("UPDATE event_players SET gift_at = %s WHERE user_id = %s", (game.TREE_START, MEMBER_ID))
            with mock.patch.object(game.random, "uniform", lambda low, high: high), mock.patch.object(game, "GIFTS", ((100, "clicks", 5),)):
                self.assertEqual(game.open_gift(MEMBER_ID)[0]["gift_in"], game.GIFT_EVERY[1] / 1.5)
        with at(game.TREE_START + timedelta(seconds=100)):
            self.assertAlmostEqual(game.state(MEMBER_ID)["total"], game.rates(levels)[1] * (100 + 2 * 90))
        # Midnight: the bonuses stop, a boost already running keeps its time
        with at(game.TREE_END - timedelta(seconds=10)):
            game.state(MEMBER_ID)
            db.execute_sql("UPDATE event_players SET golden_at = %s, total = 0 WHERE user_id = %s", (game.TREE_END - timedelta(seconds=10), MEMBER_ID))
            game.golden(MEMBER_ID)
        with at(game.TREE_END + timedelta(seconds=90)):
            self.assertAlmostEqual(game.state(MEMBER_ID)["total"], game.rates(levels)[1] * (100 + 2 * 90))
            self.assertEqual([game.tree_x(chat.levels_of(MEMBER_ID), k) for k in game.TREE_GIFTS[:3]], [1, 1, 1])
            self.assertEqual(game.golden_seconds(chat.levels_of(MEMBER_ID), game.TREE_END), 60)
        # Gone, the emoji stays with who won it and cannot be written by the others
        with at(game.TREE_END):
            self.assertIsNone(game.state(ADMIN_ID)["tree"])
            self.assertEqual(game.open_tree(ADMIN_ID)[1], "closed")
        for code in codes:
            self.assertEqual(chat.clean(code, chat.levels_of(MEMBER_ID)), (code, None))
            self.assertEqual(chat.clean(code, chat.levels_of(ADMIN_ID))[1], "locked")

    def test_gift(self):
        from app.database import db
        from app.events import christmas as game

        view = game.state(MEMBER_ID)
        self.assertGreater(view["gift_in"], 100)
        self.assertEqual(game.open_gift(MEMBER_ID)[1], "early")
        falling = ("UPDATE event_players SET upgrades = '{\"snowman\": 10}', boost_until = NULL, last_tick = NOW() AT TIME ZONE 'UTC', "
                   "gift_at = (NOW() AT TIME ZONE 'UTC') - INTERVAL '%s seconds' WHERE user_id = %s")
        rate = game.rates({"snowman": 10})[1]
        for kind, value in (("minutes", 5), ("clicks", 20)):
            with self.subTest(kind=kind), mock.patch.object(game, "GIFTS", ((100, kind, value),)):
                db.execute_sql(falling, (20, MEMBER_ID))
                before = game.state(MEMBER_ID)["total"]
                view, error = game.open_gift(MEMBER_ID)
                self.assertIsNone(error)
                self.assertGreater(view["gift_in"], game.GIFT_EVERY[0] - 10)
                self.assertEqual(game.open_gift(MEMBER_ID)[1], "early")  # opened once only
                if kind == "minutes":
                    self.assertAlmostEqual(view["total"] - before, rate * 300, delta=rate)
                else:
                    each = 20 + rate * game.FRENZY_WORTH  # the click multiplied, and a little of the production
                    self.assertEqual(view["click_x"], 20)
                    self.assertAlmostEqual(view["per_click"], each)
                    db.execute_sql("UPDATE event_players SET click_budget_at = click_budget_at - INTERVAL '10 seconds' WHERE user_id = %s", (MEMBER_ID,))
                    self.assertAlmostEqual(game.sync(MEMBER_ID, 5)["total"] - view["total"], 5 * each, delta=rate)
                    # The bonuses that last count, the golden snowflake only on the click itself; over, a click is a click again
                    plain = {"upgrades": {"snowman": 10}, "click_until": game.utc_now() + timedelta(seconds=30), "bells": {1: 0, 2: 0}, "boost_until": game.utc_now() + timedelta(seconds=30), "boost_x": 3}
                    with mock.patch.object(game, "party", lambda now=None: False):
                        self.assertAlmostEqual(game.frenzy_worth(plain, game.utc_now()), rate * game.FRENZY_WORTH * 1.2)
                    self.assertEqual(game.frenzy_worth({**plain, "click_until": None}, game.utc_now()), 0)
        # The rare emoji: once, then a big gift instead
        from app.events import chat
        for expected in ("emoji", "minutes"):
            with mock.patch.object(game, "GIFTS", ((100, "emoji", 0), (0, "clicks", 20))):
                state = chat.levels_of(MEMBER_ID)
                self.assertEqual(any(e["open"] for e in chat.emoji_of(state) if e["key"] == game.RARE_EMOJI), expected == "minutes")
                db.execute_sql("UPDATE event_players SET gift_at = (NOW() AT TIME ZONE 'UTC') - INTERVAL '20 seconds' WHERE user_id = %s", (MEMBER_ID,))
                self.assertEqual(game.open_gift(MEMBER_ID)[0]["gift"]["kind"], expected)
        # Shared: each player online gets a minute of their own production, the others nothing, and the chat tells it
        db.execute_sql("DELETE FROM event_chat")
        for user_id, seen in ((ADMIN_ID, 10), (UNKNOWN_ID, 600)):
            game.state(user_id)
            db.execute_sql("UPDATE event_players SET total = 0, flakes = 0, per_second = 5, last_tick = (NOW() AT TIME ZONE 'UTC') - INTERVAL '%s seconds' "
                           "WHERE user_id = %s", (seen, user_id))
        with mock.patch.object(game, "GIFTS", ((100, "shared", 1), (0, "clicks", 20))):
            db.execute_sql("UPDATE event_players SET gift_at = (NOW() AT TIME ZONE 'UTC') - INTERVAL '20 seconds' WHERE user_id = %s", (MEMBER_ID,))
            self.assertEqual(game.open_gift(MEMBER_ID)[0]["gift"]["players"], 1)
        totals = dict(db.execute_sql("SELECT user_id, total FROM event_players").fetchall())
        self.assertEqual((totals[ADMIN_ID], totals[UNKNOWN_ID]), (300, 0))
        said = chat.messages(ADMIN_ID)["messages"]
        self.assertEqual([(m["shared"], m["body"], m["user_id"]) for m in said], [(True, "", str(MEMBER_ID))])
        self.assertEqual(chat.clean(chat.SHARED, {})[0], "shared")  # nobody can write that line by hand
        db.execute_sql("DELETE FROM event_chat")
        # A weaker boost never replaces a stronger one still running
        now = game.utc_now()
        running = {"boost_x": 4, "boost_until": now + timedelta(seconds=10)}
        game._start_boost(running, now, 3)
        self.assertEqual((running["boost_x"], game.boost_left(running, now)), (4, 60))
        # Missed: too late to open it, another one is planned
        db.execute_sql(falling, (game.GIFT_WINDOW + 5, MEMBER_ID))
        self.assertEqual(game.open_gift(MEMBER_ID)[1], "early")
        self.assertGreater(game.state(MEMBER_ID)["gift_in"], 200)
        self.assertEqual(sum(g[0] for g in game.GIFTS), 100)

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

    def test_admin_setup(self):
        """Phone or computer and potato mode: told by the page, counted by the server, no effect on the game."""
        from app.admin.game import compute_game
        from app.database import db
        from app.events import christmas as game

        phone = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) Mobile Safari/537.36"}
        pc = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        client = self.app.test_client()
        login(client, MEMBER_ID)
        client.get("/sablier-enneige")
        with client.session_transaction() as session:
            token = session["csrf_token"]
        game.state(MEMBER_ID)
        db.execute_sql("UPDATE event_players SET upgrades = '{\"snowman\": 2}' WHERE user_id = %s", (MEMBER_ID,))

        def play(headers, seconds, **body):
            db.execute_sql("UPDATE event_players SET last_tick = (NOW() AT TIME ZONE 'UTC') - INTERVAL '%s seconds' WHERE user_id = %s", (seconds, MEMBER_ID))
            answer = client.post("/sablier-enneige/sync", json={"clicks": 1, **body}, headers={"X-CSRF-Token": token, **headers})
            self.assertEqual(answer.status_code, 200)

        def setup():
            with self.app.test_request_context():
                player = next(p for p in compute_game("fr")["players"] if p["id"] == str(MEMBER_ID))
            return player["device"], round(player["on_mobile"]), round(player["on_pc"]), player["potato"], player["levels"]

        game.sync(MEMBER_ID, 1)
        self.assertEqual(setup(), (None, 0, 0, None, {"snowman": 2}))
        play(pc, 5000)  # a page still open from before: no potato mode told, a long absence is not play time
        self.assertEqual(setup(), ("pc", 0, 0, None, {"snowman": 2}))
        play(phone, 30, potato=True)
        self.assertEqual(setup(), ("mobile", 30, 0, True, {"snowman": 2}))
        play(pc, 40, potato=False)
        play(pc, 10, potato="yes")  # nonsense is ignored
        self.assertEqual(setup(), ("pc", 30, 50, False, {"snowman": 2}))
        self.assertEqual(game.rates({"snowman": 2, "on_mobile": 30, "on_pc": 50, "potato": 1}), game.rates({"snowman": 2}))

    def test_admin_figures(self):
        """Admin section of the game: live totals, gains and clicks read from the snapshots, levels and duos; reading
        it changes nothing."""
        from app.admin.game import compute_game
        from app.database import db, utc_now
        from app.events.christmas import KEY, sync

        db.execute_sql("DELETE FROM event_snapshots")
        db.execute_sql("DELETE FROM event_chat")
        sync(ADMIN_ID, 20)
        sync(MEMBER_ID, 10)
        db.execute_sql("UPDATE event_players SET total = 1000, flakes = 400, clicks = 50, per_second = 0, "
                       "upgrades = '{\"mittens\": 100, \"snowman\": 100, \"gone\": 3}' WHERE user_id = %s", (ADMIN_ID,))
        now = utc_now()
        for hours, score, clicks in ((3, 100, 10), (2, 300, 30)):
            db.execute_sql("INSERT INTO event_snapshots (event_key, at, user_id, score, flakes, per_second, clicks, upgrades) "
                           "VALUES (%s, %s, %s, %s, 0, 5, %s, '{}')", (KEY, now - timedelta(hours=hours), ADMIN_ID, score, clicks))
        before = db.execute_sql("SELECT * FROM event_players ORDER BY user_id").fetchall()
        with self.app.test_request_context():
            data = compute_game("fr")
        self.assertEqual(db.execute_sql("SELECT * FROM event_players ORDER BY user_id").fetchall(), before)
        first = data["players"][0]
        self.assertEqual((first["id"], first["rank"], first["total"], first["flakes"], first["clicks"]), (str(ADMIN_ID), 1, 1000, 400, 50))
        self.assertEqual((first["hour"], first["day"]), (700, None))  # 300 two hours ago, nothing recorded a day ago
        self.assertEqual(first["levels"], {"mittens": 100, "snowman": 100})
        self.assertEqual(first["duos"], ["duo_snowball"])
        self.assertEqual(data["timeline"]["total"], [100, 300])
        self.assertEqual((data["timeline"]["clicks"], data["timeline"]["clickers"]), ([None, 20], [None, 1]))
        self.assertEqual(next(d["players"] for d in data["duos"] if d["key"] == "duo_snowball"), [first["name"]])
        self.assertEqual(next((u["owners"], u["maxed"]) for u in data["upgrades"] if u["key"] == "snowman"), (1, 1))
        db.execute_sql("DELETE FROM event_snapshots")

    def test_admin_wiki(self):
        """Wiki of the game: prices, effects and gains of each level are those of the rules, in the village asked."""
        from app.admin.game import compute_wiki
        from app.database import db
        from app.events.christmas import BY_KEY, UPGRADES, cost, max_level, rates, sync

        sync(ADMIN_ID, 20)
        db.execute_sql("UPDATE event_players SET total = 1000, upgrades = '{\"snowman\": 7, \"bells\": 1, \"elf\": 3}' WHERE user_id = %s", (ADMIN_ID,))
        with self.app.test_request_context():
            wiki, empty = compute_wiki("fr", str(ADMIN_ID)), compute_wiki("fr", "")
        self.assertEqual([i["key"] for i in wiki["items"]], [u[0] for u in UPGRADES])
        self.assertEqual((wiki["player"], empty["player"]), (str(ADMIN_ID), ""))
        levels = {"snowman": 7, "bells": 1, "elf": 3}
        for item in wiki["items"]:
            with self.subTest(item=item["key"]):
                rows = item["levels"]
                self.assertEqual(len(rows), 1 if BY_KEY[item["key"]][6] in ("click_mult", "auto_mult", "click_share", "helper") else max_level(item["key"]))
                self.assertEqual([r["price"] for r in rows], [cost(item["key"], n) for n in range(len(rows))])
                self.assertAlmostEqual(rows[-1]["spent"], sum(r["price"] for r in rows), delta=rows[-1]["spent"] * 1e-9)
                click, second = rates({**levels, item["key"]: len(rows)})
                self.assertEqual((rows[-1]["click"], rows[-1]["rate"]), (click, second))
        # Every entry of the list has its page, whatever the language; the odds of a gift make 100 %
        from app.admin.game import wiki_groups
        for lang in ("fr", "en"):
            with self.app.test_request_context():
                full = compute_wiki(lang, str(ADMIN_ID))
                listed = [i["key"] for g in wiki_groups(lang) for i in g["items"]]
            self.assertEqual(sorted(listed), sorted(i["key"] for i in full["items"] + full["pages"]))
            self.assertNotIn("{", "".join(p["what"] + "".join(map(str, sum(p["notes"], []))) for p in full["pages"]))
        gift = next(p for p in wiki["pages"] if p["key"] == "event_gift")
        self.assertAlmostEqual(sum(row[1]["percent"] for row in gift["table"]["rows"]), 1)
        # Alone in an empty village, a producer makes exactly the effect told
        snowman = next(i for i in empty["items"] if i["key"] == "snowman")["levels"]
        for row in snowman:
            self.assertAlmostEqual(row["effect"], row["rate"])
        self.assertEqual([r["level"] for r in snowman if r["tier"]], [25, 50, 75, 100])
        self.assertEqual(next(i["level"] for i in wiki["items"] if i["key"] == "snowman"), 7)

    def test_click_budget(self):
        from app.events.christmas import sync

        first = sync(ADMIN_ID, 10_000)
        self.assertLessEqual(first["accepted"], 10 * 3)  # a fresh game only has a couple of seconds of budget
        second = sync(ADMIN_ID, 500)
        self.assertLessEqual(second["accepted"], 5)  # the budget was used: almost nothing more right away

        # 10 a second, 20 for the seconds of a bonus (a golden snowflake and a click multiplier at once count once)
        from app.database import db
        ago = "NOW() AT TIME ZONE 'UTC' - INTERVAL '{} seconds'"
        ahead = "NOW() AT TIME ZONE 'UTC' + INTERVAL '30 seconds'"
        for boost, click, expected in (("NULL", "NULL", 100), (ahead, "NULL", 200), ("NULL", ahead, 200), (ahead, ahead, 200), (ago.format(6), "NULL", 140)):
            with self.subTest(boost=boost, click=click):
                db.execute_sql(f"UPDATE event_players SET last_tick = {ago.format(10)}, click_budget_at = {ago.format(10)}, "
                               f"boost_until = {boost}, click_until = {click} WHERE user_id = %s", (ADMIN_ID,))
                self.assertAlmostEqual(sync(ADMIN_ID, 1000)["accepted"], expected, delta=2)
                self.assertLessEqual(sync(ADMIN_ID, 1000)["accepted"], 5)
        db.execute_sql("UPDATE event_players SET boost_until = NULL, click_until = NULL WHERE user_id = %s", (ADMIN_ID,))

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
        # Falling now: caught, everything x3 for a minute (10 snowmen: 2/s become 6/s, a click 1 becomes 3)
        db.execute_sql("UPDATE event_players SET upgrades = '{\"snowman\": 10}', per_second = 2, "
                       "golden_at = (NOW() AT TIME ZONE 'UTC') - INTERVAL '2 seconds' WHERE user_id = %s", (MEMBER_ID,))
        game, error = golden(MEMBER_ID)
        self.assertIsNone(error)
        self.assertAlmostEqual(game["boost_left"], 60, delta=1)
        rate = 10 * 0.2 * 2 ** (10 / 25)  # 10 snowmen
        self.assertAlmostEqual(game["per_second"], rate * 3)
        self.assertAlmostEqual(game["per_click"], 3)
        self.assertGreater(game["golden_in"], 230)  # the next one is 4 to 12 minutes away
        self.assertEqual(golden(MEMBER_ID)[1], "early")  # caught once only
        before = game["total"]
        db.execute_sql("UPDATE event_players SET click_budget_at = click_budget_at - INTERVAL '10 seconds' WHERE user_id = %s", (MEMBER_ID,))
        self.assertAlmostEqual(sync(MEMBER_ID, 5)["total"] - before, 5 * 3, delta=1)  # clicks count three times
        # The boost covered 20 of the last 100 seconds: 100 x 2 + 20 x 4 more
        db.execute_sql("UPDATE event_players SET last_tick = last_tick - INTERVAL '100 seconds', "
                       "boost_until = (NOW() AT TIME ZONE 'UTC') - INTERVAL '80 seconds' WHERE user_id = %s", (MEMBER_ID,))
        before = state(MEMBER_ID)["total"]
        db.execute_sql("UPDATE event_players SET last_tick = last_tick - INTERVAL '100 seconds', "
                       "boost_until = (NOW() AT TIME ZONE 'UTC') - INTERVAL '80 seconds' WHERE user_id = %s", (MEMBER_ID,))
        after = state(MEMBER_ID)
        self.assertAlmostEqual(after["total"] - before, 100 * rate + 20 * 2 * rate, delta=2)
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
        # Its second step stays secret until the first one is reached
        self.assertEqual((christmas.community()["step"], christmas.community()["goal"]), (1, 1e15))
        self.assertNotIn("étape 2", self.app.test_client().get("/sablier-enneige").get_data(as_text=True))
        with mock.patch.object(christmas, "COMMUNITY_GOAL", 600):
            self.assertEqual((christmas.community()["step"], christmas.community()["goal"]), (2, 1e16))
            page = self.app.test_client().get("/sablier-enneige").get_data(as_text=True)
            self.assertIn("étape 2", page)
            self.assertNotIn("étape 3", page)
            self.assertNotIn("étape 3", self.app.test_client().get("/sablier-enneige/ranking").get_data(as_text=True))
        with mock.patch.object(christmas, "COMMUNITY_GOAL", 300), mock.patch.object(christmas, "COMMUNITY_GOAL_2", 600):
            self.assertEqual((christmas.community()["step"], christmas.community()["goal"]), (3, 1e17))
            page = self.app.test_client().get("/sablier-enneige").get_data(as_text=True)
            self.assertIn("étape 3", page)
            self.assertNotIn("étape 4", page)
            self.assertIn("Tous ensemble II Neige", page)
        with mock.patch.object(christmas, "COMMUNITY_GOAL", 200), mock.patch.object(christmas, "COMMUNITY_GOAL_2", 300), mock.patch.object(christmas, "COMMUNITY_GOAL_3", 600):
            self.assertEqual((christmas.community()["step"], christmas.community()["goal"], christmas.community()["reached"]), (4, 1e18, 3))
            page = self.app.test_client().get("/sablier-enneige").get_data(as_text=True)
            self.assertIn("étape 4", page)
            self.assertIn("Tous ensemble III Neige", page)  # the badge earned so far
            from app.admin.game import compute_wiki
            with self.app.test_request_context():
                self.assertTrue(compute_wiki("fr", str(ADMIN_ID)))
            with mock.patch.object(christmas, "COMMUNITY_GOAL_4", 650):  # the last one reached: it stays there, full
                self.assertEqual((christmas.community()["step"], christmas.community()["reached"]), (4, 4))
                self.assertIn("Tous ensemble IV Neige", self.app.test_client().get("/sablier-enneige").get_data(as_text=True))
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
        # Both steps reached: the better badge instead of the first one
        db.execute_sql("DELETE FROM event_badges")
        with mock.patch.dict(os.environ, {"EVENT_SABLIER_END": "2000-01-01T00:00:00"}), mock.patch.object(christmas, "COMMUNITY_GOAL", 300), \
                mock.patch.object(christmas, "COMMUNITY_GOAL_2", 600):
            self.assertTrue(award())
        with self.app.test_request_context():
            badges = event_badges(MEMBER_ID, "fr")
        self.assertEqual([b["tier_label"] for b in badges], ["Top 2 Neige 2026", "Tous ensemble II Neige 2026", "Participant Neige 2026"])
        self.assertEqual((badges[1]["rarity"], badges[1]["id"]), ("mythic", "sablier-enneige-2026_together2"))
        # The three steps
        db.execute_sql("DELETE FROM event_badges")
        with mock.patch.dict(os.environ, {"EVENT_SABLIER_END": "2000-01-01T00:00:00"}), mock.patch.object(christmas, "COMMUNITY_GOAL", 200), \
                mock.patch.object(christmas, "COMMUNITY_GOAL_2", 300), mock.patch.object(christmas, "COMMUNITY_GOAL_3", 600):
            self.assertTrue(award())
        with self.app.test_request_context():
            badges = event_badges(MEMBER_ID, "fr")
        self.assertEqual([b["tier_label"] for b in badges], ["Top 2 Neige 2026", "Tous ensemble III Neige 2026", "Participant Neige 2026"])
        # The four steps
        db.execute_sql("DELETE FROM event_badges")
        with mock.patch.dict(os.environ, {"EVENT_SABLIER_END": "2000-01-01T00:00:00"}), mock.patch.object(christmas, "goal_steps", lambda: (200, 300, 400, 600)):
            self.assertTrue(award())
        with self.app.test_request_context():
            badges = event_badges(MEMBER_ID, "fr")
        self.assertEqual([b["tier_label"] for b in badges], ["Top 2 Neige 2026", "Tous ensemble IV Neige 2026", "Participant Neige 2026"])
        self.assertNotIn("étape 3", self.app.test_client().get("/sablier-enneige").get_data(as_text=True))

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
