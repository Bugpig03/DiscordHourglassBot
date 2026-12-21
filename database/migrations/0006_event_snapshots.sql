-- 0006 - Snapshots of the event players, for the timeline shown at the end of the event.
--
-- Every 10 minutes while the event runs (and once more just after its end), app/events/christmas.py writes one row
-- per ranked player: the snowflakes collected (score, the ranking), the ones still to spend (flakes), the production
-- per second, the clicks counted by the server and the upgrade levels. `at` is the start of the 10-minute slot: the
-- web workers all try, the first one writes it (primary key).

CREATE TABLE IF NOT EXISTS event_snapshots (
    event_key  VARCHAR(32)      NOT NULL,
    at         TIMESTAMP        NOT NULL,
    user_id    BIGINT           NOT NULL,
    score      DOUBLE PRECISION NOT NULL,
    flakes     DOUBLE PRECISION NOT NULL,
    per_second DOUBLE PRECISION NOT NULL,
    clicks     BIGINT           NOT NULL,
    upgrades   JSONB            NOT NULL,
    PRIMARY KEY (event_key, at, user_id)
);
CREATE INDEX IF NOT EXISTS idx_event_snapshots_user ON event_snapshots (event_key, user_id, at);
