"""presence.voice_steps: members in voice, a point at every arrival and departure."""

import unittest

from tests.support import get_app


class VoiceSteps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        get_app()

    def steps(self, *sessions, start=100, end=200):
        from app.stats.presence import voice_steps
        times, counts = voice_steps(list(sessions), start, end)
        return list(zip(times, counts, strict=True))

    def test_a_point_at_every_arrival_and_departure(self):
        self.assertEqual(self.steps((1, 110.4, 150), (2, 120, 260)), [(100, 0), (110, 1), (120, 2), (150, 1)])

    def test_already_there_when_the_period_starts(self):
        self.assertEqual(self.steps((1, 20, 130), (2, 5, 90)), [(100, 1), (130, 0)])

    def test_change_of_channel_and_double_session_are_not_changes(self):
        self.assertEqual(self.steps((1, 110, 140), (1, 140, 160)), [(100, 0), (110, 1), (160, 0)])
        self.assertEqual(self.steps((1, 110, 140), (1, 120, 160)), [(100, 0), (110, 1), (160, 0)])

    def test_history_from_the_database(self):
        from app.database import db
        from app.stats.presence import get_voice_history
        self.addCleanup(db.execute_sql, "DELETE FROM voice_sessions WHERE user_id = 7702")
        before = get_voice_history()["voice"][-1]
        db.execute_sql("INSERT INTO voice_sessions (user_id, server_id, joined_at, duration_seconds, last_heartbeat) "
                       "VALUES (7702, 2001, NOW() - INTERVAL '2 hours', 0, NOW())")
        history = get_voice_history()
        self.assertTrue(history["has_data"])
        self.assertEqual(len(history["steps"]), len(history["voice"]))
        self.assertEqual(history["voice"][-1], before + 1)  # still in voice
        self.assertGreaterEqual(min(history["steps"]), 0)

    def test_record_counts_each_person_once(self):
        from app.database import db
        from app.stats.presence import get_voice_record
        self.addCleanup(db.execute_sql, "DELETE FROM voice_sessions WHERE user_id BETWEEN 7710 AND 7719")
        for user in [*range(7710, 7716), 7710, 7711]:  # two of them have a second session open at the same time
            db.execute_sql("INSERT INTO voice_sessions (user_id, server_id, joined_at, left_at, duration_seconds) "
                           "VALUES (%s, 2001, '2026-03-01 10:00', '2026-03-01 11:00', 3600)", (user,))
        self.assertEqual(get_voice_record()["count"], 6)


if __name__ == "__main__":
    unittest.main()
