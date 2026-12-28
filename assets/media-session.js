// The persistent app owns the audio/controller and queue. This adapter only
// publishes their current state and routes native media commands back to them.
export function attach({ audio, playback, getSong, canPrevious, canNext, previous, next }) {
  const session = globalThis.navigator?.mediaSession;
  if (!session) return Object.freeze({ refresh() {}, destroy() {} });

  // A Home Screen web app can have its script callbacks deferred after a
  // pause. WebKit routes unhandled Play/Pause directly to the active element.
  // Its native clock and state must not be overwritten by delayed JS events.
  const nativeTransport = navigator.standalone === true;
  // Until the first real playback, browsing or restoring a Home Screen
  // reader should leave Now Playing alone. Keep controls through pauses.
  let active = !nativeTransport || playback.isPlaying();
  let destroyed = false;
  let metadataKey = null;
  const registered = new Map();
  const listen = (action, handler) => {
    if (registered.has(action) && registered.get(action) === handler) return;
    try {
      session.setActionHandler(action, handler);
      registered.set(action, handler);
    } catch (_) { /* Individual native actions are not supported everywhere. */ }
  };
  const ready = () => audio.readyState >= 1 && Number.isFinite(audio.duration) && audio.duration > 0;
  const syncPosition = () => {
    if (nativeTransport || typeof session.setPositionState !== "function") return;
    try {
      if (!getSong() || !ready() || !Number.isFinite(audio.currentTime)
        || !Number.isFinite(audio.playbackRate) || audio.playbackRate === 0) {
        session.setPositionState();
        return;
      }
      session.setPositionState({
        duration: audio.duration,
        position: Math.max(0, Math.min(audio.duration, audio.currentTime)),
        playbackRate: audio.playbackRate,
      });
    } catch (_) { /* A partially implemented platform must not stop playback. */ }
  };
  const syncPlayback = () => {
    if (nativeTransport) return;
    const state = !getSong() ? "none" : playback.isPlaying() ? "playing" : "paused";
    try { session.playbackState = state; } catch (_) { /* Optional native state. */ }
    syncPosition();
  };
  const seek = (time, fast = false) => {
    if (!getSong() || !ready() || !Number.isFinite(time)) return;
    const position = Math.max(0, Math.min(audio.duration, time));
    playback.seek(position, fast);
    syncPosition();
  };
  const handlers = {
    play: nativeTransport ? null : () => { if (getSong()) playback.play(null, { retry: true, fromSystem: true }); },
    pause: nativeTransport ? null : () => playback.pause(),
    stop: () => { playback.pause(); seek(0); },
    previoustrack: () => { if (getSong() && canPrevious()) previous(); },
    nexttrack: () => { if (getSong() && canNext()) next(); },
    // iOS gives interval-seek controls the slots used by Previous/Next.
    // Explicitly clear them, including when adopting an existing media session.
    // Keep seekto and position state for native progress-bar scrubbing.
    seekbackward: null,
    seekforward: null,
    seekto: details => seek(details?.seekTime, details?.fastSeek === true),
  };

  const refresh = () => {
    if (destroyed || !active) return;
    const song = getSong();
    const key = song ? JSON.stringify([song.slug, song.title, song.credit]) : null;
    if (key !== metadataKey) {
      try {
        if (!song) session.metadata = null;
        else if (typeof globalThis.MediaMetadata === "function") {
          session.metadata = new MediaMetadata({
            title: song.title || "",
            artist: song.credit || "",
            album: "Bhakti",
            artwork: [
              { src: "/assets/icon-192.png", sizes: "192x192", type: "image/png" },
              { src: "/assets/favicon.png", sizes: "512x512", type: "image/png" },
            ],
          });
        }
        metadataKey = key;
      } catch (_) { /* Unsupported metadata must not prevent transport registration. */ }
    }
    for (const [action, handler] of Object.entries(handlers)) {
      const enabled = Boolean(song) && (action !== "previoustrack" || canPrevious())
        && (action !== "nexttrack" || canNext());
      listen(action, enabled ? handler : null);
    }
    syncPlayback();
  };
  const onPlaying = () => {
    if (audio.paused || audio.ended) return;
    active = true;
    audio.removeEventListener("playing", onPlaying);
    refresh();
  };
  if (!active) audio.addEventListener("playing", onPlaying);
  const stateEvents = nativeTransport ? [] : ["bhakti:playback-state", "playing", "pause", "ended", "emptied"];
  const positionEvents = nativeTransport ? [] : ["loadedmetadata", "durationchange", "timeupdate", "seeked", "ratechange"];
  for (const event of stateEvents) audio.addEventListener(event, syncPlayback);
  for (const event of positionEvents) audio.addEventListener(event, syncPosition);
  refresh();

  return Object.freeze({
    refresh,
    destroy() {
      if (destroyed) return;
      destroyed = true;
      audio.removeEventListener("playing", onPlaying);
      if (!active) return;
      for (const event of stateEvents) audio.removeEventListener(event, syncPlayback);
      for (const event of positionEvents) audio.removeEventListener(event, syncPosition);
      for (const action of registered.keys()) listen(action, null);
      try { session.metadata = null; } catch (_) {}
      if (!nativeTransport) {
        try { session.playbackState = "none"; } catch (_) {}
        try { session.setPositionState?.(); } catch (_) {}
      }
    },
  });
}
