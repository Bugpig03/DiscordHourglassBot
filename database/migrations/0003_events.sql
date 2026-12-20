-- 0003 - Temporary website events (the Christmas clicker of December 2026 first).
--
-- event_players: one game per member and event. flakes is what the member can still spend, total what they
-- collected during the event (the ranking: buying upgrades never costs places). The server alone moves these
-- figures (app/events/christmas.py): production since last_tick, clicks within a budget refilled by click_budget_at.
-- per_second is the production at the last visit: the ranking adds what a closed page made since last_tick.
-- golden_at is when the member's next golden snowflake falls (chosen by the server, caught within a few seconds);
-- boost_until is the end of the minute it doubles clicks and production.
-- event_badges: badges handed out when an event ends, kept for good (participants, top 5).

CREATE TABLE IF NOT EXISTS event_players (
    event_key       VARCHAR(32)      NOT NULL,
    user_id         BIGINT           NOT NULL,
    flakes          DOUBLE PRECISION NOT NULL DEFAULT 0,
    total           DOUBLE PRECISION NOT NULL DEFAULT 0,
    clicks          BIGINT           NOT NULL DEFAULT 0,
    upgrades        JSONB            NOT NULL DEFAULT '{}'::jsonb,
    last_tick       TIMESTAMP        NOT NULL,
    click_budget_at TIMESTAMP        NOT NULL,
    total_at        TIMESTAMP        NOT NULL,
    per_second      DOUBLE PRECISION NOT NULL DEFAULT 0,
    golden_at       TIMESTAMP,
    boost_until     TIMESTAMP,
    created_at      TIMESTAMP        NOT NULL DEFAULT (NOW() AT TIME ZONE 'UTC'),
    PRIMARY KEY (event_key, user_id)
);

CREATE TABLE IF NOT EXISTS event_badges (
    event_key  VARCHAR(32) NOT NULL,
    user_id    BIGINT      NOT NULL,
    badge      VARCHAR(32) NOT NULL,
    rank       INTEGER,
    total      DOUBLE PRECISION,
    awarded_at TIMESTAMP   NOT NULL DEFAULT (NOW() AT TIME ZONE 'UTC'),
    PRIMARY KEY (event_key, user_id, badge)
);
CREATE INDEX IF NOT EXISTS idx_event_badges_user ON event_badges (user_id);
