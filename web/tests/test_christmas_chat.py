"""Chat of the Christmas event: plain text, pixel emoji checked against the member's game, anti-spam, deletion."""

import os
import unittest
from datetime import timedelta
from unittest import mock

from tests.support import ADMIN_ID, MEMBER_ID, get_app, login


class ChristmasChat(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = get_app()

    def setUp(self):
        from app.database import db, utc_now

        now = utc_now()
        self.env = mock.patch.dict(os.environ, {"EVENT_SABLIER_START": (now - timedelta(hours=1)).isoformat(),
                                                "EVENT_SABLIER_END": (now + timedelta(hours=1)).isoformat()})
        self.env.start()
        db.execute_sql("DELETE FROM event_players")
        db.execute_sql("DELETE FROM event_chat")

    def tearDown(self):
        self.env.stop()

    def _older(self):
        """Move every message back in time (the anti-spam gap is over)."""
        from app.database import db
        db.execute_sql("UPDATE event_chat SET created_at = created_at - INTERVAL '2 minutes'")

    def test_text_and_emoji(self):
        from app.database import db
        from app.events import chat
        from app.events.christmas import state

        message, error = chat.post(MEMBER_ID, "  salut   tout\nle monde :flake: :hello: ")
        self.assertIsNone(error)
        self.assertEqual(message["body"], "salut tout le monde :flake: :hello:")  # :flake: is free, :hello: plain text
        self.assertTrue(message["mine"])
        self._older()
        self.assertEqual(chat.post(MEMBER_ID, "un :snowman:")[1], "locked")  # nothing bought yet
        state(MEMBER_ID)
        db.execute_sql("UPDATE event_players SET upgrades = '{\"snowman\": 50, \"bells\": 1}' WHERE user_id = %s", (MEMBER_ID,))
        self.assertIsNone(chat.post(MEMBER_ID, ":snowman: :snowman.1: :snowman.2: :bells:")[1])  # gold tier at level 50
        self._older()
        self.assertEqual(chat.post(MEMBER_ID, ":snowman.3:")[1], "locked")  # diamond: level 75
        self.assertEqual(chat.post(MEMBER_ID, ":bells.1:")[1], None)  # no tiers for bells: plain text
        self._older()
        self.assertEqual(chat.post(MEMBER_ID, "x" * 201)[1], "long")
        self.assertEqual(chat.post(MEMBER_ID, ":flake:" * 13)[1], "emoji")
        self.assertEqual(chat.post(MEMBER_ID, "   ")[1], "empty")
        codes = {e["code"]: e["open"] for e in chat.emoji_of({"snowman": 50})}
        self.assertTrue(codes[":snowman.2:"])
        self.assertFalse(codes[":snowman.3:"])
        self.assertFalse(codes[":comet:"])
        self.assertNotIn(":bells.1:", codes)

    def test_spam_and_delete(self):
        from app.events import chat

        first, _ = chat.post(MEMBER_ID, "bonjour")
        self.assertEqual(chat.post(MEMBER_ID, "encore")[1], "fast")  # a few seconds between two messages
        self._older()
        self.assertEqual(chat.post(MEMBER_ID, "bonjour")[1], None)
        self.assertEqual(chat.post(MEMBER_ID, "bonjour")[1], "fast")
        self.assertFalse(chat.delete(first["id"], ADMIN_ID, admin=False))  # not their message
        self.assertTrue(chat.delete(first["id"], MEMBER_ID, admin=False))
        listed = chat.messages(MEMBER_ID)
        self.assertNotIn(first["id"], [m["id"] for m in listed["messages"]])
        self.assertIn(first["id"], listed["removed"])
        other = listed["messages"][0]
        self.assertTrue(chat.delete(other["id"], ADMIN_ID, admin=True))  # an admin removes anyone's message
        self.assertEqual(chat.messages(None, after=0)["messages"], [])

    def test_routes(self):
        client = self.app.test_client()
        self.assertEqual(client.get("/sablier-enneige/chat").status_code, 401)  # members only
        login(client, MEMBER_ID, "bob")
        data = client.get("/sablier-enneige/chat").get_json()
        self.assertEqual(data["messages"], [])
        self.assertIn(":flake:", [e["code"] for e in data["emoji"]])
        self.assertEqual(client.post("/sablier-enneige/chat", json={"text": "hey"}).status_code, 400)  # no CSRF token
        page = client.get("/sablier-enneige").get_data(as_text=True)
        self.assertIn('id="xmChat"', page)
        with client.session_transaction() as session:
            token = session["csrf_token"]
        sent = client.post("/sablier-enneige/chat", json={"text": "hey <b>"}, headers={"X-CSRF-Token": token}).get_json()
        self.assertEqual(sent["message"]["body"], "hey <b>")  # kept as text: the page escapes it
        later = client.get(f"/sablier-enneige/chat?after={sent['message']['id'] - 1}").get_json()
        self.assertEqual([m["body"] for m in later["messages"]], ["hey <b>"])
        gone = client.post(f"/sablier-enneige/chat/{sent['message']['id']}/delete", headers={"X-CSRF-Token": token})
        self.assertTrue(gone.get_json()["removed"])


if __name__ == "__main__":
    unittest.main()
