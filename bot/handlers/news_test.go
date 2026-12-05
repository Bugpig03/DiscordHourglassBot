package handlers

import (
	"strings"
	"testing"

	"hourglass-bot/database"
)

func TestNewsEmbeds(t *testing.T) {
	base := "https://hourglassbot.net"
	a := database.NewsArticle{ID: 3, Slug: "wrapped-2026", Tag: "event", TitleFR: "Le Wrapped arrive", TitleEN: "Wrapped is coming",
		SummaryFR: "Résumé", ButtonFR: "Voir", ButtonURL: "/wrapped/2026", CoverID: 7}
	embeds := newsEmbeds(a, base)
	if len(embeds) != 2 {
		t.Fatalf("want English then French, got %d embeds", len(embeds))
	}
	en, fr := embeds[0], embeds[1]
	if en.Title != "Wrapped is coming" || en.URL != base+"/news/wrapped-2026" || en.Color != 0xb07cff || en.Author.Name != "🎉 Event" {
		t.Fatalf("english embed: %+v", en)
	}
	// No English summary or button: the French ones are used
	if !strings.Contains(en.Description, "Résumé") || !strings.Contains(en.Description, "[Voir →](https://hourglassbot.net/wrapped/2026)") {
		t.Fatalf("english description: %q", en.Description)
	}
	if !strings.HasPrefix(fr.Title, "🇫🇷 ") || en.Image != nil || fr.Image == nil || fr.Image.URL != base+"/news/image/7" || fr.Footer == nil {
		t.Fatalf("french embed: %+v", fr)
	}

	// French only, unknown tag, no cover, external link kept as is
	b := database.NewsArticle{Slug: "x", Tag: "?", TitleFR: "Titre", ButtonFR: "Lien", ButtonURL: "https://example.com/a"}
	embeds = newsEmbeds(b, base)
	if len(embeds) != 1 || embeds[0].Color != 0x717cf8 || embeds[0].Image != nil || !strings.Contains(embeds[0].Description, "(https://example.com/a)") {
		t.Fatalf("french only: %+v", embeds[0])
	}
	if got := cut(strings.Repeat("é", 20), 10); len([]rune(got)) != 10 || !strings.HasSuffix(got, "…") {
		t.Fatalf("cut: %q", got)
	}
}
