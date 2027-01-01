"""End of the Christmas event: the game frozen as it was, the recap and the results, the chat open a few days more, the
part of the Wrapped."""

import json
import os
import unittest
from datetime import timedelta
from unittest import mock
from xml.etree import ElementTree

from tests.support import ADMIN_ID, MEMBER_ID, UNKNOWN_ID, get_app, login

LEVELS = '{"snowman": 30, "mittens": 12}'


class ChristmasEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = get_app()

    def setUp(self):
        from app.database import db, utc_now
        from app.events import christmas, recap

        self.now = utc_now()
        self.env = self._event(-24, 1)
        self.env.start()
        # The admin of the game has no place: here, only where a test says so
        real = christmas._params
        self.owner = 0
        patch = mock.patch.object(christmas, "_params", lambda *a, **k: {**real(*a, **k), "owner": self.owner})
        patch.start()
        self.addCleanup(patch.stop)
        for table in ("event_players", "event_badges", "event_marks", "event_mark_log", "event_habits", "event_catches", "event_buys", "event_honey", "event_sled", "event_bells", "event_chat", "event_snapshots"):
            db.execute_sql("DELETE FROM " + table)
        recap._results = None

    def tearDown(self):
        from app.database import db
        from app.events import recap

        self.env.stop()
        db.execute_sql("DELETE FROM event_snapshots")
        db.execute_sql("DELETE FROM event_chat")
        db.execute_sql("DELETE FROM event_marks")
        recap._results = None

    def _event(self, start: float, end: float):
        return mock.patch.dict(os.environ, {"EVENT_SABLIER_START": (self.now + timedelta(hours=start)).isoformat(),
                                            "EVENT_SABLIER_END": (self.now + timedelta(hours=end)).isoformat(),
                                            "EVENT_LETTERS_AT": (self.now - timedelta(minutes=1)).isoformat()})

    def _players(self):
        """Two players: the admin first (one gift of 2 flakes a second until the end), the member second."""
        from app.database import db
        from app.events.christmas import state

        for user_id, total, clicks, play in ((ADMIN_ID, 5e6, 700, 7200), (MEMBER_ID, 2e6, 900, 3600)):
            state(user_id)
            db.execute_sql("UPDATE event_players SET total = %s, flakes = 1000, clicks = %s, play_seconds = %s, upgrades = %s, per_second = 2, "
                           "last_tick = %s WHERE user_id = %s", (total, clicks, play, LEVELS, self.now - timedelta(hours=2), user_id))
        # 10 hours of snapshots: 100 clicks an hour, 400 in one of them for the member
        for hour in range(10):
            for user_id, extra in ((ADMIN_ID, 0), (MEMBER_ID, 300 if hour >= 5 else 0)):
                db.execute_sql("INSERT INTO event_snapshots (event_key, user_id, at, score, flakes, per_second, clicks, upgrades) SELECT event_key, user_id, "
                               "date_trunc('hour', %s::timestamp), %s, 0, 2, %s, upgrades FROM event_players WHERE user_id = %s",
                               (self.now - timedelta(hours=12 - hour), 10.0 ** hour, 100 * hour + extra, user_id))

    def _rows(self):
        from app.database import db
        return db.execute_sql("SELECT * FROM event_players ORDER BY user_id").fetchall()

    def test_wrapped_badge(self):
        """One badge per open year, for who was active: it leads to the Wrapped, and names the style once it was opened."""
        from app.database import db
        from app.events.badges import event_badges
        from app.tools import wrapped as wr

        def clean():
            wr._stored.clear()
            db.execute_sql("DELETE FROM wrapped_population")
            db.execute_sql("DELETE FROM wrapped_results")
        clean()
        self.addCleanup(clean)
        with mock.patch.object(wr, "is_open", lambda *a: True):
            self.assertEqual(event_badges(MEMBER_ID, "fr"), [])   # nothing stored: nothing computed
            db.execute_sql("INSERT INTO wrapped_population (year, data) VALUES (2026, %s)", (json.dumps({str(MEMBER_ID): [7200, 1500, 12], str(ADMIN_ID): [0, 0, 0]}),))
            badge, = event_badges(MEMBER_ID, "fr")
            self.assertEqual((badge["id"], badge["tier_label"], badge["url"]), ("wrapped-2026", "Wrapped 2026", f"/wrapped/2026/{MEMBER_ID}"))
            self.assertEqual(badge["short"]["label"], "Platine")
            self.assertEqual(event_badges(ADMIN_ID, "fr"), [])    # no activity that year
            page = self.app.test_client().get(f"/profile/{MEMBER_ID}").get_data(as_text=True)
            self.assertIn(f'class="bd-card rarity-platinum" href="/wrapped/2026/{MEMBER_ID}"', page)
            self.assertEqual(page.count('<button type="button" class="bd-card '), 10)
            self.app.test_client().get(f"/wrapped/2026/{MEMBER_ID}")
            self.assertNotEqual(event_badges(MEMBER_ID, "fr")[0]["short"]["label"], "Platine")
        with mock.patch.object(wr, "is_open", lambda *a: False):
            self.assertEqual(event_badges(MEMBER_ID, "fr"), [])

    def test_badge_left(self):
        from app.profile.gamification import _left_text
        for kind, value, goal, text in (("rank", (4, 10), 3, "Encore 1 place"), ("rank", (None, 0), 100, "Pas encore classé"), ("servers", 9, 12, "Encore 3 serveurs"),
                                        ("days", 29, 30, "Encore 1 jour"), ("hours30", 124.3, 200, "Encore 75,7 h"), ("hours", 9.99, 10, "Encore 0,1 h"),
                                        ("hybrid", (600, 9999), (1000, 10000), "Encore 400 h + 1 messages"), ("level", 0, 5, "Encore 5 niveaux")):
            self.assertEqual(_left_text(kind, value, goal, "fr").replace("\u202f", " "), text)

    def test_statistics(self):
        """Detailed statistics: nothing before the end (they name the secrets), then the whole game for everybody, without
        the figures kept for the dashboard."""
        import gzip
        import json

        from app.config import Config
        from app.database import db
        from app.events.christmas import KEY

        def read(client, step=60, more=""):
            answer = client.get(f"/sablier-enneige/stats/data?step={step}{more}", headers={"Accept-Encoding": "gzip"})
            return answer.status_code, json.loads(gzip.decompress(answer.data)) if answer.status_code == 200 else None

        self._players()
        visitor, member, owner = self.app.test_client(), self.app.test_client(), self.app.test_client()
        login(member, MEMBER_ID)
        login(owner, ADMIN_ID)
        with mock.patch.object(Config, "GAME_ADMIN_USER_ID", str(ADMIN_ID)):
            for client in (visitor, member):
                for more in ("", "&preview=1"):
                    self.assertEqual(client.get("/sablier-enneige/stats?" + more).status_code, 404)
                    self.assertEqual(read(client, more=more)[0], 404)
            self.assertEqual(owner.get("/sablier-enneige/stats").status_code, 404)
            self.assertEqual(owner.get("/sablier-enneige/stats?preview=1").status_code, 200)
            self.assertEqual(read(owner, more="&preview=1")[0], 200)
        for score, whole in ((800, True), (90, False)):
            db.execute_sql("INSERT INTO event_honey (event_key, user_id, at, score, whole) VALUES (%s, %s, %s, %s, %s)", (KEY, MEMBER_ID, self.now - timedelta(hours=3), score, whole))
        with self._event(-24, -1):
            stats_page = visitor.get("/sablier-enneige/stats")
            self.assertEqual(stats_page.status_code, 200)
            self.assertIn("/sablier-enneige/stats", visitor.get("/sablier-enneige").get_data(as_text=True))
            status, data = read(visitor)
            self.assertEqual(status, 200)
            self.assertEqual([p["id"] for p in data["players"]], [str(ADMIN_ID), str(MEMBER_ID)])
            self.assertEqual((data["players"][0]["place"], data["players"][0]["clicks"], data["players"][0]["levels"]["snowman"]), (1, 700, 30))
            for key in ("score", "flakes", "rate", "clicks"):
                self.assertEqual([len(line) for line in data[key]], [len(data["times"])] * 2, key)
            self.assertEqual(data["times"], sorted(set(data["times"])))
            # The small games played to the end: when, who (in the order of the players), and the score
            self.assertEqual((data["games"]["sled"], [game[1:] for game in data["games"]["honey"]]), ([], [[1, 800]]))
            text = json.dumps(data)
            for word in ("potato", "mobile", "device"):
                self.assertNotIn(word, text)
            self.assertNotIn("buys", read(visitor, 10)[1])
            self.assertEqual(visitor.get("/sablier-enneige/stats/data?step=7").status_code, 404)
            # An upgrade nobody has stays unnamed
            from app.events.christmas import UPGRADES
            secret = next(u for u in UPGRADES if u[0] == "ice_king")
            config = stats_page.get_data(as_text=True).split('id="stConfig"')[1].split("</script>")[0]
            self.assertNotIn("ice_king", config)
            self.assertNotIn(secret[1] if isinstance(secret[1], str) else secret[1][0], config)

    def test_frozen_game(self):
        """After the end: the game is the one of the last second, and no request writes anything any more."""
        from app.events.christmas import buy, frozen, state, sync

        self._players()
        before = self._rows()
        with self._event(-24, -1):
            view = state(ADMIN_ID)
            self.assertEqual((view["status"], view["place"], view["players"]), ("closed", 1, 2))
            # An hour of production between the last visit and the end, nothing after it
            self.assertAlmostEqual(view["total"], 5e6 + 7200, delta=1)
            self.assertAlmostEqual(view["flakes"], 1000 + 7200, delta=1)
            self.assertEqual(view["levels"]["snowman"], 30)
            self.assertIsNone(view["golden_in"])
            self.assertEqual(view, frozen(ADMIN_ID))
            self.assertIsNone(frozen(UNKNOWN_ID))
            self.assertEqual(state(UNKNOWN_ID), {"status": "closed", "levels": {}})
            sync(ADMIN_ID, 50)
            buy(ADMIN_ID, "snowman")
        self.assertEqual(self._rows(), before)

    def test_settled(self):
        """The badges wait for the last requests to be written."""
        from app.events.christmas import SETTLE_SECONDS, end, settled

        self.assertFalse(settled(end() + timedelta(seconds=SETTLE_SECONDS - 1)))
        self.assertTrue(settled(end() + timedelta(seconds=SETTLE_SECONDS)))

    def test_recap_and_results(self):
        from app.events import recap

        self._players()
        with self._event(-24, -1):
            mine = recap.mine(MEMBER_ID, "fr")
            self.assertEqual((mine["place"], mine["players"], mine["clicks"], mine["play"], mine["bought"]), (2, 2, 900, 3600, 42))
            self.assertAlmostEqual(mine["part"] + recap.mine(ADMIN_ID, "fr")["part"], 1)
            self.assertAlmostEqual(mine["part"], 2 / 7, places=2)
            self.assertAlmostEqual(mine["spent"], 2e6 - 1000, delta=1)
            self.assertEqual(mine["hour"]["clicks"], 400)
            self.assertEqual(mine["favorite"]["level"], 30)
            self.assertAlmostEqual(mine["favorite"]["share"], 1)
            self.assertEqual([m["n"] for m in mine["curve"]["milestones"]], [1e3, 1e6, 1e9])
            self.assertTrue(all(0 <= x <= 100 and 0 <= y <= 100 for x, y in mine["curve"]["points"]))
            self.assertEqual(len(mine["badges"]), 2)  # second place, participant: the shared goal is far away
            self.assertIsNone(recap.mine(UNKNOWN_ID, "fr"))
            self.assertEqual(mine["tops"], {"score": 100, "clicks": 50, "play": 100, "bought": mine["tops"]["bought"]})

            res = recap.results()
            self.assertEqual([p["id"] for p in res["top"]], [str(ADMIN_ID), str(MEMBER_ID)])
            self.assertEqual((res["players"], res["steps"], res["clicks"]), (2, 0, 1600))
            best = {r["key"]: r["id"] for r in res["records"]}
            self.assertEqual((best["play"], best["clicks"], best["spent"], best["hour"]), (str(ADMIN_ID), str(MEMBER_ID), str(ADMIN_ID), str(MEMBER_ID)))
            self.assertNotIn("messages", best)  # nobody wrote
            self.assertIs(recap.results(), res)  # kept
            recap._results = None
            self.owner = ADMIN_ID  # no record for the creator of the game
            self.assertEqual({r["id"] for r in recap.results()["records"]}, {str(MEMBER_ID)})
            recap._results = None

    def test_mechanical_elves(self):
        """A marked player: out of the ranking everywhere, and the next one takes the place."""
        from app.config import Config
        from app.database import db
        from app.events import recap
        from app.events.badges import event_badges
        from app.events.christmas import award, community, frozen, producers, standings
        from app.events.elves import mark, marked, view

        self._players()
        owner, other = self.app.test_client(), self.app.test_client()
        login(owner, ADMIN_ID)
        login(other, MEMBER_ID)
        with mock.patch.object(Config, "GAME_ADMIN_USER_ID", str(ADMIN_ID)):
            owner.get("/sablier-enneige")
            with owner.session_transaction() as session:
                token = session["csrf_token"]
            form = {"player": str(ADMIN_ID), "level": "2", "csrf_token": token}
            self.assertEqual(owner.post("/admin/game/elf", data={**form, "csrf_token": "no"}).status_code, 400)
            for path in ("/admin/game/elf", "/admin/game/badges"):
                self.assertNotEqual(other.post(path, data=form).status_code, 200)
            self.assertFalse(owner.post("/admin/game/elf", data={**form, "player": str(UNKNOWN_ID)}).get_json()["ok"])
            self.assertFalse(owner.post("/admin/game/elf", data={**form, "player": "x"}).get_json()["ok"])
            answer = owner.post("/admin/game/elf", data=form).get_json()
            self.assertEqual((answer["ok"], answer["elves"]["marked"], answer["elves"]["over"]), (True, [str(ADMIN_ID)], False))
            # Too early for the badges
            self.assertFalse(owner.post("/admin/game/badges", data=form).get_json()["ok"])
            self.assertEqual(db.execute_sql("SELECT COUNT(*) FROM event_badges").fetchone()[0], 0)
            self.assertFalse(owner.post("/admin/game/elf", data={**form, "level": "4"}).get_json()["ok"])
            # At once, for everybody
            now = standings(MEMBER_ID)
            self.assertEqual(([p["user_id"] for p in now["top"]], [p.get("elf") for p in now["top"]], now["place"]), ([str(ADMIN_ID), str(MEMBER_ID)], [True, None], 1))
            self.assertIsNone(standings(ADMIN_ID)["place"])
            self.assertEqual([p.get("elf") for p in producers()["top"]], [None])  # the letter was not read: nothing produced
            with self._event(-24, -1):
                end = standings(MEMBER_ID)
                self.assertEqual((end["place"], [p.get("elf") for p in end["top"]]), (1, [True, None]))
                self.assertIsNone(standings(ADMIN_ID)["place"])
                total = community()["total"]
                mark(ADMIN_ID, 0)
                self.assertEqual(community()["total"], total)  # still counted in the shared goal
                mark(ADMIN_ID, 2)
                self.assertEqual((frozen(ADMIN_ID)["place"], frozen(ADMIN_ID)["elf"], frozen(MEMBER_ID)["place"]), (None, True, 1))
                res = recap.results()
                self.assertEqual([(p["id"], p["place"]) for p in res["top"]], [(str(MEMBER_ID), 1)])
                self.assertEqual({r["id"] for r in res["records"]}, {str(MEMBER_ID)})
                self.assertEqual((res["elves"]["count"], res["elves"]["top"][0]["id"], res["elves"]["top"][0]["place"]), (1, str(ADMIN_ID), 1))
                mine = recap.mine(ADMIN_ID, "fr")
                self.assertEqual((mine["elf"], [b["tier_label"] for b in mine["badges"]], mine["handed"]), (1, ["Participant Mécanique 2026"], False))
                self.assertIsNone(recap.mine(MEMBER_ID, "fr")["elves"])
                self.assertIn("méchants lutins", other.get("/sablier-enneige/results").get_data(as_text=True))
                self.assertIn("méchants lutins", owner.get("/sablier-enneige/recap").get_data(as_text=True))
                self.assertNotIn("méchants lutins", other.get("/sablier-enneige/recap").get_data(as_text=True))
                self.assertIn("is-elf", other.get("/sablier-enneige").get_data(as_text=True))
                # The page of the badges: who would get what, then what was given, then what changed
                self.assertNotEqual(other.get("/admin/game/badges").status_code, 200)

                def page(answer=None):
                    d = answer or owner.get("/admin/game/badges").get_json()
                    return d["handed"], d["add"], d["remove"], {b["key"]: [(p["id"], p["state"]) for p in b["players"]] for b in d["badges"]}
                one, two = str(MEMBER_ID), str(ADMIN_ID)
                self.assertEqual(page(), (False, 3, 0, {"top1": [(one, "add")], "participant": [(one, "add")], "elf": [(two, "add")]}))
                self.assertEqual(db.execute_sql("SELECT COUNT(*) FROM event_badges").fetchone()[0], 0)  # looking gives nothing
                answer = owner.post("/admin/game/badges", data=form).get_json()
                self.assertTrue(answer["ok"])
                self.assertEqual(page(answer["badges"]), (True, 0, 0, {"top1": [(one, "have")], "participant": [(one, "have")], "elf": [(two, "have")]}))
                self.assertEqual([b["tier_label"] for b in event_badges(ADMIN_ID, "fr")], ["Participant Mécanique 2026"])
                self.assertEqual([b["tier_label"] for b in event_badges(MEMBER_ID, "fr")], ["Top 1 Neige 2026", "Participant Neige 2026"])
                self.assertFalse(view()["stale"])
                # A mistake: the mark taken back, the badges handed out again
                self.assertTrue(mark(ADMIN_ID, 0))
                self.assertEqual((marked(), view()["stale"]), (set(), True))
                self.assertEqual(page(), (True, 3, 2, {"top1": [(two, "add"), (one, "remove")], "top2": [(one, "add")], "participant": [(two, "add"), (one, "have")], "elf": [(two, "remove")]}))
                self.assertEqual(recap.results()["top"][0]["id"], str(ADMIN_ID))  # not the results kept before
                self.assertTrue(award(again=True))
                self.assertEqual([b["tier_label"] for b in event_badges(ADMIN_ID, "fr")], ["Top 1 Neige 2026", "Participant Neige 2026"])
                self.assertEqual([b["tier_label"] for b in event_badges(MEMBER_ID, "fr")], ["Top 2 Neige 2026", "Participant Neige 2026"])

    def test_old_mark(self):
        """Marked before the pact existed (no level): told by the job of the letters, with a level from what the script did."""
        from app.database import db
        from app.events.christmas import standings, state
        from app.events.elves import read, sign, tell_old

        self._players()
        db.execute_sql("INSERT INTO event_marks (event_key, user_id) VALUES ('sablier-enneige-2026', %s)", (ADMIN_ID,))
        self.assertIsNone(state(ADMIN_ID)["mark"])
        self.assertEqual((standings(ADMIN_ID)["place"], sign(ADMIN_ID)), (1, "none"))
        self.assertIsNone(standings(ADMIN_ID, final=True)["place"])
        db.execute_sql("INSERT INTO event_catches (event_key, user_id, at, kind, how) SELECT 'sablier-enneige-2026', %s, %s, 'gift', 'script' FROM generate_series(1, 183)",
                       (ADMIN_ID, self.now))
        self.assertFalse(read(ADMIN_ID))
        self.assertEqual((tell_old(), tell_old()), (1, 0))
        view_ = state(ADMIN_ID)
        self.assertEqual((view_["mark"]["state"], view_["mark"]["level"], view_["mark"]["read"], view_["per_second"]), ("naughty", 2, False, 0))
        self.assertIsNone(standings(ADMIN_ID)["place"])

    def test_before_the_letters(self):
        """Marked before the letters go out: nothing shows and nothing stops. At the hour, the letter comes with the planned level."""
        from app.database import db
        from app.events.christmas import standings, state
        from app.events.elves import mark, read, tell_old, view

        self._players()
        later = {"EVENT_LETTERS_AT": (self.now + timedelta(minutes=30)).isoformat()}
        with mock.patch.dict(os.environ, later):
            rate = state(ADMIN_ID)["per_second"]
            self.assertTrue(mark(ADMIN_ID, 1))
            self.assertTrue(mark(ADMIN_ID, 3))
            self.assertEqual((tell_old(), read(ADMIN_ID), read(MEMBER_ID)), (0, False, False))
            self.assertEqual((state(ADMIN_ID)["mark"], state(MEMBER_ID)["mark"], state(ADMIN_ID)["per_second"]), (None, None, rate))
            ranking = standings(ADMIN_ID)
            self.assertEqual((ranking["place"], ranking["counts"]["naughty"]), (1, 0))
            told = view()["marks"][str(ADMIN_ID)]
            self.assertEqual((told["state"], told["level"], view()["out"]), ("old", 3, False))
            self.assertTrue(mark(MEMBER_ID, 2))
            self.assertTrue(mark(MEMBER_ID, 0))  # changed their mind
            client = self.app.test_client()
            login(client, MEMBER_ID)
            self.assertNotIn("Mode anti-méchants lutins".encode(), client.get("/sablier-enneige").data)
        self.assertEqual((tell_old(), tell_old()), (1, 0))
        view_ = state(ADMIN_ID)
        self.assertEqual((view_["mark"]["state"], view_["mark"]["level"], view_["mark"]["read"], view_["per_second"]), ("naughty", 3, False, 0))
        self.assertEqual(state(MEMBER_ID)["mark"]["state"], "nice")
        self.assertIn("Mode anti-méchants lutins".encode(), client.get("/sablier-enneige").data)
        self.assertEqual([r[0] for r in db.execute_sql("SELECT step FROM event_mark_log").fetchall()], ["marked"])

    def test_started_again(self):
        """The admin page: the verdict since the pact only counts what was done after the signature."""
        from app.admin.automation import compute_automation
        from app.database import db, utc_now
        from app.events.christmas import KEY
        from app.events.elves import mark, sign, view

        def caught(at, how, times):
            for table, more, values in (("event_catches", "kind, server_ms", "'golden', 900"), ("event_buys", "upgrade, levels", "'snowman', 1")):
                db.execute_sql(f"INSERT INTO {table} (event_key, user_id, at, {more}, how) SELECT %s, %s, %s, {values}, %s FROM generate_series(1, %s)",
                               (KEY, ADMIN_ID, at, how, times))

        def pact():
            with self.app.test_request_context():
                return next(p for p in compute_automation("fr")["players"] if p["id"] == str(ADMIN_ID))["pact"]
        self._players()
        caught(self.now - timedelta(hours=3), "script", 50)
        self.assertTrue(mark(ADMIN_ID, 2))
        self.assertIsNone(pact())
        self.assertIsNone(sign(ADMIN_ID))
        clean = pact()
        self.assertEqual((clean["level"], clean["scripted"], clean["scripted_buys"], clean["last_script"], clean["signs"]), ("wait", 0, 0, None, []))
        caught(utc_now(), "script", 1)
        self.assertEqual((pact()["level"], pact()["scripted"], pact()["scripted_buys"]), ("look", 1, 1))
        caught(utc_now(), "script", 2)
        again = pact()
        self.assertEqual((again["level"], again["scripted"], again["caught"], again["scripted_buys"]), ("script", 3, 3, 3))
        self.assertIsNotNone(again["last_script"])
        self.assertEqual(view()["marks"][str(ADMIN_ID)]["again"], 6)

    def test_making(self):
        """What the rate of a player is made of, in the ranking: it adds up to the figure shown, whatever the letter changed."""
        from app.config import Config
        from app.database import db
        from app.events.christmas import making, rates, standings, state
        from app.events.elves import mark, read, sign

        self._players()
        click, village = rates({"snowman": 30, "mittens": 12})
        both = {ADMIN_ID, MEMBER_ID}
        # The maker of the game, out of the places: told in the tooltip, for them alone
        with mock.patch.object(Config, "GAME_ADMIN_USER_ID", str(ADMIN_ID)):
            self.assertEqual([making(both)[str(u)].get("owner") for u in (ADMIN_ID, MEMBER_ID)], [True, None])

        def check(user_id, percent):
            state(user_id)
            part = making(both)[str(user_id)]
            rate = next(p for p in standings(None)["top"] if p["user_id"] == str(user_id))["rate"]
            self.assertEqual(part["percent"], percent)
            self.assertAlmostEqual(part["village"], village)
            self.assertAlmostEqual(part["village"] + part["bear"] + part["bonus"], part["rate"])
            self.assertAlmostEqual(part["rate"], rate, places=4)
            return part
        check(MEMBER_ID, 0)
        self.assertTrue(read(MEMBER_ID))
        check(MEMBER_ID, 20)
        self.assertTrue(mark(ADMIN_ID, 2))
        check(ADMIN_ID, -100)
        self.assertIsNone(sign(ADMIN_ID))
        db.execute_sql("UPDATE event_players SET bear_until = %s, upgrades = (upgrades::jsonb || '{\"bear\": 1}')::json WHERE user_id = %s", (self.now + timedelta(hours=1), ADMIN_ID))
        part = check(ADMIN_ID, -25)
        self.assertAlmostEqual(part["bear"], 10 * click)
        self.assertAlmostEqual(part["click"], click * 0.75)
        db.execute_sql("INSERT INTO event_snapshots (event_key, user_id, at, score, flakes, per_second, clicks, upgrades) SELECT event_key, user_id, %s, 0, 0, 0, clicks - 720, upgrades "
                       "FROM event_players WHERE user_id = %s", (self.now - timedelta(minutes=12), ADMIN_ID))
        self.assertIsNone(making(both)[str(ADMIN_ID)]["clicks"])  # the bear takes them all
        db.execute_sql("UPDATE event_players SET bear_until = NULL")
        self.assertAlmostEqual(making(both)[str(ADMIN_ID)]["clicks"] / (click * 0.75), 1, places=1)
        self.assertIn(str(ADMIN_ID), self.app.test_client().get("/sablier-enneige/ranking").get_json()["making"])
        with self._event(-24, -1):
            self.assertEqual(making(both), {})

    def test_honey(self):
        """The honey rush: once an hour with the bear, a whole game pays by its pot, the bonus counts the same page open
        or closed, and who was marked brings tar back."""
        from app.admin.game import _games
        from app.database import db
        from app.events import chat
        from app.events import christmas as game
        from app.events.elves import mark, read, sign

        self._players()

        def ago(user_id, seconds):
            db.execute_sql("UPDATE event_players SET honey_at = honey_at - make_interval(secs => %s) WHERE user_id = %s", (seconds, user_id))
        self.assertEqual(game.honey_start(MEMBER_ID)[1], "none")  # no bear
        self.assertIsNone(game.state(MEMBER_ID)["honey"])
        db.execute_sql("UPDATE event_players SET upgrades = (upgrades::jsonb || '{\"bear\": 1}')::json")
        self.assertEqual(game.honey_end(MEMBER_ID, 900)[1], "none")  # not started
        self.assertIsNone(game.honey_start(MEMBER_ID)[1])
        self.assertEqual(game.honey_start(MEMBER_ID)[1], "early")
        view, error = game.honey_end(MEMBER_ID, 900)  # at once: the smallest pot, whatever the page says
        self.assertIsNone(error)
        self.assertEqual((view["honey_won"]["score"], view["honey_won"]["percent"], view["honey"]["best"]), (0, 0.25, 0))
        self.assertEqual((view["honey_won"]["emoji"], view["honey"]["emoji"]), (True, True))  # the pot of the chat, for good
        self.assertEqual([chat.clean(":honey_pot:", chat.levels_of(user))[1] for user in (MEMBER_ID, ADMIN_ID)], [None, "locked"])
        self.assertGreater(view["bear_left"], 0)
        self.assertEqual(game.honey_end(MEMBER_ID, 900)[1], "none")  # only once
        for score, percent in ((0, 0.25), (70, 0.375), (350, 0.875), (700, 1.5), (9999, 1.5)):
            ago(MEMBER_ID, 3600)
            self.assertIsNone(game.honey_start(MEMBER_ID)[1])
            ago(MEMBER_ID, 46)
            self.assertEqual(game.honey_end(MEMBER_ID, score)[0]["honey_won"]["percent"], percent)
        self.assertEqual(game.state(MEMBER_ID)["honey"]["best"], game.HONEY_MOST)
        # Lost: finished far too late
        ago(MEMBER_ID, 3600)
        game.honey_start(MEMBER_ID)
        ago(MEMBER_ID, 1000)
        self.assertEqual(game.honey_end(MEMBER_ID, 100)[1], "none")
        # What the admin page tells of it: the game stopped at once, the five whole ones, not the lost one
        told = _games("honey", self.now + timedelta(minutes=1), game.HONEY_FULL)
        last = told[MEMBER_ID].pop("last")
        self.assertEqual(told, {MEMBER_ID: {"games": 6, "day": 6, "stopped": 1, "full": 2, "average": 624.0, "best": game.HONEY_MOST, "free": 0}})
        self.assertIsNotNone(last)

        # The best pots: each player once, the first to get there ahead, the admin of the game like the others, no naughty elf
        def pots(user_id=MEMBER_ID):
            return [(p["name"] and p["rank"], p["best"], p.get("me", False)) for p in game.honey_top(user_id)]
        self.assertEqual(pots(), [(1, game.HONEY_MOST, True)])
        db.execute_sql("INSERT INTO event_players (event_key, user_id, flakes, total, clicks, upgrades, last_tick, click_budget_at, total_at, per_second, honey_best) "
                       "SELECT event_key, 9200 + n, 0, 0, 0, '{}', last_tick, click_budget_at, total_at, 0, 3000 - n FROM event_players, generate_series(1, 12) n WHERE user_id = %s", (MEMBER_ID,))
        self.assertEqual([p[0] for p in pots()], [*range(1, 11), 13])  # further down: their own line too
        self.assertEqual((len(pots(None)), pots()[-1]), (10, (13, game.HONEY_MOST, True)))
        self.owner = 9201
        self.assertEqual(([p[0] for p in pots()], [p.get("owner") for p in game.honey_top(MEMBER_ID)][:2]), ([*range(1, 11), 13], [True, None]))
        self.owner = 0
        mark(9201, 1)
        self.assertEqual(pots()[0], (1, 2998, False))
        client = self.app.test_client()
        self.assertEqual(client.get("/sablier-enneige/honey").status_code, 401)
        login(client, MEMBER_ID)
        self.assertEqual(len(client.get("/sablier-enneige/honey").get_json()["top"]), 11)
        db.execute_sql("DELETE FROM event_players WHERE user_id > 9200 AND user_id < 9300")
        db.execute_sql("DELETE FROM event_marks")

        # Two hours away, ten minutes of honey in them: the ranking, then the game itself, count the same
        village = game.rates({"snowman": 30, "mittens": 12})[1]
        db.execute_sql("UPDATE event_players SET total = 0, flakes = 0, bear_until = NULL, honey_x = 0.015, last_tick = %s, honey_until = %s WHERE user_id = %s",
                       (self.now - timedelta(hours=2), self.now - timedelta(minutes=110), MEMBER_ID))
        db.execute_sql("UPDATE event_players SET per_second = %s WHERE user_id = %s", (village, MEMBER_ID))
        listed = next(p for p in game.standings(None)["top"] if p["user_id"] == str(MEMBER_ID))
        self.assertAlmostEqual(listed["total"] / (village * (7200 + 0.15 * 600)), 1, places=2)
        self.assertAlmostEqual(game.state(MEMBER_ID)["total"] / listed["total"], 1, places=2)
        # Right now: the same figure in the game, the ranking and its detail
        db.execute_sql("UPDATE event_players SET honey_until = %s WHERE user_id = %s", (self.now + timedelta(minutes=20), MEMBER_ID))
        read(MEMBER_ID)
        view = game.state(MEMBER_ID)
        rate = view["per_second"] + view["bear"]  # the bear sleeps in this test: its clicks are told, not counted
        clicks = game.bear_rate({"mittens": 12, "snowman": 30, "bear": 1})
        self.assertAlmostEqual((rate - clicks) / (village * 1.2 * 1.15), 1, places=6)  # 10 clicks a second, 1.5 % each, of the production with its bonus
        db.execute_sql("UPDATE event_players SET bear_until = %s WHERE user_id = %s", (self.now + timedelta(hours=1), MEMBER_ID))
        self.assertAlmostEqual(game.state(MEMBER_ID)["per_second"] / rate, 1, places=6)
        # Away with the congratulations and the honey at once: the game and the ranking still agree
        db.execute_sql("UPDATE event_players SET total = 0, flakes = 0, bear_until = NULL, last_tick = %s, honey_until = %s, nice_until = %s WHERE user_id = %s",
                       (self.now - timedelta(hours=2), self.now - timedelta(minutes=60), self.now - timedelta(minutes=90), MEMBER_ID))
        listed = next(p for p in game.standings(None)["top"] if p["user_id"] == str(MEMBER_ID))
        self.assertAlmostEqual(listed["total"] / (village * (7200 + 0.2 * 1800 + 0.15 * (3600 + 0.2 * 1800))), 1, places=2)
        self.assertAlmostEqual(game.state(MEMBER_ID)["total"] / listed["total"], 1, places=2)
        db.execute_sql("UPDATE event_players SET bear_until = %s, honey_until = %s, nice_until = %s WHERE user_id = %s",
                       (self.now + timedelta(hours=1), self.now + timedelta(minutes=20), self.now + timedelta(hours=1), MEMBER_ID))
        part = game.making({MEMBER_ID})[str(MEMBER_ID)]
        self.assertAlmostEqual(part["rate"] / rate, 1, places=6)
        self.assertAlmostEqual((part["village"] + part["bear"] + part["bonus"] + part["honey"]["bonus"]) / rate, 1, places=6)
        self.assertAlmostEqual(next(p for p in game.standings(None)["top"] if p["user_id"] == str(MEMBER_ID))["rate"] / rate, 1, places=6)

        # Marked: tar until the pact is signed, then honey again
        self.assertTrue(mark(ADMIN_ID, 1))
        read(ADMIN_ID)
        for signed, percent in ((False, 0), (True, 1.5)):
            if signed:
                self.assertIsNone(sign(ADMIN_ID))
            ago(ADMIN_ID, 3600)
            self.assertIsNone(game.honey_start(ADMIN_ID)[1])
            ago(ADMIN_ID, 46)
            won = game.honey_end(ADMIN_ID, 800)[0]["honey_won"]
            self.assertEqual((won["percent"], won["tar"]), (percent, not signed))
        with self._event(-24, -1):
            self.assertEqual(game.honey_start(MEMBER_ID)[1], "closed")

    def test_sled(self):
        """The New Year: nothing before it opens, then a bonus for every village and the sled every 75 minutes. All the
        village makes counts more while the fireworks last, the same in the game, the ranking and its detail."""
        from app.admin.game import _games
        from app.database import db
        from app.events import chat, christmas as game
        from app.events.elves import mark, read, sign

        self._players()
        still = mock.patch.object(game, "SHINE_BONUS", 0)  # the clean treasures have their own test
        still.start()
        self.addCleanup(still.stop)
        base = game.state(MEMBER_ID)["per_second"]
        self.assertEqual((game.state(MEMBER_ID)["party"], game.state(MEMBER_ID)["sled"], game.sled_start(MEMBER_ID)[1]), (None, None, "closed"))
        opened = mock.patch.dict(os.environ, {"EVENT_PARTY_AT": (self.now - timedelta(minutes=80)).isoformat()})
        opened.start()
        self.addCleanup(opened.stop)

        def ago(user_id, seconds):
            db.execute_sql("UPDATE event_players SET sled_at = sled_at - make_interval(secs => %s) WHERE user_id = %s", (seconds, user_id))

        def play(user_id, score, lasted=31):
            ago(user_id, 4500)
            self.assertIsNone(game.sled_start(user_id)[1])
            ago(user_id, lasted)
            return game.sled_end(user_id, score)

        view = game.state(MEMBER_ID)
        self.assertEqual((view["party"], view["sled"]["in"], view["sled"]["left"]), (27, 0, 0))
        self.assertAlmostEqual(view["per_second"] / base, 1.27, places=6)
        self.assertEqual(game.sled_end(MEMBER_ID, 90)[1], "none")  # not started
        self.assertIsNone(game.sled_start(MEMBER_ID)[1])
        self.assertEqual(game.sled_start(MEMBER_ID)[1], "early")
        view, error = game.sled_end(MEMBER_ID, 90)  # at once: nothing, whatever the page says
        self.assertIsNone(error)
        self.assertEqual((view["sled_won"]["score"], view["sled_won"]["whole"], view["sled"]["left"], view["sled"]["best"]), (0, False, 0, 0))
        self.assertEqual(game.sled_end(MEMBER_ID, 90)[1], "none")  # only once
        for score, kept, fired in ((54, 54, 54), (190, 190, 180), (9999, 300, 180), (-5, 0, 0)):
            db.execute_sql("UPDATE event_players SET sled_until = NULL")
            view, error = play(MEMBER_ID, score)
            self.assertEqual((error, view["sled_won"]["score"], view["sled_won"]["fired"]), (None, kept, fired))
            self.assertAlmostEqual(view["sled"]["left"], fired * 10, delta=1)
        self.assertEqual(view["sled"]["best"], game.SLED_MOST)
        self.assertTrue(view["sled"]["emoji"])  # one game is enough: the firework of the chat
        firework = [e for e in chat.emoji_of(chat.levels_of(MEMBER_ID)) if e["key"] == game.SLED_EMOJI][0]
        self.assertEqual((firework["open"], firework["hidden"]), (True, False))
        self.assertIn(":firework:", chat.ALL)
        self.assertEqual(play(MEMBER_ID, 100, 1000)[1], "none")  # finished far too late: lost
        told = _games("sled", self.now + timedelta(minutes=1), game.SLED_FULL)[MEMBER_ID]
        self.assertEqual((told["games"], told["stopped"], told["full"], told["best"]), (5, 1, 2, 300))
        self.assertEqual([(p["rank"], p["best"]) for p in game.sled_top(MEMBER_ID)], [(1, 300)])
        client = self.app.test_client()
        self.assertEqual(client.get("/sablier-enneige/sled").status_code, 401)
        login(client, MEMBER_ID)
        self.assertEqual(len(client.get("/sablier-enneige/sled").get_json()["top"]), 1)

        # Two hours away: 80 minutes of the New Year, 30 of fireworks, with the honey, the congratulations, the bear and its snowballs
        levels = {"snowman": 100, "mittens": 100, "bear": 1}
        click, village = game.rates(levels)
        bear, two = 10 * click + village * 2 / 30, self.now - timedelta(hours=2)
        db.execute_sql("UPDATE event_players SET total = 0, flakes = 0, upgrades = %s, per_second = %s, bear_rate = %s, last_tick = %s, honey_x = 0.015, honey_until = %s, "
                       "nice_until = %s, bear_until = %s, sled_until = %s, boost_until = NULL, snowball_at = NULL WHERE user_id = %s",
                       (json.dumps(levels), village, 10 * click, two, two + timedelta(minutes=20), two + timedelta(minutes=60), two + timedelta(minutes=90), two + timedelta(minutes=30), MEMBER_ID))

        def made(first, last):  # minutes, one by one
            return sum(60 * (village * (1 + 0.2 * (m < 60)) * (1 + 0.15 * (m < 20)) + bear * (m < 90)) for m in range(first, last))
        due = made(0, 120) + 0.27 * made(40, 120) + 0.2 * made(0, 30)  # the New Year came after the fireworks
        listed = next(p for p in game.standings(None)["top"] if p["user_id"] == str(MEMBER_ID))
        self.assertAlmostEqual(listed["total"] / due, 1, places=2)
        self.assertAlmostEqual(game.state(MEMBER_ID)["total"] / listed["total"], 1, places=2)

        # Right now, everything at once: one figure in the game, the ranking and its detail
        db.execute_sql("UPDATE event_players SET honey_until = %(t)s, nice_until = %(t)s, bear_until = %(t)s, sled_until = %(t)s WHERE user_id = %(u)s",
                       {"t": self.now + timedelta(minutes=30), "u": MEMBER_ID})
        read(MEMBER_ID)
        rate = game.state(MEMBER_ID)["per_second"]
        self.assertAlmostEqual(game.state(MEMBER_ID)["sled"]["makes"] * 1.2 / (rate * 0.2), 1, places=6)
        self.assertAlmostEqual(rate / ((village * 1.2 * 1.15 + 10 * click) * 1.27 * 1.2), 1, places=6)
        self.assertAlmostEqual(next(p for p in game.standings(None)["top"] if p["user_id"] == str(MEMBER_ID))["rate"] / rate, 1, places=6)
        part = game.making({MEMBER_ID})[str(MEMBER_ID)]
        self.assertAlmostEqual(part["rate"] / rate, 1, places=6)
        self.assertAlmostEqual((part["village"] + part["bear"] + part["bonus"] + part["honey"]["bonus"] + part["party"]["bonus"] + part["party"]["fires"]) / rate, 1, places=6)
        self.assertEqual((part["party"]["year"], part["party"]["sled"]), (27, 20))
        # A minute with the page open counts what it shows
        db.execute_sql("UPDATE event_players SET total = 0, snowball_at = %s, last_tick = last_tick - INTERVAL '40 seconds' WHERE user_id = %s", (self.now, MEMBER_ID))
        self.assertAlmostEqual(game.state(MEMBER_ID)["total"] / (40 * rate), 1, places=1)

        # Marked: wet fireworks until the pact is signed
        self.assertTrue(mark(ADMIN_ID, 1))
        read(ADMIN_ID)
        db.execute_sql("UPDATE event_players SET sled_at = %s WHERE user_id = %s", (self.now - timedelta(hours=1), ADMIN_ID))
        won = play(ADMIN_ID, 80)[0]
        self.assertEqual((won["sled_won"]["wet"], won["sled_won"]["fired"], won["sled"]["left"]), (True, 0, 0))
        self.assertEqual([p["best"] for p in game.sled_top(MEMBER_ID)], [300])
        self.assertIsNone(sign(ADMIN_ID))
        self.assertEqual(play(ADMIN_ID, 80)[0]["sled_won"]["fired"], 80)
        with self._event(-24, -1):
            self.assertEqual(game.sled_start(MEMBER_ID)[1], "closed")
            self.assertIsNone(game.state(MEMBER_ID)["sled"])

    def test_shine(self):
        """The treasures: the cleaner they are together, the more the village makes, the same in the game, the ranking and
        its detail, page closed too. They get dirty with time."""
        from app.database import db
        from app.events import christmas as game

        self._players()
        base = game.state(MEMBER_ID)["per_second"]
        self.assertIsNone(game.state(MEMBER_ID)["shine"])
        self.assertEqual((game.clean(MEMBER_ID, ":flake:", 0)[1], game.dirt_of(MEMBER_ID)), ("closed", {}))
        opened = mock.patch.dict(os.environ, {"EVENT_PARTY_AT": (self.now - timedelta(minutes=80)).isoformat()})
        opened.start()
        self.addCleanup(opened.stop)

        view = game.state(MEMBER_ID)  # they have been waiting for a while
        dirt = game.dirt_of(MEMBER_ID)
        self.assertIn(":flake:", dirt)
        self.assertTrue(all(0.29 < d <= 1 for d in dirt.values()))
        self.assertEqual(view["shine"]["clean"], round(100 - 100 * sum(dirt.values()) / len(dirt)))
        self.assertAlmostEqual(view["per_second"] / base, 1.27 + view["shine"]["percent"] / 100, places=3)

        def ranked():
            return next(p for p in game.standings(None)["top"] if p["user_id"] == str(MEMBER_ID))
        client = self.app.test_client()
        login(client, MEMBER_ID)
        self.assertEqual(client.post("/sablier-enneige/clean", json={"code": ":flake:", "left": 0}).status_code, 400)  # no token
        half = dirt[":flake:"] / 2
        self.assertIsNone(game.clean(MEMBER_ID, ":flake:", half)[1])
        self.assertAlmostEqual(game.dirt_of(MEMBER_ID)[":flake:"], half, places=2)
        game.clean(MEMBER_ID, ":flake:", 1)  # never dirtier
        self.assertAlmostEqual(game.dirt_of(MEMBER_ID)[":flake:"], half, places=2)
        self.assertEqual(game.clean(MEMBER_ID, ":ice_king:", 0)[1], "none")  # not theirs
        with mock.patch.object(game.random, "expovariate", return_value=3600):  # they start to get dirty in an hour
            for code in dirt:
                view = game.clean(MEMBER_ID, code, 0)[0]
        kept = game.clean(MEMBER_ID, ":flake:", 0)[0]  # already spotless: the date stays
        self.assertEqual(kept["shine"]["clean"], 100)
        dates = set(db.execute_sql("SELECT shine FROM event_players WHERE user_id = %s", (MEMBER_ID,)).fetchone()[0].values())
        self.assertTrue(all(abs(d - 3600 - game._clock(self.now)) < 60 for d in dates))
        draws = [game._soils_at(0) for _ in range(20000)]
        self.assertAlmostEqual(sum(d < 3600 for d in draws) / len(draws), 0.12, delta=0.015)
        self.assertEqual((view["shine"]["percent"], view["shine"]["clean"], game.dirt_of(MEMBER_ID)), (15, 100, {}))
        self.assertAlmostEqual(view["per_second"] / base, 1.42, places=6)
        self.assertAlmostEqual(view["shine"]["makes"] / (0.15 * base), 1, places=6)
        self.assertAlmostEqual(ranked()["rate"] / view["per_second"], 1, places=6)
        part = game.making({MEMBER_ID})[str(MEMBER_ID)]
        self.assertAlmostEqual(part["rate"] / view["per_second"], 1, places=6)
        self.assertEqual(part["party"]["shine"], 15)

        # Two hours away: already half dirty on leaving, or starting to get dirty after an hour, or all dirty on the way
        with mock.patch.dict(os.environ, {"EVENT_PARTY_AT": (self.now - timedelta(hours=2)).isoformat()}):
            for hours, mean, left in ((5, 1 / 3, 1 / 6), (1, 23 / 24, 5 / 6), (7, 1 / 24, 0), (-1, 1, 1)):
                db.execute_sql("UPDATE event_players SET total = 0, shine = (SELECT jsonb_object_agg(key, %s) FROM jsonb_each(shine)), last_tick = %s WHERE user_id = %s",
                               (int(game._clock(self.now)) - hours * 3600, self.now - timedelta(hours=2), MEMBER_ID))
                listed = ranked()["total"]
                self.assertAlmostEqual(listed / (base * 7200 * (1.27 + 0.15 * mean)), 1, places=3)
                view = game.state(MEMBER_ID)
                self.assertAlmostEqual(view["total"] / listed, 1, places=4)
                self.assertAlmostEqual(ranked()["rate"] / view["per_second"], 1, places=6)
                self.assertAlmostEqual(view["shine"]["clean"], 100 * left, delta=1)

    def test_bells(self):
        """The parcels of Santa: one each, after some play. Each bell makes every village produce more from the moment it is
        opened, the same in the game, the ranking and its detail, page closed too."""
        from app.database import db
        from app.events import chat, christmas as game
        from app.events.christmas import KEY

        self._players()
        play = "UPDATE event_players SET play_seconds = %s WHERE user_id = %s"
        db.execute_sql(play, (900, MEMBER_ID))
        base = game.state(MEMBER_ID)["per_second"]
        hidden = [e for e in chat.emoji_of({}) if e["key"] == game.BELL_EMOJI][0]
        self.assertEqual((game.state(MEMBER_ID)["bells"], game.open_parcel(MEMBER_ID)[1], hidden["hidden"]), (None, "none", True))
        client = self.app.test_client()
        login(client, MEMBER_ID)
        page = client.get("/sablier-enneige").get_data(as_text=True)
        self.assertNotIn("Un colis du Père Noël", page)
        self.assertEqual(client.get("/sablier-enneige/bells").get_json(), {"bells": []})
        opened = mock.patch.dict(os.environ, {"EVENT_BELL_AT": (self.now - timedelta(hours=5)).isoformat()})
        opened.start()
        self.addCleanup(opened.stop)

        self.assertIn("Un colis du Père Noël", client.get("/sablier-enneige").get_data(as_text=True))
        self.assertEqual(client.post("/sablier-enneige/parcel", json={}).status_code, 400)  # no token
        view = game.state(MEMBER_ID)
        self.assertEqual((view["bells"]["count"], view["bells"]["mine"], view["bells"]["parcel"]), (0, False, True))
        db.execute_sql(play, (100, ADMIN_ID))  # hardly played: later
        self.assertEqual((game.state(ADMIN_ID)["bells"]["parcel"], game.open_parcel(ADMIN_ID)[1]), (False, "none"))
        view, error = game.open_parcel(MEMBER_ID)
        self.assertIsNone(error)
        self.assertEqual((view["bells"]["percent"], view["bells"]["mine"], view["bells"]["parcel"]), (10, True, False))
        self.assertAlmostEqual(view["per_second"] / base, 1.1, places=6)
        self.assertAlmostEqual(view["bells"]["makes"] / (0.1 * base), 1, places=6)
        self.assertEqual(game.open_parcel(MEMBER_ID)[1], "none")  # only one
        self.assertTrue([e for e in chat.emoji_of(chat.levels_of(MEMBER_ID)) if e["key"] == game.BELL_EMOJI][0]["open"])
        db.execute_sql(play, (900, ADMIN_ID))
        self.assertIsNone(game.open_parcel(ADMIN_ID)[1])
        self.assertAlmostEqual(game.state(MEMBER_ID)["per_second"] / base, 1.2, places=6)  # the bell of another counts as much
        self.assertEqual([b["me"] for b in game.bells(MEMBER_ID)], [True, False])  # in the order they were opened

        def ranked():
            return next(p for p in game.standings(None)["top"] if p["user_id"] == str(MEMBER_ID))
        part = game.making({MEMBER_ID})[str(MEMBER_ID)]
        self.assertEqual(part["party"]["bells"], 20)
        self.assertAlmostEqual(part["rate"] / game.state(MEMBER_ID)["per_second"], 1, places=6)
        self.assertAlmostEqual(ranked()["rate"] / part["rate"], 1, places=6)
        # Two hours away, a bell opened before, the other halfway: 1.5 on average. Then with the New Year for the last hour
        for user_id, hours in ((MEMBER_ID, 3), (ADMIN_ID, 1)):
            db.execute_sql("UPDATE event_bells SET at = %s WHERE event_key = %s AND user_id = %s", (self.now - timedelta(hours=hours), KEY, user_id))
        for party, more in (("2099-01-01T00:00:00", 0), ((self.now - timedelta(hours=1)).isoformat(), 0.27 / 2)):
            with mock.patch.dict(os.environ, {"EVENT_PARTY_AT": party}), mock.patch.object(game, "SHINE_BONUS", 0):
                db.execute_sql("UPDATE event_players SET total = 0, last_tick = %s WHERE user_id = %s", (self.now - timedelta(hours=2), MEMBER_ID))
                listed = ranked()["total"]
                self.assertAlmostEqual(listed / (base * 7200 * (1.15 + more)), 1, places=2)
                self.assertAlmostEqual(game.state(MEMBER_ID)["total"] / listed, 1, places=3)

    def test_sled_on_everything(self):
        """The fireworks count on the other bonuses too, now and for the time away they lasted."""
        from app.database import db
        from app.events import christmas as game

        self._players()
        base = game.state(MEMBER_ID)["per_second"]
        two = self.now - timedelta(hours=2)
        with mock.patch.dict(os.environ, {"EVENT_BELL_AT": (self.now - timedelta(hours=5)).isoformat(), "EVENT_PARTY_AT": (self.now - timedelta(hours=3)).isoformat()}):
            game.state(MEMBER_ID)
            for user_id, at in ((MEMBER_ID, self.now - timedelta(hours=4)), (ADMIN_ID, two + timedelta(minutes=15))):
                db.execute_sql("INSERT INTO event_bells (event_key, user_id, at) VALUES (%s, %s, %s)", (game.KEY, user_id, at))
            # Spotless until an hour before the end, a sixth dirty then
            db.execute_sql("UPDATE event_players SET total = 0, shine = (SELECT jsonb_object_agg(key, %s) FROM jsonb_each(shine)), last_tick = %s, sled_until = %s WHERE user_id = %s",
                           (int(game._clock(self.now)) - 3600, two, two + timedelta(minutes=30), MEMBER_ID))
            due = 7200 * (1.27 + 0.15 * 23 / 24 + 0.1 * (1 + 105 / 120)) + 0.2 * 1800 * (1.42 + 0.1 * 1.5)

            def ranked():
                return next(p for p in game.standings(None)["top"] if p["user_id"] == str(MEMBER_ID))
            listed = ranked()["total"]
            self.assertAlmostEqual(listed / (base * due), 1, places=3)
            self.assertAlmostEqual(game.state(MEMBER_ID)["total"] / listed, 1, places=3)
            without = game.state(MEMBER_ID)["per_second"]
            db.execute_sql("UPDATE event_players SET sled_until = %s WHERE user_id = %s", (self.now + timedelta(minutes=30), MEMBER_ID))
            view = game.state(MEMBER_ID)
            self.assertAlmostEqual(view["per_second"] / without, 1.2, places=4)
            self.assertAlmostEqual(view["sled"]["makes"] / without, 0.2, places=4)
            self.assertAlmostEqual(ranked()["rate"] / view["per_second"], 1, places=4)
            self.assertAlmostEqual(game.making({MEMBER_ID})[str(MEMBER_ID)]["rate"] / view["per_second"], 1, places=4)

    def test_lively_village(self):
        """A quarter more on everything until 12 hours after the last visit, never for what was made before it started."""
        from app.database import db
        from app.events import christmas as game

        self._players()
        hours = lambda n: (self.now - timedelta(hours=n))  # noqa: E731
        base = game.state(MEMBER_ID)["per_second"]

        def ranked():
            return next(p for p in game.standings(None)["top"] if p["user_id"] == str(MEMBER_ID))
        # Hours away, hours since it started, hours that count, still running when the ranking is read
        for away, began, counted, on in ((20, 23, 12, False), (4, 1, 1, True), (14, 13, 11, False), (2, 6, 2, True), (13, 0.5, 0, False), (3, -1, 0, False)):
            with self.subTest(away=away, began=began), mock.patch.dict(os.environ, {"EVENT_LIVELY_AT": hours(began).isoformat()}):
                db.execute_sql("UPDATE event_players SET total = 0, last_tick = %s WHERE user_id = %s", (hours(away), MEMBER_ID))
                line, part = ranked(), game.making({MEMBER_ID})[str(MEMBER_ID)]
                self.assertAlmostEqual(line["total"] / (base * 3600 * (away + 0.25 * counted)), 1, places=3)
                self.assertAlmostEqual(line["rate"] / base, 1.25 if on else 1)
                self.assertAlmostEqual(part["rate"] / line["rate"], 1, places=6)
                self.assertEqual(bool(part["lively"]), on)
                view = game.state(MEMBER_ID)  # back: it starts again
                self.assertAlmostEqual(view["total"] / line["total"], 1, places=3)
                self.assertAlmostEqual(view["per_second"] / base, 1.25 if began > 0 else 1)
                self.assertEqual(view["lively"], {"percent": 25, "hours": 12} if began > 0 else None)
        # With every other bonus: the page, the ranking and its detail still agree, and the clicks by hand do not change
        with mock.patch.dict(os.environ, {"EVENT_BELL_AT": hours(20).isoformat(), "EVENT_PARTY_AT": hours(9).isoformat()}):
            db.execute_sql("INSERT INTO event_bells (event_key, user_id, at) VALUES (%s, %s, %s)", (game.KEY, ADMIN_ID, hours(5)))
            game.state(MEMBER_ID)
            click = game.state(MEMBER_ID)["per_click"]
            db.execute_sql("UPDATE event_players SET upgrades = %s WHERE user_id = %s", (json.dumps({"snowman": 100, "mittens": 100, "bear": 1}), MEMBER_ID))
            game.state(MEMBER_ID)  # its rate is kept for the ranking
            for away, began in ((16, 14), (10, 3), (6, 8)):
                with self.subTest(away=away, began=began), mock.patch.dict(os.environ, {"EVENT_LIVELY_AT": hours(began).isoformat()}):
                    db.execute_sql("UPDATE event_players SET total = 0, last_tick = %s, bear_until = %s, honey_x = 0.015, honey_until = %s, nice_until = %s, sled_until = %s, "
                                   "boost_until = NULL, shine = (SELECT jsonb_object_agg(key, %s) FROM jsonb_each(shine)) WHERE user_id = %s",
                                   (hours(away), hours(1), hours(2), hours(1.5), hours(-1), int(game._clock(hours(4))), MEMBER_ID))
                    listed = ranked()["total"]
                    self.assertAlmostEqual(game.state(MEMBER_ID)["total"] / listed, 1, places=3)
                    view, line, part = game.state(MEMBER_ID), ranked(), game.making({MEMBER_ID})[str(MEMBER_ID)]
                    self.assertAlmostEqual(line["rate"] / view["per_second"], 1, places=4)
                    self.assertAlmostEqual(part["rate"] / view["per_second"], 1, places=4)
                    parts = part["village"] + part["bear"] + part["bonus"] + part["party"]["bonus"] + part["party"]["fires"] + part["lively"]["bonus"] + (part["honey"]["bonus"] if part["honey"] else 0)
                    self.assertAlmostEqual(parts / part["rate"], 1, places=6)
                    self.assertAlmostEqual(view["sled"]["makes"] / part["party"]["fires"], 1, places=3)
            db.execute_sql("UPDATE event_players SET upgrades = %s WHERE user_id = %s", (LEVELS, MEMBER_ID))
            with mock.patch.dict(os.environ, {"EVENT_LIVELY_AT": hours(1).isoformat()}):
                self.assertAlmostEqual(game.state(MEMBER_ID)["per_click"], click)

    def test_gifts_with_the_bonuses(self):
        """The gifts count the New Year, the clean treasures and the bells, for who opens one and who shares it, but none of the short bonuses."""
        from app.database import db
        from app.events import christmas as game

        self._players()
        for user_id in (MEMBER_ID, ADMIN_ID):
            game.state(user_id)
        soon = self.now + timedelta(minutes=30)
        with mock.patch.dict(os.environ, {"EVENT_BELL_AT": (self.now - timedelta(hours=5)).isoformat(), "EVENT_PARTY_AT": (self.now - timedelta(hours=3)).isoformat()}):
            db.execute_sql("INSERT INTO event_bells (event_key, user_id, at) VALUES (%s, %s, %s)", (game.KEY, ADMIN_ID, self.now - timedelta(hours=1)))
            for user_id in (MEMBER_ID, ADMIN_ID):
                game.state(user_id)  # their treasures
            db.execute_sql("UPDATE event_players SET shine = (SELECT jsonb_object_agg(key, %(d)s) FROM jsonb_each(shine)), sled_until = %(t)s, nice_until = %(t)s, "
                           "boost_until = %(t)s, boost_x = 4", {"d": int(game._clock(self.now)) + 3600, "t": soon})
            db.execute_sql("UPDATE event_players SET gift_at = %s WHERE user_id = %s", (game.utc_now() - timedelta(seconds=10), MEMBER_ID))
            rate = {u: game.rates(json.loads(held) if isinstance(held, str) else held) for u, held in db.execute_sql("SELECT user_id, upgrades FROM event_players").fetchall()}
            before = db.execute_sql("SELECT total FROM event_players WHERE user_id = %s", (ADMIN_ID,)).fetchone()[0]
            with mock.patch.object(game, "GIFTS", ((100, "shared", 1), (0, "clicks", 5))):
                gift = game.open_gift(MEMBER_ID)[0]["gift"]
            after = db.execute_sql("SELECT total FROM event_players WHERE user_id = %s", (ADMIN_ID,)).fetchone()[0]
            self.assertEqual(gift["players"], 1)
            self.assertAlmostEqual(gift["gained"] / (max(rate[MEMBER_ID]) * 60 * 1.52), 1, places=4)  # 27 + 15 + 10 %
            self.assertAlmostEqual((after - before) / (rate[ADMIN_ID][1] * 60 * 1.52), 1, places=4)

    def test_stars_in_the_ranking(self):
        """The evening of the stars is in the ranking and its detail, only for who found the duo and has the page open."""
        from app.database import db
        from app.events import christmas as game

        self._players()
        levels = {"comet": 75, "north_star": 100, "mittens": 10, "bear": 1}
        now = game.utc_now()
        for window, starry in (((now - timedelta(hours=1), now + timedelta(hours=1)), True), ((now + timedelta(hours=1), now + timedelta(hours=2)), False)):
            with mock.patch.object(game, "star_window", return_value=window), mock.patch.dict(os.environ, {"EVENT_PARTY_AT": (self.now - timedelta(hours=3)).isoformat()}):
                for held, found in ((levels, True), ({**levels, "comet": 74}, False)):
                    db.execute_sql("UPDATE event_players SET upgrades = %s, honey_x = 0.015, honey_until = %s, bear_until = %s, boost_until = NULL WHERE user_id = %s",
                                   (json.dumps(held), self.now + timedelta(minutes=30), self.now + timedelta(minutes=30), MEMBER_ID))
                    view = game.state(MEMBER_ID)
                    part = game.making({MEMBER_ID})[str(MEMBER_ID)]
                    listed = next(p for p in game.standings(None)["top"] if p["user_id"] == str(MEMBER_ID))["rate"]
                    self.assertAlmostEqual(part["rate"] / view["per_second"], 1, places=5)
                    self.assertAlmostEqual(listed / view["per_second"], 1, places=5)
                    self.assertEqual(part["stars"] and part["stars"]["percent"], 20 if starry and found else None)
                    parts = part["village"] + part["bear"] + part["bonus"] + (part["stars"]["bonus"] if part["stars"] else 0) + part["party"]["bonus"] + part["honey"]["bonus"] + part["party"]["fires"]
                    self.assertAlmostEqual(parts / part["rate"], 1, places=6)
                # Page closed for a while: no star any more
                db.execute_sql("UPDATE event_players SET upgrades = %s WHERE user_id = %s", (json.dumps(levels), MEMBER_ID))
                game.state(MEMBER_ID)
                db.execute_sql("UPDATE event_players SET last_tick = %s WHERE user_id = %s", (self.now - timedelta(minutes=5), MEMBER_ID))
                part = game.making({MEMBER_ID})[str(MEMBER_ID)]
                self.assertIsNone(part["stars"])
                self.assertAlmostEqual(next(p for p in game.standings(None)["top"] if p["user_id"] == str(MEMBER_ID))["rate"] / part["rate"], 1, places=5)

    def test_bells_of_marked(self):
        """A marked player has a parcel too, before and after the pact; the bells also count in what the pact leaves."""
        from app.database import db
        from app.events import christmas as game
        from app.events.elves import mark, read, sign

        self._players()
        db.execute_sql("UPDATE event_players SET play_seconds = 900")
        with mock.patch.dict(os.environ, {"EVENT_BELL_AT": (self.now - timedelta(hours=5)).isoformat()}):
            mark(MEMBER_ID, 1)
            read(MEMBER_ID)
            self.assertTrue(game.state(MEMBER_ID)["bells"]["parcel"])  # not signed yet
            sign(MEMBER_ID)
            before = game.state(MEMBER_ID)
            self.assertEqual((before["pact_x"] < 1, before["bells"]["parcel"]), (True, True))
            after, error = game.open_parcel(MEMBER_ID)
            self.assertIsNone(error)
            self.assertAlmostEqual(after["per_second"] / before["per_second"], 1.1, places=6)
            self.assertTrue(game.bells(MEMBER_ID)[0]["me"])
            self.assertEqual(game.state(ADMIN_ID)["bells"]["count"], 1)  # it rings for the others too

    def test_malus(self):
        """The admin sets the production cut of one player: in the letter before the pact, at once after it."""
        from app.admin.automation import compute_automation
        from app.database import db
        from app.events.christmas import KEY, rates, state
        from app.events.elves import mark, read, set_malus, sign, view

        self._players()
        base = rates({"snowman": 30, "mittens": 12})[1]
        self.assertFalse(set_malus(ADMIN_ID, 10))  # not marked
        for how, times in (("script", 3), ("hand", 1)):
            db.execute_sql("INSERT INTO event_catches (event_key, user_id, at, kind, how, server_ms) SELECT %s, %s, %s, 'golden', %s, 900 FROM generate_series(1, %s)",
                           (KEY, ADMIN_ID, self.now - timedelta(hours=1), how, times))
        db.execute_sql("INSERT INTO event_habits (event_key, user_id, since, made_golden, made_gifts) VALUES (%s, %s, %s, 300, 100) "
                       "ON CONFLICT (event_key, user_id) DO UPDATE SET made_golden = 300, made_gifts = 100", (KEY, ADMIN_ID, self.now - timedelta(hours=2)))
        self.assertTrue(mark(ADMIN_ID, 2))
        with self.app.test_request_context():
            self.assertAlmostEqual(next(p for p in compute_automation("fr")["players"] if p["id"] == str(ADMIN_ID))["script_gain"], 300)
        client = self.app.test_client()
        login(client, ADMIN_ID)
        with mock.patch("app.config.Config.GAME_ADMIN_USER_ID", str(ADMIN_ID)):
            client.get("/sablier-enneige")
            with client.session_transaction() as session:
                form = {"player": str(ADMIN_ID), "csrf_token": session["csrf_token"]}
            for wrong in ("96", "-5", "", "x", "100"):
                self.assertFalse(client.post("/admin/game/malus", data={**form, "malus": wrong}).get_json()["ok"])
            answer = client.post("/admin/game/malus", data={**form, "malus": "40"}).get_json()
        self.assertEqual((answer["ok"], answer["elves"]["marks"][str(ADMIN_ID)]["malus"]), (True, 40))
        self.assertEqual((state(ADMIN_ID)["mark"]["malus"], state(ADMIN_ID)["per_second"]), (40, 0))  # still frozen
        self.assertTrue(read(ADMIN_ID))
        self.assertAlmostEqual(state(ADMIN_ID)["per_second"], base)
        self.assertIsNone(sign(ADMIN_ID))
        self.assertAlmostEqual(state(ADMIN_ID)["per_second"], base * 0.6)
        self.assertTrue(set_malus(ADMIN_ID, 0))
        self.assertAlmostEqual(state(ADMIN_ID)["per_second"], base)
        self.assertTrue(set_malus(ADMIN_ID, 70))
        self.assertAlmostEqual(state(ADMIN_ID)["per_second"], base * 0.3)
        self.assertEqual(view()["marks"][str(ADMIN_ID)]["malus"], 70)
        login(client, MEMBER_ID)
        self.assertNotEqual(client.post("/admin/game/malus", data={**form, "malus": "0"}).status_code, 200)

    def test_nice_letter(self):
        """The others: congratulations, +20 % for a day from the opening, page closed too, the same in the ranking."""
        from app.database import db
        from app.events.christmas import KEY, rates, standings, state
        from app.events.elves import mark, read

        state(UNKNOWN_ID)
        self.assertIsNone(state(UNKNOWN_ID)["mark"])  # nothing collected yet
        self.assertFalse(read(UNKNOWN_ID))
        self._players()
        base = rates({"snowman": 30, "mittens": 12})[1]
        self.assertEqual((state(MEMBER_ID)["mark"]["state"], state(MEMBER_ID)["mark"]["read"]), ("nice", False))
        self.assertAlmostEqual(state(MEMBER_ID)["per_second"], base)
        self.assertTrue(read(MEMBER_ID))
        until = db.execute_sql("SELECT nice_until FROM event_players WHERE user_id = %s", (MEMBER_ID,)).fetchone()[0]
        self.assertTrue(read(MEMBER_ID))  # opened again: not one more day
        self.assertEqual(db.execute_sql("SELECT nice_until FROM event_players WHERE user_id = %s", (MEMBER_ID,)).fetchone()[0], until)
        self.assertAlmostEqual(state(MEMBER_ID)["per_second"], base * 1.2)
        # Page closed for 2 hours, the bonus over half way: the ranking and the game count the same
        db.execute_sql("UPDATE event_players SET total = 0, last_tick = %s, nice_until = %s WHERE user_id = %s",
                       (self.now - timedelta(hours=2), self.now - timedelta(hours=1), MEMBER_ID))
        live = next(p for p in standings(None)["top"] if p["user_id"] == str(MEMBER_ID))
        self.assertAlmostEqual(live["total"] / (base * 3600 * 2.2), 1, places=2)
        self.assertAlmostEqual(live["rate"], base)
        self.assertAlmostEqual(state(MEMBER_ID)["total"] / live["total"], 1, places=2)
        # Marked: no bonus left. The mark taken back: the letter waits for them again
        db.execute_sql("UPDATE event_players SET nice_until = %s WHERE user_id = %s", (self.now + timedelta(hours=9), MEMBER_ID))
        self.assertTrue(mark(MEMBER_ID, 1))
        self.assertTrue(read(MEMBER_ID))
        self.assertAlmostEqual(state(MEMBER_ID)["per_second"], base)
        self.assertTrue(mark(MEMBER_ID, 0))
        self.assertEqual((state(MEMBER_ID)["mark"]["state"], state(MEMBER_ID)["mark"]["read"]), ("nice", False))
        self.assertEqual(db.execute_sql("SELECT COUNT(*) FROM event_marks WHERE event_key = %s", (KEY,)).fetchone()[0], 0)

    def _game(self, user_id):
        from app.database import db
        return db.execute_sql("SELECT total, flakes, per_second, upgrades::text FROM event_players WHERE user_id = %s", (user_id,)).fetchone()

    def test_pact(self):
        """The letter: coal until it is signed, then the price, the production cut, the way back; and everything given back."""
        from app.database import db
        from app.events.christmas import KEY, community, golden, open_gift, rates, standings, state, sync
        from app.events.elves import break_pact, mark, sign, view

        self._players()
        self.assertEqual(sign(ADMIN_ID), "none")
        for how in ("script", "script", "hand"):
            db.execute_sql("INSERT INTO event_catches (event_key, user_id, at, kind, how) VALUES (%s, %s, %s, 'gift', %s)", (KEY, ADMIN_ID, self.now, how))
        before = state(ADMIN_ID)
        self.assertEqual((before["mark"]["state"], before["pact_x"]), ("nice", 1))
        self.assertTrue(mark(ADMIN_ID, 1))
        self.assertTrue(mark(ADMIN_ID, 3))  # another level, as long as it is not signed
        told = state(ADMIN_ID)["mark"]
        self.assertEqual((told["state"], told["take"], told["malus"], told["seen"], told["denied"]), ("naughty", 75, 40, 2, False))

        def fall():
            db.execute_sql("UPDATE event_players SET golden_at = %s, gift_at = %s, boost_until = NULL WHERE user_id = %s", (self.now, self.now, ADMIN_ID))
        fall()
        caught, error = golden(ADMIN_ID)
        self.assertEqual((error, caught["coal"], caught["boost_left"]), (None, True, 0))
        opened, error = open_gift(ADMIN_ID)
        self.assertEqual((error, opened["gift"]), (None, {"kind": "coal", "value": 0, "gained": 0.0}))

        client = self.app.test_client()
        login(client, ADMIN_ID)
        self.assertEqual(client.post("/sablier-enneige/pact", json={"answer": "sign"}).status_code, 400)  # no token
        page = client.get("/sablier-enneige").get_data(as_text=True)
        self.assertIn('id="xmLetter"', page)
        with client.session_transaction() as session:
            head = {"X-CSRF-Token": session["csrf_token"]}
        self.assertEqual(client.post("/sablier-enneige/pact", json={"answer": "x"}, headers=head).status_code, 409)
        self.assertTrue(client.post("/sablier-enneige/pact", json={"answer": "deny"}, headers=head).get_json()["mark"]["denied"])
        self.assertIsNotNone(view()["marks"][str(ADMIN_ID)]["denied"])

        goal, (total, flakes, *_rest) = community()["total"], self._game(ADMIN_ID)
        answer = client.post("/sablier-enneige/pact", json={"answer": "sign"}, headers=head).get_json()
        self.assertEqual((answer["error"], answer["mark"]["state"], answer["pact_x"], answer["place"]), (None, "signed", 0.6, 2))
        after = self._game(ADMIN_ID)
        self.assertAlmostEqual(after[0] / total, 0.25, places=3)
        self.assertAlmostEqual(after[1] / flakes, 0.25, places=1)
        self.assertAlmostEqual(community()["total"] / goal, 1, places=3)  # the shared goal loses nothing
        levels = {"snowman": 30, "mittens": 12}
        self.assertAlmostEqual(after[2], rates(levels)[1] * 0.6)
        self.assertAlmostEqual(answer["per_click"], rates(levels)[0] * 0.6)
        self.assertEqual(client.post("/sablier-enneige/pact", json={"answer": "sign"}, headers=head).status_code, 409)  # once
        self.assertEqual((sign(ADMIN_ID), mark(ADMIN_ID, 2)), ("none", False))
        sync(ADMIN_ID, 1)
        self.assertEqual(state(ADMIN_ID)["pact_x"], 0.6)
        self.assertTrue([p for p in standings(MEMBER_ID)["top"] if p.get("pact")])
        fall()
        self.assertGreater(golden(ADMIN_ID)[0]["boost_left"], 0)  # the bonuses are back

        # They start again: out for good, and no second pact
        db.execute_sql("INSERT INTO event_buys (event_key, user_id, at, upgrade, levels, how) VALUES (%s, %s, %s, 'elf', 1, 'script')", (KEY, ADMIN_ID, self.now + timedelta(minutes=5)))
        self.assertEqual(view()["marks"][str(ADMIN_ID)]["again"], 1)
        self.assertEqual((break_pact(ADMIN_ID), break_pact(ADMIN_ID), sign(ADMIN_ID)), (True, False, "none"))
        self.assertEqual(state(ADMIN_ID)["mark"]["state"], "broken")
        self.assertIsNone(standings(ADMIN_ID)["place"])
        # A mistake after all: everything comes back
        lost = self._game(ADMIN_ID)[0]
        self.assertTrue(mark(ADMIN_ID, 0))
        self.assertAlmostEqual((self._game(ADMIN_ID)[0] - lost) / (total * 0.75), 1, places=3)
        self.assertNotIn("pact", self._game(ADMIN_ID)[3])
        self.assertAlmostEqual(self._game(ADMIN_ID)[2], rates(levels)[1])
        self.assertEqual((state(ADMIN_ID)["mark"]["state"], standings(ADMIN_ID)["place"]), ("nice", 1))

    def test_frozen_until_read(self):
        """Marked: the village makes nothing until the letter is closed; each step is noted, to compare before and after."""
        from app.admin.automation import compute_automation
        from app.database import db
        from app.events.christmas import KEY, rates, standings, state, sync
        from app.events.elves import mark, read, sign, view

        self._players()
        levels = {"snowman": 30, "mittens": 12}
        whole = rates(levels)

        def later(minutes):  # everything happened that long ago
            db.execute_sql("UPDATE event_players SET last_tick = last_tick - %s * INTERVAL '1 minute'", (minutes,))
            db.execute_sql("UPDATE event_marks SET frozen_at = frozen_at - %s * INTERVAL '1 minute'", (minutes,))
        self.assertTrue(mark(ADMIN_ID, 2))
        view_ = state(ADMIN_ID)
        self.assertEqual((view_["mark"]["read"], view_["pact_x"], view_["per_second"], view_["per_click"]), (False, 0, 0, 0))
        total = self._game(ADMIN_ID)[0]
        later(10)
        self.assertAlmostEqual(next(p for p in standings(None)["top"] if p["user_id"] == str(ADMIN_ID))["total"], total, places=3)
        self.assertAlmostEqual(sync(ADMIN_ID, 50)["total"], total, places=3)
        self.assertTrue(mark(ADMIN_ID, 1))  # another level: still waiting
        self.assertFalse(state(ADMIN_ID)["mark"]["read"])

        client = self.app.test_client()
        login(client, ADMIN_ID)
        client.get("/sablier-enneige")
        with client.session_transaction() as session:
            head = {"X-CSRF-Token": session["csrf_token"]}
        answer = client.post("/sablier-enneige/pact", json={"answer": "read"}, headers=head).get_json()
        self.assertEqual((answer["error"], answer["mark"]["read"], answer["mark"]["state"], answer["pact_x"]), (None, True, "naughty", 1))
        self.assertAlmostEqual(answer["per_second"], whole[1])
        self.assertTrue(read(ADMIN_ID))  # twice: nothing more
        self.assertIsNone(sign(ADMIN_ID))
        steps = [r[0] for r in db.execute_sql("SELECT step FROM event_mark_log WHERE event_key = %s AND user_id = %s ORDER BY at", (KEY, ADMIN_ID)).fetchall()]
        self.assertEqual(steps, ["marked", "level", "read", "signed"])

        # Before and after, side by side
        db.execute_sql("INSERT INTO event_habits (event_key, user_id, since) VALUES (%s, %s, %s) ON CONFLICT (event_key, user_id) DO UPDATE SET since = EXCLUDED.since",
                       (KEY, ADMIN_ID, self.now - timedelta(hours=2)))
        for minutes, how in ((-60, "script"), (-50, "script"), (-40, "hand")):
            db.execute_sql("INSERT INTO event_catches (event_key, user_id, at, kind, how, page_ms) VALUES (%s, %s, %s, 'golden', %s, 300)", (KEY, ADMIN_ID, self.now + timedelta(minutes=minutes), how))
        with self.app.test_request_context():
            phases = {f["key"]: f for f in next(p for p in compute_automation("fr")["players"] if p["id"] == str(ADMIN_ID))["phases"]}
        self.assertEqual(list(phases), ["before", "letter", "pact"])
        self.assertEqual((phases["before"]["caught"], phases["before"]["scripted"], phases["before"]["place"], phases["letter"]["caught"]), (3, 2, 1, 0))
        self.assertAlmostEqual(phases["before"]["rate"], 2.0)  # as the ranking showed it (_players)
        self.assertAlmostEqual(phases["pact"]["rate"], whole[1] * 0.85)
        self.assertIsNotNone(view()["marks"][str(ADMIN_ID)]["read"])

        # A mistake: what the village would have made meanwhile comes back too
        lost = 50 * 60 * whole[1]
        mark(MEMBER_ID, 1)
        had = self._game(MEMBER_ID)[0]
        db.execute_sql("UPDATE event_players SET upgrades = upgrades || '{\"snowman\": 30, \"mittens\": 12}'::jsonb WHERE user_id = %s", (MEMBER_ID,))
        later(50)
        self.assertTrue(mark(MEMBER_ID, 0))
        self.assertAlmostEqual((self._game(MEMBER_ID)[0] - had) / lost, 1, places=2)

    def test_groups(self):
        """The nice elves, the naughty ones, or all of them: the naughty ones never take a place."""
        from app.database import db
        from app.events.christmas import producers, standings, state
        from app.events.elves import mark

        ids = [ADMIN_ID, MEMBER_ID, 1003, 9001, 9002]
        for n, user_id in enumerate(ids):
            state(user_id)
            db.execute_sql("UPDATE event_players SET total = %s, flakes = 0, per_second = %s WHERE user_id = %s", (10.0 ** (9 - n), 5 - n, user_id))
        mark(MEMBER_ID, 1)
        mark(9001, 1)

        def lines(group, **more):
            return [(int(p["user_id"]), p["rank"], p.get("elf", False)) for p in standings(None, group=group, **more)["top"]]
        self.assertEqual(lines("all"), [(ADMIN_ID, 1, False), (MEMBER_ID, 1, True), (1003, 2, False), (9001, 2, True), (9002, 3, False)])
        self.assertEqual(lines("nice"), [(ADMIN_ID, 1, False), (1003, 2, False), (9002, 3, False)])
        self.assertEqual(lines("naughty"), [(MEMBER_ID, 1, True), (9001, 2, True)])
        self.assertEqual(lines("all", limit=2, page=2), [(1003, 2, False), (9001, 2, True)])
        seen = standings(9002, 1, group="nice")
        self.assertEqual((seen["counts"], seen["count"], seen["place"], [p["rank"] for p in seen["around"]]), ({"all": 5, "nice": 3, "naughty": 2}, 3, 3, [2, 3]))
        self.assertEqual(standings(9002, group="naughty")["place"], 3)  # known whatever the list shown
        self.assertEqual([int(p["user_id"]) for p in producers(None, group="nice")["top"]], [ADMIN_ID, 1003, 9002])
        self.assertEqual(producers(None, group="naughty")["top"], [])  # letters not read: nothing produced
        client = self.app.test_client()
        self.assertEqual(len(client.get("/sablier-enneige/ranking?group=naughty").get_json()["top"]), 2)
        self.assertEqual(len(client.get("/sablier-enneige/ranking?group=x").get_json()["top"]), 5)

    def test_podium(self):
        """Who signed the pact is ranked, off the podium, and the next ones take it; the admin of the game takes no place at all."""
        from app.database import db
        from app.events import recap
        from app.events.badges import event_badges
        from app.events.christmas import award, frozen, producers, standings, state
        from app.events.elves import mark, sign

        ids = [ADMIN_ID, MEMBER_ID, 1003, 9001, 9002, 9003]
        for n, user_id in enumerate(ids):
            state(user_id)
            db.execute_sql("UPDATE event_players SET total = %s, flakes = 0 WHERE user_id = %s", (10.0 ** (9 - n), user_id))
        self.owner = ADMIN_ID
        mark(MEMBER_ID, 1)
        self.assertIsNone(sign(MEMBER_ID))
        wanted = [1003, 9001, 9002, MEMBER_ID, 9003]
        for group in ("all", "nice"):  # still shown where their snowflakes put them
            view = standings(ADMIN_ID, group=group)
            self.assertEqual([(int(p["user_id"]), p["rank"]) for p in view["top"]], [(ADMIN_ID, 0), *((u, n) for n, u in enumerate(wanted, start=1))])
            self.assertEqual([(p.get("owner"), p.get("pact")) for p in view["top"]][::4], [(True, None), (None, True)])
            self.assertIsNone(view["place"])
        self.assertEqual(standings(9003)["place"], 5)
        db.execute_sql("UPDATE event_players SET per_second = 5 WHERE user_id <> %s", (MEMBER_ID,))
        self.assertEqual([(int(p["user_id"]), p["rank"]) for p in producers(None)["top"]][:2], [(ADMIN_ID, 0), (1003, 1)])
        db.execute_sql("UPDATE event_players SET per_second = 0")
        with self._event(-24, -1):
            self.assertEqual([int(p["id"]) for p in recap.results()["top"]], wanted)
            self.assertEqual((frozen(ADMIN_ID)["place"], frozen(ADMIN_ID)["owner"], recap.mine(ADMIN_ID, "fr")["place"]), (None, True, None))
            self.assertTrue(award())
            labels = {u: [b["tier_label"] for b in event_badges(u, "fr")] for u in ids}
            self.assertEqual(labels[1003], ["Top 1 Neige 2026", "Participant Neige 2026"])
            self.assertEqual(labels[ADMIN_ID], ["Participant Neige 2026"])
            self.assertEqual(labels[MEMBER_ID], ["Top 4 Neige 2026", "Participant Mécanique 2026"])
            self.assertEqual(labels[9003], ["Top 5 Neige 2026", "Participant Neige 2026"])
            for u in (ADMIN_ID, MEMBER_ID):
                self.assertEqual([b["tier_label"] for b in recap.mine(u, "fr")["badges"]], labels[u])
            self.assertEqual(sign(MEMBER_ID), "closed")

    def test_last_day(self):
        """The bonus of the New Year goes from 27 to 54 %, the same in the game and in the ranking, and the small games are open for
        the record only: written apart, no bonus, and the usual game keeps its wait."""
        from app.database import db
        from app.events import christmas as game

        self._players()
        still = mock.patch.object(game, "SHINE_BONUS", 0)
        still.start()
        self.addCleanup(still.stop)
        base = game.state(MEMBER_ID)["per_second"]
        self.assertEqual(game.free_game("sled", MEMBER_ID)["error"], "closed")

        def ranked():
            return next(p for p in game.standings(None)["top"] if p["user_id"] == str(MEMBER_ID))
        # Page closed for two hours, the last day started one hour ago: half of the time with each bonus
        with mock.patch.dict(os.environ, {"EVENT_PARTY_AT": (self.now - timedelta(hours=3)).isoformat(), "EVENT_EVE_AT": (self.now - timedelta(hours=1)).isoformat()}):
            before = float(db.execute_sql("UPDATE event_players SET last_tick = %s, golden_at = NULL, boost_until = NULL WHERE user_id = %s RETURNING total",
                                          (self.now - timedelta(hours=2), MEMBER_ID)).fetchone()[0])
            listed = ranked()
            view = game.state(MEMBER_ID)
            self.assertEqual(view["party"], 54)
            self.assertAlmostEqual(view["per_second"] / base, 1.54, places=6)
            self.assertAlmostEqual(listed["rate"] / base, 1.54, places=6)
            self.assertAlmostEqual((view["total"] - before) / (base * 7200), 1.405, places=2)
            self.assertAlmostEqual((listed["total"] - before) / (view["total"] - before), 1, places=2)
            self.assertAlmostEqual(game.making({MEMBER_ID})[str(MEMBER_ID)]["rate"] / base, 1.54, places=6)

            self.assertTrue(view["sled"]["free"])
            self.assertIsNone(game.sled_start(MEMBER_ID)[1])  # the usual one is being played: apart
            client = self.app.test_client()
            login(client, MEMBER_ID)
            client.get("/sablier-enneige")
            with client.session_transaction() as session:
                token = session["csrf_token"]

            def call(kind, **body):
                return client.post(f"/sablier-enneige/{kind}", json={"free": True, **body}, headers={"X-CSRF-Token": token}).get_json()
            for score, lasted, kept, record in ((120, 31, 120, True), (80, 31, 80, False), (9999, 31, game.SLED_MOST, True)):
                self.assertIsNone(call("sled")["error"])
                db.execute_sql("UPDATE event_players SET free_at = free_at - make_interval(secs => %s)", (lasted,))
                won = call("sled", score=score)["free_won"]
                self.assertEqual((won["score"], won["record"]), (kept, record))
            self.assertEqual(call("sled", score=50)["error"], "none")  # not started
            self.assertIsNone(call("sled")["error"])
            self.assertEqual(call("honey", score=50)["error"], "none")  # not that one
            self.assertIsNone(call("sled")["error"])
            self.assertEqual(call("sled", score=250)["free_won"]["whole"], False)  # at once: nothing
            self.assertEqual(db.execute_sql("SELECT score FROM event_sled WHERE free AND user_id = %s ORDER BY at, score", (MEMBER_ID,)).fetchall().__len__(), 3)
            after = game.state(MEMBER_ID)
            self.assertEqual((after["sled"]["best"], after["sled"]["left"], after["sled"]["emoji"]), (game.SLED_MOST, 0, False))
            self.assertGreater(after["sled"]["in"], 4000)  # the usual wait
            self.assertEqual(game.sled_top(None)[0]["best"], game.SLED_MOST)
            # The letter of the last day: a treasure once opened, spotless
            self.assertEqual(after["year_letter"], {"read": False})
            self.assertNotIn(game.YEAR_LETTER, game._load(MEMBER_ID, game.utc_now(), lock=False)["shine"])
            opened = client.post("/sablier-enneige/year-letter", json={}, headers={"X-CSRF-Token": token}).get_json()
            self.assertEqual((opened["error"], opened["year_letter"]), (None, {"read": True}))
            self.assertIn(game.YEAR_LETTER, game._load(MEMBER_ID, game.utc_now(), lock=False)["shine"])
            self.assertNotIn(game.YEAR_LETTER, game.dirt_of(MEMBER_ID))
            self.assertIn("Dernière journée", client.get("/sablier-enneige").get_data(as_text=True))
        self.assertEqual(game.read_year_letter(MEMBER_ID)[1], "closed")
        self.assertNotIn("Dernière journée", client.get("/sablier-enneige").get_data(as_text=True))

    def test_top_ten(self):
        """A badge for each of the first ten, none for the eleventh; the results show these ten. A marked
        player who signed nothing has the mechanical badge, the one of the shared goal, and no place."""
        from app.database import db
        from app.events import recap
        from app.events.badges import event_badges
        from app.events.christmas import award, state
        from app.events.elves import mark

        ids = [ADMIN_ID, *range(9101, 9112)]
        for n, user_id in enumerate(ids):
            state(user_id)
            db.execute_sql("UPDATE event_players SET total = %s, flakes = 0 WHERE user_id = %s", (10.0 ** (14 - n), user_id))
        mark(ADMIN_ID, 1)
        with self._event(-24, -1), mock.patch("app.events.christmas.goal_steps", lambda: (1e14, 1e16)):
            self.assertEqual([(p["id"], p["place"]) for p in recap.results()["top"]], [(str(u), n) for n, u in enumerate(ids[1:11], start=1)])
            self.assertTrue(award())
            first = [event_badges(u, "fr")[0]["tier_label"] for u in ids]
            self.assertEqual([b["tier_label"] for b in event_badges(ids[0], "fr")], ["Tous ensemble Neige 2026", "Participant Mécanique 2026"])
            self.assertEqual(first[1:11], [f"Top {n} Neige 2026" for n in range(1, 11)])
            self.assertNotIn("Top", " ".join(b["tier_label"] for b in event_badges(ids[11], "fr")))
            # The tooltip of each badge: the game of the member, a line each
            db.execute_sql("UPDATE event_players SET clicks = 1234, play_seconds = 7300 WHERE user_id = %s", (ids[1],))
            self.assertTrue(award(again=True))
            top, together, participant = (b["description"].split("\n") for b in event_badges(ids[1], "fr"))
            self.assertEqual(top[1:], ["Place : #1 / 12", "Flocons récoltés : 10 billions", "Avance sur le 2e : +900 %", "Clics à la main : 1\u202f234", "Temps de jeu : 2 h"])
            self.assertEqual(together[1:], ["Part du total de tous : 9 %", "Palier 1 · 100 billions", "Palier 2 · 10 billiards · Pas atteint"])
            self.assertTrue(participant[1].startswith("Début de partie : "))
            self.assertEqual(participant[2:4], ["Flocons récoltés : 10 billions", "Place : #1 / 12"])
            self.assertEqual(event_badges(ids[0], "fr")[1]["description"].split("\n")[-1], "Place : #1 des méchants lutins")
            for u in ids[1:]:
                self.assertEqual([b["tier_label"] for b in recap.mine(u, "fr")["badges"]], [b["tier_label"] for b in event_badges(u, "fr")])

    def test_aces(self):
        """The best player of each small game has its badge: not the admin of the game, nor a naughty elf; a tie goes to the first one."""
        from app.database import db
        from app.events import recap
        from app.events.badges import event_badges
        from app.events.christmas import KEY, award, state
        from app.events.elves import mark, view

        owner, naughty, first, late = ids = [9201, 9202, 9203, 9204]
        for user_id, honey, sled in zip(ids, (900, 800, 500, 500), (50, 0, 20, 70)):
            state(user_id)
            db.execute_sql("UPDATE event_players SET total = 1e6, honey_best = %s, sled_best = %s WHERE user_id = %s", (honey, sled, user_id))
        for user_id, day in ((late, 30), (first, 29)):
            db.execute_sql("INSERT INTO event_honey (event_key, user_id, at, score, whole) VALUES (%s, %s, %s, 500, TRUE)", (KEY, user_id, f"2026-12-{day} 12:00"))
        mark(naughty, 1)
        self.owner = owner
        with self._event(-24, -1):
            self.assertTrue(award())
            labels = {u: [b["tier_label"] for b in event_badges(u, "fr")] for u in ids}
            self.assertEqual([u for u in ids if "As du miel Neige 2026" in labels[u]], [first])
            self.assertEqual([u for u in ids if "As de la luge Neige 2026" in labels[u]], [late])
            self.assertEqual(next(b for b in event_badges(late, "fr") if b["id"].endswith("sled"))["card"]["rows"], [("Meilleur score", "70"), ("Avance sur le 2e", "+50")])
            self.assertEqual(next(b for b in event_badges(first, "fr") if b["id"].endswith("honey"))["card"]["rows"][1], ("Record réalisé", "29 Déc 2026"))
            for u in ids:
                self.assertEqual([b["tier_label"] for b in recap.mine(u, "fr")["badges"]], labels[u])
            # Handed out before these badges existed: the admin page offers to do it again
            self.assertFalse(view()["stale"])
            db.execute_sql("DELETE FROM event_badges WHERE badge IN ('honey', 'sled')")
            self.assertTrue(view()["stale"])
            self.assertTrue(award(again=True))
            self.assertFalse(view()["stale"])

    def test_podium_too_small(self):
        """Fewer than three players may be on it: nobody else gets its badges."""
        from app.events.badges import event_badges
        from app.events.christmas import award

        self._players()
        self.owner = ADMIN_ID
        with self._event(-24, -1):
            award()
            self.assertEqual([b["tier_label"] for b in event_badges(ADMIN_ID, "fr")], ["Participant Neige 2026"])
            self.assertEqual(event_badges(MEMBER_ID, "fr")[0]["tier_label"], "Top 1 Neige 2026")

    def test_only_elves(self):
        """Everybody marked: no podium, no record, and the pages still open."""
        from app.events import recap
        from app.events.christmas import award
        from app.events.elves import mark

        self._players()
        mark(ADMIN_ID, 2)
        mark(MEMBER_ID, 2)
        with self._event(-24, -1):
            res = recap.results()
            self.assertEqual((res["top"], res["records"], res["elves"]["count"]), ([], [], 2))
            self.assertEqual(self.app.test_client().get("/sablier-enneige/results").status_code, 200)
            self.assertTrue(award())

    def test_forgiven(self):
        """The admin forgives who signed the pact: a nice elf like the others, but what Santa took stays taken."""
        from app.database import db
        from app.events import recap
        from app.events.badges import event_badges
        from app.events.christmas import award, community, rates, standings, state
        from app.events.elves import break_pact, forgive, mark, marked, set_malus, sign, view

        self._players()
        self.assertFalse(forgive(ADMIN_ID))  # nothing to forgive
        mark(ADMIN_ID, 1)
        self.assertFalse(forgive(ADMIN_ID))  # not signed
        self.assertIsNone(sign(ADMIN_ID))
        db.execute_sql("UPDATE event_players SET total = 5e6 WHERE user_id = %s", (ADMIN_ID,))
        full, cut, goal, total = rates({"snowman": 30, "mittens": 12})[1], self._game(ADMIN_ID)[2], community()["total"], self._game(ADMIN_ID)[0]
        self.assertLess(cut, full)
        self.assertTrue([p for p in standings(MEMBER_ID)["top"] if p.get("pact")])
        self.assertEqual((forgive(ADMIN_ID), forgive(ADMIN_ID)), (True, False))
        self.assertAlmostEqual(self._game(ADMIN_ID)[2], full)
        self.assertAlmostEqual(self._game(ADMIN_ID)[0] / total, 1, places=3)
        self.assertAlmostEqual(community()["total"] / goal, 1, places=3)
        told = state(ADMIN_ID)
        self.assertEqual((told["mark"]["state"], told["mark"]["forgiven"], told["mark"]["malus"], told["pact_x"]), ("signed", True, 0, 1))
        self.assertFalse([p for p in standings(MEMBER_ID)["top"] if p.get("pact")])
        self.assertEqual((standings(ADMIN_ID)["place"], marked(), set_malus(ADMIN_ID, 30)), (1, set(), False))
        self.assertEqual(view()["marks"][str(ADMIN_ID)]["state"], "forgiven")
        # Undone: the pact again
        self.assertEqual((forgive(ADMIN_ID, False), forgive(ADMIN_ID, False)), (True, False))
        self.assertAlmostEqual(self._game(ADMIN_ID)[2], cut)
        with self._event(-24, -1):
            self.assertTrue(award())
            labels = lambda: [b["tier_label"] for b in event_badges(ADMIN_ID, "fr")]  # noqa: E731
            self.assertEqual(labels(), ["Participant Mécanique 2026"])
            self.assertNotIn(str(ADMIN_ID), [r["id"] for r in recap.results()["records"]])
            self.assertFalse(view()["stale"])
            self.assertTrue(forgive(ADMIN_ID))  # after the end too: the badges are to be worked out again
            self.assertTrue(view()["stale"])
            self.assertTrue(award(again=True))
            self.assertFalse(view()["stale"])
            self.assertEqual(labels(), ["Top 1 Neige 2026", "Participant Mécanique 2026"])
            self.assertEqual([b["tier_label"] for b in recap.mine(ADMIN_ID, "fr")["badges"]], labels())
            self.assertIn(str(ADMIN_ID), [r["id"] for r in recap.results()["records"]])
        # They start again: out for good
        self.assertTrue(break_pact(ADMIN_ID))
        self.assertEqual((view()["marks"][str(ADMIN_ID)]["state"], forgive(ADMIN_ID)), ("broken", False))

    def test_small_games(self):
        """The best scores of the small games: in the results of everybody, and in the recap of who played."""
        from app.database import db
        from app.events import recap
        from app.events.christmas import KEY

        self._players()
        with self._event(-24, -1):
            self.assertEqual((recap.results()["champions"], recap.mine(MEMBER_ID, "fr")["games"]), ([], []))
        recap._results = None
        for user_id, score, whole in ((ADMIN_ID, 300, True), (MEMBER_ID, 800, True), (MEMBER_ID, 100, True), (MEMBER_ID, 0, False)):
            db.execute_sql("INSERT INTO event_honey (event_key, user_id, at, score, whole) VALUES (%s, %s, %s, %s, %s)", (KEY, user_id, self.now, score, whole))
            db.execute_sql("UPDATE event_players SET honey_best = GREATEST(honey_best, %s) WHERE user_id = %s", (score, user_id))
        with self._event(-24, -1):
            honey, = recap.results()["champions"]  # nobody took the sled
            self.assertEqual([(p["rank"], p["best"]) for p in honey["top"]], [(1, 800), (2, 300)])
            self.assertEqual((honey["kind"], honey["games"], honey["score"], honey["most"]["games"]), ("honey", 3, 1200, 2))
            mine, = recap.mine(MEMBER_ID, "fr")["games"]
            self.assertEqual((mine["best"], mine["place"], mine["games"], mine["champion"]), (800, 1, 2, None))
            other, = recap.mine(ADMIN_ID, "fr")["games"]
            self.assertEqual((mine["top"], other["top"]), (50, 100))
            self.assertEqual((other["place"], other["champion"]["best"]), (2, 800))
            client = self.app.test_client()
            login(client, MEMBER_ID, "bob")
            for story, text in (("recap", "Meilleur score de tous"), ("results", "Les champions des mini-jeux")):
                page = client.get(f"/sablier-enneige/{story}?lang=fr").get_data(as_text=True)
                self.assertIn("La ruée vers le miel", page)
                self.assertIn(text, page)
                self.assertNotIn("La luge du Nouvel An", page)

    def test_pages(self):
        """The stories open with the end, not before; ?preview=1 is for the admin of the game only."""
        self._players()
        urls = ("/sablier-enneige/recap", "/sablier-enneige/results")
        admin, member, visitor = (self.app.test_client() for _ in range(3))
        login(admin)
        login(member, MEMBER_ID, "bob")
        before = self._rows()
        for url in urls:
            self.assertEqual(admin.get(url).status_code, 404)
            self.assertEqual(member.get(url + "?preview=1").status_code, 404)
            self.assertEqual(visitor.get(url + "?preview=1").status_code, 404)
            self.assertEqual(admin.get(url + "?preview=1").status_code, 200)
        self.assertIn(b"is-frozen", admin.get("/sablier-enneige?preview=1").data)
        self.assertEqual(self._rows(), before)  # looking at the preview changes nothing
        self.assertNotIn(b"is-frozen", member.get("/sablier-enneige?preview=1").data)
        with self._event(-24, -1):
            page = member.get("/sablier-enneige")
            self.assertIn(b"is-frozen", page.data)
            self.assertIn(b"xmState", page.data)
            self.assertEqual(member.get(urls[0]).status_code, 200)
            self.assertEqual(visitor.get(urls[0]).status_code, 404)
            for client in (member, visitor):
                self.assertIn(b"alice", client.get(urls[1]).data.lower())
            self.assertEqual(visitor.get("/sablier-enneige").status_code, 200)

    def test_chat_after_the_end(self):
        """Players talk for a week more, then the chat can only be read."""
        from app.events import chat

        self._players()
        client = self.app.test_client()
        login(client)
        with self._event(-48, -24):
            self.assertIsNone(chat.post(ADMIN_ID, "Bravo à tous")[1])
            self.assertNotIn(b"is-closed", client.get("/sablier-enneige").data)
        with self._event(-24 * 12, -24 * chat.DAYS_AFTER - 1):
            self.assertEqual(chat.post(MEMBER_ID, "Trop tard")[1], "closed")
            page = client.get("/sablier-enneige")
            self.assertIn(b"is-closed", page.data)
            self.assertEqual(client.get("/sablier-enneige/chat").status_code, 200)

    def test_wrapped(self):
        """The Wrapped of the year ends with the game, for the members who played."""
        from app.routes.wrapped import _event_recap

        self._players()
        with self.app.test_request_context("/wrapped/2026/bob"):
            self.assertIsNone(_event_recap(MEMBER_ID, 2026, "fr")[0])  # not over yet
            with self._event(-24, -1):
                self.assertEqual(_event_recap(MEMBER_ID, 2026, "fr")[0]["place"], 2)
                self.assertIsNone(_event_recap(UNKNOWN_ID, 2026, "fr")[0])
                self.assertIsNone(_event_recap(MEMBER_ID, 2025, "fr")[0])

    def test_wrapped_card(self):
        """The image of the Wrapped: every tile of the recap, and no hole for who has next to nothing."""
        from app.cards import builders
        from app.tools import wrapped as wr

        bare = {"year": 2026, "voice": 0, "messages": 3, "active_days": 1, "days_in_year": 365, "streak": 1, "style": "chill", "top_voice": None,
                "top_messages": None, "top_days": None, "servers": [], "friends": [], "best_day": None, "best_month": None, "months": [[0, 0]] * 12,
                "month_names": ["m"] * 12, "hour": None, "weekday": None, "longest": None, "prestige": None, "exact_label": None}
        full = {**bare, "voice": 7200, "streak": 4, "hour": 22, "weekday": 5, "prestige": [1, 3], "longest": {"seconds": 5400, "label": "5 mai"},
                "servers": [{"name": "A & <B>", "avatar": None, "private": False}], "friends": [{"name": "bob", "avatar": None, "seconds": 3600}],
                "best_day": {"label": "4 mai", "voice": 3600, "messages": 2}, "months": [[3600, 1]] * 12, "best_month": {"month": 5, "label": "mai"}}
        event = {"score_text": "12 k", "elf": None, "owner": None, "place": 4, "players": 9, "badges": []}
        styles = wr.personalities("fr")
        with self.app.test_request_context("/"):
            small = builders.wrapped_card(bare, {"name": "bob", "avatar": None}, "fr", styles)
            whole = builders.wrapped_card(full, {"name": "bob", "avatar": None}, "fr", styles, event)
        ElementTree.fromstring(small)
        ElementTree.fromstring(whole)
        for label in ("SERVEUR PRÉFÉRÉ", "MEILLEUR AMI", "LES RECORDS", "LE SABLIER ENNEIGÉ", "#4 sur 9 joueurs", "HEURES EN VOCAL PAR MOIS"):
            self.assertIn(label, whole)
            self.assertNotIn(label, small)


if __name__ == "__main__":
    unittest.main()
