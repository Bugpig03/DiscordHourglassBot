-- 0007 - Santa's gifts and secret duos of the Christmas event (rules in app/events/christmas.py).
--
-- boost_x: what the running golden snowflake multiplies by (2, or 4 with a duo).
-- click_until: end of the click multiplier a gift can give.
-- gift_at: when Santa drops the member's next gift. snowball_at: last giant snowball of the member.

ALTER TABLE event_players ADD COLUMN IF NOT EXISTS boost_x DOUBLE PRECISION NOT NULL DEFAULT 2;
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS click_until TIMESTAMP;
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS gift_at TIMESTAMP;
ALTER TABLE event_players ADD COLUMN IF NOT EXISTS snowball_at TIMESTAMP;
