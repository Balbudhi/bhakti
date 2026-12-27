package main

import (
	"fmt"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
)

// Partitions: origin/method/type/body/automation; repeat plays by one listener;
// window edges, uncounted days, quiet days and all time beyond visitor retention;
// per-network and daily limits; corrupt storage; concurrency with visits.
func (b *browser) listen(remote string) map[string]any {
	b.t.Helper()
	return decode(b.t, b.anonymous("/api/listen", remote, "{}", nil), 200)
}

func TestListenBoundariesNeverCountRejectedRequests(t *testing.T) {
	b, _ := visitorFixture(t)
	for name, change := range map[string]func(map[string]string){
		"owner origin": func(h map[string]string) { h["Origin"] = testOrigin },
		"no origin":    func(h map[string]string) { delete(h, "Origin") },
		"get":          func(h map[string]string) { h["method"] = "GET" },
		"json":         func(h map[string]string) { h["Content-Type"] = "application/json" },
	} {
		w := b.anonymous("/api/listen", "192.0.2.1", "{}", func(_ *httptest.ResponseRecorder, h map[string]string) { change(h) })
		if w.Code == 200 || w.Header().Get("Access-Control-Allow-Origin") != "" {
			t.Fatalf("%s: %d", name, w.Code)
		}
	}
	for _, body := range []string{"", "[]", `{"song":"x"}`, "{}{}", "{" + strings.Repeat(" ", maxVisitBody) + "}"} {
		if w := b.anonymous("/api/listen", "192.0.2.1", body, nil); w.Code != 400 {
			t.Fatalf("%q: %d", body, w.Code)
		}
	}
	for _, agent := range []string{"", "Googlebot/2.1", "Bhakti-owner-deployment/1"} {
		w := b.anonymous("/api/listen", "192.0.2.1", "{}", func(_ *httptest.ResponseRecorder, h map[string]string) { h["User-Agent"] = agent })
		if got := decode(t, w, 200); got["counted"] != false {
			t.Fatalf("%q counted", agent)
		}
	}
	if s := b.summary(400); s.ListensTotal != 0 || s.ListensSince != nil {
		t.Fatalf("%+v", s.listenSummary)
	}
	w := b.anonymous("/api/listen", "192.0.2.1", "{}", nil)
	if got := decode(t, w, 200); got["counted"] != true || w.Header().Get("Access-Control-Allow-Origin") != testPublicOrigin || w.Header().Get("Set-Cookie") != "" {
		t.Fatalf("%v %v", got, w.Header())
	}
}

func TestListensInEveryWindow(t *testing.T) {
	b, now := visitorFixture(t)
	start := *now
	// Read directly: the owner's sign-in expires long before these windows do.
	summary := func(days int) *visitSummary {
		out, e := summarizeVisits(b.service.Directory, *now, days)
		if e != nil {
			t.Fatal(e)
		}
		return out
	}
	// A visitor before any song: that day was not counted, which is not zero.
	decode(t, b.visit("192.0.2.1", "{}", nil), 200)
	if s := summary(7); s.Listens != 0 || s.ListensSince != nil || s.Daily[0].Listens != nil {
		t.Fatalf("%+v", s)
	}
	// Day 1: one listener plays three songs. Day 2: none. Day 3: two songs.
	*now = start.AddDate(0, 0, 1)
	first := visitDay(*now)
	for i := 0; i < 3; i++ {
		b.listen("192.0.2.1")
	}
	*now = start.AddDate(0, 0, 3)
	b.listen("192.0.2.1")
	b.listen("192.0.2.2")
	s := summary(7)
	if s.Listens != 5 || s.ListensTotal != 5 || s.ListensSince == nil || *s.ListensSince != first || len(s.Daily) != 4 {
		t.Fatalf("%+v", s)
	}
	if s.Daily[0].Listens != nil || *s.Daily[1].Listens != 3 || *s.Daily[2].Listens != 0 || *s.Daily[3].Listens != 2 {
		t.Fatalf("%+v", s.Daily)
	}
	// Day 1 is the last day of a seven-day window ending on day 7, and leaves on day 8.
	*now = start.AddDate(0, 0, 7)
	if s = summary(7); s.Listens != 5 {
		t.Fatalf("inclusive edge %d", s.Listens)
	}
	*now = start.AddDate(0, 0, 8)
	if s = summary(7); s.Listens != 2 || s.ListensTotal != 5 {
		t.Fatalf("%+v", s.listenSummary)
	}
	// Visitor days expire after 400 days; the all-time number does not.
	*now = start.AddDate(0, 0, 500)
	b.listen("192.0.2.1")
	if s = summary(400); s.Listens != 1 || s.ListensTotal != 6 || *s.ListensSince != first {
		t.Fatalf("%+v", s.listenSummary)
	}
	if _, e := os.Stat(filepath.Join(b.service.Directory, visitsDirectory, visitDay(start)+".json")); !os.IsNotExist(e) {
		t.Fatal("old visitor day retained")
	}
}

func TestListenLimitsAndCorruptStorage(t *testing.T) {
	b, now := visitorFixture(t)
	b.listen("192.0.2.7")
	dir := filepath.Join(b.service.Directory, visitsDirectory)
	today := visitDay(*now)
	limiter, e := openLimiter(dir, today)
	if e != nil {
		t.Fatal(e)
	}
	for key := range limiter.Listens {
		limiter.Listens[key] = maxNetworkListens - 1
	}
	if e = writePrivate(dir, limiterFile, limiter, nil); e != nil {
		t.Fatal(e)
	}
	if b.listen("192.0.2.7")["counted"] != true || b.listen("192.0.2.7")["counted"] != false || b.listen("192.0.2.8")["counted"] != true {
		t.Fatal("network limit")
	}
	// Songs and visits have separate allowances.
	if got := decode(t, b.visit("192.0.2.7", "{}", nil), 200); got["counted"] != true {
		t.Fatalf("songs used up the visit allowance: %v", got)
	}
	if e = writePrivate(dir, listensFile, listenHistory{1, map[string]int{today: maxDayListens}}, nil); e != nil {
		t.Fatal(e)
	}
	if b.listen("192.0.2.9")["counted"] != false || b.summary(7).Listens != maxDayListens {
		t.Fatal("daily limit")
	}
	*now = now.AddDate(0, 0, 1)
	if b.listen("192.0.2.7")["counted"] != true {
		t.Fatal("limits did not reset")
	}
	for _, corrupt := range []string{"{", "null", `{"version":2,"days":{}}`, `{"version":1,"days":{"x":1}}`, `{"version":1,"days":{"2026-01-01":0}}`} {
		path := filepath.Join(dir, listensFile)
		if e = os.WriteFile(path, []byte(corrupt), 0600); e != nil {
			t.Fatal(e)
		}
		if w := b.anonymous("/api/listen", "192.0.2.9", "{}", nil); w.Code != 503 {
			t.Fatalf("%s: listen %d", corrupt, w.Code)
		}
		if w := b.request("GET", "/api/visitors?days=7", nil); w.Code != 503 {
			t.Fatalf("%s: summary %d", corrupt, w.Code)
		}
		if after, _ := os.ReadFile(path); string(after) != corrupt {
			t.Fatal("unreadable history was overwritten")
		}
	}
}

func TestConcurrentListensAndVisitsAllCount(t *testing.T) {
	b, _ := visitorFixture(t)
	var wait sync.WaitGroup
	for i := 0; i < 20; i++ {
		for _, path := range []string{"/api/listen", "/api/visit"} {
			wait.Add(1)
			go func() {
				defer wait.Done()
				if w := b.anonymous(path, fmt.Sprintf("192.0.2.%d", i+1), "{}", nil); w.Code != 200 {
					t.Errorf("HTTP %d", w.Code)
				}
			}()
		}
	}
	wait.Wait()
	if s := b.summary(7); s.Listens != 20 || s.Visitors != 20 {
		t.Fatalf("%d songs, %d visitors", s.Listens, s.Visitors)
	}
}
