-- 0015 - The honey pot emoji of the chat goes to whoever played the honey rush (HONEY_EMOJI in app/events/christmas.py):
-- the players of the first hours, before it existed, get it too.

UPDATE event_players SET upgrades = upgrades || '{"honey_pot": 1}'::jsonb WHERE honey_at IS NOT NULL;
