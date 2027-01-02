"""Shared setup of the website tests: an empty PostgreSQL database built by the migrations (database/migrations,
web/migrate.py), filled with a few made-up members and servers, and the Flask application connected to it.

The database is dropped and created again at every run. Its name must end with "_test" (default: hourglass_test),
so the tests can never touch a real database. The connection comes from the usual POSTGRESQL_* variables
(environment or web/.env): host, port, user and password; only the database name is replaced.

Run from web/:  python -m unittest discover -s tests -t .
"""

import os
import sys
import tempfile


WEB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, WEB)

TEST_DB = os.environ.get("HOURGLASS_TEST_DB", "hourglass_test")
if not TEST_DB.endswith("_test"):
    raise SystemExit(f"Refused: the test database must end with '_test' (got {TEST_DB!r}).")

# Set before the application reads its configuration (web/.env never replaces a variable already set)
os.environ["POSTGRESQL_DBNAME"] = TEST_DB
os.environ["ADMIN_USER_IDS"] = "1001"
os.environ["GAME_ADMIN_USER_ID"] = "1001"
os.environ["SECRET_KEY"] = "tests-only-secret"
os.environ["SESSION_COOKIE_SECURE"] = "false"
os.environ["CARD_TOKEN"] = "tests-only-card-token"
os.environ["GRAPHS_CACHE_DIR"] = os.path.join(tempfile.gettempdir(), "hourglass-graphs-test")  # never the figures of the local website
os.environ["EVENT_BELL_AT"] = "2099-01-01T00:00:00"  # the parcels of Santa too
os.environ["EVENT_LIVELY_AT"] = "2099-01-01T00:00:00"  # the lively village too
os.environ["EVENT_EVE_AT"] = "2099-01-01T00:00:00"  # the last day, the same
os.environ["EVENT_PARTY_AT"] = "2099-01-01T00:00:00"  # the bonus of the New Year: only where a test asks for it
for name in ("TOPGG_TOKEN", "TOPGG_WEBHOOK_SECRET", "DISCORD_TOKEN", "DISCORD_CLIENT_SECRET"):
    os.environ[name] = ""

from dotenv import load_dotenv  # noqa: E402

load_dotenv(os.path.join(WEB, ".env"))

# Made-up members and servers: 1001 is the admin, server 2002 is private (1002 is one of its members)
ADMIN_ID = 1001
MEMBER_ID = 1002
PUBLIC_SERVER = 2001
PRIVATE_SERVER = 2002
UNKNOWN_ID = 999999

SEED = """
SET search_path = public;
INSERT INTO users (user_id, username, avatar) VALUES
    (1001, 'alice', NULL), (1002, 'bob', NULL), (1003, 'carol', NULL);
INSERT INTO servers (server_id, servername, avatar) VALUES
    (2001, 'Serveur Public', NULL), (2002, 'Serveur Prive', NULL);
INSERT INTO server_settings (server_id, private) VALUES (2002, TRUE);
INSERT INTO guild_meta (server_id, owner_id, member_count) VALUES (2001, 1001, 3), (2002, 1002, 2);
INSERT INTO guild_members (server_id, user_id, username, display_name, joined_at) VALUES
    (2001, 1001, 'alice', 'Alice', NOW() - INTERVAL '200 days'),
    (2001, 1002, 'bob', 'Bob', NOW() - INTERVAL '100 days'),
    (2001, 1003, 'carol', 'Carol', NOW() - INTERVAL '10 days'),
    (2002, 1002, 'bob', 'Bob', NOW() - INTERVAL '50 days'),
    (2002, 1003, 'carol', 'Carol', NOW() - INTERVAL '5 days');
INSERT INTO stats (user_id, server_id, messages, seconds) VALUES
    (1001, 2001, 120, 36000), (1002, 2001, 80, 18000), (1003, 2001, 5, 600),
    (1002, 2002, 40, 7200), (1003, 2002, 2, 300);
INSERT INTO channels (channel_id, server_id, name, type) VALUES
    (3001, 2001, 'general', 'text'), (3002, 2001, 'Vocal', 'voice'), (3003, 2002, 'Vocal', 'voice');
INSERT INTO voice_sessions (user_id, server_id, channel_id, joined_at, left_at, duration_seconds, last_heartbeat) VALUES
    (1001, 2001, 3002, NOW() - INTERVAL '3 days', NOW() - INTERVAL '3 days' + INTERVAL '2 hours', 7200, NOW() - INTERVAL '3 days'),
    (1002, 2001, 3002, NOW() - INTERVAL '40 days', NOW() - INTERVAL '40 days' + INTERVAL '1 hour', 3600, NOW() - INTERVAL '40 days'),
    (1002, 2002, 3003, NOW() - INTERVAL '1 day', NOW() - INTERVAL '1 day' + INTERVAL '30 minutes', 1800, NOW() - INTERVAL '1 day'),
    (1001, 2001, 3002, NOW() - INTERVAL '20 minutes', NULL, 0, NOW());
INSERT INTO message_events (user_id, server_id, channel_id, created_at, count) VALUES
    (1001, 2001, 3001, NOW() - INTERVAL '2 days', 10),
    (1002, 2001, 3001, NOW() - INTERVAL '35 days', 4),
    (1003, 2002, 3003, NOW() - INTERVAL '1 hour', 2);
INSERT INTO user_presence (user_id, status) VALUES (1001, 'online'), (1002, 'idle'), (1003, 'offline');
INSERT INTO live_server_status (server_id, online_count, idle_count, offline_count, voice_count) VALUES
    (2001, 1, 1, 1, 1), (2002, 0, 1, 1, 0);
INSERT INTO presence_history (server_id, online_count, idle_count, dnd_count, offline_count, recorded_at) VALUES
    (2001, 1, 1, 0, 1, NOW() - INTERVAL '2 hours'), (2001, 2, 0, 0, 1, NOW() - INTERVAL '1 hour');
"""


def _connect(dbname: str):
    import psycopg2

    conn = psycopg2.connect(
        dbname=dbname,
        host=os.environ.get("POSTGRESQL_HOST", "localhost"),
        port=int(os.environ.get("POSTGRESQL_PORT", "5432")),
        user=os.environ.get("POSTGRESQL_USER", "postgres"),
        password=os.environ.get("POSTGRESQL_PASSWORD", ""),
        connect_timeout=5,
    )
    conn.autocommit = True
    return conn


def create_empty_database(name: str) -> None:
    """Drop and create a database of the tests (its name must end with "_test")."""
    if not name.endswith("_test"):
        raise SystemExit(f"Refused: {name!r} is not a test database.")
    server = _connect(os.environ.get("POSTGRESQL_MAINTENANCE_DB", "postgres"))
    with server.cursor() as cur:
        cur.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        cur.execute(f'CREATE DATABASE "{name}"')
    server.close()


def build_database() -> None:
    """Drop and create the test database, then its tables (every migration, as on a new server) and the made-up data."""
    from migrate import run

    create_empty_database(TEST_DB)
    conn = _connect(TEST_DB)
    run(conn, by="tests")
    with conn.cursor() as cur:
        cur.execute(SEED)
    conn.close()


_app = None


def get_app():
    """The application on the test database, built once per test run."""
    global _app
    if _app is None:
        build_database()
        from app import create_app
        from app.database import db

        # The application was imported before this file (python -m unittest without -s tests): it uses the database of web/.env
        if db.database != TEST_DB:
            raise SystemExit(f"Refused: the application is connected to {db.database!r}. Run: python -m unittest discover -s tests -t .")

        _app = create_app()
        _app.config.update(TESTING=True)
    return _app


def login(client, user_id: int = ADMIN_ID, username: str = "alice") -> None:
    """Open a site session on the test client, as if the member had signed in with Discord."""
    with client.session_transaction() as session:
        session["user"] = {"id": str(user_id), "username": username, "global_name": username, "avatar": None}
        session["guild_ids"] = []
        session["identity_saved"] = True
