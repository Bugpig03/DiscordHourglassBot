"""End of the Christmas event: the game frozen as it was, the recap and the results, the chat open a few days more, the
part of the Wrapped."""

import os
import unittest
from datetime import timedelta
from unittest import mock

from tests.support import ADMIN_ID, MEMBER_ID, UNKNOWN_ID, get_app, login

LEVELS = '{"snowman": 30, "mittens": 12}'


class ChristmasEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = get_app()

    def setUp(self):
        from app.database import db, utc_now
        from app.events import recap

        self.now = utc_now()
        self.env = self._event(-24, 1)
        self.env.start()
        for table in ("event_players", "event_badges", "event_marks", "event_chat", "event_snapshots"):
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
                                            "EVENT_SABLIER_END": (self.now + timedelta(hours=end)).isoformat()})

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

    def test_statistics(self):
        """Detailed statistics: nothing before the end (they name the secrets), then the whole game for everybody, without
        the figures kept for the dashboard."""
        import gzip
        import json

        from app.config import Config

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

            res = recap.results()
            self.assertEqual([p["id"] for p in res["top"]], [str(ADMIN_ID), str(MEMBER_ID)])
            self.assertEqual((res["players"], res["steps"], res["clicks"]), (2, 0, 1600))
            best = {r["key"]: r["id"] for r in res["records"]}
            self.assertEqual((best["play"], best["clicks"], best["spent"], best["hour"]), (str(ADMIN_ID), str(MEMBER_ID), str(ADMIN_ID), str(MEMBER_ID)))
            self.assertNotIn("messages", best)  # nobody wrote
            self.assertIs(recap.results(), res)  # kept

    def test_mechanical_elves(self):
        """A marked player: nothing before the end, then out of the ranking everywhere, and the next one takes the place."""
        from app.config import Config
        from app.database import db
        from app.events import recap
        from app.events.badges import event_badges
        from app.events.christmas import award, community, frozen, standings
        from app.events.elves import mark, marked, view

        self._players()
        owner, other = self.app.test_client(), self.app.test_client()
        login(owner, ADMIN_ID)
        login(other, MEMBER_ID)
        with mock.patch.object(Config, "GAME_ADMIN_USER_ID", str(ADMIN_ID)):
            owner.get("/sablier-enneige")
            with owner.session_transaction() as session:
                token = session["csrf_token"]
            form = {"player": str(ADMIN_ID), "on": "1", "csrf_token": token}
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
            # During the event nothing shows, for anybody
            now = standings(MEMBER_ID)
            self.assertEqual(([p["rank"] for p in now["top"]], now["top"][0]["user_id"], now["place"]), ([1, 2], str(ADMIN_ID), 2))
            self.assertNotIn("elf", now["top"][0])
            self.assertEqual(standings(MEMBER_ID, final=True)["place"], 1)  # the preview of the admin
            with self._event(-24, -1):
                end = standings(MEMBER_ID)
                self.assertEqual((end["place"], [p.get("elf") for p in end["top"]]), (1, [None, True]))
                self.assertIsNone(standings(ADMIN_ID)["place"])
                total = community()["total"]
                mark(ADMIN_ID, False)
                self.assertEqual(community()["total"], total)  # still counted in the shared goal
                mark(ADMIN_ID, True)
                self.assertEqual((frozen(ADMIN_ID)["place"], frozen(ADMIN_ID)["elf"], frozen(MEMBER_ID)["place"]), (None, True, 1))
                res = recap.results()
                self.assertEqual([(p["id"], p["place"]) for p in res["top"]], [(str(MEMBER_ID), 1)])
                self.assertEqual({r["id"] for r in res["records"]}, {str(MEMBER_ID)})
                self.assertEqual((res["elves"]["count"], res["elves"]["top"][0]["id"], res["elves"]["top"][0]["place"]), (1, str(ADMIN_ID), 1))
                mine = recap.mine(ADMIN_ID, "fr")
                self.assertEqual((mine["elf"], [b["tier_label"] for b in mine["badges"]], mine["handed"]), (1, ["Lutin mécanique 2026"], False))
                self.assertIsNone(recap.mine(MEMBER_ID, "fr")["elves"])
                self.assertIn("mauvais lutins", other.get("/sablier-enneige/results").get_data(as_text=True))
                self.assertIn("mauvais lutins", owner.get("/sablier-enneige/recap").get_data(as_text=True))
                self.assertNotIn("mauvais lutins", other.get("/sablier-enneige/recap").get_data(as_text=True))
                self.assertIn("is-elf", other.get("/sablier-enneige").get_data(as_text=True))
                self.assertTrue(owner.post("/admin/game/badges", data=form).get_json()["ok"])
                self.assertEqual([b["tier_label"] for b in event_badges(ADMIN_ID, "fr")], ["Lutin mécanique 2026"])
                self.assertEqual([b["tier_label"] for b in event_badges(MEMBER_ID, "fr")], ["Top 1 Neige 2026", "Participant Neige 2026"])
                self.assertFalse(view()["stale"])
                # A mistake: the mark taken back, the badges handed out again
                self.assertTrue(mark(ADMIN_ID, False))
                self.assertEqual((marked(), view()["stale"]), (set(), True))
                self.assertEqual(recap.results()["top"][0]["id"], str(ADMIN_ID))  # not the results kept before
                self.assertTrue(award(again=True))
                self.assertEqual([b["tier_label"] for b in event_badges(ADMIN_ID, "fr")], ["Top 1 Neige 2026", "Participant Neige 2026"])
                self.assertEqual([b["tier_label"] for b in event_badges(MEMBER_ID, "fr")], ["Top 2 Neige 2026", "Participant Neige 2026"])

    def test_only_elves(self):
        """Everybody marked: no podium, no record, and the pages still open."""
        from app.events import recap
        from app.events.christmas import award
        from app.events.elves import mark

        self._players()
        mark(ADMIN_ID, True)
        mark(MEMBER_ID, True)
        with self._event(-24, -1):
            res = recap.results()
            self.assertEqual((res["top"], res["records"], res["elves"]["count"]), ([], [], 2))
            self.assertEqual(self.app.test_client().get("/sablier-enneige/results").status_code, 200)
            self.assertTrue(award())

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


if __name__ == "__main__":
    unittest.main()
