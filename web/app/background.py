"""Background work of a Gunicorn worker: periodic jobs, once-a-day tasks and warnings that must not flood the logs.

Each worker runs its own jobs (badge tiers, best records, top.gg votes, audience and security journal writes):
a job started a second time in the same worker does nothing.
"""

import logging
import threading
import time
from datetime import date, datetime, timezone

log = logging.getLogger(__name__)

_started: set[str] = set()
_lock = threading.Lock()


def start_periodic(name: str, every: float, job, first_delay: float | None = None) -> bool:
    """Run job() every `every` seconds in a daemon thread, the first time after `first_delay` (default: `every`).
    An exception is logged and the next run still happens. The database connection is released after each run. False when this job already runs in this worker."""
    with _lock:
        if name in _started:
            return False
        _started.add(name)

    def loop():
        time.sleep(every if first_delay is None else first_delay)
        while True:
            try:
                job()
            except Exception as e:  # never break the worker for a background job
                log.warning("Background job %s failed: %s", name, e)
            finally:
                _release_connection()
            time.sleep(every)

    threading.Thread(target=loop, name=name, daemon=True).start()
    return True


def _release_connection() -> None:
    """Give the thread's connection back to the pool between two runs: a job that sleeps for an hour must not keep
    one of the worker's 8 connections (PostgreSQL refused new clients when every job held its own)."""
    try:
        from app.database import db
        if not db.is_closed():
            db.close()
    except Exception as e:
        log.warning("Background job connection not released: %s", e)


class OncePerDay:
    """due() is True the first time it is asked on a given UTC day, then False until the next day."""

    def __init__(self):
        self._day: date | None = None

    def due(self, today: date | None = None) -> bool:
        today = today or datetime.now(timezone.utc).date()
        if self._day == today:
            return False
        self._day = today
        return True


class HourlyWarning:
    """A warning written at most once an hour (a database down would otherwise log the same line every 30 s)."""

    def __init__(self, logger: logging.Logger):
        self._logger = logger
        self._last: float | None = None

    def warn(self, message: str, *args) -> None:
        now = time.monotonic()
        if self._last is not None and now - self._last < 3600:
            return
        self._last = now
        self._logger.warning(message, *args)
