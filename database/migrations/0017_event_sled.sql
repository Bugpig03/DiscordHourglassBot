-- 0017 - The New Year sled of the event: a small game, every 75 minutes (rules in app/events/christmas.py).
--
-- sled_at: when the last game started. sled_open: that game was not finished yet. sled_until: when the last firework
-- brought back is fired (the whole village makes more until then). sled_best: most fireworks the player brought back.
-- event_sled: one row per game, for the admin page. at: when it ended. score: fireworks. whole: false when stopped before the end.

ALTER TABLE event_players ADD COLUMN IF NOT EXISTS sled_at TIMESTAMP;
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS sled_open BOOLEAN NOT NULL DEFAULT FALSE;
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS sled_until TIMESTAMP;
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS sled_best INTEGER NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS event_sled (
    event_key VARCHAR(32) NOT NULL,
    user_id   BIGINT      NOT NULL,
    at        TIMESTAMP   NOT NULL,
    score     INTEGER     NOT NULL,
    whole     BOOLEAN     NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_event_sled_user ON event_sled (event_key, user_id, at);
