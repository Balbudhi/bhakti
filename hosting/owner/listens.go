package main

import (
	"net/http"
	"net/netip"
	"os"
	"path/filepath"
	"time"
)

// Songs played, counted anonymously. The contract is in docs/OWNER_INTAKE.md,
// "Songs played": a daily number without a song, place or identifier.
const (
	listenPath        = "/api/listen"
	listensFile       = "listens.json"
	maxNetworkListens = 1000
	maxDayListens     = 100000
)

// listenHistory holds every day since counting began and is never pruned. A day
// without an entry after the first one had no songs played.
type listenHistory struct {
	Version int            `json:"version"`
	Days    map[string]int `json:"days"`
}

// listenSummary covers one window, plus all time. Since is nil until a song counts.
type listenSummary struct {
	Listens      int     `json:"listens"`
	ListensTotal int     `json:"listensTotal"`
	ListensSince *string `json:"listensSince"`
}

// readListens treats a missing file as no songs yet; an unreadable one is an error.
func readListens(dir string) (*listenHistory, error) {
	var history listenHistory
	if e := readPrivate(dir, listensFile, maxVisitFile, &history); os.IsNotExist(e) {
		return &listenHistory{Version: 1, Days: map[string]int{}}, nil
	} else if e != nil {
		return nil, e
	}
	if history.Version != 1 || history.Days == nil {
		return nil, errVisitState
	}
	for day, count := range history.Days {
		if _, e := parseDay(day); e != nil || count < 1 || count > maxDayListens {
			return nil, errVisitState
		}
	}
	return &history, nil
}

func (h *listenHistory) summarize(from, to string) listenSummary {
	var out listenSummary
	for day, count := range h.Days {
		out.ListensTotal += count
		if day >= from && day <= to {
			out.Listens += count
		}
		if out.ListensSince == nil || day < *out.ListensSince {
			out.ListensSince = &day
		}
	}
	return out
}

// recordListen reports whether it added one song. As with visits, a limit is
// success without a count and the limiter is written first.
func recordListen(directory string, now time.Time, address netip.Addr) (bool, error) {
	dir := filepath.Join(directory, visitsDirectory)
	if e := os.Mkdir(dir, 0700); e != nil && !os.IsExist(e) {
		return false, e
	}
	unlock, e := lockDirectory(dir)
	if e != nil {
		return false, e
	}
	defer unlock()
	today := visitDay(now)
	limiter, e := openLimiter(dir, today)
	if e != nil {
		return false, e
	}
	history, e := readListens(dir)
	if e != nil {
		return false, e
	}
	key := networkKey(limiter.Salt, address)
	if limiter.Listens[key] >= maxNetworkListens || (limiter.Listens[key] == 0 && len(limiter.Listens) >= maxDayNetworks) || history.Days[today] >= maxDayListens {
		return false, nil
	}
	limiter.Listens[key]++
	if e = writePrivate(dir, limiterFile, limiter, nil); e != nil {
		return false, e
	}
	history.Days[today]++
	return true, writePrivate(dir, listensFile, history, nil)
}

// Both counters accept only an empty object and return no client state.
func (s *Service) count(w http.ResponseWriter, r *http.Request, record func(string, time.Time, netip.Addr) (bool, error)) error {
	if r.Method != "POST" {
		return errInvalid
	}
	if e := decodeLimited(r, "text/plain", maxVisitBody, &struct{}{}); e != nil {
		return e
	}
	counted := false
	if !automated(r) {
		address, e := senderAddress(r)
		if e != nil {
			return e
		}
		if counted, e = record(s.Directory, s.now(), address); e != nil {
			return e
		}
	}
	w.Header().Set("Access-Control-Allow-Origin", publicOrigin)
	jsonResponse(w, http.StatusOK, map[string]bool{"counted": counted})
	return nil
}
