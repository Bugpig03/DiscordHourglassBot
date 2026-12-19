"""app.background: a job runs once per worker, the once-a-day guard, the hourly warning."""

import logging
import threading
import unittest
from datetime import date
from unittest import mock

from tests.support import get_app


class Background(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        get_app()

    def test_job_runs_and_starts_only_once(self):
        from app.background import start_periodic

        ran = threading.Event()
        self.assertTrue(start_periodic("test-job", 60, ran.set, first_delay=0))
        self.assertTrue(ran.wait(5))
        self.assertFalse(start_periodic("test-job", 60, ran.set, first_delay=0))

    def test_connection_released_between_runs(self):
        """A job that sleeps between runs must not keep one of the pool's connections (PostgreSQL ran out of clients)."""
        from app.background import start_periodic
        from app.database import db

        closed_at_start = []
        done = threading.Event()

        def job():
            closed_at_start.append(db.is_closed())
            db.execute_sql("SELECT 1")
            if len(closed_at_start) == 2:
                done.set()

        start_periodic("test-connection", 0.05, job, first_delay=0)
        self.assertTrue(done.wait(5))
        self.assertEqual(closed_at_start[:2], [True, True])

    def test_once_per_day(self):
        from app.background import OncePerDay

        guard = OncePerDay()
        self.assertTrue(guard.due(date(2026, 12, 12)))
        self.assertFalse(guard.due(date(2026, 12, 12)))
        self.assertTrue(guard.due(date(2026, 12, 13)))

    def test_hourly_warning(self):
        from app.background import HourlyWarning

        warning = HourlyWarning(logging.getLogger("test.hourly"))
        with mock.patch("app.background.time.monotonic", side_effect=[10.0, 20.0, 3700.0]):
            with self.assertLogs("test.hourly", level="WARNING") as logs:
                warning.warn("down %s", 1)
                warning.warn("down %s", 2)  # 10 s later: not written
                warning.warn("down %s", 3)
        self.assertEqual([r.getMessage() for r in logs.records], ["down 1", "down 3"])

    def test_utc_now_is_naive_utc(self):
        from datetime import datetime, timezone

        from app.database import utc_now

        now = utc_now()
        self.assertIsNone(now.tzinfo)
        self.assertLess(abs((datetime.now(timezone.utc).replace(tzinfo=None) - now).total_seconds()), 5)


if __name__ == "__main__":
    unittest.main()
