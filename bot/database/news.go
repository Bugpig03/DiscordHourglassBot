package database

import (
	"context"
	"errors"
	"time"

	"github.com/jackc/pgx/v5"
)

// News articles written on the website (admin page > Actus). The "Discord" button of an article asks the bot to post
// it in the news channel (news_settings, another channel than the patch notes one).

// NewsArticle is what the bot posts of an article.
type NewsArticle struct {
	ID        int64
	Slug      string
	Tag       string
	TitleFR   string
	TitleEN   string
	SummaryFR string
	SummaryEN string
	ButtonFR  string
	ButtonEN  string
	ButtonURL string
	CoverID   int64
}

// NewsSettings is the single row of news_settings.
type NewsSettings struct {
	ServerID    int64
	ChannelID   int64
	MentionRole int64
}

// EnsureNewsTables creates the settings table on startup when it is missing (same definition as the website's; the
// articles table is the website's own).
func (db *DB) EnsureNewsTables(ctx context.Context) error {
	_, err := db.Pool.Exec(ctx, `CREATE TABLE IF NOT EXISTS news_settings (
		id SMALLINT PRIMARY KEY DEFAULT 1,
		server_id BIGINT,
		channel_id BIGINT,
		mention_role_id BIGINT,
		updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL DEFAULT NOW(),
		updated_by BIGINT
	)`)
	return err
}

// LoadNewsSettings returns the news channel (found=false before the admin page saved one).
func (db *DB) LoadNewsSettings(ctx context.Context) (s NewsSettings, found bool, err error) {
	err = db.Pool.QueryRow(ctx, `
		SELECT COALESCE(server_id, 0), COALESCE(channel_id, 0), COALESCE(mention_role_id, 0)
		FROM news_settings WHERE id = 1`).Scan(&s.ServerID, &s.ChannelID, &s.MentionRole)
	if errors.Is(err, pgx.ErrNoRows) {
		return s, false, nil
	}
	return s, err == nil, err
}

// PendingNews returns the published articles asked to be posted and not posted yet, oldest request first.
func (db *DB) PendingNews(ctx context.Context) ([]NewsArticle, error) {
	rows, err := db.Pool.Query(ctx, `
		SELECT id, slug, tag, title_fr, title_en, summary_fr, summary_en, button_fr, button_en, button_url, COALESCE(cover_id, 0)
		FROM news_articles
		WHERE discord_requested_at IS NOT NULL AND discord_posted_at IS NULL AND status = 'published'
		ORDER BY discord_requested_at LIMIT 5`)
	if err != nil {
		return nil, err
	}
	defer rows.Close()
	var out []NewsArticle
	for rows.Next() {
		var a NewsArticle
		if err := rows.Scan(&a.ID, &a.Slug, &a.Tag, &a.TitleFR, &a.TitleEN, &a.SummaryFR, &a.SummaryEN, &a.ButtonFR, &a.ButtonEN,
			&a.ButtonURL, &a.CoverID); err != nil {
			return nil, err
		}
		out = append(out, a)
	}
	return out, rows.Err()
}

// ReserveNews books an article before posting it: false when someone else already did (never posted twice).
func (db *DB) ReserveNews(ctx context.Context, id int64) (bool, error) {
	tag, err := db.Pool.Exec(ctx, `UPDATE news_articles SET discord_posted_at = $2 WHERE id = $1 AND discord_posted_at IS NULL`,
		id, time.Now().UTC())
	if err != nil {
		return false, err
	}
	return tag.RowsAffected() == 1, nil
}

// FinishNews records how the post went (shown on the admin page).
func (db *DB) FinishNews(ctx context.Context, id int64, ok bool, detail string) error {
	_, err := db.Pool.Exec(ctx, `UPDATE news_articles SET discord_ok = $2, discord_detail = NULLIF($3, '') WHERE id = $1`,
		id, ok, trim(detail, 300))
	return err
}
