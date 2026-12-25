# Private owner page: release evidence

> Record, not instructions: evidence of past work. Its statuses, commands and next steps are not current. Current documents are listed in [AGENTS.md](../../AGENTS.md#documents).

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
is not evidence of owner enrollment. Bitwarden enrollment and physical iPhone
Now Playing behavior require the owner's device.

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
