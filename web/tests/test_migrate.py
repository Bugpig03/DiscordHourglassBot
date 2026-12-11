"""The migrations (web/migrate.py): a new database gets every table, running again changes nothing, a database from
before the system (production) only records the baseline, a failed migration leaves nothing behind."""

import os
import shutil
import tempfile
import unittest

from tests.support import TEST_DB, _connect, create_empty_database, get_app

from migrate import BASELINE, migrations_dir, pending_files, run

OTHER_DB = TEST_DB[: -len("_test")] + "_migrate_test"


def versions(conn) -> list[str]:
    with conn.cursor() as cur:
        cur.execute("SELECT version FROM schema_migrations ORDER BY version")
        return [r[0] for r in cur.fetchall()]


def has_table(conn, name: str) -> bool:
    with conn.cursor() as cur:
        cur.execute("SELECT to_regclass(%s) IS NOT NULL", (f"public.{name}",))
        return cur.fetchone()[0]


class Migrations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        get_app()  # the test database, built by the migrations
        cls.all = [v for v, _ in pending_files(migrations_dir())]

    def setUp(self):
        create_empty_database(OTHER_DB)
        self.conn = _connect(OTHER_DB)

    def tearDown(self):
        self.conn.close()

    def test_new_database(self):
        self.assertEqual(run(self.conn, by="tests"), self.all)
        self.assertEqual(versions(self.conn), self.all)
        for table in ("users", "servers", "stats", "voice_sessions", "news_articles", "wrapped_results"):
            self.assertTrue(has_table(self.conn, table), table)
        # nothing left to do the second time
        self.assertEqual(run(self.conn, by="tests"), [])

    def test_existing_database(self):
        """Production: the tables exist, schema_migrations does not. The baseline is only recorded (running it would
        fail on the existing tables), the next migrations run."""
        run(self.conn, by="tests")
        with self.conn.cursor() as cur:
            cur.execute("DROP TABLE schema_migrations")
            cur.execute("ALTER TABLE users DROP COLUMN is_bot")  # as on a database the bot never ran on
        self.assertEqual(run(self.conn, by="web"), self.all)
        with self.conn.cursor() as cur:
            cur.execute("SELECT applied_by FROM schema_migrations WHERE version = %s", (BASELINE,))
            self.assertEqual(cur.fetchone()[0], "web (existing database)")
            cur.execute("SELECT COUNT(*) FROM information_schema.columns WHERE table_name = 'users' AND column_name = 'is_bot'")
            self.assertEqual(cur.fetchone()[0], 1)

    def test_failed_migration(self):
        folder = tempfile.mkdtemp()
        try:
            for name in os.listdir(migrations_dir()):
                shutil.copy(os.path.join(migrations_dir(), name), folder)
            with open(os.path.join(folder, "9998_good.sql"), "w", encoding="utf-8") as f:
                f.write("CREATE TABLE kept_table (id INT);")
            with open(os.path.join(folder, "9999_broken.sql"), "w", encoding="utf-8") as f:
                f.write("CREATE TABLE half_table (id INT);\nSELECT * FROM no_such_table;")
            with self.assertRaises(RuntimeError):
                run(self.conn, folder=folder, by="tests")
            self.assertIn("9998_good", versions(self.conn))
            self.assertNotIn("9999_broken", versions(self.conn))
            self.assertTrue(has_table(self.conn, "kept_table"))
            self.assertFalse(has_table(self.conn, "half_table"))  # rolled back with the rest of its file
            with self.conn.cursor() as cur:  # the lock was given back
                cur.execute("SELECT COUNT(*) FROM pg_locks WHERE locktype = 'advisory'")
                self.assertEqual(cur.fetchone()[0], 0)
        finally:
            shutil.rmtree(folder)

    def test_command_of_the_image(self):
        """`python migrate.py`, as the Dockerfile runs it before the site, on an empty database (a new server)."""
        import subprocess
        import sys

        web = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        env = dict(os.environ, POSTGRESQL_DBNAME=OTHER_DB)
        done = subprocess.run([sys.executable, "migrate.py"], cwd=web, env=env, capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(versions(self.conn), self.all)

    def test_files_in_order(self):
        self.assertEqual(self.all[0], BASELINE)
        self.assertEqual(self.all, sorted(self.all))
        self.assertEqual(len(set(v[:4] for v in self.all)), len(self.all), "two migrations share a number")


if __name__ == "__main__":
    unittest.main()
