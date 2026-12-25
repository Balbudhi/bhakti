# Player reliability

> Record, not instructions: evidence of past work. Its statuses, commands and next steps are not current. Current documents are listed in [AGENTS.md](../../AGENTS.md#documents).

## Outcome and current work

Listeners can remove earlier playlist occurrences, repeat a song or playlist,
and operate playback from their phone's system media controls. Playback state,
seeking and update adoption must preserve the current listening session. Investigate
the reported iPhone Home Screen app cross-launch and floating player without
claiming that a plausible cause is a reproduced device failure.

### Background track changes, resumed sound and cross-platform media controls (2026-12-23)

Start the next queue occurrence on the same audio node at natural completion.
Accept a terminal pause with native `ended` already true if
the final event is delayed. Never infer completion from proximity to the end,
an ordinary pause or a stall. A late event for the old resource cannot skip
or cancel its replacement. Browser history and optional system integrations
must not interrupt a track change.

Check clock motion through the first seconds of a hidden start, including repeat
and a request hidden during startup. Keep the slow-load allowance while seeking
or waiting for data. A ready but frozen clock gets one same-position reconnect.
Stop background checks on forward motion. Respect Pause, replacement, platform
denial and interruption. On explicit Play after an app switch, seek the ready
paused recording to its current point in the gesture, as a lyric tap would.
Preserve paused scrubs, deferred lyrics, replay from the end and user volume.

Refresh native actions when asynchronous playlist restoration finishes.
Use Media Session previous/next actions and standard MediaTrackPrevious and
MediaTrackNext events delivered to the page. Leave all numbered function keys
to the browser and operating system, even when both queue actions are available.
Respect boundaries, repeat, handled keys and editing. Never invent a next song
for a standalone reader.

Exercise the existing DOM, controller, bootstrap and adapter tests first.
Change the controller before its queue callers, harden the adapter independently,
then check their integration on the assembled site. Test native decoding and
desktop and 390 px controls in the in-app Browser. A moving clock cannot prove
sound reached a speaker. Physical key delivery and suspended execution require
device checks.

The assembled player ran three muted hosted recordings in the in-app Browser.
With simulated hidden visibility it advanced before the reader returned and
repeated the same occurrence at zero. On return, Play sought to the paused
position before resuming. The player stayed at the bottom with no horizontal overflow at
390, 768, 1440 and 1920 px. Controlled tests also exercised an unavailable
history API, late completion, a cancelled deferred lyric seek, shared playlist
startup and frozen clocks. All 60,712 ready and deferred line seeks matched
the stored starts in 725 readers. Physical output and OS routing remain untested.

### System Play after pausing in another app (2026-12-18)

Keep the same native audio element. The Media Session Play handler must issue
Play synchronously and retain the latest paused position if the browser evicted
the resource. Also cover a native resume that bypasses the handler. A ready
decoder can accept Play without moving, even when it emits playing. Check the
clock after a resume while hidden. Stop checking after real progress. Allow
one reconnect at the same position on a freeze. A second freeze waits for a
new command. Do not poll healthy hidden playback, advance on a freeze, retry
a denied gesture or override Pause, replacement or an interruption.

Exercise the controller and actual adapter together first. Keep the timer,
position and cancellation in song.js, then route system Play from media-session.js.
Verify the assembled player and queue. A page cannot receive a command the OS
never delivers, or execute recovery while the browser has suspended its process.

The controller tests reproduced a ready, frozen hidden resume, both with a
playing event and with an unresolved promise. They also cover native Play
without the adapter, a pause during reconnect on either side of metadata arrival,
duplicate Play, OS interruption, denial and source replacement. In a local
in-app Browser harness, the registered handlers paused a hosted track, sought
to 47 seconds, and resumed at that point after a forced media reload. The
desktop and 390 px checks used muted playback. These checks do not establish
command delivery or audible output on an actual phone or headphones.

### Buffering across app switches (2026-12-17)

After Play or an automatic track change, keep the native request alive across
visibility changes. The reader and playlist must show the action that cancels
loading. A slow transfer can outlast the old 16-second timeout. Allow 32 seconds
without media or download progress before a single automatic reconnect at the
same position. When offline, wait for connectivity instead of skipping the
queue. A second sustained stall needs an explicit retry. Never fight a pause,
a platform denial, a replacement or an audio interruption. Keep healthy hidden
playback free of polling and leave its reader fetch until the app is visible.

Test the controller with deterministic events first, then the actual queue and
controls. Implement the recovery policy in song.js before connecting the
presentation in app.js and CSS. Check with delayed native responses and the
assembled site. Device suspension remains outside the page's control.

The in-app browser reproduced a premature pause with a 20-second first-byte
delay. With this change the native audio element started at 20.2 seconds.
A separate stalled response recovered on the next request at 32.1 seconds.
A synthetic HTTP 503 before metadata surfaced as a source error with no
MediaError. Once all candidates fail during an active request, allow the same
single reconnect before treating the recording as unavailable. Idle preloads
must never start playback.

The local fixture used a silent WAV, real delayed HTTP responses and the
production player. Simulated visibility and connectivity events also exercised
reconnection, cancellation and repeated server errors. Actual background
execution on a locked phone and OS playback permission remain unverified.

### Installed library and lyric following (2026-12-16)

Give the lamp and About control breathing room below the installed viewport’s
top inset. Keep the player and ordinary browser layout in place. During playback,
begin moving to the next vocal line 200 ms before its cue. Interpolate scroll
and highlight geometry together so the band stays centered between centered
lines, including across reader chunks. Clamp at either end. The actual sung
occurrence and all seek times still use the recording clock. Reduced motion
is immediate. Unlinking, manual scrolling and navigation must stop pending movement.

Keep one native audio element. Reuse an in-flight direct preload, overlap the
first selected recording’s metadata with reader navigation, and keep queue
play independent of reader loading. A transient active network error gets one
same-recording recovery at the interrupted position. Never resume a user pause,
override an autoplay denial or loop on unavailable media. Check with controlled
events, real reader geometry, hosted byte ranges and the assembled application.
The reported Android interruption has no device reproduction yet.

Controlled frame tests cover centering between lines of different heights,
input cancellation, reduced motion and stale writes after navigation. The
in-app browser advanced between two hosted songs, played a valid fallback
after a 404, and stopped on an exhausted list. In a simulated installed layout,
the band stayed centered at 380 px in a 760 px reader while the text moved.
A quick Play tap during a seek exposed premature cancellation. Only scroll
gestures, navigation and layout changes should interrupt that motion.

The 387-song check exercised 30,874 ready and deferred seeks. All 607 media
URLs returned the first 4 KiB via HTTP 206. In 76 M4A files the media precedes
the index. Explicit offsets returned the index for all 76, although suffix-only
ranges returned HTTP 501. These probes do not establish full-file integrity or
phone startup latency. No recordings or cue data changed.

### Previous work (2026-10-28)

Remove the rejected visible ±10-second controls and
restore the compact player geometry from `b3df7865`. Clear timed-seek Media Session
handlers so they do not compete with Previous/Next, retaining native scrubbing,
position state and queue-boundary checks. Preserve the separately shipped offline
cache normalization and deployment regression checks. Production handler tests and all four responsive layout checks pass. Browser
playback advances to a second song and returns to the first; paused scrubbing
remains paused. The 265-song contract audit and 20,540 ready/deferred lyric seeks
pass. The local audio audit passes 275 recordings; six historical trim-evidence
conflicts remain unchanged. Independent review found no blocking findings. The owner (iOS 26.3.1)
confirmed that manifest changes did not fix wrong-PWA title taps; that defect is
unresolved and must not be reported as fixed by this release.

## Interfaces and invariants

- `queue.js` owns ordered occurrences, cursor and session-local `repeat`:
  `off`, `one`, `all`. `advance(state, {reason})` distinguishes natural completion,
  explicit Next and failed media. Failures move forward without wrapping;
  song repeat keeps occurrence identity. Removing history shifts the cursor
  while preserving the current occurrence. Shared URLs exclude repeat preference.
- `app.js` owns the persistent audio node and queue-to-media transitions. Native
  completion calls `advance` with `ended`; explicit Next bypasses repeat-one.
  A same-occurrence repeat calls the playback controller at zero without loading
  sources or replacing the reading view.
- `song.js` owns playback intent, failure and seeking. Explicit retry may reselect
  sources once; automatic queue advancement must not become an unbounded retry.
  Buffering is distinguished from confirmed playback. The progress slider supports
  pointer, keyboard and assistive technology without changing pause state.
- The Media Session adapter receives the audio/controller and queue action callbacks.
  It exposes evidenced metadata, actual playback state, valid duration/position and
  Play/Pause/Previous/Next and seek-to-position commands. Interval seeking is
  explicitly disabled to keep native track navigation available. The operating
  system chooses the displayed controls; absent or partial APIs must not break
  in-app listening.
- PWA updates may reload an idle page but cannot reload a document that has started
  a listening session, even when subsequently paused or backgrounded.
- The visible viewport's height and offset remain in CSS pixels during zoom. Keep
  native magnification and anchor to that visible edge; do not inverse-scale controls.

## Implementation order and evidence

Queue and repeat semantics were specified and regression-tested before the UI caller
changed. Independent investigation then split into media controls, PWA lifecycle,
viewport diagnosis and audio/accessibility. Each owner writes focused tests before
its dependent implementation; the lead owns shared app integration and CSS.

Checks include queue persistence/sharing and boundaries; production completion routing
with the real playback controller and controlled media events; generated queue markup;
partial Media Session APIs; seek bounds/paused state; PWA update lifecycle; viewport
zoom/offset/restore cases; syntax, contract and audio-quality audits. Controlled media
events do not prove native decoding, Safari event ordering or background operation.

The catalogue-wide seek check runs the production renderer, delegated click handler
and playback controller for all 265 published songs: 10,270 occurrence buttons,
including 3,533 returning-reference occurrences and six lazily rendered readers.
All 20,540 ready/deferred-metadata seeks match their exact stored occurrence starts.
This verifies timestamp routing, not a fresh acoustic audit of first syllables.

In-app Browser checks covered 375/390px phones, 768px tablet, 1440px desktop,
1920px large display, 2560px geometry, and 844×390 landscape. Player bottoms match
the viewport and controls remain within their panels. These checks exposed and
fixed a large-display implicit grid column that clipped playlist controls.
Native audio completion restarted the same occurrence with repeat-one and wrapped
the last of two songs to the first with repeat-all. History removal preserved
the playing occurrence; paused keyboard seeking, repeat persistence after reload,
Escape focus return, Back navigation, empty search and expanded filters passed.
The real-CSS fixture passed all 24 supplied viewport/zoom/pan geometry assertions.
No browser console warnings/errors were recorded. Desktop viewport overrides and
supplied geometry do not emulate iPhone pinch input, safe-area hardware, background
media controls, or Safari's occasional stale viewport measurements.

## Unresolved observations

- The owner reconfirmed on 2026-10-28 that Now Playing title taps still open
  TimeCrystals. WebKit reports 267810, 318944 and 321673 remain open; the last
  reproduces across unrelated domains, so moving to another domain is not an
  evidenced cure. The [Media Session specification](https://www.w3.org/TR/mediasession/#user-interface-guidelines)
  exposes no action or target for title taps. The browser owns that routing.
  No additional JavaScript, manifest or service-worker fix is established.
- Both apps already have distinct origin-qualified manifest identities. TimeCrystals'
  inspected local installation code does not register a service worker. Its live site
  returned HTTP 406 during inspection. There is no evidence of a shared web storage or
  service-worker scope causing the reported cross-launch. The user confirmed the
  wrong-app launch happens through the Lock Screen / Control
  Center title, matching the reported platform failure rather than a direct Home
  Screen icon launch. WebKit reports
  [267810](https://bugs.webkit.org/show_bug.cgi?id=267810),
  [321673](https://bugs.webkit.org/show_bug.cgi?id=321673), and
  [318944](https://bugs.webkit.org/show_bug.cgi?id=318944) describe Now Playing
  title taps opening another installed PWA, even across unrelated domains.
  A fresh installation after adding explicit manifest ID helped one reporter;
  other reports persist after reinstall. Bhakti already has an explicit ID.
  This is a reported workaround, not a web-code guarantee. Apple also repaired
  stale native parent-app attribution in [WebKit PR 61189](https://github.com/WebKit/WebKit/pull/61189);
  its shipping iOS version was not established here. Prefer the Bhakti Home
  Screen icon over the affected Now Playing title-tap route.
- Deeper attribution review (2026-10-28): WebKit derives Now Playing ownership
  from the document's native presenting app, not the recording URL or metadata.
  Its [audio-session manager](https://github.com/WebKit/WebKit/blob/46ef5f9666c0aac242e89f4f325c6db15369ad42/Source/WebKit/GPUProcess/media/RemoteAudioSessionProxyManager.cpp#L216)
  shares a session per web process and uses the first page's native audit token.
  That is a plausible process-attribution failure point, not a reproduction of
  this device's cause. Bug 321673 reproduces with `audioSession.type = "playback"`;
  bug 318944 survives reinstallation and top-level audio. Do not ship those as fixes.
  The owner completed the second-install test on iOS 26.3.1: a fresh copy named
  “Bhakti Test” still opens the wrong app from the lock-screen title. Fresh
  installation identity is therefore a failed workaround on this device, not a
  pending test or recommended fix. Do not repeat installation/name/manifest
  changes without new evidence. The report does not isolate which launch-order
  phase failed. No reliable website-only routing fix is established. Safari
  playback would bypass the installed-PWA host but is untested on this device;
  a separately signed native player with native audio ownership is a different
  implementation path, not an existing delivered fix. An iOS update likewise
  has no confirmed resolution for this specific defect.
- WebKit has reported stale visual viewport dimensions after keyboard/rotation changes.
  The zoom fallback in this app has a reproducible arithmetic error; fixing it does
  not establish that every reported unzoomed upward drift has the same cause. Capture
  layout, visual viewport and player bounds together before adding another heuristic.
- Existing broad UI tests fail on historical asset-version/generator/workflow assertions;
  comparison with HEAD found the same 271 failures before and after the repeat change.
  The content contract audit separately flags `kaise-lagaun-tumse-main-preet` metadata
  in already-dirty content work. Preserve that work rather than regenerate the library.
- Local quality audit passed 275 recordings. A live audit found six sole source
  URLs returning 404; their reviewed native AAC recordings exist locally. Restore
  hosting and project audio URLs only, preserving all lyric/translation/timing
  content. The trim audit still reports six historical evidence conflicts; none
  establishes a verified qualifying intro remaining unapplied. Keep those findings
  as content work rather than erase their evidence or claim the library is repaired.
