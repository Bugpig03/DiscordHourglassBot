package database

import (
	"context"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

const projectMigrations = "../../database/migrations"

func TestListMigrations(t *testing.T) {
	files, err := ListMigrations(projectMigrations)
	if err != nil {
		t.Fatal(err)
	}
	if files[0].Version != BaselineMigration {
		t.Fatalf("first migration %s, want %s", files[0].Version, BaselineMigration)
	}
	seen := map[string]bool{}
	for i, f := range files {
		if i > 0 && files[i-1].Version >= f.Version {
			t.Errorf("out of order: %s then %s", files[i-1].Version, f.Version)
		}
		if seen[f.Version[:4]] {
			t.Errorf("two migrations numbered %s", f.Version[:4])
		}
		seen[f.Version[:4]] = true
	}
}

func TestListMigrationsIgnoresOtherFiles(t *testing.T) {
	dir := t.TempDir()
	for _, name := range []string{"0002_b.sql", "0001_baseline.sql", "README.md", "draft.sql", "0003_Bad-Name.sql"} {
		if err := os.WriteFile(filepath.Join(dir, name), []byte("SELECT 1;"), 0o644); err != nil {
			t.Fatal(err)
		}
	}
	files, err := ListMigrations(dir)
	if err != nil {
		t.Fatal(err)
	}
	if len(files) != 2 || files[0].Version != "0001_baseline" || files[1].Version != "0002_b" {
		t.Fatalf("got %+v", files)
	}
	if _, err := ListMigrations(t.TempDir()); err == nil {
		t.Fatal("an empty folder must be refused")
	}
}

// Runs the migrations on a real database; only with HOURGLASS_TEST_MIGRATE_URL, a database whose name ends with
// "_test" (it is emptied first), e.g. postgres://postgres:***@localhost:5432/hourglass_migrate_test
func TestMigrateDatabase(t *testing.T) {
	url := os.Getenv("HOURGLASS_TEST_MIGRATE_URL")
	if url == "" {
		t.Skip("HOURGLASS_TEST_MIGRATE_URL not set")
	}
	if !strings.HasSuffix(strings.SplitN(url, "?", 2)[0], "_test") {
		t.Fatal("HOURGLASS_TEST_MIGRATE_URL must name a database ending with _test")
	}
	db, err := New(url)
	if err != nil {
		t.Fatal(err)
	}
	defer db.Close()
	ctx := context.Background()
	exec := func(sql string) {
		t.Helper()
		if _, err := db.Pool.Exec(ctx, sql); err != nil {
			t.Fatal(err)
		}
	}
	exec("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
	files, _ := ListMigrations(projectMigrations)

	// A new database: every migration runs, then nothing the second time
	done, err := db.Migrate(ctx, projectMigrations, "bot")
	if err != nil {
		t.Fatal(err)
	}
	if len(done) != len(files) {
		t.Fatalf("applied %v, want %d migrations", done, len(files))
	}
	if done, err := db.Migrate(ctx, projectMigrations, "bot"); err != nil || len(done) != 0 {
		t.Fatalf("second run: %v %v", done, err)
	}

	// A database from before the system (production): the baseline is only recorded, the rest runs
	exec("DROP TABLE schema_migrations; ALTER TABLE users DROP COLUMN is_bot")
	done, err = db.Migrate(ctx, projectMigrations, "bot")
	if err != nil {
		t.Fatal(err)
	}
	if len(done) != len(files) || done[0] != BaselineMigration {
		t.Fatalf("existing database: applied %v", done)
	}
	var by string
	if err := db.Pool.QueryRow(ctx, "SELECT applied_by FROM schema_migrations WHERE version = $1", BaselineMigration).Scan(&by); err != nil || by != "bot (existing database)" {
		t.Fatalf("baseline recorded by %q (%v)", by, err)
	}

	// A failed migration: nothing of it is kept, the lock is given back
	dir := t.TempDir()
	for _, f := range files {
		data, _ := os.ReadFile(f.Path)
		os.WriteFile(filepath.Join(dir, filepath.Base(f.Path)), data, 0o644) //nolint:errcheck
	}
	os.WriteFile(filepath.Join(dir, "9999_broken.sql"), []byte("CREATE TABLE half_table (id INT);\nSELECT * FROM no_such_table;"), 0o644) //nolint:errcheck
	if _, err := db.Migrate(ctx, dir, "bot"); err == nil {
		t.Fatal("a broken migration must fail")
	}
	var half bool
	db.Pool.QueryRow(ctx, "SELECT to_regclass('public.half_table') IS NOT NULL").Scan(&half) //nolint:errcheck
	if half {
		t.Fatal("the broken migration left its table behind")
	}
	var locks int
	db.Pool.QueryRow(ctx, "SELECT COUNT(*) FROM pg_locks WHERE locktype = 'advisory'").Scan(&locks) //nolint:errcheck
	if locks != 0 {
		t.Fatalf("%d advisory lock(s) still held", locks)
	}
}
