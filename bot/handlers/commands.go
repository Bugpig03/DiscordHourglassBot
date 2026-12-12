package handlers

import (
	"bytes"
	"context"
	"errors"
	"log"
	"strconv"
	"strings"
	"time"

	"hourglass-bot/card"

	"github.com/bwmarrin/discordgo"
)

var Commands = []*discordgo.ApplicationCommand{
	{
		Name:        "stats",
		Description: "Your voice and message stats on this server, as a card.",
		Options: []*discordgo.ApplicationCommandOption{
			{
				Type:        discordgo.ApplicationCommandOptionUser,
				Name:        "user",
				Description: "Target user (defaults to yourself)",
				Required:    false,
			},
		},
	},
	{
		Name:        "allstats",
		Description: "Your voice and message stats across every server, as a card.",
		Options: []*discordgo.ApplicationCommandOption{
			{
				Type:        discordgo.ApplicationCommandOptionUser,
				Name:        "user",
				Description: "Target user (defaults to yourself)",
				Required:    false,
			},
		},
	},
	{
		Name:        "versus",
		Description: "Head-to-head duel between two members, as a card.",
		Options: []*discordgo.ApplicationCommandOption{
			{
				Type:        discordgo.ApplicationCommandOptionUser,
				Name:        "player1",
				Description: "First member to compare",
				Required:    true,
			},
			{
				Type:        discordgo.ApplicationCommandOptionUser,
				Name:        "player2",
				Description: "Second member to compare",
				Required:    true,
			},
			{
				Type:        discordgo.ApplicationCommandOptionString,
				Name:        "scope",
				Description: "Compare on this server (default) or across every server",
				Required:    false,
				Choices: []*discordgo.ApplicationCommandOptionChoice{
					{Name: "This server", Value: "server"},
					{Name: "All servers", Value: "global"},
				},
			},
		},
	},
	{
		Name:        "server",
		Description: "Statistics of this server, as a card.",
	},
	{
		Name:        "top",
		Description: "Top 10 by voice time or messages, as a card.",
		Options: []*discordgo.ApplicationCommandOption{
			{
				Type:        discordgo.ApplicationCommandOptionString,
				Name:        "type",
				Description: "Ranking type (Voice or Messages)",
				Required:    false,
				Choices: []*discordgo.ApplicationCommandOptionChoice{
					{Name: "Voice", Value: "vocal"},
					{Name: "Messages", Value: "messages"},
				},
			},
			{
				Type:        discordgo.ApplicationCommandOptionString,
				Name:        "period",
				Description: "Time period filter",
				Required:    false,
				Choices: []*discordgo.ApplicationCommandOptionChoice{
					{Name: "All-Time", Value: "all"},
					{Name: "Last 30 Days", Value: "month"},
					{Name: "Last 7 Days", Value: "week"},
				},
			},
			{
				Type:        discordgo.ApplicationCommandOptionString,
				Name:        "scope",
				Description: "Leaderboard scope",
				Required:    false,
				Choices: []*discordgo.ApplicationCommandOptionChoice{
					{Name: "This Server", Value: "server"},
					{Name: "Global (All Servers)", Value: "global"},
				},
			},
		},
	},
	{
		Name:        "alltop",
		Description: "Top 10 across every server, as a card.",
	},
	{
		Name:        "help",
		Description: "Every Hourglass command.",
	},
	{
		Name:        "vote",
		Description: "Vote for Hourglass on top.gg, and see your votes.",
	},
	{
		// Hidden: only members with the Administrator permission see it, and /help does not list it
		Name:                     "version",
		Description:              "Running bot version and build date.",
		DefaultMemberPermissions: &adminOnly,
	},
}

var adminOnly int64 = discordgo.PermissionAdministrator

func (h *BotHandler) RegisterSlashCommands(s *discordgo.Session) {
	_, err := s.ApplicationCommandBulkOverwrite(s.State.User.ID, "", Commands)
	if err != nil {
		log.Printf("ApplicationCommandBulkOverwrite failed: %v, falling back to individual registration...", err)
		for _, cmd := range Commands {
			_, errCreate := s.ApplicationCommandCreate(s.State.User.ID, "", cmd)
			if errCreate != nil {
				log.Printf("Failed to register command /%s: %v", cmd.Name, errCreate)
			}
		}
	} else {
		log.Printf("✅ %d slash commands synchronized with Discord (BulkOverwrite).", len(Commands))
	}
}

func (h *BotHandler) OnInteractionCreate(s *discordgo.Session, i *discordgo.InteractionCreate) {
	if i.Type != discordgo.InteractionApplicationCommand {
		return
	}

	started := time.Now()
	success := true
	note := ""
	// A panic in a command handler must never take the whole bot (and voice tracking) down.
	// Every command is then recorded for the website admin page (without any member identifier).
	defer func() {
		if r := recover(); r != nil {
			success = false
			log.Printf("❌ Panic in /%s command handler: %v", i.ApplicationCommandData().Name, r)
		}
		h.recordCommand(i, note, success, time.Since(started))
	}()

	data := i.ApplicationCommandData()

	// Server-scoped commands cannot run in DMs (no guild, no member)
	if i.GuildID == "" && (data.Name == "stats" || data.Name == "server") {
		note = "dm_refused"
		_ = s.InteractionRespond(i.Interaction, &discordgo.InteractionResponse{
			Type: discordgo.InteractionResponseChannelMessageWithSource,
			Data: &discordgo.InteractionResponseData{
				Content: msg(i, "server_only"),
				Flags:   discordgo.MessageFlagsEphemeral,
			},
		})
		return
	}

	// Answered at once, visible to the member only (no database, no deferral needed)
	if data.Name == "version" {
		h.handleVersion(s, i)
		return
	}

	// Immediate deferral to guarantee response within Discord's 3-second deadline
	_ = s.InteractionRespond(i.Interaction, &discordgo.InteractionResponse{
		Type: discordgo.InteractionResponseDeferredChannelMessageWithSource,
	})

	ctx, cancel := context.WithTimeout(context.Background(), 15*time.Second)
	defer cancel()

	switch data.Name {
	case "stats":
		h.handleStats(ctx, s, i, false)
	case "allstats":
		h.handleStats(ctx, s, i, true)
	case "versus":
		h.handleVersus(ctx, s, i)
	case "server":
		h.handleServerStats(ctx, s, i)
	case "top":
		h.handleTopFiltered(ctx, s, i, false)
	case "alltop":
		h.handleTopFiltered(ctx, s, i, true)
	case "help":
		h.handleHelp(ctx, s, i)
	case "vote":
		h.handleVote(ctx, s, i)
	}
}

// sendCard posts a card drawn by the website with a short message; when the website cannot provide it
// (CARD_TOKEN missing, website down, no data) the command answers with text instead.
// The link of the message gets no Discord preview: the website's preview is the same card a second time
// (often for another scope: global under a server card). The card itself is an attachment, still shown.
func sendCard(s *discordgo.Session, i *discordgo.InteractionCreate, png []byte, err error, fileName, content string, fallback func() string) {
	if err == nil && len(png) > 0 {
		_, _ = s.FollowupMessageCreate(i.Interaction, true, &discordgo.WebhookParams{
			Content: content,
			Flags:   discordgo.MessageFlagsSuppressEmbeds,
			Files: []*discordgo.File{
				{Name: fileName, ContentType: "image/png", Reader: bytes.NewReader(png)},
			},
		})
		return
	}
	if err != nil && !errors.Is(err, card.ErrDisabled) && !errors.Is(err, card.ErrNotFound) {
		log.Printf("Card %s unavailable, answering with text: %v", fileName, err)
	}
	_, _ = s.FollowupMessageCreate(i.Interaction, true, &discordgo.WebhookParams{Content: fallback(), Flags: discordgo.MessageFlagsSuppressEmbeds})
}

// fallbackContext gives the text answer its own short deadline (the card request may have used the command's).
func fallbackContext() (context.Context, context.CancelFunc) {
	return context.WithTimeout(context.Background(), 5*time.Second)
}

// recordCommand stores the command, its server and its choice options (type, period, scope) in the
// background: user options (mentions) are never stored, and a slow database never delays the reply.
func (h *BotHandler) recordCommand(i *discordgo.InteractionCreate, note string, success bool, duration time.Duration) {
	data := i.ApplicationCommandData()
	var parts []string
	for _, opt := range data.Options {
		if opt.Type == discordgo.ApplicationCommandOptionString {
			parts = append(parts, opt.Name+"="+opt.StringValue())
		}
	}
	if note != "" {
		parts = append(parts, note)
	}
	var serverID *int64
	if id, err := strconv.ParseInt(i.GuildID, 10, 64); err == nil {
		serverID = &id
	}
	command, options := data.Name, strings.Join(parts, " ")
	go func() {
		ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
		defer cancel()
		if err := h.DB.RecordCommand(ctx, command, serverID, options, success, duration); err != nil {
			log.Printf("⚠️ Impossible d'enregistrer la commande /%s: %v", command, err)
		}
	}()
}
