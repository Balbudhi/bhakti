package main

import (
	"context"
	"encoding/base64"
	"encoding/json"
	"errors"
	"io"
	"net/http"
	"net/url"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"slices"
	"strings"
	"sync"
	"time"
)

// The sites page shows the owner every address and code project of theirs as a
// stranger meets it. The hosting account and GitHub supply the list, so a new address
// appears without anyone recording it. The private book holds only what the owner
// decided about each one, plus addresses kept elsewhere. No name belongs in this file.
const (
	sitesDirectory = "sites"
	sitesFile      = "sites.json"
	maxSitesFile   = 1 << 20
	maxPage        = 256 << 10
	githubAccount  = "Balbudhi"
	projectPrefix  = "github.com/" + githubAccount + "/"
	siteWorkers    = 12
)

// What a stranger gets from an address.
const (
	stateOpen    = "open"    // The page itself.
	stateSignIn  = "signin"  // A request to sign in.
	stateClosed  = "closed"  // A refusal, or nothing published.
	stateBroken  = "broken"  // No usable answer.
	stateUnknown = "unknown" // The source that would tell did not answer.
)

var intents = []string{"", "public", "private", "other"}
var errSites = &apiError{503, "The list of sites could not be checked. Please try again."}
var pageTitle = regexp.MustCompile(`(?is)<title[^>]*>([^<]*)`)
var passwordField = regexp.MustCompile(`(?i)type\s*=\s*["']?password`)

// Names the hosting panel creates beside every domain; they lead to no site of the owner's.
var serviceNames = map[string]bool{"www": true, "mail": true, "ftp": true, "cpanel": true, "webmail": true, "whm": true, "webdisk": true,
	"autodiscover": true, "autoconfig": true, "cpcontacts": true, "cpcalendars": true, "localhost": true, "imap": true, "pop": true, "smtp": true, "ssh": true}

type siteResult struct {
	Name  string `json:"name"` // An address without its scheme, or a code project.
	Kind  string `json:"kind"` // "site" or "project".
	State string `json:"state"`
	Title string `json:"title"`
}
type siteReport struct {
	CheckedAt time.Time    `json:"checkedAt"`
	Sites     []siteResult `json:"sites"`
	Problems  []string     `json:"problems"` // Sources that did not answer, in plain words.
}

// siteBook is the private record. Watch names what the sources cannot list.
type siteBook struct {
	Version int               `json:"version"`
	Intents map[string]string `json:"intents"`
	Watch   []string          `json:"watch"`
	Report  *siteReport       `json:"report"`
}

// siteSources are the outside world of a check. Tests replace them.
type siteSources struct {
	panel     func(ctx context.Context, module, function string, arguments ...string) ([]byte, error)
	transport http.RoundTripper
}

func hostingPanel(ctx context.Context, module, function string, arguments ...string) ([]byte, error) {
	return exec.CommandContext(ctx, "/usr/bin/uapi", append([]string{"--output=json", module, function}, arguments...)...).Output()
}

func readBook(dir string) (*siteBook, error) {
	book := siteBook{Version: 1}
	if e := readPrivate(dir, sitesFile, maxSitesFile, &book); e != nil && !os.IsNotExist(e) {
		return nil, e
	}
	if book.Version != 1 {
		return nil, errors.New("invalid sites state")
	}
	if book.Intents == nil {
		book.Intents = map[string]string{}
	}
	return &book, nil
}

// changeBook reads the record, applies one change and saves it under the lock.
func changeBook(directory string, change func(*siteBook) error) (*siteBook, error) {
	dir := filepath.Join(directory, sitesDirectory)
	if e := os.Mkdir(dir, 0700); e != nil && !os.IsExist(e) {
		return nil, e
	}
	unlock, e := lockDirectory(dir)
	if e != nil {
		return nil, e
	}
	defer unlock()
	book, e := readBook(dir)
	if e != nil || change == nil {
		return book, e
	}
	if e = change(book); e != nil {
		return nil, e
	}
	return book, writePrivate(dir, sitesFile, book, nil)
}

type domainRecord struct {
	Domain string `json:"domain"`
	Root   string `json:"documentroot"`
	Server string `json:"servername"`  // The panel's own name for the same site.
	Alias  string `json:"serveralias"` // Other names of the same site, separated by spaces.
}

// hostedDomains returns every domain of the hosting account, and those with their own zone.
func (s siteSources) hostedDomains(ctx context.Context) (all []domainRecord, zones []string, e error) {
	raw, e := s.panel(ctx, "DomainInfo", "domains_data")
	if e != nil {
		return nil, nil, e
	}
	var answer struct {
		Result struct {
			Status int `json:"status"`
			Data   struct {
				Main  domainRecord   `json:"main_domain"`
				Addon []domainRecord `json:"addon_domains"`
				Sub   []domainRecord `json:"sub_domains"`
			} `json:"data"`
		} `json:"result"`
	}
	if e = json.Unmarshal(raw, &answer); e != nil {
		return nil, nil, e
	}
	data := answer.Result.Data
	if answer.Result.Status != 1 || data.Main.Domain == "" {
		return nil, nil, errors.New("incomplete domain list")
	}
	own := append([]domainRecord{data.Main}, data.Addon...)
	for _, d := range own {
		zones = append(zones, d.Domain)
	}
	return append(own, data.Sub...), zones, nil
}

// zoneNames returns the addresses one domain's records point anywhere, which is how
// sites kept outside this hosting account are found.
func (s siteSources) zoneNames(ctx context.Context, zone string) ([]string, error) {
	raw, e := s.panel(ctx, "DNS", "parse_zone", "zone="+zone)
	if e != nil {
		return nil, e
	}
	var answer struct {
		Result struct {
			Status int `json:"status"`
			Data   []struct {
				Type   string `json:"type"`
				Record string `json:"record_type"`
				Name   string `json:"dname_b64"`
			} `json:"data"`
		} `json:"result"`
	}
	if e = json.Unmarshal(raw, &answer); e != nil {
		return nil, e
	}
	if answer.Result.Status != 1 {
		return nil, errors.New("incomplete zone")
	}
	names := []string{}
	for _, record := range answer.Result.Data {
		if record.Type != "record" || (record.Record != "A" && record.Record != "AAAA" && record.Record != "CNAME") {
			continue
		}
		decoded, e := base64.StdEncoding.DecodeString(record.Name)
		if e != nil {
			return nil, e
		}
		name := strings.ToLower(string(decoded))
		if full, ok := strings.CutSuffix(name, "."); ok {
			name = full
		} else {
			name += "." + zone
		}
		first, _, _ := strings.Cut(name, ".")
		if !serviceNames[first] && !strings.HasPrefix(first, "_") && first != "*" {
			names = append(names, name)
		}
	}
	return names, nil
}

func hasIndex(dir string) bool {
	for _, name := range []string{"index.html", "index.htm", "index.php"} {
		if info, e := os.Stat(filepath.Join(dir, name)); e == nil && info.Mode().IsRegular() {
			return true
		}
	}
	return false
}

// looseFolders finds pages in folders of a domain that has no front page. Nothing
// links to such a page, so it is easily forgotten.
func looseFolders(domains []domainRecord) []string {
	roots := map[string]bool{}
	for _, d := range domains {
		roots[filepath.Clean(d.Root)] = true
	}
	found := []string{}
	for _, d := range domains {
		if d.Root == "" || hasIndex(d.Root) {
			continue
		}
		entries, e := os.ReadDir(d.Root)
		if e != nil {
			continue
		}
		for _, entry := range entries {
			folder := filepath.Join(d.Root, entry.Name())
			if entry.IsDir() && !roots[folder] && hasIndex(folder) {
				found = append(found, d.Domain+"/"+entry.Name()+"/")
			}
		}
	}
	return found
}

func (s siteSources) get(ctx context.Context, address string, limit int64) (*http.Response, []byte, error) {
	client := &http.Client{Timeout: 10 * time.Second, Transport: s.transport}
	request, e := http.NewRequestWithContext(ctx, "GET", address, nil)
	if e != nil {
		return nil, nil, e
	}
	request.Header.Set("User-Agent", "Mozilla/5.0 (owner site check)")
	response, e := client.Do(request)
	if e != nil {
		return nil, nil, e
	}
	defer response.Body.Close()
	body, e := io.ReadAll(io.LimitReader(response.Body, limit))
	return response, body, e
}

// publicProjects returns the account's code projects that anyone can read.
func (s siteSources) publicProjects(ctx context.Context) ([]string, error) {
	response, body, e := s.get(ctx, "https://api.github.com/users/"+githubAccount+"/repos?per_page=100", 4<<20)
	if e != nil {
		return nil, e
	}
	var projects []struct {
		Name string `json:"name"`
	}
	if response.StatusCode != 200 {
		return nil, errors.New("project list refused")
	}
	if e = json.Unmarshal(body, &projects); e != nil {
		return nil, e
	}
	names := []string{}
	for _, p := range projects {
		names = append(names, projectPrefix+p.Name)
	}
	return names, nil
}

// visit reports what a stranger without an account gets from one address.
func (s siteSources) visit(ctx context.Context, name string) (result siteResult, final *url.URL) {
	result = siteResult{Name: name, Kind: "site", State: stateBroken}
	response, body, e := s.get(ctx, "https://"+name, maxPage)
	if e != nil {
		return result, nil
	}
	final = response.Request.URL
	if title := pageTitle.FindSubmatch(body); title != nil {
		words := []rune(strings.Join(strings.Fields(string(title[1])), " "))
		result.Title = string(words[:min(len(words), 120)])
	}
	switch code := response.StatusCode; {
	case code == 401 || strings.HasSuffix(final.Hostname(), ".cloudflareaccess.com"):
		result.State = stateSignIn
	case code == 403 || code == 404 || code == 410:
		result.State, result.Title = stateClosed, ""
	case code != 200:
		result.State, result.Title = stateBroken, ""
	case passwordField.Match(body):
		result.State = stateSignIn
	default:
		result.State = stateOpen
	}
	return result, final
}

// check builds a fresh report. A source that fails is named in Problems, and what
// only it could tell is reported as unknown, never as private.
func (s siteSources) check(ctx context.Context, watch []string, now time.Time) *siteReport {
	report := &siteReport{CheckedAt: now.UTC(), Sites: []siteResult{}, Problems: []string{}}
	addresses := map[string]bool{}
	aliases := map[string]bool{}
	projects := map[string]string{}
	for _, name := range watch {
		if strings.HasPrefix(name, projectPrefix) {
			projects[name] = stateClosed
		} else {
			addresses[name] = true
		}
	}
	domains, zones, e := s.hostedDomains(ctx)
	if e != nil {
		report.Problems = append(report.Problems, "The hosting account did not list its domains, so new addresses may be missing.")
	}
	for _, d := range domains {
		addresses[d.Domain] = true
		for alias := range strings.FieldsSeq(d.Alias + " " + d.Server) {
			aliases[alias] = true
		}
	}
	for _, folder := range looseFolders(domains) {
		addresses[folder] = true
	}
	for _, zone := range zones {
		names, e := s.zoneNames(ctx, zone)
		if e != nil {
			report.Problems = append(report.Problems, "The records of "+zone+" could not be read, so new addresses there may be missing.")
		}
		for _, name := range names {
			if !aliases[name] {
				addresses[name] = true
			}
		}
	}
	public, e := s.publicProjects(ctx)
	if e != nil {
		report.Problems = append(report.Problems, "GitHub did not answer, so it is not known which projects are public.")
		for name := range projects {
			projects[name] = stateUnknown
		}
	}
	for _, name := range public {
		projects[name] = stateOpen
	}
	for name, state := range projects {
		report.Sites = append(report.Sites, siteResult{Name: name, Kind: "project", State: state})
	}

	// A private project can still publish a website under the account's own address.
	pagesHost := strings.ToLower(githubAccount) + ".github.io"
	jobs := make(chan string)
	var lock sync.Mutex
	var workers sync.WaitGroup
	for range siteWorkers {
		workers.Go(func() {
			for name := range jobs {
				result, final := s.visit(ctx, name)
				if strings.HasPrefix(name, pagesHost+"/") && !addresses[name] &&
					(result.State != stateOpen || final.Hostname() != pagesHost) {
					continue // No such website, or one already listed under its own address.
				}
				lock.Lock()
				report.Sites = append(report.Sites, result)
				lock.Unlock()
			}
		})
	}
	for name := range addresses {
		jobs <- name
	}
	for name := range projects {
		if page := pagesHost + "/" + strings.TrimPrefix(name, projectPrefix) + "/"; !addresses[page] {
			jobs <- page
		}
	}
	close(jobs)
	workers.Wait()
	slices.SortFunc(report.Sites, func(a, b siteResult) int { return strings.Compare(a.Name, b.Name) })
	return report
}

// sites serves the saved report, runs a new check, or saves one decision.
func (s *Service) sites(w http.ResponseWriter, r *http.Request) error {
	if (r.URL.Path == "/api/sites") != (r.Method == "GET") {
		return errInvalid
	}
	if e := s.requireSession(r); e != nil {
		return e
	}
	var book *siteBook
	var e error
	switch r.URL.Path {
	case "/api/sites":
		book, e = changeBook(s.Directory, nil)
	case "/api/sites/check":
		if book, e = changeBook(s.Directory, nil); e != nil {
			break
		}
		sources := siteSources{hostingPanel, http.DefaultTransport}
		if s.sources != nil {
			sources = *s.sources
		}
		// No lock is held here: the check also visits this very service.
		ctx, cancel := context.WithTimeout(r.Context(), 50*time.Second)
		defer cancel()
		report := sources.check(ctx, book.Watch, s.now())
		book, e = changeBook(s.Directory, func(b *siteBook) error {
			b.Report = report
			return nil
		})
	case "/api/sites/decide":
		var input struct {
			Name   string `json:"name"`
			Intent string `json:"intent"`
		}
		if e = decodeBody(r, &input); e != nil {
			return e
		}
		book, e = changeBook(s.Directory, func(b *siteBook) error {
			if b.Report == nil || !slices.Contains(intents, input.Intent) ||
				!slices.ContainsFunc(b.Report.Sites, func(site siteResult) bool { return site.Name == input.Name }) {
				return errInvalid
			}
			b.Intents[input.Name] = input.Intent
			return nil
		})
	}
	if errors.Is(e, errInvalid) {
		return e
	}
	if e != nil {
		return errSites
	}
	jsonResponse(w, 200, map[string]any{"intents": book.Intents, "report": book.Report})
	return nil
}
