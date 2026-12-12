package handlers

// Voice sessions: joins and leaves, the 30-second heartbeat loop and the reconciliation with the real channels.

import (
	"context"
	"fmt"
	"log"
	"strconv"
	"time"

	"github.com/bwmarrin/discordgo"
)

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
