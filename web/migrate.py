"""Database migrations, shared by the website and the bot (bot/database/migrate.go does exactly the same).

The files are database/migrations/NNNN_name.sql, applied in the order of their number. The table schema_migrations
keeps the ones already done. The website and the bot both run this at startup, from the same files (GitHub Actions
copies the folder into both images): the first one to start applies what is missing, under a PostgreSQL lock, the
other one waits for it, then finds nothing left to do.

Each file runs in one transaction: it is applied whole or not at all. A failed migration stops the program (the
container shows why in its logs) instead of letting it run on a half-ready database.

Rules: never change a file once it is in production, add a new one. 0001_baseline is the database as it was before
this system: on a database that already has its tables it is only recorded, never run.

Kept outside the app package on purpose: loading the app (app/config.py) already creates a table (web_settings),
which would make the baseline fail on an empty database. This file only needs psycopg2 and python-dotenv.

Run alone:  python migrate.py   (from web/, with the usual POSTGRESQL_* settings)
"""

import logging
import os
import re
import sys

log = logging.getLogger(__name__)

LOCK_ID = 727_031_986_442  # same number in bot/database/migrate.go: one program at a time
BASELINE = "0001_baseline"
FILE_RE = re.compile(r"^(\d{4}_[a-z0-9_]+)\.sql$")
HERE = os.path.dirname(os.path.abspath(__file__))
# In the image (copied by GitHub Actions), then the project folder (development, tests)
DIRS = (os.path.join(HERE, "migrations"), os.path.join(HERE, "..", "database", "migrations"))


def migrations_dir() -> str:
    folder = os.environ.get("MIGRATIONS_DIR")
    if folder:
        return folder
    for folder in DIRS:
        if os.path.isdir(folder):
            return os.path.normpath(folder)
    raise RuntimeError("migrations folder not found (database/migrations)")


def pending_files(folder: str) -> list[tuple[str, str]]:
    """(version, path) of every migration file of the folder, in order."""
    out = []
    for name in sorted(os.listdir(folder)):
        m = FILE_RE.match(name)
        if m:
            out.append((m.group(1), os.path.join(folder, name)))
    if not out or out[0][0] != BASELINE:
        raise RuntimeError(f"{folder}: the first migration must be {BASELINE}.sql")
    return out


def connect(dbname: str | None = None):
    import psycopg2

    conn = psycopg2.connect(
        dbname=dbname or os.environ.get("POSTGRESQL_DBNAME", "devhourglass"),
        host=os.environ.get("POSTGRESQL_HOST", "localhost"),
        port=int(os.environ.get("POSTGRESQL_PORT", "5432")),
        user=os.environ.get("POSTGRESQL_USER", "postgres"),
        password=os.environ.get("POSTGRESQL_PASSWORD", ""),
        connect_timeout=10,
        options="-c timezone=UTC",
    )
    return conn


def run(conn=None, folder: str | None = None, by: str = "web") -> list[str]:
    """Apply the missing migrations; returns the versions applied (recorded only, for the baseline of an existing
    database)."""
    files = pending_files(folder or migrations_dir())
    own = conn is None
    if own:
        conn = connect()
    conn.autocommit = True
    done = []
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT pg_advisory_lock(%s)", (LOCK_ID,))
            try:
                cur.execute(
                    "CREATE TABLE IF NOT EXISTS schema_migrations ("
                    " version TEXT PRIMARY KEY,"
                    " applied_at TIMESTAMP NOT NULL DEFAULT NOW(),"
                    " applied_by TEXT NOT NULL)")
                cur.execute("SELECT version FROM schema_migrations")
                applied = {row[0] for row in cur.fetchall()}
                if not applied:
                    cur.execute("SELECT to_regclass('public.users') IS NOT NULL")
                    if cur.fetchone()[0]:
                        # A database from before this system: it already is the baseline
                        cur.execute("INSERT INTO schema_migrations (version, applied_by) VALUES (%s, %s)",
                                    (BASELINE, f"{by} (existing database)"))
                        applied.add(BASELINE)
                        done.append(BASELINE)
                        log.info("migrations: existing database, %s recorded without running it", BASELINE)
                for version, path in files:
                    if version in applied:
                        continue
                    with open(path, encoding="utf-8") as f:
                        sql = f.read()
                    log.info("migrations: applying %s", version)
                    conn.autocommit = False
                    try:
                        cur.execute(sql)
                        cur.execute("INSERT INTO schema_migrations (version, applied_by) VALUES (%s, %s)", (version, by))
                        conn.commit()
                    except Exception as e:
                        conn.rollback()
                        raise RuntimeError(f"migration {version} failed, nothing of it was kept: {e}") from e
                    finally:
                        conn.autocommit = True
                    done.append(version)
            finally:
                cur.execute("SELECT pg_advisory_unlock(%s)", (LOCK_ID,))
    finally:
        if own:
            conn.close()
    return done


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    from dotenv import load_dotenv

    load_dotenv(os.path.join(HERE, ".env"))
    try:
        applied = run()
    except Exception as e:
        print(f"Migrations FAILED: {e}", file=sys.stderr)
        sys.exit(1)
    print(f"Migrations: {', '.join(applied) if applied else 'nothing to apply'}")
