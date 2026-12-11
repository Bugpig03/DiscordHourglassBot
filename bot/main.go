package main

import (
	"context"
	_ "embed"
	"io"
	"log"
	"os"
	"os/signal"
	"syscall"
	"time"

	"hourglass-bot/config"
	"hourglass-bot/database"
	"hourglass-bot/handlers"

	"github.com/bwmarrin/discordgo"
)

// The bot's own CHANGELOG, built into the binary: its entries become the patch notes posted on the official server
//
//go:embed CHANGELOG.md
var changelog string

// Its English version (posted first in the patch notes)
//
//go:embed CHANGELOG.en.md
var changelogEN string

func main() {
	log.Printf("🚀 Démarrage de Hourglass Bot v%s (Go Edition, build %s)...", handlers.Version, handlers.BuildDate)

	// 1. Chargement de la configuration
	cfg, err := config.LoadConfig()
	if err != nil {
		log.Fatalf("❌ Erreur de configuration: %v", err)
	}

	// 2. Connexion à PostgreSQL via pgxpool
	db, err := database.New(cfg.DatabaseURL())
	if err != nil {
		log.Fatalf("❌ Erreur de connexion à PostgreSQL: %v", err)
	}
	defer db.Close()

	// Migrations (database/migrations, shared with the website): whoever of the bot and the website starts first
	// applies what is missing; the bot never runs on a database that is not ready
	migrationsDir, err := database.MigrationsDir()
	if err != nil {
		log.Fatalf("❌ Migrations: %v", err)
	}
	migrateCtx, migrateCancel := context.WithTimeout(context.Background(), 5*time.Minute)
	applied, err := db.Migrate(migrateCtx, migrationsDir, "bot")
	migrateCancel()
	if err != nil {
		log.Fatalf("❌ Migrations: %v", err)
	}
	if len(applied) > 0 {
		log.Printf("✅ Migrations appliquées : %v", applied)
	}

	// The tables come from the migrations above. This version's CHANGELOG entries, posted by the bot on the official server
	startCtx, startCancel := context.WithTimeout(context.Background(), 10*time.Second)
	if err := db.RegisterPatchnotes(startCtx, "bot", handlers.MergeEnglish(handlers.ParseChangelog(changelog), handlers.ParseChangelog(changelogEN))); err != nil {
		log.Printf("⚠️ Patch notes du bot non enregistrées: %v", err)
	}
	startCancel()
	// Log lines copied to bot_logs as well (website admin page, "Logs du bot")
	logs := db.NewLogWriter()
	log.SetOutput(io.MultiWriter(os.Stderr, logs))
	defer logs.Close()

	// 3. Initialisation de la session DiscordGo
	dg, err := discordgo.New("Bot " + cfg.DiscordToken)
	if err != nil {
		log.Fatalf("❌ Erreur d'initialisation Discord: %v", err)
	}

	// Configurer tous les intents nécessaires
	dg.Identify.Intents = discordgo.IntentsAll

	// 4. Enregistrement des écouteurs d'événements
	h := handlers.New(db)
	dg.AddHandler(h.OnReady)
	dg.AddHandler(h.OnMessageCreate)
	dg.AddHandler(h.OnVoiceStateUpdate)
	dg.AddHandler(h.OnPresenceUpdate)
	dg.AddHandler(h.OnGuildCreate)
	dg.AddHandler(h.OnGuildDelete)
	dg.AddHandler(h.OnInteractionCreate)
	// Copie des serveurs pour le site : membres, propriétaire, salons et rôles
	dg.AddHandler(h.OnGuildMembersChunk)
	dg.AddHandler(h.OnGuildMemberAdd)
	dg.AddHandler(h.OnGuildMemberRemove)
	dg.AddHandler(h.OnGuildMemberUpdate)
	dg.AddHandler(h.OnGuildUpdate)
	dg.AddHandler(h.OnChannelCreate)
	dg.AddHandler(h.OnChannelUpdate)
	dg.AddHandler(h.OnChannelDelete)
	dg.AddHandler(h.OnGuildRoleCreate)
	dg.AddHandler(h.OnGuildRoleUpdate)
	dg.AddHandler(h.OnGuildRoleDelete)

	// 5. Connexion à la Gateway Discord
	if err := dg.Open(); err != nil {
		log.Fatalf("❌ Erreur de connexion à Discord Gateway: %v", err)
	}
	defer dg.Close()

	// Enregistrement des commandes slash
	h.RegisterSlashCommands(dg)

	log.Println("⏳ Bot Hourglass opérationnel. En attente d'événements (Ctrl+C pour arrêter)...")

	// Attente d'un signal d'arrêt gracieux
	sc := make(chan os.Signal, 1)
	signal.Notify(sc, syscall.SIGINT, syscall.SIGTERM, os.Interrupt)
	<-sc

	log.Println("🛑 Arrêt du bot en cours...")
}
