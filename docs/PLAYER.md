# Player behaviour

Rules the audio player must keep, and the device problems still open. Read it before
changing playback, the queue, media keys, the service worker or the installed app. Visual
rules are in [DESIGN_STANDARD.md](DESIGN_STANDARD.md).

## Who owns what

- `assets/queue.js`: ordered occurrences, the cursor and session repeat (`off`, `one`, `all`).
  `advance(state, {reason})` tells a natural end, an explicit Next and failed media apart.
  Failure moves forward and never wraps. Removing history keeps the current occurrence.
- `assets/app.js`: the one audio element, which survives navigation, and queue changes.
- `assets/song.js`: play intent, recovery and seeking.
- `assets/media-session.js`: metadata, position, Play/Pause, Previous/Next and seek-to.
  Interval seeking stays disabled because it hides the track buttons on iOS.

## Rules

- **Play and pause.** Show what the audio element is actually doing. A pause by the listener
  or the system, a denied `play()`, a replacement or an interruption always wins over recovery.
  If native Pause precedes its event during startup, the first tap on Play resumes.
  A pending request that has never unpaused can still be cancelled. Once a media
  or lifecycle event sees an unpaused element, honor any subsequent Pause even
  when the original play promise remains unsettled.
- **Track end.** Start the next occurrence on the same element. Accept a pause with `ended`
  true. Never infer the end from a position near it, a pause or a stall. A late event from the
  previous song must not skip or cancel the new one.
- **Installed iPhone playlists.** Keep the active audio session through a track
  change. When another occurrence is due, use native looping and route the
  actual return from the end to the start to the same queue completion handler,
  synchronously. A near-end position alone never advances the queue. Disarm on
  every explicit seek, cancellation, replacement or removal of the successor.
  A final track with repeat off must end normally. Preserve ordinary browser
  playback and never run a second or silent player.
- **Track changes.** Call `play()` on the existing element before reader loading.
  Replacing a source invalidates its timers, promises and pending seek. Avoid an
  extra native pause before loading the successor. A denied start requires a
  gesture. A ready successor whose clock never moves gets one reload.
- **Interrupted transfers.** Recovery belongs to the active request. Preserve the
  current occurrence and latest seek. A scrub supersedes any retry position
  saved after a timeout. Pausing a reconnect before metadata arrives preserves
  the position for Play. Cancelling an initial unplayed lyric seek discards it.
  On a network error reconnect immediately,
  then back off 3, 10, 30 and 60 seconds before offering manual retry. If every
  source fails before metadata, let native fallback finish and retry selection
  before treating the recording as unavailable. Wait offline without spending a
  retry. A real online transition may wake a delayed retry. Cancel on Pause,
  replacement or denial and suspend during a system interruption.
- **Stalls.** Allow 32 seconds for incoming data. Progress events alone cannot
  indefinitely postpone recovery. Bound the number of reloads without real
  playback progress. A ready resume gets four seconds to show sustained
  motion. A decoder adjustment shorter than a quarter second alone does
  not confirm it. Duplicate play notifications for one request must not
  reset that clock. Allow fresh time after buffering or a completed seek.
  Never poll healthy background playback.
- **Lock Screen and Control Center.** In an installed Apple web app
  (`navigator.standalone === true`), let WebKit deliver Play and Pause directly
  to the persistent audio element. Leave the native playback state and clock
  to that element. Request the playback audio session at Play. Publish metadata,
  track commands and the scrubber when playback begins and keep them through pause. A queue
  refresh must preserve this routing. Reconcile native events with the current
  element state. If the element paused while the app was asleep, show Play
  on return even before the pause event arrives. A delayed event must never
  replay a command or cancel a newer start.
  When `playing` arrives first on a ready, unpaused recording after Pause,
  verify clock movement from that event. Never issue a second Play just to
  synchronize the controls.
- **After an app switch.** An ordinary native resume reuses the buffer without
  a scripted seek or a second Play. If the stream was evicted, preserve the
  last paused position through metadata loading and a bounded reconnect.
  If eviction erases the clock before Pause arrives, retain the last observed
  position for this recording. A later scrub, including zero, wins.
  Elsewhere, route explicit Play synchronously from the Media Session handler.
  No application code can run while the OS suspends the entire web process.
- **After a call.** An interruption can leave the page visible and the clock
  advancing silently. The next explicit Play after a reported interruption
  reloads the same recording once at its current position if online. Keep
  buffered audio offline. A lyric tap supplies its own cue. Even without an
  interruption event, Play in the installed iPhone app seeks to the paused
  point in the same gesture. Never start a paused song because a call ended.
- **Failed media.** Try the next source, then move forward; never loop on an unavailable list.
  An idle preload never starts playback.
- **Seeking** keeps the paused state and any later scrub, and works by pointer and keyboard.
  While hidden, keep tracking the recording without updating the page's progress
  slider. Refresh the slider as soon as the page is visible.
- **Keys.** Use the standard track events and leave numbered function keys to the system.
  Never invent a next song for a single page.
- **Following the lyrics.** Movement starts 200 ms before the cue; seeks use the recording's
  own clock. Manual scrolling, unlinking and navigation stop it. Reduced motion is immediate.
- **Updates.** Check for releases in the background. Never reload an open page on
  worker activation or foregrounding. Adopt new HTML on the next normal load.
- **Playlist dismissal.** A tap above the mobile sheet closes only the playlist.
  Keep the reader scroller, queue, audio, position and address intact through the
  exit, including a rapid reopen. A long playlist link pasted into the same
  document decodes in place. An invalid link cannot replace active audio.
  On desktop the whole lyric column including its Play buttons stays within
  the space left of the playlist. The lock and player remain fixed.
- **Large mobile playlists.** Keep the full order in the listening session.
  The mobile sheet renders at most 24 adjacent rows, with no full-height spacer.
  Opening centers the current occurrence. Scrolling in either direction replaces
  offscreen rows while preserving an overlapping row's screen position. Keyboard
  and drag moves operate on the full order even across a window boundary.
  Verify the bounds on open, during exit and after scrolling with a full library.
- **Page recovery.** If an installed app document is actually reloaded, restore
  the last saved time paused only for the same session, occurrence and recording.
  Save it at playlist open and dismissal, pause, seek and backgrounding. A new
  link or a completed song starts fresh. Explicit seeks always take precedence.
- **Installed app.** The player sits in the normal layout below a scrolling area. Never fix or
  translate it, move its audio element, or size the resting shell from a stored viewport.

## Checking a change

Run the queue, controller, media-session and service-worker tests (`song.py check` runs them
all), then test the assembled site at 390 px and desktop. Simulated events and muted playback
do not prove sound on a phone, delivery of media keys or background playback; say which of
those were not tested.

For a Home Screen regression check, start a playlist, lock the phone and
pause from Now Playing. Wait ten seconds, then resume without opening Bhakti.
Verify sound and elapsed time, repeat after two minutes, then try a quick
Pause → Play → Pause. Reopening the app must leave it paused. Test Previous,
Next and scrubbing on the same playlist. Record whether the controls disappear,
wait until the app opens or show an advancing clock without sound.

## Still open

- On iOS, tapping the Lock Screen title can open another installed web app instead
  of Bhakti. The system chooses that destination, and WebKit bugs 267810, 318944 and 321673
  describe it. A fresh install, a new name and manifest changes all failed; do not repeat them.
- The player drifting upward after rotation or restoration on an installed iPhone was rebuilt
  on 18 November 2026. Desktop tests cannot confirm the phone. If it recurs, record the layout,
  viewport and player bounds together before changing anything.

Earlier investigations: [player](history/PLAYER_RELIABILITY.md), [interface](history/UI_REPAIR_TASKS.md).

## Accessible line controls

Each line button names its start on the recording and the opening words in
romanization. Keep the label short and include the time so that a returning
refrain is distinguishable in a list of controls. Selecting ordinary words
must never seek.
