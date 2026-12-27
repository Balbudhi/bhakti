package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

const testPublicOrigin = "https://bhakti.eeshan.xyz"
const phoneAgent = "Mozilla/5.0 (iPhone; CPU iPhone OS 26_1 like Mac OS X) AppleWebKit/605.1.15 Version/26.1 Mobile Safari/604.1"

func (b *browser) visit(remote, body string, change func(*httptest.ResponseRecorder, map[string]string)) *httptest.ResponseRecorder {
	return b.anonymous("/api/visit", remote, body, change)
}
func (b *browser) anonymous(path, remote, body string, change func(*httptest.ResponseRecorder, map[string]string)) *httptest.ResponseRecorder {
	headers := map[string]string{"Origin": testPublicOrigin, "Content-Type": "text/plain;charset=UTF-8", "User-Agent": phoneAgent}
	method := "POST"
	if change != nil {
		change(nil, headers)
		if headers["method"] != "" {
			method = headers["method"]
			delete(headers, "method")
		}
	}
	r := httptest.NewRequest(method, testOrigin+path, bytes.NewReader([]byte(body)))
	for k, v := range headers {
		r.Header.Set(k, v)
	}
	r.RemoteAddr = remote + ":0"
	w := httptest.NewRecorder()
	b.service.ServeHTTP(w, r)
	return w
}
func (b *browser) summary(days int) visitSummary {
	b.t.Helper()
	w := b.request("GET", fmt.Sprintf("/api/visitors?days=%d", days), nil)
	if w.Code != 200 {
		b.t.Fatalf("summary HTTP %d: %s", w.Code, w.Body.String())
	}
	var out visitSummary
	if e := json.Unmarshal(w.Body.Bytes(), &out); e != nil {
		b.t.Fatal(e)
	}
	return out
}
func visitorFixture(t *testing.T) (*browser, *time.Time) {
	b, code, now := fixture(t)
	b.enroll(code)
	return b, now
}
func (b *browser) leaveLegacyDatabase() {
	data, e := os.ReadFile("testdata/GeoIP2-City-Test.mmdb")
	if e != nil {
		b.t.Fatal(e)
	}
	if e = os.WriteFile(filepath.Join(b.service.Directory, "geo.mmdb"), data, 0600); e != nil {
		b.t.Fatal(e)
	}
}

func TestVisitBoundariesNeverCountRejectedRequests(t *testing.T) {
	b, _ := visitorFixture(t)
	for name, change := range map[string]func(map[string]string){
		"owner origin": func(h map[string]string) { h["Origin"] = testOrigin },
		"no origin":    func(h map[string]string) { delete(h, "Origin") },
		"lookalike":    func(h map[string]string) { h["Origin"] = testPublicOrigin + ".example" },
		"json type":    func(h map[string]string) { h["Content-Type"] = "application/json" },
		"forwarded":    func(h map[string]string) { h["X-Forwarded-For"] = "214.0.1.1" },
		"get":          func(h map[string]string) { h["method"] = "GET" },
		"preflight":    func(h map[string]string) { h["method"] = "OPTIONS" },
	} {
		w := b.visit("214.0.1.1", "{}", func(_ *httptest.ResponseRecorder, h map[string]string) { change(h) })
		if w.Code < 400 || w.Header().Get("Access-Control-Allow-Origin") != "" {
			t.Fatalf("%s: HTTP %d %v", name, w.Code, w.Header())
		}
	}
	for _, body := range []string{"", `{"last":"2026-10-20"}`, "null{}", `{"last":"2026-13-01"}`, `{"last":"yesterday"}`, `{"last":1}`, `{"id":"tracker"}`, `{} {}`, `{"last":"` + strings.Repeat("2", 300) + `"}`} {
		if w := b.visit("214.0.1.1", body, nil); w.Code != 400 {
			t.Fatalf("body %.30q: HTTP %d", body, w.Code)
		}
	}
	if got := b.summary(7); got.Visitors != 0 || got.Since != nil || len(got.Daily) != 0 {
		t.Fatalf("rejected requests were counted: %+v", got)
	}
	// The public origin may not reach any owner endpoint.
	r := httptest.NewRequest("POST", testOrigin+"/api/requests", strings.NewReader("{}"))
	r.Header.Set("Origin", testPublicOrigin)
	r.Header.Set("Content-Type", "application/json")
	r.Header.Set("X-CSRF-Token", b.csrf)
	for _, c := range b.cookies {
		r.AddCookie(c)
	}
	w := httptest.NewRecorder()
	b.service.ServeHTTP(w, r)
	if w.Code != 403 || w.Header().Get("Access-Control-Allow-Origin") != "" {
		t.Fatalf("public origin reached the inbox: %d", w.Code)
	}
}

func TestVisibleLoadsCountSeparatelyAcrossLibraryMidnight(t *testing.T) {
	b, now := visitorFixture(t)
	// 03:30 UTC on 1 November is still 31 October in New York, whose clocks go
	// back during 1 November, making that day 25 hours long.
	*now = time.Date(2026, 11, 1, 3, 30, 0, 0, time.UTC)
	w := b.visit("192.0.2.1", "{}", nil)
	got := decode(t, w, 200)
	if len(got) != 1 || got["counted"] != true {
		t.Fatalf("receipt %v", got)
	}
	if w.Header().Get("Access-Control-Allow-Origin") != testPublicOrigin || w.Header().Get("Access-Control-Allow-Credentials") != "" || w.Header().Get("Set-Cookie") != "" {
		t.Fatalf("headers %v", w.Header())
	}
	*now = time.Date(2026, 11, 1, 4, 0, 0, 0, time.UTC)
	for i := 0; i < 2; i++ {
		decode(t, b.visit("192.0.2.1", "{}", nil), 200)
	}
	if s := b.summary(7); s.Visitors != 3 || len(s.Daily) != 2 || s.Daily[0].Day != "2026-10-31" || s.Daily[0].Visitors != 1 || s.Daily[1].Visitors != 2 {
		t.Fatalf("counts across midnight: %+v", s)
	}
}

func TestNewVisitsNeverAcquirePlaces(t *testing.T) {
	b, now := visitorFixture(t)
	b.leaveLegacyDatabase()
	// The old reader resolves these addresses to Melbourne, Singapore and Japan.
	for _, address := range []string{"214.0.1.1", "214.0.0.9", "[2001:218::1]", "127.0.0.1"} {
		decode(t, b.visit(address, "{}", nil), 200)
	}
	decode(t, b.visit("192.0.2.5", "{}", nil), 200)
	summary := b.summary(7)
	if summary.Visitors != 5 {
		t.Fatalf("unexpected location in new counts: %+v", summary)
	}
	stored, e := readDay(filepath.Join(b.service.Directory, visitsDirectory), visitDay(*now))
	if e != nil || len(stored.Places) != 1 || stored.Places[0].place != (place{}) || stored.Places[0].Gaps[0] != 5 || len(stored.Places[0].Gaps) != 1 {
		t.Fatalf("unexpected visitor storage: %+v, %v", stored, e)
	}
	// No address, agent or previous-day value reaches storage.
	filepath.Walk(filepath.Join(b.service.Directory, visitsDirectory), func(path string, info os.FileInfo, e error) error {
		if e != nil {
			t.Fatal(e)
		}
		if info.Mode().Perm()&0077 != 0 {
			t.Fatalf("%s is not private", path)
		}
		if !info.IsDir() {
			data, err := os.ReadFile(path)
			if err != nil {
				t.Fatal(err)
			}
			for _, secret := range []string{"214.0", "2001:218", "127.0.0", "192.0.2.5", "iPhone", "Mozilla", "2026-09-27"} {
				if bytes.Contains(data, []byte(secret)) {
					t.Fatalf("%s retains %s", path, secret)
				}
			}
		}
		return nil
	})
}

// The previous service could already have written part of today's file before
// activation. Use the old JSON directly so changes to the writer cannot mask
// incompatibility. The counts below describe three earlier devices and one new one.
func TestLegacyPlacesSurviveOnlyTheirRetentionWindow(t *testing.T) {
	b, now := visitorFixture(t)
	*now = now.AddDate(0, 0, -400)
	day := visitDay(*now)
	b.leaveLegacyDatabase()
	dir := filepath.Join(b.service.Directory, visitsDirectory)
	if e := os.Mkdir(dir, 0700); e != nil {
		t.Fatal(e)
	}
	path := filepath.Join(dir, day+".json")
	legacy := `{"version":1,"day":"` + day + `","places":[
 {"country":"AU","region":"Victoria","city":"Melbourne","lat":-37.8,"lon":145,"gaps":{"0":2}},
 {"country":"JP","region":"","city":"","lat":35.7,"lon":139.8,"gaps":{"0":1}}]}`
	if e := os.WriteFile(path, []byte(legacy), 0600); e != nil {
		t.Fatal(e)
	}
	decode(t, b.visit("214.0.1.1", "{}", nil), 200)
	*now = now.AddDate(0, 0, 1)
	decode(t, b.visit("214.0.0.9", "{}", nil), 200)
	summary := b.summary(7)
	raw := b.request("GET", "/api/visitors?days=400", nil).Body.String()
	if summary.Visitors != 5 || strings.Contains(raw, "Melbourne") || strings.Contains(raw, "places") || strings.Contains(raw, "firstTime") {
		t.Fatalf("mixed history: %+v", summary)
	}
	*now = now.AddDate(0, 0, 398)
	decode(t, b.visit("214.0.1.2", "{}", nil), 200)
	if s := b.summary(400); s.Visitors != 6 {
		t.Fatalf("day 400: %+v", s)
	}
	*now = now.AddDate(0, 0, 1)
	decode(t, b.visit("214.0.1.3", "{}", nil), 200)
	// Only the three newer visits remain.
	if s := b.summary(400); s.Visitors != 3 {
		t.Fatalf("day 401: %+v", s)
	}
	if _, e := os.Stat(path); !os.IsNotExist(e) {
		t.Fatal("expired location file remains")
	}
}

func TestVisitLimitsAcknowledgeWithoutCounting(t *testing.T) {
	b, now := visitorFixture(t)
	for i := 0; i < maxNetworkVisits+5; i++ {
		decode(t, b.visit("192.0.2.7", "{}", nil), 200)
	}
	// One IPv6 subscriber controls a whole /64 and must not evade the limit.
	for i := 0; i < maxNetworkVisits+5; i++ {
		decode(t, b.visit(fmt.Sprintf("[2001:db8::%x]", i+1), "{}", nil), 200)
	}
	decode(t, b.visit("[2001:db8:0:1::1]", "{}", nil), 200)
	if s := b.summary(7); s.Visitors != 2*maxNetworkVisits+1 {
		t.Fatalf("network limit counted %d", s.Visitors)
	}
	if got := decode(t, b.visit("192.0.2.7", "{}", nil), 200); len(got) != 1 || got["counted"] != false {
		t.Fatalf("refused visit: %v", got)
	}
	var limiter visitLimiter
	if e := readPrivate(filepath.Join(b.service.Directory, visitsDirectory), limiterFile, maxVisitFile, &limiter); e != nil {
		t.Fatal(e)
	}
	for key := range limiter.Networks {
		if len(key) != 4 { // 16 bits: many addresses share each bucket.
			t.Fatalf("limiter key %q identifies a network", key)
		}
	}
	*now = now.AddDate(0, 0, 1)
	decode(t, b.visit("192.0.2.7", `{}`, nil), 200)
	if s := b.summary(7); s.Daily[1].Visitors != 1 {
		t.Fatalf("limit did not reset: %+v", s.Daily)
	}
	dir := filepath.Join(b.service.Directory, visitsDirectory)
	today := visitDay(*now)
	full := dayVisits{Version: 1, Day: today, Places: []placeVisits{{Gaps: map[int]int{0: maxDayVisits}}}}
	if e := writePrivate(dir, today+".json", full, nil); e != nil {
		t.Fatal(e)
	}
	decode(t, b.visit("192.0.2.8", "{}", nil), 200)
	if s := b.summary(7); s.Daily[1].Visitors != maxDayVisits {
		t.Fatalf("daily limit exceeded: %d", s.Daily[1].Visitors)
	}
	// A full legacy place table still accepts counts in one unlocated row.
	crowded := dayVisits{Version: 1, Day: today}
	const fullLegacyTable = 2300
	for i := 0; i < fullLegacyTable; i++ {
		crowded.Places = append(crowded.Places, placeVisits{place: place{Country: "US", City: fmt.Sprint(i), Lat: 1, Lon: 1}, Gaps: map[int]int{0: 1}})
	}
	if e := writePrivate(dir, today+".json", crowded, nil); e != nil {
		t.Fatal(e)
	}
	b.leaveLegacyDatabase()
	decode(t, b.visit("214.0.1.1", "{}", nil), 200)
	decode(t, b.visit("214.0.1.2", "{}", nil), 200)
	var stored dayVisits
	if e := readPrivate(dir, today+".json", maxVisitFile, &stored); e != nil {
		t.Fatal(e)
	}
	last := stored.Places[len(stored.Places)-1]
	if len(stored.Places) != fullLegacyTable+1 || last.place != (place{}) || last.Gaps[0] != 2 {
		t.Fatalf("overfull place %+v", last)
	}
}

func TestVisitRetentionAndCorruptStorage(t *testing.T) {
	b, now := visitorFixture(t)
	*now = now.AddDate(0, 0, -450) // Stay inside the enrolled session's lifetime.
	decode(t, b.visit("192.0.2.1", "{}", nil), 200)
	dir := filepath.Join(b.service.Directory, visitsDirectory)
	first := filepath.Join(dir, visitDay(*now)+".json")
	note := filepath.Join(dir, "unrelated.json")
	if e := os.WriteFile(note, []byte("keep"), 0600); e != nil {
		t.Fatal(e)
	}
	*now = now.AddDate(0, 0, retainedDays-1)
	decode(t, b.visit("192.0.2.1", "{}", nil), 200)
	if _, e := os.Stat(first); e != nil {
		t.Fatal("oldest retained day removed early")
	}
	*now = now.AddDate(0, 0, 1)
	decode(t, b.visit("192.0.2.1", "{}", nil), 200)
	if _, e := os.Stat(first); !os.IsNotExist(e) {
		t.Fatal("expired day retained")
	}
	if _, e := os.Stat(note); e != nil {
		t.Fatal("unrelated file removed")
	}
	// The address-derived limiter does not outlive its day once the owner looks.
	limiter := filepath.Join(dir, limiterFile)
	b.summary(7)
	if _, e := os.Stat(limiter); e != nil {
		t.Fatal("current limiter removed")
	}
	// A killed write must not strand private data past the next day or owner read.
	stranded := filepath.Join(dir, ".state-killed")
	if e := os.WriteFile(stranded, []byte("salt"), 0600); e != nil {
		t.Fatal(e)
	}
	b.summary(7)
	if _, e := os.Stat(stranded); !os.IsNotExist(e) {
		t.Fatal("stranded write survived an owner read")
	}
	os.WriteFile(stranded, []byte("salt"), 0600)
	*now = now.AddDate(0, 0, 1)
	decode(t, b.visit("192.0.2.1", `{}`, nil), 200)
	if _, e := os.Stat(stranded); !os.IsNotExist(e) {
		t.Fatal("stranded write survived a new day")
	}
	*now = now.AddDate(0, 0, 1)
	b.summary(7)
	if _, e := os.Stat(limiter); !os.IsNotExist(e) {
		t.Fatal("stale limiter retained")
	}
	damaged := filepath.Join(dir, visitDay(*now)+".json")
	for _, content := range []string{"{", `{"version":2}`, `{"version":1,"day":"2001-01-01","places":[]}`, `{"version":1,"day":"` + visitDay(*now) + `","places":[{"country":"","region":"","city":"","lat":0,"lon":0,"gaps":{"0":-5}}]}`, `{"version":1,"day":"` + visitDay(*now) + `","places":[{"country":"","region":"","city":"","lat":0,"lon":0,"gaps":null}]}`} {
		if e := os.WriteFile(damaged, []byte(content), 0600); e != nil {
			t.Fatal(e)
		}
		if w := b.visit("192.0.2.1", "{}", nil); w.Code != 503 {
			t.Fatalf("visit over damaged day: %d", w.Code)
		}
		if w := b.request("GET", "/api/visitors?days=7", nil); w.Code != 503 {
			t.Fatalf("summary over damaged day: %d", w.Code)
		}
		if data, _ := os.ReadFile(damaged); string(data) != content {
			t.Fatal("damaged day overwritten")
		}
	}
	// Visitor damage must not affect the private inbox.
	decode(t, b.request("GET", "/api/requests", nil), 200)
}

func TestVisitorSummaryRequiresOwner(t *testing.T) {
	b, _ := visitorFixture(t)
	for _, query := range []string{"", "?days=0", "?days=8", "?days=07", "?days=-7", "?days=7&days=30", "?days=999999"} {
		if w := b.request("GET", "/api/visitors"+query, nil); w.Code != 400 {
			t.Fatalf("%q: %d", query, w.Code)
		}
	}
	if w := b.request("POST", "/api/visitors?days=7", map[string]any{}); w.Code != 400 {
		t.Fatal(w.Code)
	}
	if s := b.summary(7); s.Since != nil || s.Visitors != 0 {
		t.Fatalf("%+v", s)
	}
	if w := b.request("GET", "/api/visitors?days=7", nil); !strings.Contains(w.Body.String(), `"daily":[]`) || strings.Contains(w.Body.String(), `"places"`) || !strings.Contains(w.Body.String(), `"since":null`) {
		t.Fatal(w.Body.String())
	}
	if _, e := os.Stat(filepath.Join(b.service.Directory, visitsDirectory)); !os.IsNotExist(e) {
		t.Fatal("reading created visitor storage")
	}
	signedOut := &browser{t: t, service: b.service}
	if w := signedOut.request("GET", "/api/visitors?days=7", nil); w.Code != 401 || strings.Contains(w.Body.String(), "places") {
		t.Fatal(w.Code)
	}
}

func TestConcurrentVisitsAllCountAndLeaveStateAlone(t *testing.T) {
	b, _ := visitorFixture(t)
	path := filepath.Join(b.service.Directory, "state.json")
	before, e := os.ReadFile(path)
	if e != nil {
		t.Fatal(e)
	}
	var wait sync.WaitGroup
	for i := 0; i < 25; i++ {
		wait.Add(1)
		go func() {
			defer wait.Done()
			if w := b.visit(fmt.Sprintf("192.0.2.%d", i+1), "{}", nil); w.Code != 200 {
				t.Errorf("HTTP %d", w.Code)
			}
		}()
	}
	wait.Wait()
	if s := b.summary(7); s.Visitors != 25 {
		t.Fatalf("counted %d", s.Visitors)
	}
	if after, _ := os.ReadFile(path); !bytes.Equal(before, after) {
		t.Fatal("anonymous traffic rewrote owner state")
	}
}
