package main

import (
	"bytes"
	"encoding/json"
	"os"
	"strings"
	"testing"
)

// Both entry points must install the owner page with the public library's artwork.
func TestOwnerAppIdentity(t *testing.T) {
	b, _, _ := fixture(t)
	for _, path := range []string{"/", "/setup"} {
		page := b.request("GET", path, nil).Body.String()
		for _, fragment := range []string{`href="/assets/favicon-32.png"`, `href="/assets/favicon.svg"`, `rel="apple-touch-icon" href="/assets/favicon.png"`, `rel="manifest" href="/manifest.webmanifest"`, `name="apple-mobile-web-app-title" content="Bhakti Owner"`, `content="noindex, nofollow"`} {
			if !strings.Contains(page, fragment) {
				t.Errorf("%s missing %s", path, fragment)
			}
		}
	}
	for _, name := range []string{"favicon-32.png", "favicon.svg", "favicon.png", "icon-192.png", "icon-maskable-512.png"} {
		want, err := os.ReadFile("../../assets/" + name)
		if err != nil {
			t.Fatal(err)
		}
		mime := "image/png"
		if strings.HasSuffix(name, ".svg") {
			mime = "image/svg+xml"
		}
		w := b.request("GET", "/assets/"+name, nil)
		if w.Code != 200 || w.Header().Get("Content-Type") != mime || !bytes.Equal(w.Body.Bytes(), want) || !strings.Contains(w.Header().Get("Cache-Control"), "no-store") {
			t.Errorf("owner icon %s does not match library or response policy (%d)", name, w.Code)
		}
	}
	if w := b.request("GET", "/assets/state.json", nil); w.Code != 404 {
		t.Error("unexpected asset route")
	}
	w := b.request("GET", "/manifest.webmanifest", nil)
	if w.Code != 200 || w.Header().Get("Content-Type") != "application/manifest+json" {
		t.Fatalf("manifest response %d", w.Code)
	}
	var m struct {
		Name, Display, Scope string
		Start                string `json:"start_url"`
		Icons                []struct{ Src, Sizes, Purpose string }
	}
	if err := json.Unmarshal(w.Body.Bytes(), &m); err != nil {
		t.Fatal(err)
	}
	if m.Name != "Bhakti Owner" || m.Display != "standalone" || m.Scope != "/" || m.Start != "/" {
		t.Errorf("unexpected owner launch: %+v", m)
	}
	want := map[string]string{"/assets/icon-192.png": "192x192 any", "/assets/favicon.png": "512x512 any", "/assets/icon-maskable-512.png": "512x512 maskable"}
	for _, icon := range m.Icons {
		if want[icon.Src] != icon.Sizes+" "+icon.Purpose {
			t.Errorf("unexpected icon %+v", icon)
		}
		delete(want, icon.Src)
	}
	if len(want) != 0 {
		t.Errorf("missing icons %v", want)
	}
}
