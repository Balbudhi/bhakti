# Owner library breakdown and request status

Catalogue compatibility: read the JSON song array from `window.BHAKTI_SONGS`,
accepting the optional generated `window.BHAKTI_SHUFFLE_REVISION` SHA-256
assignment after it. Parse data without executing JavaScript; reject any other
trailing content. A regression must consume the actual `data/songs.js` producer
output as well as legacy and invalid fixtures. Fix the parser after that test,
then verify the authenticated endpoint and the rendered lists together.

The breakdown has its own Refresh action, which retries only the catalogue.
Loading hides previous figures; failure and an empty catalogue hide both chart
headings and the chart explanation. Failure never reports zero songs. The action
shares the page's busy guard, remains keyboard accessible, and preserves focus.

Verification (2026-12-06): the old parser fails the current-producer and revision
regressions; the repaired Go race suite, owner UI tests and 13 deployment tests
pass. An isolated authenticated handler test on the hosting server fetched all
384 live songs without touching owner state. In-app Browser checks used the
shipped UI and current public catalogue in a localhost fixture: 390, 768, 1440
and 2560px layouts, 18 language rows, 46 subject rows, failure/retry and Enter/Space
focus restoration passed. Owner passkey sign-in and physical phone input were
not exercised. The owner service was activated with hash verification and passed
HTTPS/access checks. Contract, subject and shuffle checks pass; six existing
audio-trim evidence failures remain outside this owner-only change.

The authenticated owner page shows the current public catalogue as two sorted horizontal bar lists and a pending request list. Each distinct languageTags or subjectTags label is counted once per song; missing labels count as Unspecified. Each bar shows its actual song count and percentage of all songs. Multilingual and multi-tag songs count in every applicable category, so percentages can sum above 100%. All categories stay visible, including small categories; no Other grouping or fractional allocation. Bars use the same zero-to-100% scale, cream ink on the existing red ground, visible category labels/counts/percentages, and accessible text independent of the bar. Fetch date/count are explicit; catalogue loading failure must not affect requests or imply zero songs. No new dependencies.

Pending means server status queued. Completed requests are retained in a collapsed history. Counters count requests, never inferred songs. A pending request has an explicit Mark completed action. POST /api/requests/complete sends its existing ID with the session CSRF token. Only an exact matching receipt (id/text/createdAt, completed status and valid completedAt) changes local state. Transport or malformed response leaves it pending and retryable. A confirmed completion remains completed if a later refresh fails. The removed control moves focus to the pending heading. Dynamic actions respect the existing busy guard. Session expiry clears private request DOM. Existing add-request retry may return completed; accept it without reopening, preserving a newer draft.

Backend owner R supplies completion endpoint/schema and authenticated fixed-public-URL catalogue endpoint; frontend B owns web files and scripts/test_owner_ui.js. G reviews spec/tests before implementation, then final code. First establish independently derived denominator and request transitions in the existing DOM harness; next pure breakdown + safe bar/text rendering; then completion/history UI and integrated backend tests. Root alone deploys and performs browser/live checks. No queue entries are auto-completed from titles, catalogue counts or this UI change.

Tests: five-song overlapping/deduplicated/empty-label fixture; empty catalogue; every category retained; malicious labels as text; unauthenticated no catalogue read; pending/completed partition; completed add replay; complete CSRF + exact receipt; ambiguous failure/same-ID retry; malformed receipt; confirmed completion then failed refresh; busy double click; expired-session clearing. Existing auth/import/exact-draft tests remain in force. Real HTTP storage/auth tests are backend-owned; this harness only certifies shipped client behavior.

Research rationale: Heer and Bostock, CHI 2010, experiment 1A (pp. 3–4) found common-scale position judgments more accurate than length, angle, or area judgments. Aligned horizontal bars make the endpoints comparable on a shared baseline and retain readable category text on mobile. This supports the chosen display without claiming that their experiment proved length superior to angle. https://hci.stanford.edu/publications/2010/crowd-perception/heer-chi2010.pdf


# Visitors

Contract, privacy limits and storage: `docs/OWNER_INTAKE.md`, "Visitor counts". The section uses the same single ink, hairlines and bar lists as the library breakdown; it adds no card, color or dependency. Daily counts are columns (at most 24px wide) on one labelled scale, dense above 100 days. The map answers "roughly where" only; circle area is proportional to visitors, and the country and city lists carry every value. Pointing at or tapping a mark writes its value below the figure; the Daily numbers table and the lists give the same values without a pointer. Refetching keeps the previous figures dimmed; failure removes them instead of showing zero.
