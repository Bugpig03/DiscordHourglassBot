-- 0005 - Play time and chat of the event players.
--
-- play_seconds: time spent with the game page open and shown (app/events/christmas.py adds the gap between two
-- requests of the page when it is short enough), private to the member. Counted from this version on.
-- event_chat: messages of the event chat (app/events/chat.py). The body is plain text; :key: or :key.N: are the pixel
-- emoji of the upgrades the member unlocked (N: tier variant), checked by the server when posting. A deleted message
-- (by its author or an admin) keeps its row with deleted_at, so the open pages can remove it.

ALTER TABLE event_players ADD COLUMN IF NOT EXISTS play_seconds DOUBLE PRECISION NOT NULL DEFAULT 0;

CREATE TABLE IF NOT EXISTS event_chat (
    id         BIGSERIAL   PRIMARY KEY,
    event_key  VARCHAR(32) NOT NULL,
    user_id    BIGINT      NOT NULL,
    body       VARCHAR(400) NOT NULL,
    created_at TIMESTAMP   NOT NULL DEFAULT (NOW() AT TIME ZONE 'UTC'),
    deleted_at TIMESTAMP,
    deleted_by BIGINT
);
CREATE INDEX IF NOT EXISTS idx_event_chat_event ON event_chat (event_key, id);
CREATE INDEX IF NOT EXISTS idx_event_chat_user ON event_chat (user_id, created_at);
