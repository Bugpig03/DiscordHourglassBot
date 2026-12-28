-- 0012 - The pact with Santa, offered to the players set apart by the admin of the event (event_marks, app/events/elves.py).
--
-- level: how much was caught by a machine, 1 to 3 (christmas.PACTS). NULL: the letter has not gone out yet (christmas.LETTERS, elves.tell_old);
-- planned: the level it will get, when the admin chose one.
-- seen: catches and purchases made by a script, counted when the player was marked (told in the letter).
-- signed_at, taken, taken_flakes: the pact, and what Santa took (total, and snowflakes left to spend). Given back with the mark.
-- read_at: they closed the letter. Until then (frozen_at) their village makes nothing; frozen: seconds spent like that,
-- given back with the mark.
-- broken_at: they started again after signing. denied_at: they say they did not cheat.

ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS level SMALLINT;
ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS planned SMALLINT;
ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS seen INTEGER NOT NULL DEFAULT 0;
ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS signed_at TIMESTAMP;
ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS taken DOUBLE PRECISION NOT NULL DEFAULT 0;
ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS taken_flakes DOUBLE PRECISION NOT NULL DEFAULT 0;
ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS broken_at TIMESTAMP;
ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS denied_at TIMESTAMP;
ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS read_at TIMESTAMP;
ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS frozen_at TIMESTAMP;
ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS frozen DOUBLE PRECISION NOT NULL DEFAULT 0;

-- The figures of a marked player at every step (marked, level, read, signed, denied, broken, removed), taken just before
-- it: what the letter changed in the way they play (admin page). play, clicks: the sums of event_habits at that moment.
CREATE TABLE IF NOT EXISTS event_mark_log (
    event_key  VARCHAR(32)      NOT NULL,
    user_id    BIGINT           NOT NULL,
    at         TIMESTAMP        NOT NULL,
    step       VARCHAR(8)       NOT NULL,
    total      DOUBLE PRECISION NOT NULL,
    per_second DOUBLE PRECISION NOT NULL,
    place      INTEGER,
    play       DOUBLE PRECISION NOT NULL,
    clicks     DOUBLE PRECISION NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_event_mark_log_user ON event_mark_log (event_key, user_id, at);

-- The players who never cheated get a letter too: until when their village makes more (NULL: letter not opened yet).
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS nice_until TIMESTAMP;
