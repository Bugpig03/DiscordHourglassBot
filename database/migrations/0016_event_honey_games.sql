-- 0016 - Every game of honey rush of the event players, for the admin page (app/events/habits.py, app/admin/game.py).
--
-- event_honey: one row per game brought back.
--   at: when it ended. score: its pot. whole: false when the player stopped before the end (score 0).
-- Nothing was written before: who already played gets one row, their last game with their best pot.

CREATE TABLE IF NOT EXISTS event_honey (
    event_key VARCHAR(32) NOT NULL,
    user_id   BIGINT      NOT NULL,
    at        TIMESTAMP   NOT NULL,
    score     INTEGER     NOT NULL,
    whole     BOOLEAN     NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_event_honey_user ON event_honey (event_key, user_id, at);

INSERT INTO event_honey (event_key, user_id, at, score, whole)
SELECT event_key, user_id, honey_at, honey_best, honey_best > 0 FROM event_players p
WHERE honey_at IS NOT NULL AND (NOT honey_open OR honey_best > 0)
  AND NOT EXISTS (SELECT 1 FROM event_honey h WHERE h.event_key = p.event_key AND h.user_id = p.user_id);
