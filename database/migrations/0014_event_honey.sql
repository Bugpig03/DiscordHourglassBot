-- 0014 - The honey rush of the event: a small game of the Christmas bear, once an hour (rules in app/events/christmas.py).
--
-- honey_at: when the last game started. honey_open: that game was not finished yet. honey_until, honey_x: until when the
-- clicks of the bear are worth more, and the share of a second of production each one adds (0.01: 1 %). honey_best: best pot of the player.

ALTER TABLE event_players ADD COLUMN IF NOT EXISTS honey_at TIMESTAMP;
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS honey_open BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS honey_until TIMESTAMP;
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS honey_x DOUBLE PRECISION NOT NULL DEFAULT 0;
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS honey_best INTEGER NOT NULL DEFAULT 0;
