-- 0021 - What the game of the member looked like when an event badge was handed out (app/events/christmas.py, award).
--
-- facts: first visit, place, clicks, play time, share of the shared goal and its steps reached. Shown when the mouse is
-- over the badge; kept here so that the figures stay true whatever the event becomes later. NULL: nothing more to show.

ALTER TABLE event_badges ADD COLUMN IF NOT EXISTS facts JSONB;
