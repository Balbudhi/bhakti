#!/usr/bin/env node
"use strict";

// Production controller, deterministic clock and native-event seam. This tests
// recovery decisions, NOT iOS audio output. Frozen currentTime despite playing
// is the reported WebKit condition. Distinct cases reject unconditional reload,
// autoplay after pause, unbounded recovery and treating a seek as playback.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const source = fs.readFileSync(require("node:path").join(__dirname, "../assets/song.js"), "utf8");
const code = source.slice(source.indexOf("const PLAYBACK_CONTROLLERS"), source.indexOf("function fmtTime"));
function events(target = {}) {
  const listeners = new Map();
  return Object.assign(target, {
    addEventListener(type, fn) { if (!listeners.has(type)) listeners.set(type, []); listeners.get(type).push(fn); },
    removeEventListener(type, fn) { listeners.set(type, (listeners.get(type) || []).filter(cb => cb !== fn)); },
    dispatchEvent(event) { for (const fn of listeners.get(event.type) || []) fn(event); return !event.defaultPrevented; },
    emit(type) { this.dispatchEvent({ type, target: this }); },
  });
}
function setup({ unsupported = false, throws = false } = {}) {
  let now = 0, id = 0;
  const timers = new Map(), requests = [], problems = [];
  const session = events({ state: "active", type: "auto" });
  if (throws) Object.defineProperty(session, "type", { get: () => "auto", set() { throw Error("unsupported"); } });
  const win = events({ navigator: unsupported ? {} : { audioSession: session },
    performance: { now: () => now },
    setTimeout(fn, delay) { timers.set(++id, { fn, due: now + delay }); return id; },
    clearTimeout(key) { timers.delete(key); },
  });
  const doc = events({ visibilityState: "visible", defaultView: win });
  const audio = events({ ownerDocument: doc, paused: true, ended: false, seeking: false,
    readyState: 4, networkState: 1, currentTime: 42, duration: 240, error: null, loads: 0,
    querySelectorAll: () => [{}],
    play() { this.paused = false; this.emit("play"); return new Promise((resolve, reject) => requests.push({ resolve, reject })); },
    pause() { this.paused = true; this.emit("pause"); },
    load() { this.loads++; this.readyState = 0; this.currentTime = 0; this.error = null; },
  });
  audio.addEventListener("bhakti:playback-problem", e => { problems.push(e.detail); e.preventDefault(); });
  const ctx = vm.createContext({ CustomEvent, Promise, showControlStatus() {} });
  vm.runInContext(code, ctx);
  const playback = ctx.getPlaybackController(audio);
  const tick = ms => {
    const end = now + ms;
    while (true) {
      const next = [...timers].sort((a, b) => a[1].due - b[1].due)[0];
      if (!next || next[1].due > end) break;
      now = next[1].due; timers.delete(next[0]); next[1].fn();
    }
    now = end;
  };
  const start = () => { playback.play(); audio.emit("playing"); };
  const visible = value => { doc.visibilityState = value ? "visible" : "hidden"; doc.emit("visibilitychange"); };
  const bindPlayer = () => {
    const button = events({ classList: { toggle() {} }, setAttribute(k, v) { this[k] = v; } });
    const progress = events({ style: {}, setAttribute() {} });
    audio.dataset = {};
    const controls = { songAudio: audio, apPlayPause: button, apProgress: progress, apProgressBar: progress };
    doc.getElementById = id => controls[id];
    ctx.document = doc;
    vm.runInContext(source.slice(source.indexOf("function fmtTime"), source.indexOf("function snapshotGlobals(")), ctx);
    ctx.setupAudioPlayer();
    return button;
  };
  return { audio, playback, requests, problems, timers, session, win, start, tick, visible, bindPlayer };
}
const flush = () => new Promise(resolve => setImmediate(resolve));
(async () => {
  let app;
  // A call can leave the page visible and even leave the native clock moving.
  // Exercise the actual bottom button. A call ending is never itself a Play.
  for (const before of ["paused", "playing", "native-resume", "scrub", "cancel", "replaced", "offline"]) {
    app = setup();
    app.win.navigator.standalone = true;
    const button = app.bindPlayer();
    app.start();
    app.audio.currentTime = 68.25;
    if (before !== "playing" && before !== "native-resume") button.emit("click");
    app.session.state = "interrupted"; app.session.emit("statechange");
    if (before === "playing") app.audio.pause();
    app.tick(12000);
    app.session.state = "inactive"; app.session.emit("statechange");
    if (before === "native-resume") {
      app.audio.currentTime += 2;
      app.tick(4000);
      assert.equal(button["aria-label"], "Pause");
      button.emit("click");
    }
    assert.equal(app.requests.length, 1);
    assert.equal(app.audio.loads, 0);
    assert.equal(button["aria-label"], "Play");
    if (before === "scrub") app.playback.seek(103.75);
    if (before === "replaced") { app.playback.reset({replacing:true}); app.audio.currentTime = 0; }
    if (before === "offline") app.win.navigator.onLine = false;
    const position = app.audio.currentTime;
    button.emit("click");
    assert.equal(app.requests.length, 2, before + ": one synchronous Play");
    assert.equal(app.audio.loads, ["replaced","offline"].includes(before) ? 0 : 1,
      before + ": renew the interrupted audio stream only on explicit resume");
    if (before === "cancel") {
      button.emit("click");
      app.audio.readyState = 4; app.audio.emit("loadedmetadata");
      assert.ok(app.audio.paused);
      assert.equal(app.requests.length, 2);
      button.emit("click");
    }
    app.audio.readyState = 4; app.audio.emit("loadedmetadata"); app.audio.emit("playing");
    assert.equal(app.audio.currentTime, position, before + ": keep the exact cue");
    button.emit("click"); button.emit("click");
    assert.ok(app.audio.loads <= 1, "A second pause/play must not reload again");
    app.playback.pause();
  }

  // A successful explicit lyric start already gave the decoder a fresh cue.
  app = setup();
  const afterCall = app.bindPlayer();
  app.start();
  app.session.state = "interrupted"; app.session.emit("statechange");
  app.audio.pause();
  app.session.state = "active"; app.session.emit("statechange");
  app.playback.play(38.75, {retry:true});
  app.audio.emit("playing");
  assert.equal(app.audio.currentTime, 38.75);
  afterCall.emit("click"); afterCall.emit("click");
  assert.equal(app.audio.loads, 0, "Do not discard a lyric restart on the next Play");
  app.playback.pause();

  // A scrub while waiting for a second network retry replaces the saved
  // checkpoint, even if the failed decoder still reports the old position.
  app = setup(); app.start();
  for (let attempt = 0; attempt < 2; attempt++) {
    app.audio.error = { code: 2 };
    app.audio.emit("error");
  }
  app.playback.seek(71.5);
  app.tick(3000);
  app.audio.readyState = 1;
  app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 71.5, "Reconnect honours the latest seek");
  app = setup();
  app.start();
  app.audio.error = { code: 2 };
  app.audio.emit("error");
  app.playback.pause();
  app.playback.play(null, { retry: true });
  app.audio.readyState = 1;
  app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 42, "Pausing a reconnect keeps the pre-drop position");
  // A phone can stay nominally online through multiple failed connections.
  // Preserve the checkpoint through several metadata-less loads and cancel
  // every outstanding retry if the user or the system takes control.
  for (const action of ["resume", "pause", "reset", "native", "interrupt", "deny", "online"]) {
    app = setup(); app.start(); app.visible(false);
    app.audio.currentTime = 93.5;
    const drop = () => { app.audio.error = {code:2}; app.audio.emit("error"); };
    drop(); drop();
    assert.equal(app.audio.loads, 1);
    assert.equal(app.playback.isPending(), true, "keep intent after the second network error");
    assert.ok(!app.problems.some(p => p.advance), "do not drain a queue on transient failures");
    app.tick(2999);
    if (action === "native") app.audio.pause();
    if (action === "pause" || action === "reset") app.playback[action]();
    if (action === "interrupt") { app.session.state = "interrupted"; app.session.emit("statechange"); }
    if (action === "online") { app.win.emit("online"); app.win.emit("online"); }
    app.tick(1);
    if (["pause","reset","native","interrupt"].includes(action)) {
      app.tick(120000);
      assert.equal(app.audio.loads,1,action);
      if (action !== "interrupt") continue;
      app.session.state = "active"; app.session.emit("statechange");
    }
    assert.equal(app.audio.loads, 2, action);
    if (action === "deny") {
      app.requests.at(-1).reject({name:"NotAllowedError"}); await flush();
      app.win.emit("online"); app.tick(120000);
      assert.equal(app.audio.loads, 2);
      assert.ok(!app.playback.isPending());
      continue;
    }
    drop(); app.tick(10000);
    assert.equal(app.audio.loads, 3);
    app.audio.readyState = 4; app.audio.emit("loadedmetadata");
    assert.equal(app.audio.currentTime, 93.5, "retry preserves the first checkpoint");
    app.audio.emit("playing");app.audio.currentTime=102;app.audio.emit("timeupdate");
    app.tick(60000); assert.equal(app.audio.loads,3);
    assert.equal(app.timers.size,0);
    app.playback.pause();
  }
  app = setup(); app.start();
  for (const delay of [0,3000,10000,30000,60000,120000]) {
    app.audio.error={code:2};app.audio.emit("error");app.tick(delay);
  }
  assert.equal(app.audio.loads,5,"bounded retries");
  assert.equal(app.playback.isPending(),false);
  assert.ok(!app.problems.some(p=>p.advance));
  app.win.emit("online");app.tick(120000);assert.equal(app.audio.loads,5);

  app = setup(); app.audio.readyState=0;app.playback.play(18);app.visible(false);
  for (let i=0;i<10;i++) {app.tick(12000);app.audio.emit("progress");}
  assert.ok(app.audio.loads>0,"empty progress events cannot hold a load forever");
  app.playback.pause();

  // A TV may leave play() pending without even sending a play event. An
  // explicit Pause or policy denial still takes precedence over recovery.
  for (const action of ["pending", "legacy", "pause", "deny", "latePause"]) {
    app = setup();
    const nativePlay = app.audio.play;
    app.audio.play = function () {
      this.play = nativePlay;
      if (action === "legacy") return;
      return new Promise((resolve, reject) => app.requests.push({ resolve, reject }));
    };
    app.playback.play(null, { handoff: true });
    if (action === "pause") app.audio.emit("pause");
    if (action === "deny") app.requests[0].reject({name: "NotAllowedError"});
    if (action === "latePause") {
      app.audio.paused = false; app.audio.currentTime++; app.tick(4000);
      app.audio.paused = true; app.tick(32000);
      assert.ok(app.audio.paused, "Clock movement ends the pending-start exception");
    }
    await flush();
    app.tick(4000);
    assert.equal(app.audio.loads, ["pending", "legacy"].includes(action) ? 1 : 0, action);
    app.playback.pause();
  }

  // A pending play() can unpause asynchronously. Once the element has
  // actually unpaused, a second Pause wins even before its event arrives.
  for (const signal of ["timeupdate", "progress", "canplay", "waiting", "loadedmetadata", "pageshow", "visible"]) {
    app = setup();
    const nativePlay = app.audio.play;
    app.audio.play = function () {
      this.play = nativePlay;
      return new Promise((resolve, reject) => app.requests.push({ resolve, reject }));
    };
    app.playback.play(null, { fromSystem: true, retry: true });
    app.visible(false);
    app.audio.paused = false;
    if (signal === "waiting") app.audio.readyState = 2;
    if (signal === "visible") app.visible(true);
    else if (signal === "pageshow") app.win.emit(signal);
    else app.audio.emit(signal);
    app.audio.paused = true;
    app.tick(32000);
    assert.equal(app.audio.loads, 0, signal + ": do not replay after native Pause");
    assert.equal(app.playback.isPending(), false);
    assert.equal(app.timers.size, 0);
  }

  // A pair of 503s before metadata may surface only as source events.
  // Do not skip the successor, and stop trying a genuinely missing file.
  for (const recovers of [true, false]) {
    app = setup();
    const candidates = [1, 2].map(() => ({tagName: "SOURCE", parentElement: app.audio}));
    app.audio.querySelectorAll = () => candidates;
    app.audio.readyState = 0;
    app.playback.play(12, { handoff: true });
    app.visible(false);
    for (const delay of [0, 3000, 10000]) {
      for (const target of candidates) app.audio.dispatchEvent({type: "error", target});
      app.requests.at(-2)?.reject({name: "NotSupportedError"});
      await flush();
      app.tick(delay);
      assert.equal(app.problems.length, 0);
    }
    assert.equal(app.audio.loads, 3);
    if (recovers) {
      app.audio.readyState = 4;
      app.audio.emit("loadedmetadata");
      assert.equal(app.audio.currentTime, 12);
      app.audio.emit("playing");
      app.audio.currentTime++;
      app.tick(4000);
      assert.ok(app.playback.isPlaying());
    } else {
      for (const target of candidates) app.audio.dispatchEvent({type: "error", target});
      assert.deepEqual(app.problems.map(p => p.advance), [true]);
    }
    app.playback.pause();
  }

  // A TV can report ready data but neither settle the promise nor move.
  app=setup();app.playback.play(null,{handoff:true});app.tick(4000);
  assert.equal(app.audio.loads,1,"watch a ready successor in a visible player");
  app.audio.readyState=4;app.audio.emit("loadedmetadata");app.audio.emit("playing");
  app.audio.currentTime++; app.tick(4000);
  assert.equal(app.playback.isPlaying(),true);
  app.playback.pause();

  app=setup();
  app.visible(false); app.visible(true); app.win.emit("pageshow");
  assert.equal(app.session.type, "auto", "Opening and restoring a reader must leave other audio alone");
  const playAudio = app.audio.play;
  app.audio.play = function () {
    assert.equal(app.session.type, "playback", "Declare playback in the gesture before native play");
    return playAudio.call(this);
  };
  for (const options of [{ unsupported: true }, { throws: true }]) {
    const other = setup(options); other.start(); assert.equal(other.requests.length, 1); other.playback.pause();
  }
  app.start();
  for (let i = 0; i < 6; i++) { app.audio.currentTime++; app.tick(4000); }
  assert.equal(app.requests.length, 1, "Healthy playback must not be restarted");
  assert.equal(app.audio.loads, 0);
  assert.equal(app.timers.size, 1, "Only one monitor may be live");
  app.visible(false); app.tick(60000);
  assert.equal(app.requests.length, 1, "No background recovery or polling");
  assert.equal(app.timers.size, 0);
  app.visible(true); app.win.emit("pageshow");
  assert.equal(app.timers.size, 1, "Restoration events must coalesce");
  app.tick(4000);
  assert.equal(app.requests.length, 2, "Frozen playback gets one restart");
  assert.equal(app.audio.currentTime, 48, "Recovery retains the exact position");
  assert.equal(app.audio.loads, 0, "First recovery retains native buffered media");
  app.requests[1].resolve(); await flush();
  app.tick(4000);
  assert.equal(app.audio.paused, true, "A second frozen interval becomes actionable Play");
  assert.equal(app.playback.isPending(), false);
  assert.equal(app.playback.isPlaying(), false);
  assert.equal(app.problems.length, 1);
  assert.equal(app.problems[0].advance, false, "Interruption must not skip the song");
  app.tick(60000); assert.equal(app.requests.length, 2, "Recovery is bounded");
  app.playback.play(null, { retry: true });
  assert.equal(app.audio.loads, 1, "Explicit retry reinitializes a still-frozen resource");
  app.audio.readyState = 1; app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 48);
  app.playback.pause(); app.requests[2].resolve(); await flush();
  app.tick(60000); assert.equal(app.requests.length, 3, "Pause cancels recovery");

  app = setup(); app.start(); app.playback.reset(); app.tick(60000);
  assert.equal(app.requests.length, 1, "Replacement cancels old recovery");
  app = setup(); app.start(); app.audio.pause(); app.visible(false); app.visible(true); app.tick(60000);
  assert.equal(app.requests.length, 1, "An OS pause is not permission to resume");
  // Browser/native resume can occur without routing through controller.play().
  app.audio.play(); app.audio.emit("playing");
  assert.equal(app.playback.isPlaying(), true, "Native resume must refresh shared controls");
  app.playback.pause();

  app = setup(); app.start(); app.tick(4000);
  app.audio.emit("pause"); // Native pause from recovery arrives after play().
  app.requests[1].resolve(); await flush();
  assert.equal(app.playback.isPlaying(), true, "Queued pause cannot cancel recovery");
  app.audio.currentTime++; app.tick(4000);
  app.tick(4000);
  assert.equal(app.requests.length, 3, "Real progress permits recovery of a later freeze");
  app.playback.pause();
  app = setup(); app.start(); app.tick(4000);
  app.requests[1].reject({ name: "NotAllowedError" }); await flush();
  assert.equal(app.audio.paused, true);
  assert.equal(app.playback.isPending(), false);
  assert.equal(app.problems[0].advance, false, "Blocked recovery must not advance the queue");
  app.tick(60000); assert.equal(app.requests.length, 2);

  // A hidden pending request still needs recovery. A healthy hidden track
  // above is intentionally different. Progress buys time even before metadata.
  app = setup();
  app.audio.readyState = 0;
  app.playback.play(71);
  app.visible(false);
  for (let i = 0; i < 5; i++) { app.tick(12000); app.audio.emit("progress"); }
  assert.equal(app.audio.loads, 0, "Do not discard incoming data");
  app.tick(32000);
  assert.equal(app.requests.length, 2, "Stalled hidden startup reconnects");
  assert.equal(app.audio.loads, 1);
  app.requests[0].reject({ name: "AbortError" }); await flush();
  app.audio.readyState = 1; app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 71);
  app.audio.readyState = 4; app.audio.emit("playing");
  app.audio.currentTime += 1; app.audio.emit("timeupdate");
  app.tick(60000); assert.equal(app.timers.size, 0);
  assert.equal(app.playback.isPlaying(), true);
  app.playback.pause();

  app = setup(); app.start(); app.visible(false);
  app.audio.readyState = 2; app.audio.emit("waiting");
  app.tick(20000); app.visible(true); app.tick(12000);
  assert.equal(app.audio.loads, 1, "App switches must not reset the stall interval");
  app.audio.readyState = 1; app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 42, "Resume an underrun in place");
  app.playback.pause();

  for (const cancel of ["pause", "reset", "native", "none"]) {
    app = setup(); app.start(); app.visible(false);
    app.win.navigator.onLine = false;
    app.audio.error = {code: 2}; app.audio.emit("error");
    assert.equal(app.audio.loads, 0, "Don't spend a retry offline");
    assert.ok(app.playback.isPending());
    assert.ok(!app.problems.some(problem => problem.advance));
    if (cancel === "native") app.audio.pause();
    else if (cancel !== "none") app.playback[cancel]();
    app.tick(90000);
    app.win.navigator.onLine = true; app.win.emit("online"); app.win.emit("online");
    assert.equal(app.audio.loads, cancel === "none" ? 1 : 0, "Only a live request may resume");
    if (cancel === "none") {
      app.audio.readyState = 1; app.audio.emit("loadedmetadata");
      assert.equal(app.audio.currentTime, 42);
    }
    app.playback.pause();
  }

  // Waiting for data can be the only sign of a disconnected network.
  // Once the browser reports a stall, resume on reconnect even if hidden.
  app = setup(); app.start(); app.visible(false);
  app.win.navigator.onLine = false;
  app.audio.emit("stalled");
  assert.equal(app.playback.isPlaying(), true, "Keep using buffered audio");
  app.audio.readyState = 2; app.audio.emit("waiting"); app.audio.emit("stalled");
  app.win.navigator.onLine = true; app.win.emit("online");
  assert.equal(app.audio.loads, 1);
  app.audio.readyState = 1; app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 42);
  app.audio.readyState = 4; app.audio.emit("playing");
  app.audio.currentTime = 55; app.audio.emit("timeupdate");
  app.audio.error = {code: 2}; app.audio.emit("error");
  assert.equal(app.audio.loads, 2, "A later interruption gets its own recovery");
  app.playback.pause();

  // System Pause can win the race with a retry before the DOM event runs.
  // A network failure that already left the element paused is different.
  for (const path of ["underrun", "offline", "backoff", "alreadyPaused"]) {
    app = setup(); app.start(); app.visible(false);
    if (path === "alreadyPaused") app.audio.paused = true;
    if (path !== "backoff") app.win.navigator.onLine = false;
    if (path === "underrun") {
      app.audio.readyState = 1; app.audio.emit("waiting");
    } else {
      const drop = () => { app.audio.error = {code: 2}; app.audio.emit("error"); };
      drop();
      if (path === "backoff") drop();
    }
    const prior = app.requests.length;
    app.audio.paused = true;
    if (path === "backoff") app.tick(3000);
    else { app.win.navigator.onLine = true; app.win.emit("online"); }
    const recover = path === "alreadyPaused";
    assert.equal(app.requests.length, prior + Number(recover), path);
    assert.equal(app.audio.paused, !recover, path);
    app.playback.pause();
  }

  app = setup(); app.audio.readyState = 0; app.playback.play(63); app.visible(false);
  app.requests[0].reject({name:"AbortError"}); await flush();
  assert.ok(app.playback.isPending(), "An aborted promise alone is not a pause");
  app.audio.readyState = 1; app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 63);
  app.audio.readyState = 4; app.audio.emit("playing");
  assert.ok(app.playback.isPlaying());
  app.playback.pause();

  // Connectivity can return while the process is suspended, without online.
  app = setup(); app.start(); app.visible(false);
  app.win.navigator.onLine = false; app.audio.error = {code:2}; app.audio.emit("error");
  app.win.navigator.onLine = true; app.visible(true); app.win.emit("pageshow");
  assert.equal(app.audio.loads, 1, "Restoration notices a missed online event once");
  app.playback.pause();

  // Failure before metadata is often reported on the source, without MediaError.
  app = setup(); app.audio.readyState = 0; app.playback.play(39);
  app.visible(false); app.win.navigator.onLine = false;
  const sourceNode = {tagName: "SOURCE", parentElement: app.audio};
  app.audio.querySelectorAll = () => [sourceNode];
  app.audio.dispatchEvent({type: "error", target: sourceNode});
  app.requests[0].reject({name:"NotSupportedError"}); await flush();
  assert.ok(app.playback.isPending());
  assert.ok(!app.problems.some(problem => problem.advance));
  app.session.state = "interrupted"; app.session.emit("statechange");
  app.win.navigator.onLine = true; app.win.emit("online");
  assert.equal(app.audio.loads, 0);
  app.session.state = "active"; app.session.emit("statechange");
  assert.equal(app.audio.loads, 1);
  app.audio.readyState = 1; app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 39);
  app.playback.pause();

  app = setup(); app.start(); app.tick(8000);
  app.playback.play(73, { retry: true }); // Reload has not produced metadata.
  assert.equal(app.audio.currentTime, 0);
  app.tick(20000);
  assert.equal(app.audio.paused, false, "Slow metadata must not cancel Play");
  app.tick(12000);
  assert.equal(app.audio.loads, 2, "One automatic reconnect after 32s without data");
  app.tick(32000);
  assert.equal(app.audio.paused, true, "A second full stall offers manual retry");
  app.playback.play(null, { retry: true });
  app.audio.readyState = 1; app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 73, "Timeout must retain a pending lyric seek across retries");
  app.playback.pause();

  app = setup(); app.start(); app.audio.readyState = 2; app.audio.emit("waiting");
  app.tick(4000); assert.equal(app.requests.length, 1, "Buffering is not a frozen decoder");
  app.tick(60000); assert.equal(app.playback.isPending(), false, "Loading cannot strand Cancel loading forever");
  assert.equal(app.audio.paused, true); assert.equal(app.problems[0].advance, false);
  app = setup(); app.start(); app.audio.seeking = true; app.tick(4000);
  assert.equal(app.requests.length, 1, "Do not restart a legitimate seek");
  app.tick(60000); assert.equal(app.audio.paused, true, "A stuck seek also has a bounded wait");
  app = setup(); app.start(); app.session.state = "interrupted"; app.session.emit("statechange"); app.tick(60000);
  assert.equal(app.requests.length, 1, "Do not compete for audio focus during an interruption");
  app.session.state = "active"; app.session.emit("statechange"); app.audio.currentTime++; app.tick(4000);
  assert.equal(app.requests.length, 1, "A healthy native resume needs no recovery");
  app.playback.pause();
  app = setup();
  app.audio.readyState = 0; app.audio.currentTime = 0;
  app.playback.play(112, {retry: true});
  app.visible(false); app.visible(true); app.playback.pause();
  app.audio.readyState = 1; app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 0, "Cancel discards an unplayed lyric seek across app switches");

  // The decoder may become ready while hidden, then stall even after
  // playing. A repeat seek to zero is not evidence the clock advanced.
  for (const path of ["rollover", "repeat", "hideDuringStart", "unsettled"]) {
    app = setup();
    if (path !== "hideDuringStart") app.visible(false);
    app.playback.play(path === "repeat" ? 0 : null);
    if (path === "hideDuringStart") app.visible(false);
    if (path !== "unsettled") {
      app.audio.emit("playing");
      app.requests[0].resolve(); await flush();
    }
    app.tick(4000);
    assert.equal(app.audio.loads, 1, path + ": reconnect a ready hidden startup with no clock movement");
    app.audio.readyState = 4; app.audio.emit("loadedmetadata");
    assert.equal(app.audio.currentTime, path === "repeat" ? 0 : 42);
    app.audio.emit("seeked"); app.audio.emit("playing");
    app.audio.currentTime += 0.5; app.audio.emit("timeupdate");
    app.tick(60000);
    assert.equal(app.requests.length, 2);
    assert.equal(app.timers.size, 0, "Recovered hidden song needs no ongoing checks");
    app.playback.pause();
  }
  // Drive the actual system adapter and controller together. OS Play may be
  // delivered in the background without a foreground visibility transition.
  const adapter = fs.readFileSync(require("node:path").join(__dirname, "../assets/media-session.js"), "utf8");
  const { attach } = await import("data:text/javascript;base64," + Buffer.from(adapter).toString("base64"));
  // Reproduce the reported burst. Delay script work, but allow native media
  // commands to change the element immediately. Only custom handlers queue
  // commands. Native DOM events may arrive later and in a group.
  for (const result of ["paused", "moving", "frozen", "interrupted"]) {
    const finishPaused = result === "paused";
    app = setup();
    const actions = {};
    const session = {setActionHandler(name, handler) { actions[name] = handler; }};
    Object.defineProperty(globalThis, "navigator", { configurable: true,
      value: { standalone: true, mediaSession: session } });
    attach({ audio: app.audio, playback: app.playback, getSong: () => ({slug: "first"}),
      canNext: () => true, canPrevious: () => false });
    app.start();
    app.audio.currentTime = 83.25;
    app.tick(4000); // Retire the original startup check before the OS takes over.
    app.visible(false);
    const delayed = [];
    function command(action) {
      if (actions[action]) delayed.push(actions[action]);
      else {
        app.audio.paused = action === "pause";
        delayed.push(() => app.audio.emit(action));
        if (action === "play") delayed.push(() => app.audio.emit("playing"));
      }
    }
    command("pause");
    assert.ok(app.audio.paused, "Pause must not depend on the JS action queue");
    app.tick(180000);
    command("play");
    assert.equal(app.audio.paused, false, "Resume before the page wakes");
    command("pause");
    if (!finishPaused) command("play");
    for (const task of delayed) task();
    assert.equal(app.playback.isPlaying(), !finishPaused);
    assert.equal(app.audio.currentTime, 83.25);
    assert.equal(app.requests.length, 1, "No extra scripted Play after the page wakes");
    if (result === "moving") app.audio.currentTime += 1;
    if (result === "interrupted") {
      app.session.state = "interrupted"; app.session.emit("statechange");
    }
    app.tick(4000);
    assert.equal(app.audio.loads, result === "frozen" ? 1 : 0, result);
    if (result === "frozen") {
      app.audio.readyState = 4; app.audio.emit("loadedmetadata"); app.audio.emit("playing");
      assert.equal(app.audio.currentTime, 83.25);
    }
    app.tick(60000);
    assert.equal(app.requests.length, result === "frozen" ? 2 : 1, result);
    assert.equal(app.audio.paused, finishPaused || result === "frozen", result);
    assert.equal(app.timers.size, 0, result);
    app.playback.pause();
  }

  function pausedInBackground() {
    const app = setup();
    const actions = {};
    const session = { setActionHandler(action, fn) { actions[action] = fn; } };
    Object.defineProperty(globalThis, "navigator", { configurable: true, value: {mediaSession: session} });
    attach({audio: app.audio, playback: app.playback, getSong: () => ({slug: "bhakti"}),
      canNext: () => false, canPrevious: () => false});
    app.start();
    app.audio.currentTime = 83.25;
    actions.pause();
    app.visible(false);
    app.tick(180000);
    assert.equal(app.requests.length, 1, "Switching apps must not resume a pause");
    return {...app, actions, media: session};
  }
  // Native controls, interruptions and loss of metadata can all move the
  // clock to the beginning without the browser actually looping.
  for (const reason of ["seek", "pause", "interrupted", "evicted", "error", "reset", "wrap"]) {
    app = pausedInBackground();
    let completions = 0;
    app.audio.addEventListener("bhakti:playback-ended", () => completions++);
    app.playback.setContinuation(true);
    app.actions.play();
    app.audio.emit("playing");
    app.audio.currentTime = 239.75;
    app.audio.emit("timeupdate");
    assert.equal(app.audio.loop, true);
    if (reason === "seek") app.actions.seekto({seekTime: 0});
    if (reason === "pause") app.actions.pause();
    if (reason === "interrupted") {
      app.session.state = "interrupted";
      app.session.emit("statechange");
    }
    if (reason === "evicted") { app.audio.readyState = 0; app.audio.emit("emptied"); }
    if (reason === "error") app.audio.error = {code: 2};
    if (reason === "reset") app.playback.reset();
    app.audio.currentTime = 0;
    for (const event of ["seeking", "timeupdate", "seeked"]) app.audio.emit(event);
    assert.equal(completions, reason === "wrap" ? 1 : 0, reason);
    app.playback.pause();
  }
  for (const path of ["handler", "native", "unsettled"]) {
    app = pausedInBackground();
    if (path === "native") app.audio.play();
    else app.actions.play();
    assert.equal(app.requests.length, 2, "Use the OS gesture immediately");
    assert.equal(app.audio.loads, 0, "Try buffered audio first");
    if (path !== "unsettled") {
      app.audio.emit("playing");
      app.requests[1].resolve(); await flush();
    }
    app.tick(4000);
    assert.equal(app.audio.loads, 1, path + ": a frozen hidden resume must recover without reopening");
    assert.equal(app.requests.length, 3);
    app.audio.readyState = 1; app.audio.emit("loadedmetadata");
    assert.equal(app.audio.currentTime, 83.25);
    app.audio.readyState = 4; app.audio.emit("seeked"); app.audio.emit("playing");
    app.tick(4000);
    assert.equal(app.media.playbackState, "paused");
    assert.equal(app.problems.length, 1);
    assert.equal(app.problems[0].advance, false);
    app.tick(60000);
    assert.equal(app.requests.length, 3, "Only one recovery per stuck resume");
  }

  // A long-paused session may signal readiness more than once. Neither
  // a tiny decoder adjustment nor another notification proves that
  // playback continued. The original four-second check still runs.
  for (const path of ["tiny", "play", "playing", "promise", "buffer", "seek", "moving", "pause"]) {
    app = pausedInBackground();
    if (path === "promise") app.actions.play();
    else app.audio.play();
    app.audio.emit("playing");
    app.tick(3200);
    if (path === "buffer") { app.audio.readyState = 2; app.audio.emit("waiting"); }
    app.tick(500);
    if (path === "tiny" || path === "pause") app.audio.currentTime += 0.03125;
    if (path === "pause") app.audio.paused = true;
    if (path === "play" || path === "playing") app.audio.emit(path);
    if (path === "promise") { app.requests[1].resolve(); await flush(); }
    if (path === "buffer") { app.audio.readyState = 4; app.audio.emit("playing"); }
    if (path === "seek") { app.audio.currentTime = 98; app.audio.emit("seeked"); }
    if (path === "moving") {
      for (let i = 0; i < 8; i++) {
        app.audio.currentTime += 0.03125;
        app.audio.emit("timeupdate");
      }
      app.audio.emit("playing");
    }
    app.tick(300);
    const stalled = ["tiny", "play", "playing", "promise"].includes(path);
    assert.equal(app.audio.loads, stalled ? 1 : 0, path + ": honour the ready deadline");
    if (stalled) {
      app.audio.readyState = 4; app.audio.emit("loadedmetadata");
      assert.equal(app.audio.currentTime, path === "tiny" ? 83.28125 : 83.25);
    } else {
      if (path === "buffer" || path === "seek") app.audio.currentTime += 1;
      app.tick(60000);
      assert.equal(app.audio.loads, 0, path);
      assert.equal(app.timers.size, 0, path + ": retire the check");
    }
    app.playback.pause();
  }

  // The element may already have paused again before its pause event is
  // delivered, even when the preceding start never got as far as playing.
  for (const path of ["handler", "native"]) {
    app = pausedInBackground();
    if (path === "native") app.audio.play();
    else app.actions.play();
    app.audio.paused = true;
    app.tick(4000);
    assert.equal(app.audio.loads, 0, path + ": honour a pause before the event arrives");
    app.audio.emit("pause");
    app.tick(60000);
    assert.ok(app.audio.paused);
    assert.equal(app.requests.length, 2);
    assert.equal(app.timers.size, 0);
  }

  // A native resume can fall back to paused before the page wakes. If
  // the pause notification is still queued, return must reconcile state
  // before retiring the timer. The next tap is Play, not Cancel loading.
  for (const signal of ["visibility", "pageshow", "playing", "error"]) {
    app = pausedInBackground();
    const button = app.bindPlayer();
    app.audio.play();
    if (signal === "playing") app.audio.emit("playing");
    app.audio.paused = true;
    if (signal === "pageshow") app.win.emit("pageshow");
    else app.visible(true);
    assert.equal(button["aria-label"], "Play", signal + ": show the actual pause on return");
    assert.equal(app.playback.isPending(), false);
    assert.equal(app.timers.size, 0);
    if (signal === "error") {
      app.audio.error = {code: 2}; app.audio.emit("error");
      app.tick(60000);
      assert.equal(app.audio.loads, 0, "A later error cannot replay the paused song");
    }
    button.emit("click");
    app.audio.emit("pause");
    assert.equal(app.requests.length, 3, "The first tap must start playback");
    assert.equal(app.audio.paused, false);
    app.playback.pause();
  }

  // A native resume can already be playing before a queued play event.
  // The element, the recording and the current pause all matter.
  for (const path of ["moving", "frozen", "stillPaused", "cancel", "replaced", "interrupted"]) {
    app = pausedInBackground();
    const button = app.bindPlayer();
    if (path === "replaced") app.playback.reset({replacing:true});
    if (path !== "stillPaused") app.audio.paused = false;
    if (path === "interrupted") { app.session.state = "interrupted"; app.session.emit("statechange"); }
    app.audio.emit("playing");
    const accepted = !["stillPaused", "replaced", "interrupted"].includes(path);
    assert.equal(button["aria-label"], accepted ? "Pause" : "Play", path);
    assert.equal(app.requests.length, 1, "Observe native playback without issuing Play");
    if (path === "moving") app.audio.currentTime += 1;
    if (path === "cancel") button.emit("click");
    app.tick(3500);
    if (path === "frozen" || path === "cancel") app.audio.emit("play");
    app.tick(500);
    assert.equal(app.audio.loads, path === "frozen" ? 1 : 0, path);
    if (path === "cancel") assert.ok(app.audio.paused);
    if (path !== "frozen") assert.equal(app.timers.size, 0);
    app.playback.pause();
  }

  // Direct tap before either the pause event or a lifecycle notification.
  app = pausedInBackground();
  const resumeButton = app.bindPlayer();
  app.visible(true);
  app.audio.play();
  app.audio.paused = true;
  resumeButton.emit("click");
  app.audio.emit("pause");
  assert.equal(app.requests.length, 3, "The first tap after a native pause must play");
  assert.equal(app.audio.paused, false);
  app.playback.pause();

  // A pending start can pause again before its first clock tick. The old
  // pause event can then arrive after WebKit has resumed the same track.
  app = pausedInBackground();
  app.audio.play();
  app.audio.paused = true;
  app.tick(180000);
  assert.equal(app.playback.isPending(), false, "Retire the observed pause before a delayed event");
  app.audio.paused = false; app.audio.readyState = 1;
  app.audio.emit("pause"); app.audio.emit("play"); app.audio.emit("waiting");
  app.tick(4000);
  assert.equal(app.audio.loads, 0, "The superseded pause cannot age the next native load");
  app.tick(28000);
  assert.equal(app.audio.loads, 1, "The new transfer still has a bounded wait");
  app.playback.pause();

  for (const action of ["healthy", "pause", "nativePause", "interruption", "denied", "reset"]) {
    app = pausedInBackground();
    app.actions.play();
    if (action === "healthy") {
      app.audio.emit("playing");
      app.audio.currentTime += 1;
      app.audio.emit("timeupdate");
    } else if (action === "pause") app.actions.pause();
    else if (action === "nativePause") app.audio.pause();
    else if (action === "reset") app.playback.reset();
    else if (action === "denied") app.requests[1].reject({name:"NotAllowedError"});
    else { app.session.state = "interrupted"; app.session.emit("statechange"); }
    await flush();
    app.tick(60000);
    assert.equal(app.requests.length, 2, action);
    assert.equal(app.timers.size, 0, action + ": no ongoing background polling");
    assert.equal(app.audio.loads, 0);
  }

  // A timeout can leave a retry cue parked even as metadata and the system
  // scrubber return. The most recent explicit seek must supersede that cue.
  for (const target of [0, 102.5]) {
    app = pausedInBackground();
    app.actions.play(); app.tick(4000); app.tick(32000);
    assert.ok(app.audio.paused);
    app.audio.readyState = 1; app.audio.emit("loadedmetadata");
    app.actions.seekto({seekTime: target}); app.audio.emit("seeked");
    app.actions.play();
    app.audio.readyState = 1; app.audio.emit("loadedmetadata");
    assert.equal(app.audio.currentTime, target, "A manual retry must keep the latest scrub");
    app.playback.pause();
  }

  // Eviction can erase the clock before the queued pause. Run both
  // restoration orders, including metadata ready before its DOM event.
  for (const path of ["native", "button", "ready", "readyButton", "earlyMetadata", "scrub", "zero", "replace"]) {
    app = setup();
    app.win.navigator.standalone = true;
    const button = app.bindPlayer();
    app.start(); app.visible(false);
    app.audio.currentTime = 83.25; app.audio.emit("timeupdate");
    app.audio.paused = true;
    if (path === "scrub") app.playback.seek(101.5);
    if (path === "zero") app.playback.seek(0);
    app.audio.readyState = 0; app.audio.currentTime = 0;
    app.audio.emit("emptied"); app.audio.emit("timeupdate");
    if (path === "earlyMetadata") { app.audio.readyState = 1; app.audio.emit("loadedmetadata"); }
    app.audio.emit("pause");
    if (path === "replace") app.playback.reset({replacing:true});
    const useButton = path === "button" || path === "readyButton";
    if (path === "ready" || path === "readyButton") app.audio.readyState = 1;
    if (useButton) button.emit("click");
    else { app.audio.paused = false; app.audio.emit("play"); }
    app.audio.readyState = 1; app.audio.emit("loadedmetadata");
    const expected = path === "scrub" ? 101.5 : ["zero", "replace"].includes(path) ? 0 : 83.25;
    assert.equal(app.audio.currentTime, expected, path + ": restore only the selected recording");
    assert.equal(app.requests.length, useButton ? 2 : 1);
    app.playback.pause();
  }

  // Hidden clock ticks still maintain the checkpoint, but should not
  // rewrite the bottom player's slider and accessibility tree.
  app = setup();
  app.bindPlayer();
  app.start(); app.visible(false);
  const slider = app.audio.ownerDocument.getElementById("apProgress");
  let sliderWrites = 0;
  slider.setAttribute = function (key, value) { sliderWrites++; this[key] = value; };
  for (let i = 0; i < 60; i++) {
    app.audio.currentTime += 0.25;
    app.audio.emit("timeupdate");
  }
  assert.equal(sliderWrites, 0, "Skip hidden slider updates");
  app.visible(true);
  assert.equal(slider["aria-valuenow"], "57", "Refresh the slider on return");
  assert.equal(app.requests.length, 1);
  app.playback.pause();

  app = pausedInBackground();
  app.actions.seekto({seekTime: 102.5});
  app.audio.emit("seeked");
  app.audio.readyState = 0; app.audio.currentTime = 0; app.audio.emit("emptied");
  app.actions.play();
  assert.equal(app.audio.loads, 1, "Restart an evicted paused resource immediately");
  app.audio.readyState = 1; app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 102.5, "Use the most recent paused scrub position");
  app.playback.reset();
  app.audio.readyState = 0; app.audio.currentTime = 0;
  app.actions.play();
  app.audio.readyState = 1; app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 0, "A different song never inherits the paused position");
  app.playback.pause();

  // If metadata returns before the queued play event, the element can be
  // unpaused at zero even though the controller still sees a paused song.
  for (const action of ["resume", "scrub", "replace"]) {
    app = pausedInBackground();
    if (action === "scrub") app.actions.seekto({seekTime: 0});
    if (action === "replace") app.playback.reset({replacing: true});
    app.audio.readyState = 0;
    app.audio.currentTime = 0;
    app.audio.emit("emptied");
    app.audio.paused = false;
    app.audio.readyState = 1;
    app.audio.emit("loadedmetadata");
    app.audio.emit("play");
    assert.equal(app.audio.currentTime, action === "resume" ? 83.25 : 0, action);
    assert.equal(app.requests.length, 1, "No second play call on a native start");
    app.playback.pause();
  }

  // Browser-initiated Play can bypass the adapter. It already owns the
  // gesture. A long pause must not consume the resumed transfer's deadline.
  app = pausedInBackground();
  app.audio.readyState = 0; app.audio.currentTime = 0; app.audio.emit("emptied");
  app.audio.play();
  app.audio.emit("waiting");
  app.tick(3000); app.audio.emit("progress"); app.tick(1000);
  assert.equal(app.audio.loads, 0, "Keep the in-flight native resume after a long pause");
  app.audio.readyState = 1; app.audio.emit("loadedmetadata");
  assert.equal(app.audio.currentTime, 83.25);
  assert.equal(app.requests.length, 2);
  app.playback.pause();

  // Only a fresh native Play after Pause gets the immediate network retry.
  app = setup(); app.start(); app.visible(false);
  const drop = () => { app.audio.error = {code: 2}; app.audio.emit("error"); };
  drop();
  app.audio.readyState = 1; app.audio.emit("loadedmetadata");
  app.audio.pause(); app.audio.play();
  drop();
  assert.equal(app.audio.loads, 2, "A prior request cannot spend the new Play's first retry");
  app.audio.emit("play"); drop();
  app.tick(2999);
  assert.equal(app.audio.loads, 2, "A duplicate play event cannot reset the backoff");
  app.tick(1);
  assert.equal(app.audio.loads, 3);
  app.playback.pause();

  app = pausedInBackground();
  app.actions.play(); app.tick(4000); app.actions.pause();
  app.audio.readyState = 4; app.audio.emit("loadedmetadata");
  assert.equal(app.audio.paused, true);
  app.actions.play();
  assert.equal(app.audio.currentTime, 83.25, "Metadata can arrive between pause and resume");
  app.playback.pause();

  for (const beforeMetadata of [true, false]) {
    app = pausedInBackground();
    app.actions.play(); app.tick(4000);
    assert.equal(app.audio.loads, 1);
    if (!beforeMetadata) {
      app.audio.readyState = 4; app.audio.emit("loadedmetadata"); app.audio.emit("playing");
    }
    app.actions.pause();
    app.audio.networkState = 2; // The existing transfer may still be finishing.
    app.actions.play();
    if (beforeMetadata) {
      app.audio.readyState = 4; app.audio.emit("loadedmetadata"); app.audio.emit("playing");
    }
    assert.equal(app.audio.currentTime, 83.25, "Pause mid-reconnect preserves the original checkpoint");
    assert.equal(app.audio.loads, 1);
    app.tick(4000);
    assert.equal(app.audio.loads, 2, "A fresh Play after Pause gets its own recovery");
    app.audio.readyState = 4; app.audio.emit("loadedmetadata"); app.audio.emit("playing");
    app.actions.play();
    app.tick(4000);
    assert.equal(app.audio.loads, 2, "Repeated Play without Pause cannot replenish the budget");
    app.playback.pause();
  }

  console.log("Playback recovery: session setup, frozen/healthy/loading/seek states, lifecycle, native resume and cancellation passed");
})().catch(error => { console.error(error); process.exitCode = 1; });
