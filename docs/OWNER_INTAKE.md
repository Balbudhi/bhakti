# Private owner intake

This is the contract for the private request queue and listener counts. Saving a
request never starts transcription, translation or publication.

## What it provides

The library on GitHub Pages opens a separate [owner service](https://owner.bhakti.eeshan.xyz)
protected by a passkey. Owners can paste song links and notes or import a UTF-8
text file, submit a request, and mark it complete after delivery. The page also
shows catalogue breakdowns by language and subject, estimated visitor counts and
songs played.

## User flow and design

- Tap the library's existing `?` button, then tap the About heading five times.
  Taps need not be fast. The fifth completed tap opens owner sign-in directly,
  in a new tab so that the song playing on the library page continues.
  No label, link, counter, hint or button advertises login. Other clicks, Escape,
  backgrounding and page restoration clear partial taps.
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

The Go CGI service uses `go-webauthn` and embeds the owner HTML, CSS and JavaScript
in the binary. Keep all mutable state
outside every document root, with owner-only permissions and process-safe locking.
Never put actual hosting IPs, account names, absolute remote home paths, secrets,
requests or credentials in this public repository. Deployment uses a locally configured SSH alias.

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
- `POST /api/listen`: anonymous, same Origin rule; counts one played song.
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

The two public scripts estimate visitors and plays. Neither sends a song title,
page path, cookie or persistent visitor ID in its payload. Each skips counting when
`navigator.globalPrivacyControl === true` or `navigator.doNotTrack === "1"`.
The application uses the network address for daily abuse limits only. It does
not look up a location, even if an old location database remains installed.

**One count per device per day.** `assets/visit.js` runs on the public origin when
a page is visible. It sends `{}` on a first visit, or `{"last":"YYYY-MM-DD"}` with
the day it was last counted. The server answers `{day, until}`: `day` is
the device's last counted day (its earlier day, or null, when this visit was not
counted) and `until` is epoch milliseconds, the next midnight in the library's
`America/New_York` day. The device stores only that receipt and stays quiet until
then. It saves a ten-minute wait before sending, so a lost answer, a second window
or a failing server cannot cause an immediate repeat. Failure is silent. It never delays or breaks a page. Automated
browsers, other hosts, and browsers without storage send nothing.

**Distinct visitors without identifiers.** The server stores, per day,
how many visits had each gap in days since that device's previous counted day.
Gap `0` means first visit; gaps are capped at 400. A device's first visit inside a
window starting on day A is exactly a visit whose previous day precedes A, so the
distinct devices in any retained window are `gap = 0 or gap > day - A`, summed.
A replay (`last` equal to today) or a future `last` returns today and counts
nothing. Cleared storage, private windows and Safari's storage expiry make one
person look new; different devices count separately. The UI says "approximate".

**Existing data.** Keep the version-1 daily format. New counts go only into
the unlocated row (empty country, region and city, zero coordinates). On a day
with earlier location estimates, append or increment that row without assigning
any new visit to an earlier place. This also applies when the old place table
is full. The authenticated dashboard can still read the earlier DB-IP estimates
until their daily files expire. No migration or location database is required.

**Songs played.** `POST /api/listen` with body `{}` from the public origin adds one
to that library day's total. `assets/listen.js` sends it once a song has really played
for 30 seconds, or for half of a shorter song. Seeking, pausing and reconnecting add no
listening time. Finishing a song or changing to another starts a new listen, so repeats
and the same listener count every time. It carries no song, place or identifier. A lost
request is not retried, since a retry could count twice. The answer is `{counted}`.
Totals live in `visits/listens.json` as one number per day and are never pruned, so the
all-time number outlasts the 400 days kept for visitors. Counting began with this
feature. Release-file download counts mix our own processing with listeners and cannot
supply an earlier number.

**Abuse limits.** Text/plain JSON bodies of at most 256 bytes. Declared bots are
answered but not counted. One network (IPv4 address or IPv6 /64) may add 50 counts
per day; one day holds at most 20,000 visits and 20,000 network buckets.
For songs played the limits are 1,000 per network and 100,000 per day.
Over a limit the answer is still 200, so refusing creates no retry loop. Networks appear
only as 16-bit buckets of an HMAC under a random salt in the current day's limiter
file; many addresses share a bucket. The file is replaced on the next day's first
visit and removed by any later owner read, as are files stranded by a killed write.
The counter itself keeps no address. Apache's ordinary access log for this host is
outside it and rotates under the hosting account's settings. Counts remain forgeable by a determined sender; they are not audit evidence.

**Storage.** `visits/` inside the private directory, mode 0700, with its own lock,
so public traffic never holds or rewrites credential, session or request state.
One `YYYY-MM-DD.json` per day, written atomically; days older than 400 are removed
on the next visit or play that initializes a new day. An unreadable day returns 503 and is never overwritten.

**Summary.** `{from, to, since, visitors, firstTime, daily:[{day,visitors,firstTime}],
places:[{country,region,city,lat,lon,visitors}], unlocated, listens, listensTotal,
listensSince}`. `listens` covers the window and `listensTotal` all time; `listensSince`
is the first day with a counted song or null. Each `daily` row also has `listens`, null
before `listensSince` because nothing was counted then. `since` is the
earliest retained day or null. `daily` has one entry for every day from
max(from, since) to today, including zero days, and is empty when `since` is null.
`places` is sorted by visitors, then country/region/city; a place without a country
is excluded and counted in `unlocated`, so places plus `unlocated` equals `visitors`.

**Owner page.** Listening opens on All with the date counting began under the song total.
All uses lifetime plays and up to 400 days of visitors. The shorter ranges are 7, 30
and 90 days. The chart, map and country and city lists preserve historical readings. Map circles and bars are never the only carrier of a value. A failed load
says unavailable and never shows zero; it affects neither requests nor catalogue.

The historical map uses `web/world.svg`, drawn by `build_world.py` from Natural Earth
1:110m land (public domain). DB-IP City Lite attribution remains with its historical
estimates on the owner page.

## Local bridge and deployment

Provide an authenticated SSH pull command that writes a private local JSON
snapshot atomically, without modifying the server queue or running the pipeline.
Its format is intake evidence, not the pipeline's `{songs:[{slug,source,...}]}`
manifest. A later reviewed consumer must resolve sources and derive that manifest.
The hosted intake workflow spends provider quota and publishes, so it is deliberately not called.
The GitHub repository is public; private submissions must not become issues/PRs.

Deploy backend before adding the public gesture. Provision the new vhost behind a
deny-by-default document root; obtain and verify its own HTTPS certificate before
authentication or enrollment. Activate a hash-verified binary atomically. Keep
private state across releases and retain the previous binary for rollback.
Keep established DNS records intact. Never enroll test credentials on the live service.

## Operation

Deploy the owner service before publishing a notice that location collection
has stopped. A Pages deployment alone cannot update this service. Use the
authorized SSH configuration for the existing host. For an existing installation,
run these commands from the repository root.

```sh
python3 hosting/owner/deploy.py inspect
python3 hosting/owner/deploy.py activate --go "$(command -v go)"
python3 hosting/owner/deploy.py verify
python3 hosting/owner/deploy.py inspect
```

Check that the first inspection identifies the expected installation. Check the
final active SHA-256 against the activation receipt. Verification checks the public
counter boundaries without registering a visit. It does not establish the running
version on its own. A failed verification can restore the previous binary. Inspect
again after failure and assume the old behavior until the new release is confirmed.
An older release could resume location collection if its database is still present.
This release ignores that file. Activation never deletes it or historical counts.

For a new host only, `provision` creates a denied public root and requests HTTPS.
Activation requires a trusted certificate for the exact hostname. For initial
enrollment choose a private directory outside any repository or public root with
mode `0700`. Set `PRIVATE_DIR` to that directory.

```sh
python3 hosting/owner/deploy.py bootstrap --output "$PRIVATE_DIR/setup-code"
```

The command writes the setup code with mode `0600` and never prints it.
Open the owner site's `/setup` page, enter that code and complete the passkey
prompt. Enrollment consumes the code. Later visits use normal passkey sign-in.

To export the queue without modifying it or starting translation, run
`python3 hosting/owner/pull.py --output "$PRIVATE_DIR/requests.json"`.
Keep both files private.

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

## Tests

From `hosting/owner`, run `go test -race ./...`, `go vet ./...` and
`python3 -m unittest test_deploy test_completion`. From the repository root run
`node scripts/test_owner_ui.js`. The visitor tests must check a valid legacy database
left in place, a mixed day, retention through day 400 and expiry on day 401.

Tests must cover valid cryptographic enrollment/login; rejected wrong code,
origin, RP, challenge, UV, signature, credential and replay; enrollment races;
session expiry/logout; CSRF/Origin/Host enforcement; unauthenticated reads/writes;
exact Unicode text, empty/oversize payloads, duplicate/conflicting retries,
concurrent submissions, capacity and storage failure/restart. Use real filesystem
transactions and real WebAuthn signatures for those claims. Browser checks cover
sign-in/cancel/error states, draft retention, text import, safe rendering and
responsive layout. Actual passkey enrollment requires owner confirmation;
automated authenticators are tests, not owner credentials.

Earlier release evidence: [history](history/OWNER_INTAKE_RELEASES.md).
