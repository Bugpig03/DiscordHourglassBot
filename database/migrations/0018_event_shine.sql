-- 0018 - The treasures of the event get dirty with time and are cleaned by hand (rules in app/events/christmas.py).
--
-- event_players.shine: for each treasure of the player (its emoji code), when it starts (or started) to get dirty, in seconds since 1970.
-- The cleaner they are together, the more the village makes. NULL: chest not seen yet.

ALTER TABLE event_players ADD COLUMN IF NOT EXISTS shine JSONB;
