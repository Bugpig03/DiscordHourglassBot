-- 0011 - How the event players buy, for the "Automation" section of the admin page (app/events/habits.py).
--
-- event_buys: one row per purchase.
--   levels: how many at once.
--   how: hand, key, script or bare (the page told nothing), as in event_catches.
--   page_ms: from the moment the player could pay for it to the click. NULL: not told, or no wait before it.
-- event_habits.refused: purchases asked without enough snowflakes (the page does not let a player do it).

CREATE TABLE IF NOT EXISTS event_buys (
    event_key VARCHAR(32) NOT NULL,
    user_id   BIGINT      NOT NULL,
    at        TIMESTAMP   NOT NULL,
    upgrade   VARCHAR(32) NOT NULL,
    levels    INTEGER     NOT NULL,
    how       VARCHAR(8)  NOT NULL,
    page_ms   INTEGER
);
CREATE INDEX IF NOT EXISTS idx_event_buys_user ON event_buys (event_key, user_id, at);

ALTER TABLE event_habits ADD COLUMN IF NOT EXISTS refused DOUBLE PRECISION NOT NULL DEFAULT 0;
