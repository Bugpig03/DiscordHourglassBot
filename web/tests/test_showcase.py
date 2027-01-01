"""Showcase of the profile: the member's choice first, the empty slots filled with the best badges and records."""

import unittest

from tests.support import get_app


class Showcase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        get_app()

    def test_badges_choice_then_highest_tiers(self):
        from app.profile.records import featured_badges

        badges = [{"id": i, "tier": t, "unlocked": u} for i, t, u in
                  [("voice", 5, True), ("messages", 4, True), ("rank", 6, True), ("votes", 1, True), ("level", 7, False)]]
        ids = lambda chosen: [b["id"] for b in featured_badges(badges, chosen)]  # noqa: E731
        self.assertEqual(ids([]), ["rank", "voice", "messages"])
        self.assertEqual(ids(["votes"]), ["votes", "rank", "voice"])
        self.assertEqual(ids(["messages", "votes", "voice"]), ["messages", "votes", "voice"])
        self.assertEqual(ids(["level", "votes", "votes"]), ["votes", "rank", "voice"])  # locked and repeated ids dropped

    def test_records_choice_then_default_selection(self):
        from app.profile.records import RECORD_CATALOG, pinned_records

        records = {k: {"key": k} for k in RECORD_CATALOG if k not in ("top_companion", "best_month_messages")}
        keys = lambda chosen: [r["key"] for r in pinned_records(records, chosen)]  # noqa: E731
        self.assertEqual(keys([]), ["longest_session", "best_month_voice", "best_day", "max_streak"])
        self.assertEqual(keys(["active_days"]), ["active_days", "longest_session", "best_month_voice", "best_day"])
        self.assertEqual(keys(["top_companion", "peak_hour"]), ["peak_hour", "longest_session", "best_month_voice", "best_day"])

    def test_event_badges_stay_chosen(self):
        """A Wrapped or event badge picked on the customize page is still there when the choice is read."""
        from app.profile.gamification import normalize_badge_ids

        chosen = ["wrapped-2026", "sablier-enneige-2026", "sablier-enneige-2026_top3"]
        self.assertEqual(normalize_badge_ids(chosen), chosen)
        self.assertEqual(normalize_badge_ids(["voice_100h", "unknown", "wrapped-x", "wrapped-2026"]), ["voice", "wrapped-2026"])


if __name__ == "__main__":
    unittest.main()
