package database

import (
	"context"
	"time"
)

// Slash command usage shown on the website admin page. No member identifier is stored:
// only the command, the server (NULL in DMs), the choice options (type/period/scope),
// whether it completed without panicking and how long it took.

// RecordCommand stores one slash command execution.
func (db *DB) RecordCommand(ctx context.Context, command string, serverID *int64, options string, success bool, duration time.Duration) error {
	if len(options) > 120 {
		options = options[:120]
	}
	_, err := db.Pool.Exec(ctx,
		`INSERT INTO bot_command_events (command, server_id, options, success, duration_ms, created_at)
		 VALUES ($1, $2, $3, $4, $5, NOW())`,
		command, serverID, options, success, int(duration.Milliseconds()))
	return err
}

// CleanOldCommandEvents removes command events older than 90 days.
func (db *DB) CleanOldCommandEvents(ctx context.Context) error {
	_, err := db.Pool.Exec(ctx, `DELETE FROM bot_command_events WHERE created_at < NOW() - INTERVAL '90 days'`)
	return err
}
