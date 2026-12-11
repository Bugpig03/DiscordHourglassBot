-- 0002 - Same structure everywhere: what production and the development databases each had without the other.
--
-- users.is_bot: added by the bot at startup (bot v3.4.0), so missing from a database the bot never ran on.
-- The indexes: present on a development database, never created in production. Lookups by server on stats
-- (server pages, rankings) and by member, server or date on historical_stats (badges, best records).
-- stats(user_id) is not needed: the primary key (user_id, server_id) already serves it.

ALTER TABLE users ADD COLUMN IF NOT EXISTS is_bot BOOLEAN NOT NULL DEFAULT FALSE;

CREATE INDEX IF NOT EXISTS idx_stats_server ON stats (server_id);
CREATE INDEX IF NOT EXISTS idx_hist_created ON historical_stats (created_at);
CREATE INDEX IF NOT EXISTS idx_hist_server_created ON historical_stats (server_id, created_at);
CREATE INDEX IF NOT EXISTS idx_hist_user_created ON historical_stats (user_id, created_at);
