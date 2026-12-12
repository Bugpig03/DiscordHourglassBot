package handlers

import (
	"context"
	"log"
	"strconv"
	"sync"
	"time"

	"hourglass-bot/database"
	"hourglass-bot/topgg"

	"github.com/bwmarrin/discordgo"
)

// heartbeatOnce: the heartbeat and presence snapshot loop runs once per process
var heartbeatOnce sync.Once

type BotHandler struct {
	DB *database.DB
}

func New(db *database.DB) *BotHandler {
	return &BotHandler{DB: db}
}

// OnReady est déclenché quand le bot se connecte à Discord
func (h *BotHandler) OnReady(s *discordgo.Session, r *discordgo.Ready) {
	log.Printf("🤖 Bot connecté en tant que %s#%s sur %d serveur(s)", s.State.User.Username, s.State.User.Discriminator, len(s.State.Guilds))

	// Nombre de serveurs affiché sur top.gg (si TOPGG_TOKEN est défini), toutes les 30 minutes
	topgg.Start(s)

	// La liste de READY est la vérité de Discord (serveurs indisponibles compris) : les serveurs qui ont retiré le
	// bot pendant qu'il était hors ligne ne sont plus comptés comme présents
	present := make([]int64, 0, len(r.Guilds))
	for _, g := range r.Guilds {
		if id, err := strconv.ParseInt(g.ID, 10, 64); err == nil {
			present = append(present, id)
		}
	}
	go func() {
		ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
		defer cancel()
		if fixed, err := h.DB.MarkAbsentServers(ctx, present); err != nil {
			log.Printf("⚠️ Réconciliation des serveurs impossible: %v", err)
		} else if fixed > 0 {
			log.Printf("🧹 %d serveur(s) quitté(s) pendant une absence du bot marqué(s) comme partis", fixed)
		}
	}()

	// Les serveurs, puis leurs membres et leurs statuts, arrivent de nouveau : pas de relevé de présence pendant ce
	// rechargement (la liste complète est demandée par OnGuildCreate, une fois chaque serveur disponible)
	presenceGate.onReady()

	// Lancer la réconciliation des sessions avec un délai de 5s pour laisser le temps aux GUILD_CREATE d'arriver
	go func() {
		time.Sleep(5 * time.Second)
		h.reconcileSessions(s)
	}()

	// Une fois au démarrage : supprimer les anciens relevés de présence par serveur (plus enregistrés)
	go func() {
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Minute)
		defer cancel()
		if removed, err := h.DB.PurgePerServerPresenceHistory(ctx); err != nil {
			log.Printf("⚠️ Purge des relevés de présence par serveur impossible: %v", err)
		} else if removed > 0 {
			log.Printf("🧹 %d relevé(s) de présence par serveur supprimé(s) de presence_history", removed)
		}
	}()

	// Lancer la boucle de Heartbeat & actualisation présences (toutes les 30s), une seule fois quelles que soient
	// les reconnexions (chaque READY en relançait une de plus, qui prenait un relevé avant le retour des serveurs)
	heartbeatOnce.Do(func() { go h.startHeartbeatLoop(s) })

	// Copie des serveurs pour le site (page de gestion), reprise toutes les 15 minutes
	syncer.mu.Lock()
	syncer.readyAt = time.Now()
	syncer.mu.Unlock()
	h.startGuildSyncLoop(s)

	// Annonces de passage de niveau (réglages du site relus chaque minute, membres en vocal vérifiés aussi)
	h.startLevelups(s)

	// Rapports automatiques (quotidien, hebdomadaire, mensuel) et tests demandés depuis le site
	h.startReports(s)

	// Rôles automatiques : membres actifs vérifiés chaque minute, tout le serveur chaque heure
	h.startRoles(s)

	// Patch notes du site et du bot sur le serveur officiel (réglées sur la page admin du site)
	h.startPatchnotes(s)
	h.startNews(s)
}

// OnMessageCreate enregistre chaque message textuel
func (h *BotHandler) OnMessageCreate(s *discordgo.Session, m *discordgo.MessageCreate) {
	// Ignorer les messages des bots et les DMs
	if m.Author == nil || m.Author.Bot || m.GuildID == "" {
		return
	}

	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()

	userID, _ := strconv.ParseInt(m.Author.ID, 10, 64)
	serverID, _ := strconv.ParseInt(m.GuildID, 10, 64)
	channelID, _ := strconv.ParseInt(m.ChannelID, 10, 64)

	avatarURL := m.Author.AvatarURL("1024")

	log.Printf("💬 [MESSAGE] User %d (%s) a envoyé un message dans le salon %s", userID, m.Author.Username, m.ChannelID)

	// 1. Mise à jour utilisateur & message
	_ = h.DB.UpsertUser(ctx, userID, m.Author.Username, avatarURL, m.Author.Bot)
	_ = h.DB.RecordMessageEvent(ctx, userID, serverID, channelID)
	// Passage de niveau sur ce serveur (si le serveur a activé les annonces)
	go h.checkLevelup(s, serverID, userID, m.ChannelID)
	// Rôles automatiques : le membre sera vérifié à la prochaine minute
	markRoleActivity(serverID, userID)

	// 2. Mise à jour des métadonnées du salon textuel
	if ch, err := s.State.Channel(m.ChannelID); err == nil {
		_ = h.DB.UpsertChannel(ctx, channelID, serverID, ch.Name, "text")
	}

	// 3. Mise à jour du nom du serveur
	if g, err := s.State.Guild(m.GuildID); err == nil {
		serverAvatar := g.IconURL("1024")
		_ = h.DB.UpsertServer(ctx, serverID, g.Name, serverAvatar)
	}
}

// OnGuildCreate est déclenché quand le bot rejoint un serveur ou au démarrage
func (h *BotHandler) OnGuildCreate(s *discordgo.Session, g *discordgo.GuildCreate) {
	if g.Guild == nil {
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	serverID, _ := strconv.ParseInt(g.ID, 10, 64)
	avatarURL := g.IconURL("1024")
	_ = h.DB.UpsertServer(ctx, serverID, g.Name, avatarURL)
	log.Printf("📥 [GUILD] Bot présent sur le serveur %d (%s) avec %d membre(s) en vocal", serverID, g.Name, len(g.VoiceStates))

	// Copie du serveur pour le site (propriétaire, salons, rôles), puis ses membres une fois la liste complète.
	// Discord n'envoie qu'une partie des membres d'un gros serveur : la liste complète (avec les statuts) est
	// demandée ici, au démarrage, après une reconnexion ou quand le bot rejoint un serveur.
	h.scheduleGuildSync(s, g.ID)
	syncer.mu.Lock()
	joinedLater := !syncer.readyAt.IsZero() && time.Since(syncer.readyAt) > time.Minute
	syncer.mu.Unlock()
	if joinedLater {
		// Journal de la page de gestion du serveur
		_ = h.DB.LogFeature(ctx, database.FeatureLog{ServerID: serverID, Feature: "general", Action: "bot_added", OK: true})
	}
	if len(g.Members) < g.MemberCount {
		presenceGate.requested(g.ID)
		if err := s.RequestGuildMembers(g.ID, "", 0, "", true); err != nil {
			presenceGate.loaded(g.ID)
		}
	} else {
		h.scheduleMemberSync(s, g.ID)
	}

	// Synchroniser / réactiver immédiatement les sessions de tous les membres déjà en vocal
	for _, vs := range g.VoiceStates {
		if vs.ChannelID != "" {
			uID, _ := strconv.ParseInt(vs.UserID, 10, 64)
			chID, _ := strconv.ParseInt(vs.ChannelID, 10, 64)

			if ch, err := s.State.Channel(vs.ChannelID); err == nil {
				_ = h.DB.UpsertChannel(ctx, chID, serverID, ch.Name, "voice")
			}
			if vs.Member != nil && vs.Member.User != nil {
				_ = h.DB.UpsertUser(ctx, uID, vs.Member.User.Username, vs.Member.User.AvatarURL("1024"), vs.Member.User.Bot)
			}

			if err := h.DB.SyncVoiceSession(ctx, uID, serverID, chID, vs.SelfStream, vs.SelfVideo); err != nil {
				log.Printf("⚠️ Erreur SyncVoiceSession lors de OnGuildCreate (user %d): %v", uID, err)
			} else {
				log.Printf("🎙️ [SYNC] Session vocale synchronisée pour user %d (%s)", uID, g.Name)
			}
		}
	}
}

// OnGuildDelete est déclenché quand le bot est retiré d'un serveur (kické, banni ou quitte)
func (h *BotHandler) OnGuildDelete(s *discordgo.Session, g *discordgo.GuildDelete) {
	if g.Guild == nil {
		return
	}
	// Panne passagère du serveur chez Discord : le bot y est toujours, il ne faut pas le marquer comme parti
	if g.Unavailable {
		log.Printf("⏳ [GUILD] Serveur %s temporairement indisponible (panne Discord) - toujours compté", g.ID)
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	serverID, _ := strconv.ParseInt(g.ID, 10, 64)
	_ = h.DB.SetServerBotPresence(ctx, serverID, false)
	// Sa copie et ses réglages sont gardés : tout revient si le bot est invité à nouveau
	_ = h.DB.SetGuildBotPresence(ctx, serverID, false)
	_ = h.DB.LogFeature(ctx, database.FeatureLog{ServerID: serverID, Feature: "general", Action: "bot_removed", OK: true})
	log.Printf("📤 [GUILD] Bot retiré du serveur %d (%s) - Historique préservé", serverID, g.Name)
}
