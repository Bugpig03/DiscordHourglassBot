-- 0008 - The Christmas bear of the event, who clicks for the member (rules in app/events/christmas.py).
--
-- bear_until: until when it is awake. bear_rate: snowflakes a second it makes awake (kept for the ranking, like
-- per_second).

ALTER TABLE event_players ADD COLUMN IF NOT EXISTS bear_until TIMESTAMP;
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS bear_rate DOUBLE PRECISION NOT NULL DEFAULT 0;
