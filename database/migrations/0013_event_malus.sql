-- 0013 - The production cut of the pact, set for one player by the admin of the event (app/events/elves.py).
-- malus: percent taken off what the village makes. NULL: the one of the level (christmas.PACTS).

ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS malus SMALLINT;
