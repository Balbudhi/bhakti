package main

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"testing"
	"time"
)

// web answers each address from a table; an absent address does not answer at all.
type web map[string]struct {
	code   int
	body   string
	moveTo string
}

func (w web) RoundTrip(r *http.Request) (*http.Response, error) {
	page, ok := w[strings.TrimPrefix(r.URL.String(), "https://")]
	if !ok {
		return nil, errors.New("no such host")
	}
	header := http.Header{}
	if page.moveTo != "" {
		header.Set("Location", page.moveTo)
	}
	return &http.Response{StatusCode: page.code, Header: header, Body: io.NopCloser(strings.NewReader(page.body)), Request: r}, nil
}

const projectList = "api.github.com/users/Balbudhi/repos?per_page=100"

var siteTestTime = time.Date(2026, 12, 30, 12, 0, 0, 0, time.UTC)

// sample is a hosting account with one domain, one subdomain, one address kept
// elsewhere and one unlinked folder, in the hosting panel's own answer format.
func sample(t *testing.T) (siteSources, web) {
	t.Helper()
	root := t.TempDir()
	for _, name := range []string{"unlinked/index.html", "sub/index.html", "empty/notes.txt"} {
		if e := os.MkdirAll(filepath.Join(root, filepath.Dir(name)), 0700); e != nil {
			t.Fatal(e)
		}
		if e := os.WriteFile(filepath.Join(root, name), nil, 0600); e != nil {
			t.Fatal(e)
		}
	}
	record := func(kind, name string) map[string]string {
		return map[string]string{"type": "record", "record_type": kind, "dname_b64": base64.StdEncoding.EncodeToString([]byte(name))}
	}
	answers := map[string]any{
		"DomainInfo domains_data": map[string]any{
			"main_domain": map[string]string{"domain": "main.test", "documentroot": root},
			"sub_domains": []any{map[string]string{"domain": "sub.main.test", "documentroot": filepath.Join(root, "sub"),
				"serveralias": "www.sub.main.test second.main.test", "servername": "third.main.test"}},
			"addon_domains": []any{}, "parked_domains": []any{},
		},
		"DNS parse_zone zone=main.test": []any{record("A", "main.test."), record("CNAME", "elsewhere"), record("A", "webmail.sub"), record("A", "second"), record("A", "third"),
			record("MX", "main.test."), record("CNAME", "_check"), map[string]string{"type": "comment"}},
	}
	pages := web{
		"main.test": {code: 403}, "main.test/unlinked/": {code: 200, body: "<title>Left\n behind</title>"},
		"sub.main.test": {code: 200, body: `<input type="password">`}, "elsewhere.main.test": {code: 200, body: "<title>Elsewhere</title>"},
		projectList: {code: 200, body: `[{"name":"shown"}]`},
	}
	return siteSources{func(_ context.Context, module, function string, arguments ...string) ([]byte, error) {
		data, ok := answers[strings.Join(append([]string{module, function}, arguments...), " ")]
		if !ok {
			return nil, errors.New("unexpected panel call")
		}
		return json.Marshal(map[string]any{"result": map[string]any{"status": 1, "data": data}})
	}, pages}, pages
}
func states(report *siteReport) map[string]string {
	out := map[string]string{}
	for _, site := range report.Sites {
		out[site.Name] = site.State
	}
	return out
}
func expectStates(t *testing.T, got, want map[string]string) {
	t.Helper()
	if string(jsonBytes(t, got)) != string(jsonBytes(t, want)) {
		t.Fatalf("got %v\nwant %v", got, want)
	}
}

func TestSitesAreFoundWithoutBeingRecorded(t *testing.T) {
	sources, _ := sample(t)
	report := sources.check(t.Context(), nil, siteTestTime)
	expectStates(t, states(report), map[string]string{"main.test": "closed", "main.test/unlinked/": "open", "sub.main.test": "signin",
		"elsewhere.main.test": "open", "github.com/Balbudhi/shown": "open"})
	if len(report.Problems) != 0 {
		t.Fatal(report.Problems)
	}
	if i := slices.IndexFunc(report.Sites, func(s siteResult) bool { return s.Name == "main.test/unlinked/" }); report.Sites[i].Title != "Left behind" {
		t.Fatal(report.Sites[i])
	}
}

func TestPrivateProjectPublishingAWebsiteIsReported(t *testing.T) {
	sources, pages := sample(t)
	pages["balbudhi.github.io/leaky/"] = web{"": {code: 200, body: "<title>Notes</title>"}}[""]
	pages["balbudhi.github.io/named/"] = web{"": {code: 301, moveTo: "https://elsewhere.main.test"}}[""]
	got := states(sources.check(t.Context(), []string{"github.com/Balbudhi/leaky", "github.com/Balbudhi/named", "away.test"}, siteTestTime))
	if got["github.com/Balbudhi/leaky"] != "closed" || got["balbudhi.github.io/leaky/"] != "open" {
		t.Fatal("a public website of a private project was missed", got)
	}
	if _, listed := got["balbudhi.github.io/named/"]; listed || got["away.test"] != "broken" {
		t.Fatal(got)
	}
}

// Silence from a source must never read as privacy.
func TestUnansweredSourcesAreNamed(t *testing.T) {
	sources, pages := sample(t)
	pages[projectList] = web{"": {code: 403, body: "{}"}}[""]
	report := sources.check(t.Context(), []string{"github.com/Balbudhi/mine"}, siteTestTime)
	if states(report)["github.com/Balbudhi/mine"] != "unknown" || len(report.Problems) != 1 {
		t.Fatal(report)
	}
	sources.panel = func(context.Context, string, string, ...string) ([]byte, error) {
		return []byte(`{"result":{"status":0}}`), nil
	}
	if report = sources.check(t.Context(), nil, siteTestTime); len(report.Problems) != 2 {
		t.Fatal(report)
	}
}

func TestSiteAnswers(t *testing.T) {
	sources, pages := sample(t)
	for want, page := range map[string]web{
		"open": {"": {code: 200}}, "signin": {"": {code: 401}}, "closed": {"": {code: 410}}, "broken": {"": {code: 500}},
	} {
		pages["one.test"] = page[""]
		if got, _ := sources.visit(t.Context(), "one.test"); got.State != want {
			t.Fatal(got, want)
		}
	}
	pages["one.test"] = web{"": {code: 302, moveTo: "https://team.cloudflareaccess.com/login"}}[""]
	pages["team.cloudflareaccess.com/login"] = web{"": {code: 200}}[""]
	if got, _ := sources.visit(t.Context(), "one.test"); got.State != "signin" {
		t.Fatal(got)
	}
}

func TestSitesArePrivateAndRememberDecisions(t *testing.T) {
	b, code, _ := fixture(t)
	sources, _ := sample(t)
	b.service.sources = &sources
	for _, call := range [][2]string{{"GET", "/api/sites"}, {"POST", "/api/sites/check"}, {"POST", "/api/sites/decide"}} {
		decode(t, b.request(call[0], call[1], nil), 401)
	}
	b.enroll(code)
	if got := decode(t, b.request("GET", "/api/sites", nil), 200); got["report"] != nil {
		t.Fatal(got)
	}
	decision := map[string]string{"name": "main.test/unlinked/", "intent": "private"}
	decode(t, b.request("POST", "/api/sites/decide", decision), 400) // Nothing has been checked yet.
	token := b.csrf
	b.csrf = "wrong"
	decode(t, b.request("POST", "/api/sites/check", map[string]any{}), 403)
	b.csrf = token
	decode(t, b.request("GET", "/api/sites/check", nil), 400)
	decode(t, b.request("POST", "/api/sites/check", map[string]any{}), 200)
	decode(t, b.request("POST", "/api/sites/decide", decision), 200)
	for _, bad := range []map[string]string{{"name": "invented.test", "intent": "private"}, {"name": "main.test", "intent": "maybe"}} {
		decode(t, b.request("POST", "/api/sites/decide", bad), 400)
	}
	decode(t, b.request("POST", "/api/sites/check", map[string]any{}), 200) // A new check keeps decisions.
	got := decode(t, b.request("GET", "/api/sites", nil), 200)
	if got["intents"].(map[string]any)["main.test/unlinked/"] != "private" || len(got["intents"].(map[string]any)) != 1 || got["report"] == nil {
		t.Fatal(got)
	}
	if info, e := os.Stat(filepath.Join(b.service.Directory, "sites", "sites.json")); e != nil || info.Mode().Perm() != 0600 {
		t.Fatal(info, e)
	}
}
