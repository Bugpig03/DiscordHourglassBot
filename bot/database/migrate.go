package database

// Database migrations, shared by the bot and the website (web/migrate.py does exactly the same).
//
// The files are database/migrations/NNNN_name.sql, applied in the order of their number. The table
// schema_migrations keeps the ones already done. The bot and the website both run this at startup, from the same
// files (GitHub Actions copies the folder into both images): the first one to start applies what is missing, under
// a PostgreSQL lock, the other one waits for it, then finds nothing left to do.
//
// Each file runs in one transaction: it is applied whole or not at all. A failed migration stops the bot (the
// container shows why in its logs) instead of letting it run on a half-ready database.
//
// Rules: never change a file once it is in production, add a new one. 0001_baseline is the database as it was
// before this system: on a database that already has its tables it is only recorded, never run.

import (
	"context"
	"fmt"
	"os"
	"path/filepath"
	"regexp"
	"sort"
)

// MigrationLockID is the same number as LOCK_ID in web/migrate.py: one program at a time
const MigrationLockID int64 = 727_031_986_442

// BaselineMigration is the first migration: the database as it was before this system
const BaselineMigration = "0001_baseline"

var migrationFileRE = regexp.MustCompile(`^(\d{4}_[a-z0-9_]+)\.sql$`)

// Migration is one file of the migrations folder
type Migration struct {
	Version string
	Path    string
}

// MigrationsDir finds the migrations folder: MIGRATIONS_DIR, next to the program (in the image), then the project
// folder (development)
func MigrationsDir() (string, error) {
	if dir := os.Getenv("MIGRATIONS_DIR"); dir != "" {
		return dir, nil
	}
	candidates := []string{"migrations", filepath.Join("..", "database", "migrations")}
	if exe, err := os.Executable(); err == nil {
		candidates = append([]string{filepath.Join(filepath.Dir(exe), "migrations")}, candidates...)
	}
	for _, dir := range candidates {
		if info, err := os.Stat(dir); err == nil && info.IsDir() {
			return dir, nil
		}
	}
	return "", fmt.Errorf("dossier des migrations introuvable (database/migrations)")
}

// ListMigrations returns the migration files of a folder, in order
func ListMigrations(dir string) ([]Migration, error) {
	entries, err := os.ReadDir(dir)
	if err != nil {
		return nil, err
	}
	var out []Migration
	for _, e := range entries {
		if m := migrationFileRE.FindStringSubmatch(e.Name()); m != nil && !e.IsDir() {
			out = append(out, Migration{Version: m[1], Path: filepath.Join(dir, e.Name())})
		}
	}
	sort.Slice(out, func(i, j int) bool { return out[i].Version < out[j].Version })
	if len(out) == 0 || out[0].Version != BaselineMigration {
		return nil, fmt.Errorf("%s : la première migration doit être %s.sql", dir, BaselineMigration)
	}
	return out, nil
}

// Migrate applies the missing migrations of the folder; it returns the versions applied (recorded only, for the
// baseline of an existing database)
func (db *DB) Migrate(ctx context.Context, dir, by string) ([]string, error) {
	files, err := ListMigrations(dir)
	if err != nil {
		return nil, err
	}
	// The lock belongs to one connection: everything below runs on it
	conn, err := db.Pool.Acquire(ctx)
	if err != nil {
		return nil, err
	}
	defer conn.Release()
	if _, err := conn.Exec(ctx, "SELECT pg_advisory_lock($1)", MigrationLockID); err != nil {
		return nil, err
	}
	defer conn.Exec(context.Background(), "SELECT pg_advisory_unlock($1)", MigrationLockID) //nolint:errcheck

	if _, err := conn.Exec(ctx, `CREATE TABLE IF NOT EXISTS schema_migrations (
		version TEXT PRIMARY KEY,
		applied_at TIMESTAMP NOT NULL DEFAULT NOW(),
		applied_by TEXT NOT NULL)`); err != nil {
		return nil, err
	}
	rows, err := conn.Query(ctx, "SELECT version FROM schema_migrations")
	if err != nil {
		return nil, err
	}
	applied := map[string]bool{}
	for rows.Next() {
		var v string
		if err := rows.Scan(&v); err != nil {
			rows.Close()
			return nil, err
		}
		applied[v] = true
	}
	rows.Close()
	if err := rows.Err(); err != nil {
		return nil, err
	}

	var done []string
	if len(applied) == 0 {
		var existing bool
		if err := conn.QueryRow(ctx, "SELECT to_regclass('public.users') IS NOT NULL").Scan(&existing); err != nil {
			return nil, err
		}
		if existing {
			// A database from before this system: it already is the baseline
			if _, err := conn.Exec(ctx, "INSERT INTO schema_migrations (version, applied_by) VALUES ($1, $2)",
				BaselineMigration, by+" (existing database)"); err != nil {
				return nil, err
			}
			applied[BaselineMigration] = true
			done = append(done, BaselineMigration)
		}
	}

	for _, m := range files {
		if applied[m.Version] {
			continue
		}
		sql, err := os.ReadFile(m.Path)
		if err != nil {
			return done, err
		}
		tx, err := conn.Begin(ctx)
		if err != nil {
			return done, err
		}
		// No argument: the simple protocol, which runs every statement of the file
		if _, err := tx.Exec(ctx, string(sql)); err != nil {
			tx.Rollback(ctx) //nolint:errcheck
			return done, fmt.Errorf("migration %s échouée, rien n'en a été gardé : %w", m.Version, err)
		}
		if _, err := tx.Exec(ctx, "INSERT INTO schema_migrations (version, applied_by) VALUES ($1, $2)", m.Version, by); err != nil {
			tx.Rollback(ctx) //nolint:errcheck
			return done, err
		}
		if err := tx.Commit(ctx); err != nil {
			return done, err
		}
		done = append(done, m.Version)
	}
	return done, nil
}
