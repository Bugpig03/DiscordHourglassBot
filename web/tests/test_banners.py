"""Profile banners: ten free ones, those of an event come with its badge, the former ones are gone."""

import unittest
from unittest.mock import patch

from tests.support import get_app

USER = 940000000000000001
EVENT = "sablier-enneige-2026"


class Banners(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = get_app()

    def setUp(self):
        from app.database import db
        self.db = db
        self._clean()
        self.addCleanup(self._clean)

    def _clean(self):
        self.db.execute_sql("DELETE FROM event_badges WHERE user_id = %s", (USER,))

    def _badge(self, badge):
        self.db.execute_sql("INSERT INTO event_badges (event_key, user_id, badge, rank, total) VALUES (%s, %s, %s, 1, 500)", (EVENT, USER, badge))

    def test_owned(self):
        from app.profile.gallery import EVENT_BANNERS, FREE_BANNERS, owned_banners
        self.assertEqual(owned_banners(USER), set(FREE_BANNERS))
        self.assertEqual(len(FREE_BANNERS), 10)
        self._badge("honey")  # a badge of the event that is not for having taken part
        self.assertEqual(owned_banners(USER), set(FREE_BANNERS))
        for badge in ("participant", "elf"):  # one or the other: the mechanical elves have their own
            with self.subTest(badge):
                self._clean()
                self._badge(badge)
                self.assertEqual(owned_banners(USER), {*FREE_BANNERS, *EVENT_BANNERS})

    def test_picker(self):
        from app.profile.gallery import EVENT_BANNERS, FREE_BANNERS, gallery
        with self.app.test_request_context("/"):
            items = {b["key"]: b for b in gallery(set(FREE_BANNERS), "fr")}
        self.assertEqual(set(items), {*FREE_BANNERS, *EVENT_BANNERS})
        self.assertEqual({k for k, b in items.items() if b["locked"]}, set(EVENT_BANNERS))
        self.assertEqual(items["snow_village"]["tip"], "Participant Neige 2026")

    def test_save_refuses_what_is_not_owned(self):
        from app.profile.gallery import FREE_BANNERS
        from app.profile.settings import DEFAULTS
        from app.routes.customize import _validated_form

        def sent(banner, current=None):
            settings = {**DEFAULTS, "banner_mode": "image" if current else "none", "banner_image": current}
            with self.app.test_request_context("/", method="POST", data={"banner_image": banner}), patch("app.routes.customize.discord_accent_hex", return_value=None):
                out = _validated_form(settings, [], [], set(FREE_BANNERS))
            return out["banner_mode"], out["banner_image"]

        self.assertEqual(sent("plain_waves"), ("image", "plain_waves"))
        self.assertEqual(sent("snow_sled"), ("none", None))
        self.assertEqual(sent("snow_sled", current="plain_rose"), ("image", "plain_rose"))
        self.assertEqual(sent("", current="plain_rose"), ("none", None))

    def test_former_ones_are_gone(self):
        from app.profile.gallery import BANNERS, FORMER_BANNERS, banner_url
        from app.profile.settings import effective_banner_mode
        self.assertEqual((len(FORMER_BANNERS), set(FORMER_BANNERS) & set(BANNERS)), (40, set()))
        self.assertEqual(effective_banner_mode("image", "aurora"), "none")
        self.assertIsNone(banner_url("aurora"))

    def test_files(self):
        import os
        from app.profile.gallery import BANNERS
        for key in BANNERS:
            for end in ("", "_thumb"):
                self.assertTrue(os.path.exists(os.path.join(self.app.static_folder, "images", "profile", "banners", f"{key}{end}.webp")), key)


if __name__ == "__main__":
    unittest.main()
