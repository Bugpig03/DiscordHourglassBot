package handlers

import (
	"testing"
	"time"

	"github.com/bwmarrin/discordgo"
)

func TestPresenceGuardAccept(t *testing.T) {
	g := &presenceGuard{pending: map[string]time.Time{}}
	steps := []struct {
		connected int
		want      bool
	}{
		{800, true},  // first snapshot
		{760, true},  // normal variation
		{400, false}, // sudden drop: held
		{410, false}, // still low: held a second time
		{405, true},  // still low after 2 held snapshots: a real drop, recorded
		{420, true},
	}
	for i, st := range steps {
		if got := g.accept(st.connected); got != st.want {
			t.Fatalf("step %d (%d connected): accept = %v, want %v", i, st.connected, got, st.want)
		}
	}
}

func TestPresenceGuardReloading(t *testing.T) {
	s := &discordgo.Session{State: discordgo.NewState()}
	g := &presenceGuard{pending: map[string]time.Time{}}
	if busy, _ := g.reloading(s); busy {
		t.Fatal("no READY yet: not reloading")
	}
	g.onReady()
	if busy, _ := g.reloading(s); !busy {
		t.Fatal("right after READY: reloading")
	}
	g.readyAt = time.Now().Add(-3 * time.Minute)
	g.requested("1")
	if busy, _ := g.reloading(s); !busy {
		t.Fatal("member list still arriving: reloading")
	}
	g.loaded("1")
	if busy, _ := g.reloading(s); busy {
		t.Fatal("everything loaded: not reloading")
	}
	g.requested("2")
	g.pending["2"] = time.Now().Add(-presenceReloadMaxAge - time.Minute)
	if busy, _ := g.reloading(s); busy {
		t.Fatal("a reload older than the limit must not block the snapshots")
	}
}
