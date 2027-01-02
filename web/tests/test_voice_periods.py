"""progression.voice_seconds_by_period: a voice session is shared between the days and months it really covers."""

import unittest
from datetime import date, datetime

from tests.support import get_app

USER = 7701


class VoicePeriods(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        get_app()

    def setUp(self):
        from app.database import db
        self.addCleanup(db.execute_sql, "DELETE FROM voice_sessions WHERE user_id = %s", (USER,))

    def add(self, start, end, legacy=False, seconds=None):
        from app.database import db
        if seconds is None:
            seconds = int((end - start).total_seconds()) if end else 0
        db.execute_sql("INSERT INTO voice_sessions (user_id, server_id, joined_at, left_at, duration_seconds, is_legacy) "
                       "VALUES (%s, 2001, %s, %s, %s, %s)", (USER, start, end, seconds, legacy))

    def by(self, unit, **more):
        from app.stats.progression import voice_seconds_by_period
        return voice_seconds_by_period(unit, user_id=USER, **more)

    def test_session_over_midnight_and_the_end_of_the_month(self):
        self.add(datetime(2026, 3, 30, 22), datetime(2026, 4, 1, 3))
        self.assertEqual(self.by("day"), {date(2026, 3, 30): 7200, date(2026, 3, 31): 86400, date(2026, 4, 1): 10800})
        self.assertEqual(self.by("month"), {date(2026, 3, 1): 93600, date(2026, 4, 1): 10800})
        self.assertEqual(self.by("day", since=date(2026, 4, 1)), {date(2026, 4, 1): 10800})

    def test_midnight_is_the_one_of_the_time_zone(self):
        self.add(datetime(2026, 1, 10, 22), datetime(2026, 1, 11, 0))
        self.assertEqual(self.by("day", tz="Europe/Paris"), {date(2026, 1, 10): 3600, date(2026, 1, 11): 3600})

    def test_running_session_never_gives_more_than_a_day_to_a_day(self):
        from app.database import db
        from app.stats.progression import get_daily_hours_diff
        db.execute_sql("INSERT INTO voice_sessions (user_id, server_id, joined_at, duration_seconds) "
                       "VALUES (%s, 2001, NOW() - INTERVAL '5 days', 0)", (USER,))
        days = self.by("day")
        self.assertAlmostEqual(sum(days.values()), 5 * 86400, delta=5)
        self.assertLessEqual(max(days.values()), 86400)
        self.assertLessEqual(max(d["hours_this_day"] for d in get_daily_hours_diff(user_id=USER)), 24)

    def test_timeline_shares_a_session_too(self):
        from app.tools.timeline import _monthly
        self.add(datetime(2026, 3, 31, 22), datetime(2026, 4, 1, 3))
        months = _monthly("voice", 2001, [USER])
        self.assertEqual({month: who[USER] for month, who in months.items()}, {date(2026, 3, 1): 7200, date(2026, 4, 1): 10800})
        self.assertEqual(_monthly("messages", None, [USER]), {})

    def test_archives_keep_their_date(self):
        self.add(datetime(2024, 3, 1), datetime(2024, 4, 1), legacy=True, seconds=500)
        self.add(datetime(2024, 10, 5, 22), datetime(2024, 10, 5, 22), seconds=900)
        self.assertEqual(self.by("month"), {date(2024, 3, 1): 500, date(2024, 10, 1): 900})


if __name__ == "__main__":
    unittest.main()
