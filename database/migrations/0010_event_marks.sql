-- 0010 - Players set apart by the admin of the event (app/events/elves.py): a machine caught the gifts for them.
--
-- They keep playing as before. Once the event is over they leave the ranking of the others, and get the badge "elf"
-- instead of the ones of the ranking. Only the admin of the game sees this list before the end.

CREATE TABLE IF NOT EXISTS event_marks (
    event_key VARCHAR(32) NOT NULL,
    user_id   BIGINT      NOT NULL,
    marked_at TIMESTAMP   NOT NULL DEFAULT (NOW() AT TIME ZONE 'UTC'),
    PRIMARY KEY (event_key, user_id)
);
