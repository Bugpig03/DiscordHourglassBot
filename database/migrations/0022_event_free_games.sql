-- 0022 - The last day of the event: the small games can be played as often as wanted, for the record only (app/events/christmas.py, free_game).
--
-- event_honey / event_sled.free: true for a game started with the button "for the record": no bonus for the village, no wait.
-- free_kind, free_at: the game of this sort being played, and when it started. Nothing to do with the usual one (honey_at, sled_at).

ALTER TABLE event_honey ADD COLUMN IF NOT EXISTS free BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE event_sled ADD COLUMN IF NOT EXISTS free BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS free_kind VARCHAR(8);
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS free_at TIMESTAMP;
