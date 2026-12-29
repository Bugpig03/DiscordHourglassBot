-- 0019 - The divine bells of the event: the parcel from Santa each player opens once (rules in app/events/christmas.py).
--
-- One row per bell. at: when the parcel was opened; from then on, every village makes more.

CREATE TABLE IF NOT EXISTS event_bells (
    event_key VARCHAR(32) NOT NULL,
    user_id   BIGINT      NOT NULL,
    at        TIMESTAMP   NOT NULL,
    PRIMARY KEY (event_key, user_id)
);
