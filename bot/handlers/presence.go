package handlers

// Presence: live statuses, the per-server online counts and the 15-minute snapshots of the charts.

import (
	"context"
	"log"
	"strconv"
	"time"

	"hourglass-bot/database"

	"github.com/bwmarrin/discordgo"
)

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
