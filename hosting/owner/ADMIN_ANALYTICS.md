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

Earlier loader repair (2026-12-06): the old parser fails the current-producer and revision
regressions; the repaired Go race suite, owner UI tests and 13 deployment tests
pass. An isolated authenticated handler test on the hosting server fetched all
384 live songs without touching owner state. In-app Browser checks used the
shipped UI and current public catalogue in a localhost fixture: 390, 768, 1440
and 2560px layouts, 18 language rows, 46 subject rows, failure/retry and Enter/Space
focus restoration passed. Owner passkey sign-in and physical phone input were
not exercised. The owner service was activated with hash verification and passed
HTTPS/access checks. Contract, subject and shuffle checks pass; six existing
audio-trim evidence failures remain outside this owner-only change.

The library overview is a permanent subject-by-language matrix: the 10 most
frequent subjects × 6 most frequent languages. The owner rejected both the long
ranked lists and the overview/expanded mode switch. Scope is explicitly labelled.
A separate “All languages and subjects” disclosure exposes every catalogue label
in a scrollable matrix with sticky headings; opening it leaves the overview intact.
All songs remain accessible through the All songs heading. No internal scrollbar
or clipped fixed height is allowed in the overview or song results; both use
normal page flow.

Axis totals count the entire catalogue. Each cell counts distinct songs carrying
both labels; missing labels are Unspecified. Counts overlap and must not be summed
to the catalogue total. Fixed count bands (0, 1–5, 6–20, 21–50, 51+) communicate
absolute coverage, not each language's relative preference. Exact counts remain
visible. Separate label and total elements provide a clear typographic hierarchy.

Selecting a cell, row total, or column total reveals every matching song and a
percentage of the whole library. There is no Show more control or pagination.
Refresh resets selection; failure/sign-out clear the matrix and details. Native
headers, one tab stop per matrix, and arrow/Home/End navigation remain. The
390px layout fits six 44px-wide cells plus row labels without horizontal scroll.
Narrower phones compress cells, retaining 44px height. Larger layouts show song
results in two columns; phones use one. No new dependencies.

Design sources: the owner's 15.279 reading, Michael Alley's *Rethinking the Design
of Presentation Slides: The Assertion-Evidence Structure*, pp. 2–4, argues for
message-led visual evidence and making relationships visible. This is a slide
reading, not proof of a particular dashboard chart. MIT 6.894's interactive
visualization assignment recommends a focused question, dynamic queries and
details on demand: https://vis.csail.mit.edu/classes/6.894/A4.html.
The matrix is our application to overlapping catalogue labels. A pie/treemap
would falsely partition overlapping memberships; linked bars retain the long-list
form the owner rejected. The matrix trades precision of shading for compact
simultaneous comparison; printed counts supply precision.

Implementation order: independently test intersections/deduplication/empty labels
and selection; implement the matrix and detail rendering; verify real catalogue,
responsive scrolling, keyboard selection and retry; then deploy the owner service.

Pending means server status queued. Completed requests are retained in a collapsed history. Counters count requests, never inferred songs. A pending request has an explicit Mark completed action. POST /api/requests/complete sends its existing ID with the session CSRF token. Only an exact matching receipt (id/text/createdAt, completed status and valid completedAt) changes local state. Transport or malformed response leaves it pending and retryable. A confirmed completion remains completed if a later refresh fails. The removed control moves focus to the pending heading. Dynamic actions respect the existing busy guard. Session expiry clears private request DOM. Existing add-request retry may return completed; accept it without reopening, preserving a newer draft.

Verification of matrix replacement (2026-12-06): intersection/deduplication,
Unspecified, zero cells, exact subset links, safe labels, loading, retry, sign-out
and unpaginated results pass in the owner UI tests. In-app Browser verified the
permanent overview at 320px, 390px and desktop without horizontal document
overflow or internal overview/song-list scrollbars, all 47 songs for Rāma/Hindi,
and all 384 songs via All songs. The full disclosure exposes all 18 languages and
46 subjects; Kannada selects 23 songs, and keyboard navigation reaches the final
Varuṇa/Sahaskritī cell. Numeric totals and names render separately. Backend and deployment
tests pass. Physical phone input and the owner's passkey session were not exercised.



# Visitors

Contract, privacy limits and storage: `docs/OWNER_INTAKE.md`, "Visitor counts". The section uses the same single ink, hairlines and bar lists as the library breakdown; it adds no card, color or dependency. Daily counts are columns (at most 24px wide) on one labelled scale, dense above 100 days. The map answers "roughly where" only; circle area is proportional to visitors, and the country and city lists carry every value. Pointing at or tapping a mark writes its value below the figure; the Daily numbers table and the lists give the same values without a pointer. Refetching keeps the previous figures dimmed; failure removes them instead of showing zero.
