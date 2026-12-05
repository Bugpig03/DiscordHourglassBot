package handlers

import (
	"context"
	"fmt"
	"log"
	"strconv"
	"strings"
	"sync"
	"time"

	"hourglass-bot/card"
	"hourglass-bot/database"

	"github.com/bwmarrin/discordgo"
)

// News articles on the official Discord server (website admin page > Actus): the "Discord" button of a published
// article makes the bot post it in the news channel within a minute, in English then in French, with its cover, a
// link to its page and the chosen role mentioned. In an announcement channel the message is also published.

const (
	newsTick       = time.Minute
	newsTimeout    = 30 * time.Second
	newsMaxSummary = 1500
)

var (
	newsOnce   sync.Once
	newsColors = map[string]int{"announce": 0x717cf8, "event": 0xb07cff, "feature": 0x3fd1a0, "maintenance": 0xf5b03b}
	newsTags   = map[string][2]string{
		"announce": {"📣 Annonce", "📣 Announcement"}, "event": {"🎉 Événement", "🎉 Event"},
		"feature": {"✨ Nouveauté", "✨ New feature"}, "maintenance": {"🛠️ Maintenance", "🛠️ Maintenance"},
	}
)

// absoluteURL turns a website path ("/wrapped/2026") into a full address; https:// links are kept.
func absoluteURL(base, link string) string {
	if strings.HasPrefix(link, "/") {
		return base + link
	}
	return link
}

func cut(text string, max int) string {
	if r := []rune(text); len(r) > max {
		return strings.TrimSpace(string(r[:max-1])) + "…"
	}
	return text
}

// newsEmbeds builds the message of an article: one embed in English (when it has an English title) then one in
// French; the cover goes on the last one, so it closes the message.
func newsEmbeds(a database.NewsArticle, base string) []*discordgo.MessageEmbed {
	color, ok := newsColors[a.Tag]
	if !ok {
		color = newsColors["announce"]
	}
	tag := newsTags[a.Tag]
	if tag[0] == "" {
		tag = newsTags["announce"]
	}
	page := base + "/news/" + a.Slug
	build := func(english bool, title, summary, button string) *discordgo.MessageEmbed {
		var desc strings.Builder
		if summary = strings.TrimSpace(summary); summary != "" {
			desc.WriteString(cut(summary, newsMaxSummary))
		}
		if button != "" && a.ButtonURL != "" {
			if desc.Len() > 0 {
				desc.WriteString("\n\n")
			}
			fmt.Fprintf(&desc, "**[%s →](%s)**", button, absoluteURL(base, a.ButtonURL))
		}
		label := tag[0]
		if english {
			label = tag[1]
		}
		return &discordgo.MessageEmbed{
			Title: cut(title, patchnoteMaxTitle), URL: page, Description: desc.String(), Color: color,
			Author: &discordgo.MessageEmbedAuthor{Name: label},
		}
	}
	var embeds []*discordgo.MessageEmbed
	if strings.TrimSpace(a.TitleEN) != "" {
		summary, button := a.SummaryEN, a.ButtonEN
		if summary == "" {
			summary = a.SummaryFR
		}
		if button == "" {
			button = a.ButtonFR
		}
		embeds = append(embeds, build(true, a.TitleEN, summary, button))
		fr := build(false, a.TitleFR, a.SummaryFR, a.ButtonFR)
		fr.Title = cut("🇫🇷 "+a.TitleFR, patchnoteMaxTitle)
		embeds = append(embeds, fr)
	} else {
		embeds = append(embeds, build(false, a.TitleFR, a.SummaryFR, a.ButtonFR))
	}
	last := embeds[len(embeds)-1]
	if a.CoverID > 0 {
		last.Image = &discordgo.MessageEmbedImage{URL: fmt.Sprintf("%s/news/image/%d", base, a.CoverID)}
	}
	last.Footer = &discordgo.MessageEmbedFooter{Text: patchnoteFooterTag + " · " + strings.TrimPrefix(strings.TrimPrefix(base, "https://"), "http://") + "/news"}
	return embeds
}

// startNews posts the asked articles now and every minute (started once, whatever the reconnections).
func (h *BotHandler) startNews(s *discordgo.Session) {
	newsOnce.Do(func() {
		go func() {
			ticker := time.NewTicker(newsTick)
			defer ticker.Stop()
			for {
				h.runNews(s)
				<-ticker.C
			}
		}()
	})
}

func (h *BotHandler) runNews(s *discordgo.Session) {
	ctx, cancel := context.WithTimeout(context.Background(), newsTimeout)
	defer cancel()
	settings, found, err := h.DB.LoadNewsSettings(ctx)
	if err != nil || !found || settings.ChannelID == 0 {
		return
	}
	articles, err := h.DB.PendingNews(ctx)
	if err != nil {
		log.Printf("⚠️ [ACTUS] Lecture impossible: %v", err)
		return
	}
	for _, a := range articles {
		booked, err := h.DB.ReserveNews(ctx, a.ID)
		if err != nil || !booked {
			continue
		}
		ok, detail := h.postNews(s, settings, a)
		_ = h.DB.FinishNews(ctx, a.ID, ok, detail)
	}
}

// postNews sends one article; returns (sent, detail for the admin page).
func (h *BotHandler) postNews(s *discordgo.Session, settings database.NewsSettings, a database.NewsArticle) (bool, string) {
	ctx, cancel := context.WithTimeout(context.Background(), newsTimeout)
	defer cancel()
	channelID := strconv.FormatInt(settings.ChannelID, 10)
	send := &discordgo.MessageSend{
		Embeds: newsEmbeds(a, card.PublicURL()),
		// Only the chosen role may be pinged (never @everyone or @here)
		AllowedMentions: &discordgo.MessageAllowedMentions{Parse: []discordgo.AllowedMentionType{}, Roles: []string{}},
	}
	if settings.MentionRole != 0 {
		role := strconv.FormatInt(settings.MentionRole, 10)
		send.Content = "<@&" + role + ">"
		send.AllowedMentions.Roles = []string{role}
	}
	msg, err := s.ChannelMessageSendComplex(channelID, send, discordgo.WithContext(ctx))
	if err != nil {
		log.Printf("⚠️ [ACTUS] %q non postée: %v", a.Slug, err)
		return false, discordError(err)
	}
	detail := ""
	if ch, err := s.State.Channel(channelID); err == nil && ch != nil && ch.Type == discordgo.ChannelTypeGuildNews {
		if _, err := s.ChannelMessageCrosspost(channelID, msg.ID, discordgo.WithContext(ctx)); err != nil {
			detail = "not published: " + discordError(err)
		}
	}
	log.Printf("📣 [ACTUS] %q postée", a.Slug)
	return true, detail
}
