-- 0020 - A player who signed the pact, forgiven by the admin of the event (app/events/elves.py).
--
-- forgiven_at: from then on they are a nice elf like the others: no production cut any more, the podium and the usual
-- badges. What Santa took stays taken. NULL: not forgiven.

ALTER TABLE event_marks ADD COLUMN IF NOT EXISTS forgiven_at TIMESTAMP;
