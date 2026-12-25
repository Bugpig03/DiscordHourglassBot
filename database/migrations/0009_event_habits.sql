-- 0009 - How the event players play, for the "Automation" section of the admin page (app/events/habits.py).
--
-- event_habits: sums per player since the first request after this migration, never a single click.
--   since, play: first measure, and seconds with the page open since then.
--   made_*: snowflakes by source (the village alone, golden snowflake, other temporary bonuses, bear, clicks, gifts).
--   clicks ... : clicks told by the page: fake (made by a script), keyed (keyboard), still (same pixel as the one before).
--   batches ... : groups of clicks sent together (about 3 seconds): regular ones (same pause between two clicks), and the
--   sum and sum of squares of their average pause in ms.
-- event_catches: one row per golden snowflake or gift caught, or missed with the page open.
--   server_ms: since the server let it fall. page_ms: since the page showed it (NULL: not told by the page).
--   how: hand, key, script, bare (the page told nothing) or missed.

CREATE TABLE IF NOT EXISTS event_habits (
    event_key   VARCHAR(32)      NOT NULL,
    user_id     BIGINT           NOT NULL,
    since       TIMESTAMP        NOT NULL,
    play        DOUBLE PRECISION NOT NULL DEFAULT 0,
    made_alone  DOUBLE PRECISION NOT NULL DEFAULT 0,
    made_golden DOUBLE PRECISION NOT NULL DEFAULT 0,
    made_bonus  DOUBLE PRECISION NOT NULL DEFAULT 0,
    made_bear   DOUBLE PRECISION NOT NULL DEFAULT 0,
    made_clicks DOUBLE PRECISION NOT NULL DEFAULT 0,
    made_gifts  DOUBLE PRECISION NOT NULL DEFAULT 0,
    clicks      DOUBLE PRECISION NOT NULL DEFAULT 0,
    fake        DOUBLE PRECISION NOT NULL DEFAULT 0,
    keyed       DOUBLE PRECISION NOT NULL DEFAULT 0,
    still       DOUBLE PRECISION NOT NULL DEFAULT 0,
    batches     DOUBLE PRECISION NOT NULL DEFAULT 0,
    regular     DOUBLE PRECISION NOT NULL DEFAULT 0,
    pace        DOUBLE PRECISION NOT NULL DEFAULT 0,
    pace_sq     DOUBLE PRECISION NOT NULL DEFAULT 0,
    PRIMARY KEY (event_key, user_id)
);

CREATE TABLE IF NOT EXISTS event_catches (
    event_key VARCHAR(32) NOT NULL,
    user_id   BIGINT      NOT NULL,
    at        TIMESTAMP   NOT NULL,
    kind      VARCHAR(8)  NOT NULL,
    how       VARCHAR(8)  NOT NULL,
    server_ms INTEGER,
    page_ms   INTEGER
);
CREATE INDEX IF NOT EXISTS idx_event_catches_user ON event_catches (event_key, user_id, at);
