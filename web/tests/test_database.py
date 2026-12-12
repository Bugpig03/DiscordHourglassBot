"""database.safe_rows: a broken query gives an empty list (the page still shows) but is written to the logs."""

import unittest

from tests.support import get_app


class SafeRows(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        get_app()

    def test_rows_of_a_good_query(self):
        from app.database import safe_rows

        self.assertEqual(safe_rows("SELECT %s, %s", (1, "a")), [(1, "a")])

    def test_broken_query_is_logged_and_the_connection_still_works(self):
        from app.database import safe_rows

        with self.assertLogs("app.database", level="WARNING") as logs:
            self.assertEqual(safe_rows("SELECT * FROM table_that_does_not_exist"), [])
        self.assertIn("table_that_does_not_exist", logs.output[0])
        # Rolled back: the next query on the same connection is not stuck in an aborted transaction
        self.assertEqual(safe_rows("SELECT 1"), [(1,)])


if __name__ == "__main__":
    unittest.main()
