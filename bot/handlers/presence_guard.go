package handlers

import (
	"sync"
	"time"

	"github.com/bwmarrin/discordgo"
)

// After a (re)connection, Discord sends each server again, then the member lists and their statuses in pieces.
// A presence snapshot taken during that reload counts the people whose status has not arrived yet as offline
// (and the servers not loaded yet as empty): the chart showed a cliff that was not real. presenceGuard holds the
// snapshots back until the reload is over, and drops a single snapshot that loses too many connected people at once.
const (
	presenceSettleDelay  = 2 * time.Minute  // no snapshot right after a READY
	presenceReloadMaxAge = 10 * time.Minute // a reload still running after this is ignored (never blocks forever)
	presenceDropRatio    = 0.7              // fewer than 70 % of the connected people of the last snapshot: suspicious
	presenceMaxSkips     = 2                // a real drop (server removed the bot) is recorded after 2 held snapshots
)

type presenceGuard struct {
	mu            sync.Mutex
	readyAt       time.Time
	pending       map[string]time.Time // servers whose member list (with statuses) was requested and is still arriving
	lastConnected int
	skipped       int
}

var presenceGate = &presenceGuard{pending: map[string]time.Time{}}

func (g *presenceGuard) onReady() {
	g.mu.Lock()
	defer g.mu.Unlock()
	g.readyAt = time.Now()
	g.pending = map[string]time.Time{}
}

func (g *presenceGuard) requested(guildID string) {
	g.mu.Lock()
	defer g.mu.Unlock()
	g.pending[guildID] = time.Now()
}

func (g *presenceGuard) loaded(guildID string) {
	g.mu.Lock()
	defer g.mu.Unlock()
	delete(g.pending, guildID)
}

// reloading tells whether the servers and their statuses are still arriving after a (re)connection.
func (g *presenceGuard) reloading(s *discordgo.Session) (bool, string) {
	g.mu.Lock()
	defer g.mu.Unlock()
	if !g.readyAt.IsZero() && time.Since(g.readyAt) < presenceSettleDelay {
		return true, "connexion toute récente"
	}
	recent := !g.readyAt.IsZero() && time.Since(g.readyAt) < presenceReloadMaxAge
	for id, at := range g.pending {
		if time.Since(at) < presenceReloadMaxAge {
			return true, "liste des membres en cours de chargement (serveur " + id + ")"
		}
	}
	if recent {
		for _, guild := range s.State.Guilds {
			if guild.Unavailable {
				return true, "serveur " + guild.ID + " pas encore chargé"
			}
		}
	}
	return false, ""
}

// accept decides whether a snapshot with this many connected people (online + idle + dnd) is recorded.
func (g *presenceGuard) accept(connected int) bool {
	g.mu.Lock()
	defer g.mu.Unlock()
	if g.lastConnected > 0 && float64(connected) < float64(g.lastConnected)*presenceDropRatio && g.skipped < presenceMaxSkips {
		g.skipped++
		return false
	}
	g.lastConnected = connected
	g.skipped = 0
	return true
}
