# Owner page design

One column, at most 940px like the library, in this order: Listening, requests, Library.
Listening leads because the numbers are the reason to open the page.

- One refresh ring in the header reloads everything. The Library section offers Try again
  only after it fails to load.
- Listening opens on All with Songs played, Visitors and the daily chart visible.
  The figures switch the chart, which shows songs first. All uses the lifetime song
  total and shows “Counted since” with its start date under that number. Shorter
  ranges show the date only if counting started in the range, otherwise today's plays.
  Visitor totals cover at most the last 400 days. The map and place lists show only
  historical estimates. All new visits count in the unlocated group.
- Every disclosure is the same ruled row with a chevron. A row that would open nothing is not
  a disclosure. Opening a request adds only the text its row does not already show.
- Explanations live under How this is counted. No section carries standing help text.
- Place lists show five rows and one count each. Songs without a subject or language tag are
  labelled No subject and No language; the empty tag is a finished decision, not missing work.
- Text is larger from 1000px up, so the page is not a phone layout in the middle of a desktop.
- The display font has no letters such as Ś or ḍ. Names from the catalogue use Inter.

Check it at the real sizes: a 402 by 760 viewport at 3x for the phone and the full 1728px
desktop window, with the live catalogue, on day one of counting and with every
disclosure open. The notes below record earlier versions; where they differ, this section
governs.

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

The library breakdown is one complete subject-by-language matrix. Every label
appears from the start, ordered by song count. It scrolls across and down with
sticky row and column headings, retaining the approved large-cell typography.
There is no top-label overview, second matrix, disclosure, or mode switch.
All songs remain accessible through the All songs heading. Song results use
normal page flow without an internal scrollbar or pagination.

Axis totals count the entire catalogue. Each cell counts distinct songs carrying
both labels; missing labels are Unspecified. Counts overlap and must not be summed
to the catalogue total. Fixed count bands (0, 1–5, 6–20, 21–50, 51+) communicate
absolute coverage, not each language's relative preference. Exact counts remain
visible. Separate label and total elements provide a clear typographic hierarchy.

Selecting a cell, row total, or column total reveals every matching song and a
percentage of the whole library. There is no Show more control or pagination.
Refresh resets selection; failure/sign-out clear the matrix and details. Native
headers, one matrix tab stop, and arrow/Home/End navigation remain. Cells are
114px wide on desktop and 100px on mobile, with at least 44px height and the same
13px labels. The matrix occupies up to 75% of the viewport height. Larger layouts
show song results in two columns; phones use one. No new dependencies.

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

Verification of the single complete matrix (2026-12-06): owner UI tests cover
all labels in the main table, current-catalogue dimensions, intersections,
deduplication, Unspecified, zero cells, exact subset links, safe labels, loading,
retry, sign-out and unpaginated results. In-app Browser verified one 46-row,
18-language matrix at desktop and 390px mobile, with readable cells and no
horizontal document overflow. Rāma/Hindi selects 47 songs; Kannada selects 23.
Keyboard navigation reaches the final Varuṇa/Sahaskritī cell and scrolls both
axes. Physical phone input and the owner's passkey session were not exercised.



# Visitors and songs played

Days before songs were counted show no bar and a dash, never zero.

Contract, privacy limits and storage: `docs/OWNER_INTAKE.md`, "Visitor counts". The section uses one ink and hairlines; it adds no card, color or dependency. Daily counts are columns (at most 24px wide) on one labelled scale, dense above 100 days. The map shows historical estimates only. circle area is proportional to visitors, and the country and city lists carry every value. Pointing at or tapping a mark writes its value below the figure; the Daily numbers table and the lists give the same values without a pointer. Refetching keeps the previous figures dimmed; failure removes them instead of showing zero.
