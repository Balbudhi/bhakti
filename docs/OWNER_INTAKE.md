# Private owner intake

## Outcome and current step

Provide a discreet entrance from the public library to a separate passkey-only
owner service at `https://owner.bhakti.eeshan.xyz`. The owner can paste song links
and notes or load a UTF-8 text file, submit once, and see the durable private queue, explicitly mark delivered requests completed, and
view the current public library’s language and subject breakdowns and approximate visitor counts and places.
The public library stays on GitHub Pages. the other project authentication, credentials,
content and installed-app identity are unchanged.

The owner entrance is completely hidden: five ordinary taps/clicks on the About
heading, or the desktop keyboard shortcut. No public login control is rendered.
Owner enrollment and a real private submission were verified before this UI fix.

## User flow and design

- Tap the library's existing `?` button, then tap the About heading five times.
  Taps need not be fast. The fifth completed tap opens owner sign-in directly.
  No label, link, counter, hint or button advertises login. Other clicks, Escape,
  backgrounding and page restoration clear partial taps. No hold timer exists.
  `Alt/Option+Shift+O` remains the hidden desktop alternative outside editable fields.
- This entrance is discreet, not an authorization boundary. Knowing the URL or
  reading public source must never allow queue access or enrollment.
- Owner pages reuse Bhakti's burgundy ground, cream ink, serif headings, compact
  sans-serif controls, hairlines and visible keyboard focus. No public admin menu.
- Signed-out view offers one passkey sign-in action. Setup is a separate route
  requiring an owner-delivered one-time setup code, never open registration.
- Signed-in view contains a labelled text area, optional `.txt` import, submit,
  recent requests, export and sign out. Submitted text is rendered as text only.
  A failed submission retains the draft and request ID for a safe retry.
- Confirmation means the exact text is durably stored. State is `queued` and
  copy says processing is not connected yet. No model calls, URL fetching,
  workflow dispatch or publication is triggered by submission.

## Service boundary

Use a small Go CGI service with the maintained `go-webauthn` library and the
security patterns already exercised by the other project; do not copy its research
gateway. Embed the public owner HTML/CSS/JS in the binary. Keep all mutable state
outside every document root, with owner-only permissions and process-safe locking.
Never put actual hosting IPs, account names, absolute remote home paths, secrets,
requests or credentials in this public repository. Deployment uses `hostgator`.

The exact HTTPS origin and RP ID are `owner.bhakti.eeshan.xyz`. No parent-domain
RP, credentialed CORS access, shared cookies, password fallback or alternate public registration.
Require WebAuthn user verification, exact expected origin/RP/challenge, valid
signature and the enrolled owner credential. Use cryptographically random IDs,
single-use expiring challenges, opaque server-side sessions, Secure HttpOnly
SameSite=Strict host-only cookies, no-store responses, CSRF tokens and exact Origin
checks on browser mutations. Reject unexpected Host and untrusted forwarding.
Handle synced-passkey counters according to the library, not by inventing a
monotonic-counter requirement that rejects valid synced keys.

Bootstrap: a local SSH administration operation provisions one random code with
at most 24-hour validity. Store only its hash remotely. No owner credential may
exist before it is used. A successful verified registration atomically stores
the credential and closes bootstrap; competing or replayed enrollment fails.
An expired or lost first-enrollment code can be replaced over SSH while there
are still no credentials. Do not expose a web reset or recovery bypass.

## Browser API contract

All JSON responses are no-store. Errors have a bounded human-readable `error`.
WebAuthn begin responses carry `publicKey` plus an opaque `challengeId`; finish
requests carry `challengeId` and the standard serialized `credential` object.

- `GET /api/session`: `{authenticated:false}` or
  `{authenticated:true, csrfToken}`. Does not expose credential or session secrets.
- `POST /api/auth/begin`: `{}`; returns assertion options for the enrolled owner.
- `POST /api/auth/finish`: assertion above; establishes a session after verification.
- `POST /api/setup/begin`: `{code}`; returns registration options only with valid
  bootstrap authorization and no existing owner credential.
- `POST /api/setup/finish`: `{code, challengeId, credential}`; completes bootstrap.
- `POST /api/logout`: requires session and `X-CSRF-Token`; revokes that session.
- `GET /api/requests`: requires session; returns `{requests:[...]}`, newest first.
- `POST /api/requests`: requires session and CSRF header; accepts
  `{requestId, text}`. ID is a canonical UUID; UTF-8 text is nonblank, at most
  64 KiB. Preserve submitted text exactly. Return `{request}` only after commit.
- `POST /api/requests/complete`: requires session, exact Origin and CSRF header;
  accepts `{requestId}`. Marks an existing request completed, returning `{request}`
  only after durable commit. Missing IDs return 404. Repeating the action preserves
  the first completion time. It does not fetch links, process songs or publish.
- `GET /api/catalogue`: requires session before any outbound fetch. Reads only
  `https://bhakti.eeshan.xyz/data/songs.js` with a 10-second timeout, 2 MiB limit,
  no redirects and exact wrapper/JSON parsing (no JavaScript evaluation). Returns
  `{songs:[{slug,title,languageTags,subjectTags}],fetchedAt}`; failures return 503,
  never a fabricated empty library. The fetch runs outside the private state lock.
- `POST /api/visit`: the only anonymous write and the only cross-origin endpoint.
  Requires exact Origin `https://bhakti.eeshan.xyz`. See "Visitor counts".
- `GET /api/visitors?days=7|30|90|400`: requires session; returns the bounded
  summary described in "Visitor counts". Other methods and ranges return 400.
- `GET /api/export`: requires session; downloads all queued and completed requests
  as JSON. No credential/session fields are exported.

A new stored request remains `{id, text, createdAt, status:"queued"}`. Completion
changes only status to `completed` and adds `completedAt`, no earlier than creation.
Existing version-1 queued records remain readable unchanged. Same ID/same text
returns the same record, including an already-completed state; same ID/different
text returns 409. Bound overall body,
challenge/session storage, request count and aggregate text size, with explicit
capacity errors that never silently discard requests. The first release supports
up to 1,000 requests and 16 MiB total text. No deletion or automatic processing.

## Visitor counts

Outcome: the owner page shows how many people use the public library and roughly
where they are. Nothing was counted before this feature, so there is no earlier
history to show. Public pages gain no visible control, cookie or identifier.

**One count per device per day.** `assets/visit.js` runs on the public origin when
a page is visible. It sends `{}` on a first visit, or `{"last":"YYYY-MM-DD"}` with
the day it was last counted. The server answers `{day, until}`: `day` is
the device's last counted day (its earlier day, or null, when this visit was not
counted) and `until` is epoch milliseconds, the next midnight in the library's
`America/New_York` day. The device stores only that receipt and stays quiet until
then. It saves a ten-minute wait before sending, so a lost answer, a second window
or a failing server cannot cause an immediate repeat. Failure is silent. It never delays or breaks a page. Automated
browsers, other hosts, and browsers without storage send nothing.

**Distinct visitors without identifiers.** The server stores, per day and place,
how many visits had each gap in days since that device's previous counted day.
Gap `0` means first visit; gaps are capped at 400. A device's first visit inside a
window starting on day A is exactly a visit whose previous day precedes A, so the
distinct devices in any retained window are `gap = 0 or gap > day - A`, summed.
A replay (`last` equal to today) or a future `last` returns today and counts
nothing. Cleared storage, private windows and Safari's storage expiry make one
person look new; different devices count separately. The UI says "approximate".

**Place.** The address is looked up at request time in a local database file
(`geo.mmdb`, DB-IP City Lite, CC BY 4.0, attributed on the owner page) and then
discarded. Only country code, region, city (without a parenthesised neighbourhood)
and coordinates rounded to 0.1 degree are stored. A missing database, unknown
address or overfull day still counts the visit, under a less specific place.

**Abuse limits.** Text/plain JSON bodies of at most 256 bytes. Declared bots are
answered but not counted. One network (IPv4 address or IPv6 /64) may add 50 counts
per day; one day holds at most 20,000 counts, 20,000 networks and 2,000 places.
Over a limit the answer is still 200, so refusing creates no retry loop. Networks appear
only as 16-bit buckets of an HMAC under a random salt in the current day's limiter
file; many addresses share a bucket. The file is replaced on the next day's first
visit and removed by any later owner read, as are files stranded by a killed write.
The counter itself keeps no address. Apache's ordinary access log for this host is
outside it and rotates under the hosting account's settings. Counts remain forgeable by a determined sender; they are not audit evidence.

**Storage.** `visits/` inside the private directory, mode 0700, with its own lock,
so public traffic never holds or rewrites credential, session or request state.
One `YYYY-MM-DD.json` per day, written atomically; days older than 400 are removed
when a new day begins. An unreadable day returns 503 and is never overwritten.

**Summary.** `{from, to, since, visitors, firstTime, daily:[{day,visitors,firstTime}],
places:[{country,region,city,lat,lon,visitors}], unlocated}`. `since` is the
earliest retained day or null. `daily` has one entry for every day from
max(from, since) to today, including zero days, and is empty when `since` is null.
`places` is sorted by visitors, then country/region/city; a place without a country
is excluded and counted in `unlocated`, so places plus `unlocated` equals `visitors`.

**Owner page.** A `N visitors today` link under the heading jumps to a Visitors
section above Library breakdown: 7/30/90/all-time choices, headline counts, a daily
bar chart, a dotted Equal Earth map with area-scaled circles, and country and city
lists. Map circles and bars are never the only carrier of a value. A failed load
says unavailable and never shows zero; it affects neither requests nor catalogue.

Deploy order: install `geo.mmdb` (`deploy.py geo`), activate the backend, verify,
then release the public script. An older backend ignores `visits/` and `geo.mmdb`,
so rollback is safe; the public script stays silent on errors. The database comes from
https://db-ip.com/db/download/ip-to-city-lite (unzip it first); refresh it with the
same command when places look stale. The map is `web/world.svg`, drawn by
`build_world.py` from Natural Earth 1:110m land (public domain).

## Local bridge and deployment

Provide an authenticated SSH pull command that writes a private local JSON
snapshot atomically, without modifying the server queue or running the pipeline.
Its format is intake evidence, not the pipeline's `{songs:[{slug,source,...}]}`
manifest. A later reviewed consumer must resolve sources and derive that manifest.
The other translation chat and current library task both report that the new
semantic pipeline is not yet qualified end-to-end. The existing hosted workflow
immediately spends provider quota and publishes, so it is deliberately not called.
The GitHub repository is public; private submissions must not become issues/PRs.

Deploy backend before adding the public gesture. Provision the new vhost behind a
deny-by-default document root; obtain and verify its own HTTPS certificate before
authentication or enrollment. Activate a hash-verified binary atomically. Keep
private state across releases and retain the previous binary for rollback.
Do not alter Bhakti DNS or any the other project state. No test credential remains live.

## Verification and ownership

### Operation

Run `python3 hosting/owner/deploy.py inspect` before changing an existing deployment.
Provisioning creates a denied public root and requests HTTPS; activation refuses
to proceed without a trusted certificate for the exact hostname.

```sh
python3 hosting/owner/deploy.py activate --go /absolute/path/to/go
python3 hosting/owner/deploy.py verify
python3 hosting/owner/deploy.py geo --database /path/to/dbip-city-lite-YYYY-MM.mmdb
python3 hosting/owner/deploy.py bootstrap --output ~/.config/bhakti/owner-private/setup-code
python3 hosting/owner/pull.py --output ~/.config/bhakti/owner-private/requests.json
```

The private parent directory must be owner-only. The setup code is written with
mode `0600` and is never printed. Open the owner site's `/setup` page, enter that
code, and complete the normal platform passkey prompt. Enrollment consumes the
code; later visits use ordinary passkey sign-in. Never commit either local file.
The pull command reads the queue without changing it or starting translation.

After independently verifying every item in a submission, the owner may use the
browser’s explicit action or the SSH administration bridge:

```sh
python3 hosting/owner/deploy.py complete --request-id UUID --expected-text-sha256 SHA256
```

The hash is SHA256 of the exact UTF-8 request text in a fresh private export.
The bridge invokes the deployed CGI’s `-complete UUID -expected-text-sha256 SHA256`
operation under the existing deployment/state locks. Wrong hashes and missing IDs
fail without changing the queue. It prints only ID, status and completion time;
original request text, ID and creation time are preserved. A transport failure
may follow a successful commit: export and retry the same ID/hash rather than
creating another request. Completion is never inferred from catalogue matches.

Deploy and verify the compatible backend before completing records. Once records
have `completedAt`, the older queued-only binary cannot read that state; do not
roll back to it or erase completion fields. Use a compatible repaired binary.
See `hosting/owner/ADMIN_ANALYTICS.md` for the existing owner-page presentation.

Root owns the shared contract, public gesture, integration and release. Backend
worker owns `hosting/owner/` Go code and service tests. Browser worker owns its
embedded `web/` files. Deployment worker owns provisioning/export scripts once
the service layout is agreed. Independent review precedes implementation and
release of authentication/storage boundaries.

Tests must cover valid cryptographic enrollment/login; rejected wrong code,
origin, RP, challenge, UV, signature, credential and replay; enrollment races;
session expiry/logout; CSRF/Origin/Host enforcement; unauthenticated reads/writes;
exact Unicode text, empty/oversize payloads, duplicate/conflicting retries,
concurrent submissions, capacity and storage failure/restart. Use real filesystem
transactions and real WebAuthn signatures for those claims. Browser checks cover
sign-in/cancel/error states, draft retention, text import, safe rendering and
responsive layout. Actual platform enrollment requires owner confirmation;
automated authenticators are tests, not owner credentials.

## Release evidence

The deployed service rejects anonymous reads/writes, wrong Origin/Host, and
cleartext authentication. Trusted exact-host TLS, CGI response completion,
no-store responses and embedded assets were checked over the real network.
The local SSH export produced a version-1 empty queue in an owner-only file.

Go tests exercise real WebAuthn signatures and filesystem transactions; the race
suite and independent security review passed. Browser event tests cover the
entrance and inbox retry/import behavior. Codex in-app Browser checks covered
390px, tablet, desktop and large-screen layouts, literal request rendering, and
the former long-hold entrance. The owner subsequently reported that iPhone
selection/callouts intercepted it; desktop held-click evidence did not establish
phone usability. Authenticated layout used a localhost fixture; it
is not evidence of owner enrollment. platform enrollment and physical iPhone
Now Playing behavior require a physical device.

The isolated release's 265-song contract audit and Python compilation passed.
The local recording-quality audit reported 275 recordings and no errors. The
existing trim audit reports six content-evidence failures (one interval mismatch
and five invalid review artifacts), retained for the separate translation/content
repair task. This release changes no recordings, lyrics, timing or trim evidence.

Visitor counts (2026-11-22): the backend and `geo.mmdb` (DB-IP City Lite 2026-11)
were activated and verified over the real network before the public script was
released. One live request was counted with a city-level place by the deployed CGI and its
record was then removed, so counting starts with real visitors. Go race tests,
owner UI, counter, deployment, assembled service-worker and workflow tests pass.
The owner page was checked with a DOM harness and a document renderer only; the
in-app Browser check at 390px and desktop and physical iPhone use remain open.

## Hidden entrance correction

The owner rejected both long press (iPhone text-selection/callout interference)
and a visible login link inside About. Preserve the explicit requirement for a
completely hidden entrance on both mobile and desktop. Five ordinary completed
clicks on the existing heading open login without a timer. The heading keeps its
text and appearance; scoped user-select and touch-action rules prevent selection
and double-tap zoom on this target while retaining page pinch zoom. The private
service remains the authorization boundary, never the gesture.

Tests first reject any public login link and require the fifth untimed click,
no earlier navigation, cancellation/reset, hidden-panel rejection, no held-pointer
navigation and the keyboard fallback. Implementation removes the link/styles,
adds the hidden interaction, then advances the service-worker shell for release.
Verify initial and dynamically loaded library entry, narrow/desktop layouts,
then publish. Physical iPhone behavior is not established by desktop simulation.

Hidden-entry verification: regression tests pass for five untimed completed clicks,
no visible owner control, no held-pointer navigation, partial-sequence reset,
keyboard modifiers and Back/Forward restoration. In-app Browser verified no login
link in About, no navigation after four clicks, navigation on the fifth, close
and reopen reset, and entry from a dynamically loaded library. 390px and desktop
checks passed; physical iPhone input remains unverified. The focused homepage,
PWA-update and design-authority tests, Python compilation and 265-song contract
audit pass. Audio and trim evidence are unchanged from the preceding release.
