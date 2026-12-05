package handlers

import (
	"context"
	"fmt"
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

// OnVoiceStateUpdate gère les arrivées, départs et changements de salon en vocal
func (h *BotHandler) OnVoiceStateUpdate(s *discordgo.Session, v *discordgo.VoiceStateUpdate) {
	if v.VoiceState == nil || v.GuildID == "" {
		return
	}

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	userID, _ := strconv.ParseInt(v.UserID, 10, 64)
	serverID, _ := strconv.ParseInt(v.GuildID, 10, 64)

	// Métadonnées utilisateur
	if v.Member != nil && v.Member.User != nil {
		avatarURL := v.Member.User.AvatarURL("1024")
		_ = h.DB.UpsertUser(ctx, userID, v.Member.User.Username, avatarURL, v.Member.User.Bot)
	}

	isStreaming := v.SelfStream
	isCameraOn := v.SelfVideo

	oldChannelID := ""
	if v.BeforeUpdate != nil {
		oldChannelID = v.BeforeUpdate.ChannelID
	}
	newChannelID := v.ChannelID

	// CAS 1 : Connexion à un salon vocal (rejoint depuis aucun salon)
	if oldChannelID == "" && newChannelID != "" {
		chID, _ := strconv.ParseInt(newChannelID, 10, 64)
		if ch, err := s.State.Channel(newChannelID); err == nil {
			_ = h.DB.UpsertChannel(ctx, chID, serverID, ch.Name, "voice")
		}
		if err := h.DB.StartVoiceSession(ctx, userID, serverID, chID, isStreaming, isCameraOn); err != nil {
			log.Printf("Erreur StartVoiceSession: %v", err)
		} else {
			log.Printf("🎙️ [VOCAL] User %d a rejoint le salon %s sur le serveur %d", userID, newChannelID, serverID)
		}
		return
	}

	// CAS 2 : Déconnexion complète du vocal
	if oldChannelID != "" && newChannelID == "" {
		if _, err := h.DB.EndVoiceSession(ctx, userID, serverID); err != nil {
			log.Printf("Erreur EndVoiceSession: %v", err)
		} else {
			log.Printf("👋 [VOCAL] User %d a quitté le vocal sur le serveur %d", userID, serverID)
		}
		return
	}

	// CAS 3 : Changement de salon vocal (switch direct)
	if oldChannelID != "" && newChannelID != "" && oldChannelID != newChannelID {
		newChID, _ := strconv.ParseInt(newChannelID, 10, 64)
		if ch, err := s.State.Channel(newChannelID); err == nil {
			_ = h.DB.UpsertChannel(ctx, newChID, serverID, ch.Name, "voice")
		}
		if err := h.DB.SwitchVoiceChannel(ctx, userID, serverID, newChID, isStreaming, isCameraOn); err != nil {
			log.Printf("Erreur SwitchVoiceChannel: %v", err)
		} else {
			log.Printf("🔀 [VOCAL] User %d a changé de salon (%s -> %s) sur le serveur %d", userID, oldChannelID, newChannelID, serverID)
		}
		return
	}

	// CAS 4 : Même salon, activation/arrêt du partage d'écran ou de la caméra
	if newChannelID != "" && oldChannelID == newChannelID && v.BeforeUpdate != nil &&
		(v.BeforeUpdate.SelfStream != isStreaming || v.BeforeUpdate.SelfVideo != isCameraOn) {
		if err := h.DB.UpdateVoiceSessionFlags(ctx, userID, serverID, isStreaming, isCameraOn); err != nil {
			log.Printf("Erreur UpdateVoiceSessionFlags: %v", err)
		}
	}
}

// OnPresenceUpdate met à jour le statut en ligne/absent/dnd d'un membre
func (h *BotHandler) OnPresenceUpdate(s *discordgo.Session, p *discordgo.PresenceUpdate) {
	if p.User == nil {
		return
	}
	userID, err := strconv.ParseInt(p.User.ID, 10, 64)
	if err != nil {
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	_ = h.DB.UpsertUserPresence(ctx, userID, string(p.Status))
}

// startHeartbeatLoop met à jour périodiquement les heartbeats et le statut de présence des serveurs
func (h *BotHandler) startHeartbeatLoop(s *discordgo.Session) {
	ticker := time.NewTicker(30 * time.Second)
	defer ticker.Stop()

	historyTicker := time.NewTicker(15 * time.Minute)
	defer historyTicker.Stop()

	// Exécuter immédiatement une première fois
	h.refreshServerPresences(s)
	h.recordPresenceSnapshot(s)

	for {
		select {
		case <-ticker.C:
			ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
			updated, err := h.DB.UpdateHeartbeats(ctx)
			cancel()
			if err != nil {
				log.Printf("⚠️ Erreur Heartbeat: %v", err)
			} else if updated > 0 {
				log.Printf("💓 Heartbeat actualisé pour %d session(s) active(s)", updated)
			}

			// Réconciliation bidirectionnelle continue (toutes les 30s)
			h.reconcileSessions(s)
			h.refreshServerPresences(s)

		case <-historyTicker.C:
			h.recordPresenceSnapshot(s)
		}
	}
}

func (h *BotHandler) refreshServerPresences(s *discordgo.Session) {
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	// Statuts collectés sur tous les serveurs puis écrits en une seule requête (un membre présent sur plusieurs serveurs n'est écrit qu'une fois)
	presenceByUser := make(map[int64]string)

	for _, g := range s.State.Guilds {
		guild, err := s.State.Guild(g.ID)
		if err != nil {
			continue
		}
		online, idle, dnd := 0, 0, 0
		for _, p := range guild.Presences {
			switch p.Status {
			case discordgo.StatusOnline:
				online++
			case discordgo.StatusIdle:
				idle++
			case discordgo.StatusDoNotDisturb:
				dnd++
			}
			if p.User != nil {
				if uID, err := strconv.ParseInt(p.User.ID, 10, 64); err == nil {
					presenceByUser[uID] = string(p.Status)
				}
			}
		}

		memberCount := guild.MemberCount
		if memberCount < len(guild.Members) {
			memberCount = len(guild.Members)
		}
		offline := memberCount - (online + idle + dnd)
		if offline < 0 {
			offline = 0
		}

		voiceCount := 0
		for _, vs := range guild.VoiceStates {
			if vs.ChannelID != "" {
				voiceCount++
			}
		}

		serverID, _ := strconv.ParseInt(g.ID, 10, 64)
		_ = h.DB.UpdateLiveServerStatus(ctx, serverID, online, idle, dnd, offline, voiceCount)
		_ = h.DB.UpsertServer(ctx, serverID, guild.Name, guild.IconURL("1024"))
	}

	userIDs := make([]int64, 0, len(presenceByUser))
	statuses := make([]string, 0, len(presenceByUser))
	for uID, status := range presenceByUser {
		userIDs = append(userIDs, uID)
		statuses = append(statuses, status)
	}
	if err := h.DB.BulkUpsertUserPresence(ctx, userIDs, statuses); err != nil {
		log.Printf("⚠️ Erreur BulkUpsertUserPresence: %v", err)
	}
}

// knownAccounts is every account seen: the listed members, the extra accounts (bots) and every connected
// account of the presences, each once; the excluded ones (bots, for the people count) are left out.
func knownAccounts(members, extra map[string]struct{}, statusByUser map[string]discordgo.Status, excluded map[string]struct{}) map[string]struct{} {
	out := make(map[string]struct{}, len(members)+len(extra)+len(statusByUser))
	for _, set := range []map[string]struct{}{members, extra} {
		for id := range set {
			out[id] = struct{}{}
		}
	}
	for id := range statusByUser {
		out[id] = struct{}{}
	}
	for id := range excluded {
		delete(out, id)
	}
	return out
}

// recordPresenceSnapshot enregistre un point d'historique 48h pour chaque serveur et pour le global
func (h *BotHandler) recordPresenceSnapshot(s *discordgo.Session) {
	if busy, why := presenceGate.reloading(s); busy {
		log.Printf("⏸️ [PRESENCE] Instantané reporté : %s", why)
		return
	}
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()

	totalOnline := 0
	totalIdle := 0
	totalDnd := 0
	totalOffline := 0

	// Unique people across every server (admin page): a member present on several servers counts once
	members := make(map[string]struct{})
	online := make(map[string]struct{})
	statusByUser := make(map[string]discordgo.Status)
	bots := make(map[int64]struct{}) // bots and apps present on the servers, flagged in users (website)
	botIDs := make(map[string]struct{})
	memberships, listedServers := 0, 0

	for _, g := range s.State.Guilds {
		guild, err := s.State.Guild(g.ID)
		if err != nil || guild == nil {
			continue
		}
		if len(guild.Members) > 0 {
			listedServers++
		}
		for _, m := range guild.Members {
			if m.User == nil {
				continue
			}
			if m.User.Bot {
				if id, err := strconv.ParseInt(m.User.ID, 10, 64); err == nil {
					bots[id] = struct{}{}
				}
				botIDs[m.User.ID] = struct{}{}
				continue
			}
			memberships++
			members[m.User.ID] = struct{}{}
		}
		for _, p := range guild.Presences {
			if p.User != nil && p.Status != discordgo.StatusOffline && p.Status != "" {
				online[p.User.ID] = struct{}{}
				statusByUser[p.User.ID] = p.Status // the same on every server
			}
		}
		online, idle, dnd := 0, 0, 0
		for _, p := range guild.Presences {
			switch p.Status {
			case discordgo.StatusOnline:
				online++
			case discordgo.StatusIdle:
				idle++
			case discordgo.StatusDoNotDisturb:
				dnd++
			}
		}

		memberCount := guild.MemberCount
		if memberCount < len(guild.Members) {
			memberCount = len(guild.Members)
		}
		offline := memberCount - (online + idle + dnd)
		if offline < 0 {
			offline = 0
		}

		// Only the global snapshot is stored: the website never reads per-server history, and one row
		// per server every 15 min filled presence_history with millions of rows.
		totalOnline += online
		totalIdle += idle
		totalDnd += dnd
		totalOffline += offline
	}

	if len(bots) > 0 {
		ids := make([]int64, 0, len(bots))
		for id := range bots {
			ids = append(ids, id)
		}
		if err := h.DB.MarkBots(ctx, ids); err != nil {
			log.Printf("⚠️ [BOTS] Repérage des bots impossible: %v", err)
		}
	}

	// The global history keeps the per-server sums above (a member of 3 servers counts 3 times, bots included),
	// as before v3.7.1. The unique people (home tile, admin) are counted below.
	// Connected accounts come from the presences: the member lists of the cache miss many of them (people who
	// came online after the start only arrive through their presence), so they are not required to be listed.
	people := knownAccounts(members, nil, statusByUser, botIDs)

	if len(s.State.Guilds) > 0 && !presenceGate.accept(totalOnline+totalIdle+totalDnd) {
		log.Printf("⚠️ [PRESENCE] Instantané écarté : chute brutale des connectés (%d), probablement des statuts pas encore revenus", totalOnline+totalIdle+totalDnd)
	} else if len(s.State.Guilds) > 0 {
		_ = h.DB.RecordPresenceHistory(ctx, nil, totalOnline, totalIdle, totalDnd, totalOffline)
		_ = h.DB.CleanOldPresenceHistory(ctx)
		_ = h.DB.CleanOldCommandEvents(ctx)
		log.Printf("📊 [PRESENCE] Instantané 48h enregistré (En ligne: %d, Absent: %d, DND: %d, Hors-ligne: %d)", totalOnline, totalIdle, totalDnd, totalOffline)
	}

	if len(people) > 0 {
		// People only (bots and apps left out), listed members and connected ones alike
		snapshot := database.MemberSnapshot{UniqueMembers: len(people), Memberships: memberships, Servers: listedServers}
		for id := range online {
			if _, bot := botIDs[id]; !bot {
				snapshot.UniqueOnline++
			}
		}
		if known, err := h.DB.KnownUserIDs(ctx); err == nil {
			for id := range people {
				if n, perr := strconv.ParseInt(id, 10, 64); perr == nil {
					if _, ok := known[n]; ok {
						snapshot.KnownMembers++
					}
				}
			}
		}
		if err := h.DB.RecordMemberSnapshot(ctx, snapshot); err != nil {
			log.Printf("⚠️ Membres uniques non enregistrés: %v", err)
		} else {
			log.Printf("👥 [MEMBRES] %d membres uniques (%d en ligne, %d déjà actifs) sur %d serveurs", snapshot.UniqueMembers, snapshot.UniqueOnline, snapshot.KnownMembers, snapshot.Servers)
		}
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

// reconcileSessions inspecte les salons réels de Discord et effectue une réconciliation bidirectionnelle
func (h *BotHandler) reconcileSessions(s *discordgo.Session) {
	if len(s.State.Guilds) == 0 {
		return
	}

	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Second)
	defer cancel()

	// 1. Scanner tous les salons réels de Discord et s'assurer que chaque membre en vocal a une session active
	realVoiceMembers := make(map[string]bool)
	for _, g := range s.State.Guilds {
		guild, err := s.State.Guild(g.ID)
		if err != nil || guild == nil {
			continue
		}
		serverID, _ := strconv.ParseInt(guild.ID, 10, 64)

		for _, vs := range guild.VoiceStates {
			if vs.ChannelID != "" {
				key := fmt.Sprintf("%s:%s", vs.GuildID, vs.UserID)
				realVoiceMembers[key] = true

				uID, _ := strconv.ParseInt(vs.UserID, 10, 64)
				chID, _ := strconv.ParseInt(vs.ChannelID, 10, 64)

				if ch, errCh := s.State.Channel(vs.ChannelID); errCh == nil {
					_ = h.DB.UpsertChannel(ctx, chID, serverID, ch.Name, "voice")
				}
				if vs.Member != nil && vs.Member.User != nil {
					_ = h.DB.UpsertUser(ctx, uID, vs.Member.User.Username, vs.Member.User.AvatarURL("1024"), vs.Member.User.Bot)
				}

				_ = h.DB.SyncVoiceSession(ctx, uID, serverID, chID, vs.SelfStream, vs.SelfVideo)
			}
		}
	}

	// 2. Vérifier les sessions actives en BDD et clôturer celles dont l'utilisateur n'est plus en vocal
	activeSessions, err := h.DB.GetActiveVoiceSessions(ctx)
	if err != nil {
		log.Printf("⚠️ Erreur récupération sessions actives pour réconciliation: %v", err)
		return
	}

	reconciledCount := 0
	for _, sess := range activeSessions {
		key := fmt.Sprintf("%d:%d", sess.ServerID, sess.UserID)
		if !realVoiceMembers[key] {
			// L'utilisateur n'est plus en vocal : on clôture à la date de son dernier heartbeat
			closeTime := time.Now()
			if sess.LastHeartbeat != nil {
				closeTime = *sess.LastHeartbeat
			}
			_ = h.DB.CloseOrphanSession(ctx, sess.SessionID, closeTime)
			reconciledCount++
		}
	}

	if reconciledCount > 0 {
		log.Printf("✅ Réconciliation : %d session(s) orpheline(s) clôturée(s) proprement.", reconciledCount)
	}
}
