#!/usr/bin/env node
"use strict";

// The real renderer runs against jsdom's parser/tree/focus implementation.
// This verifies DOM ownership, not browser layout or physical touch behavior.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const { JSDOM } = require("jsdom");
const Queue = require("../assets/queue.js");
const source = fs.readFileSync(require.resolve("../assets/app.js"), "utf8");
const dom = new JSDOM("<!doctype html><body><section id='queue'></section></body>");
const { document } = dom.window;
const eventErrors = [];
dom.window.addEventListener("error", event => { eventErrors.push(event.error); event.preventDefault(); });
const sheet = document.getElementById("queue");
const context = vm.createContext({ document, queueSheet: sheet,
  queueState: null, draggedRow: null, resetDragGesture() {},
  playback: { isPlaying: () => false, isPending: () => false },
  escapeHtml: value => String(value ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])),
  CSS: { escape: value => value },
});
vm.runInContext(source.slice(source.indexOf("  const playIcon ="), source.indexOf("  const revealCurrentQueueRow =")), context);
const render = state => { context.queueState = state; vm.runInContext("renderQueueSheet()", context); };
const song = slug => ({ slug, queueId: slug, title: `Śrī ${slug}`, credit: "Singer", audioSources: [] });
let state = Queue.create({ mode: "custom", items: [song("a"), song("b"), song("a"), song("c")], currentIndex: 1, sessionId: "test" });
const rows = () => [...sheet.querySelectorAll(".queue-row")];
const rowFor = entry => sheet.querySelector(`[data-queue-entry-id="${entry}"]`);
const order = () => rows().map(row => row.dataset.queueEntryId);
render(state);
assert.ok(rows()[0].querySelector("[data-queue-drag]"), "Played songs expose the same reorder handle");
assert.equal(rows()[1].querySelector("[data-queue-drag]"), null, "The playing occurrence has no reorder handle");
// Resolve the playlist by slug, even when a saved item has an obsolete byline.
const library = {window: {}, document: {}};
vm.runInNewContext(fs.readFileSync(require.resolve('../data/songs.js'), 'utf8'), library);
vm.runInNewContext(fs.readFileSync(require.resolve('../assets/library.js'), 'utf8'), library);
context.BHAKTI_SEARCH = library.window.BHAKTI_SEARCH;
context.bySlug = new Map(library.window.BHAKTI_SONGS.map(song => [song.slug, song]));
const hymn = context.bySlug.get('ramakrishna-morning-prayer');
const duet = context.bySlug.get('jai-raghunandan-jai-sitaram');
const long = context.bySlug.get('jay-jay-kedara');
const sample = Queue.create({mode: 'custom', items: [{...hymn, credit: 'Svāmī Vivekānanda'}, duet, long],
  currentIndex: 0, sessionId: 'credits'});
render(sample);
const bylines = rows().map(row => row.querySelector('.queue-credit').textContent);
assert.equal(bylines[0], 'Poet Svāmī Virajānanda · Singer Robin Ganguly');
assert.equal(bylines[1], 'Poet Shakeel Badayuni · Singers Asha Bhosle and Mohammed Rafi · Composer Ravi');
assert.ok(bylines[2].includes('Singers ' + new Intl.ListFormat('en-US').format(long.singers)));
// Names must remain readable even when the credit is longer than the row.
const style = document.createElement("style");
style.textContent = fs.readFileSync(require.resolve("../assets/app.css"), "utf8");
document.head.append(style);
for (const row of rows()) {
  const credit = dom.window.getComputedStyle(row.querySelector(".queue-credit"));
  assert.notEqual(credit.whiteSpace, "nowrap", "wrap the full list of contributors");
  assert.notEqual(credit.textOverflow, "ellipsis");
}
render(state);
const originalRows = rows();
const list = sheet.querySelector(".queue-list");
const play = sheet.querySelector('[data-queue-action="queue-play"]');
const idleIcon = play.innerHTML;
context.playback.isPending = () => true;
render(state);
assert.equal(play.getAttribute("aria-label"), "Cancel loading");
assert.notEqual(play.innerHTML, idleIcon, "Cancel loading must not look like Play");
context.playback.isPending = () => false;
render(state);
assert.equal(play.innerHTML, idleIcon);
const handle = originalRows[2].querySelector("[data-queue-drag]");
handle.focus(); list.scrollTop = 71;
const originalControls = [...sheet.querySelectorAll("button")];
render(Queue.cycleRepeat(state));
assert.equal(sheet.querySelector(".queue-list"), list, "Repeat retains the scroll container");
assert.deepEqual(rows(), originalRows, "Repeat retains occurrence rows");
assert.deepEqual([...sheet.querySelectorAll("button")], originalControls, "Repeat retains controls");
assert.equal(document.activeElement, handle);
assert.equal(list.scrollTop, 71);
render(state); // reopening an unchanged playlist must do no row replacement
assert.deepEqual(rows(), originalRows);

state = Queue.append(state, song("d")); render(state);
assert.deepEqual(rows().slice(0, 4), originalRows);
assert.equal(rows().length, 5);
assert.equal(sheet.querySelector('[data-queue-action="queue-play"]'), play);
state = Queue.move(state, 2, 4); render(state);
assert.deepEqual(order(), state.items.map(item => item.entryId));
assert.equal(rowFor(originalRows[2].dataset.queueEntryId), originalRows[2]);
assert.equal(document.activeElement, handle, "Keyboard reorder retains focus on the moved occurrence");
assert.equal(handle.closest(".queue-row").dataset.queueIndex, "4");

state = Queue.advance(state).state; render(state);
assert.equal(sheet.querySelector('[aria-current="true"]').dataset.queueEntryId, state.items[state.currentIndex].entryId);
assert.ok(originalRows[1].querySelector('[data-queue-action="history"]'));
assert.equal(sheet.querySelectorAll('[aria-current="true"]').length, 1);
// Removing a focused earlier occurrence keeps current identity and provides a
// reachable next focus target even when no matching row remains at that index.
const currentId = state.items[state.currentIndex].entryId;
const remove = originalRows[0].querySelector('[data-queue-action="remove"]');
remove.focus(); state = Queue.remove(state, 0); render(state);
assert.equal(rowFor(originalRows[0].dataset.queueEntryId), null);
assert.equal(state.items[state.currentIndex].entryId, currentId);
assert.ok(sheet.contains(document.activeElement));
assert.notEqual(document.activeElement, document.body);
state = Queue.clearUpcoming(state); render(state);
assert.deepEqual(order(), state.items.map(item => item.entryId));
assert.equal(sheet.querySelector('[data-queue-action="next"]').disabled, true);
render(Queue.cycleRepeat(Queue.cycleRepeat(state)));
assert.equal(sheet.querySelector('[data-queue-action="next"]').disabled, false);
// Drive actual production keyboard and pointer handlers across the playback
// boundary. Duplicate song slugs deliberately require occurrence identity.
const frames = new Map(); let frameId = 0;
const timers = new Map(); let timerId = 0;
Object.assign(context, {
  Queue, dragHoldTimer: 0, dragPressTimer: 0, dragMoveFrame: 0,
  pendingDragPoint: null, dragPointerId: null, dragTouchId: null,
  dragInputType: "", dragStartX: 0, dragStartY: 0, dragGrabOffsetY: 0,
  dragVisualY: 0, dragActive: false, dragMoved: false, suppressQueueRowAction: false,
  TOUCH_DRAG_HOLD_MS: 300, DRAG_SLOP_PX: 12,
  requestAnimationFrame(fn) { frames.set(++frameId, fn); return frameId; },
  cancelAnimationFrame(id) { frames.delete(id); },
  setTimeout(fn, delay) { timers.set(++timerId, { fn, delay }); return timerId; },
  clearTimeout(id) { timers.delete(id); }, pulseDragHaptic() {}, animateQueueReorder() {},
  selectAudioSong() { assert.fail("Reordering must not select or reload audio"); },
  attemptPlay() { assert.fail("Reordering must not restart playback"); },
  setQueueState(next) { render(next); },
});
const keyboardStart = source.indexOf('  queueSheet.addEventListener("keydown", event => {');
const dragEnd = source.indexOf('  document.addEventListener("keydown", event => {', keyboardStart);
vm.runInContext(source.slice(keyboardStart, dragEnd), context);
sheet.setPointerCapture = () => {};
sheet.hasPointerCapture = () => false;
const flushFrames = () => {
  const callbacks = [...frames.values()]; frames.clear(); callbacks.forEach(callback => callback());
};
const initial = Queue.create({ mode: "custom", items: [song("a"), song("b"), song("a"), song("c")], currentIndex: 1, sessionId: "input-test" });
const ids = initial.items.map(item => item.entryId);
const currentEntryId = ids[1];
const currentOrder = () => Array.from(context.queueState.items, item => item.entryId);
const checkAnchor = () => {
  assert.equal(context.queueState.items[context.queueState.currentIndex].entryId, currentEntryId);
  assert.equal(sheet.querySelector('[aria-current="true"]').dataset.queueEntryId, currentEntryId);
  assert.equal(sheet.querySelector('[aria-current="true"] [data-queue-drag]'), null);
};
render(initial);
const press = (entryId, key) => {
  const control = rowFor(entryId).querySelector("[data-queue-drag]");
  control.focus();
  control.dispatchEvent(new dom.window.KeyboardEvent("keydown", { key, bubbles: true, cancelable: true }));
  flushFrames();
};
press(ids[0], "ArrowDown");
assert.deepEqual(currentOrder(), [ids[1], ids[0], ids[2], ids[3]], "Played occurrence crosses current into upcoming");
assert.equal(context.queueState.currentIndex, 0);
assert.equal(document.activeElement.dataset.queueDrag, ids[0], "Crossing roles retains keyboard focus");
checkAnchor();
press(ids[0], "ArrowUp");
assert.deepEqual(currentOrder(), ids, "Upcoming occurrence can cross current back into played");
checkAnchor();
press(ids[0], "ArrowUp");
assert.deepEqual(currentOrder(), ids, "Beginning boundary is a no-op");
press(ids[3], "ArrowDown");
assert.deepEqual(currentOrder(), ids, "End boundary is a no-op");

const pointer = (target, type, y) => {
  const event = new dom.window.MouseEvent(type, { bubbles: true, cancelable: true, clientX: 30, clientY: y });
  Object.defineProperties(event, { pointerId: { value: 7 }, pointerType: { value: "mouse" } });
  target.dispatchEvent(event);
};
const geometry = () => {
  sheet.querySelector(".queue-list").getBoundingClientRect = () => ({ top: 0, bottom: 500 });
  rows().forEach(row => { row.getBoundingClientRect = () => {
    const top = rows().indexOf(row) * 80;
    return { top, bottom: top + 80, height: 80 };
  }; });
};
render(initial); geometry();
const playingNode = rowFor(currentEntryId);
const duplicateNode = rowFor(ids[2]);
document.elementFromPoint = () => rowFor(ids[2]);
pointer(rowFor(ids[0]).querySelector("[data-queue-drag]"), "pointerdown", 20);
pointer(sheet, "pointermove", 230);
// Release before the animation frame must still commit the final destination.
pointer(document, "pointerup", 230);
assert.deepEqual(currentOrder(), [ids[1], ids[2], ids[0], ids[3]]);
assert.equal(rowFor(ids[2]), duplicateNode, "Duplicate occurrence is retained separately");
assert.equal(rowFor(currentEntryId), playingNode, "Moving history retains the playing DOM row");
checkAnchor();
// The current row is also a drop destination, allowing the first upcoming slot.
render(initial); geometry();
document.elementFromPoint = () => rowFor(currentEntryId);
pointer(rowFor(ids[0]), "pointerdown", 20);
pointer(sheet, "pointermove", 150);
pointer(document, "pointerup", 150);
assert.deepEqual(currentOrder(), [ids[1], ids[0], ids[2], ids[3]]);
checkAnchor();
// Cancellation restores transient DOM order and leaves queue state unchanged.
render(initial); geometry();
document.elementFromPoint = () => rowFor(ids[2]);
pointer(rowFor(ids[0]), "pointerdown", 20);
pointer(sheet, "pointermove", 230); flushFrames();
pointer(document, "pointercancel", 230);
assert.deepEqual(currentOrder(), ids);
assert.deepEqual(order(), ids);
checkAnchor();
pointer(rowFor(currentEntryId), "pointerdown", 20);
assert.equal(vm.runInContext("draggedRow", context), null, "Current row cannot initiate a drag");
// Touch uses the same destination logic after the established long press. A
// normal scrolling movement before that hold must continue to cancel dragging.
const touch = (target, type, y) => {
  const event = new dom.window.Event(type, { bubbles: true, cancelable: true });
  const point = { identifier: 9, clientX: 30, clientY: y };
  Object.defineProperties(event, {
    touches: { value: type === "touchend" ? [] : [point] },
    changedTouches: { value: [point] },
  });
  target.dispatchEvent(event);
};
render(initial); geometry();
touch(rowFor(ids[0]), "touchstart", 20);
touch(sheet, "touchmove", 60);
assert.equal(vm.runInContext("draggedRow", context), null, "Ordinary touch scrolling cancels a pending hold");
assert.deepEqual(currentOrder(), ids);
touch(rowFor(ids[0]), "touchstart", 20);
const hold = [...timers.values()].find(timer => timer.delay === 300);
assert.ok(hold); hold.fn();
document.elementFromPoint = () => rowFor(currentEntryId);
touch(sheet, "touchmove", 150);
touch(sheet, "touchend", 150);
assert.deepEqual(currentOrder(), [ids[1], ids[0], ids[2], ids[3]], "Held played row can return to upcoming by touch");
checkAnchor();
assert.deepEqual(eventErrors, [], "Production input handlers must complete without suppressed DOM event errors");
console.log("Playlist retained DOM, focus, cross-current keyboard/pointer/touch, duplicate identity, cancellation and boundaries passed");

// A large mobile queue must never build a catalogue-height scrolling layer,
// even transiently on the first open. Exercise mixed row heights and duplicates.
document.body.classList.add("app-shell");
context.matchMedia = query => ({matches:query === "(max-width: 1100px)"});
const full = Queue.create({mode:"custom", items:Array.from({length:926},(_,i)=>song("s"+i%80)),
  currentIndex:463, sessionId:"long"});
render(full);
const checkWindow = () => {
  const mounted = rows();
  assert.ok(mounted.length <= 24 && mounted.length > 5, "mobile row budget exceeded: "+mounted.length);
  assert.equal(list.children.length,mounted.length,"do not substitute a giant spacer for the full queue");
  const first = Number(mounted[0].dataset.queueIndex);
  assert.deepEqual(order(),currentOrder().slice(first,first+mounted.length));
  assert.equal(vm.runInContext("queueRows.size",context),mounted.length);
  return first;
};
checkWindow();
assert.ok(rowFor(full.items[463].entryId).hasAttribute("aria-current"));
const proto=dom.window.HTMLElement.prototype;
Object.defineProperties(proto,{
  offsetHeight:{configurable:true,get(){return this.matches('.queue-row')?80+Number(this.dataset.queueIndex)%3*24:0;}},
  offsetTop:{configurable:true,get(){
    let top=0;
    if(this.matches('.queue-row')) for(let node=this.previousElementSibling;node;node=node.previousElementSibling) top+=node.offsetHeight;
    return top;
  }},
});
Object.defineProperties(list,{
  clientHeight:{value:400},
  scrollHeight:{get(){return this.lastElementChild.offsetTop+this.lastElementChild.offsetHeight;}},
});
const scrollEdge = down => {
  list.scrollTop=down?list.scrollHeight-list.clientHeight:0;
  const anchor=down?list.lastElementChild:list.firstElementChild;
  const before=anchor.offsetTop-list.scrollTop;
  list.dispatchEvent(new dom.window.Event("scroll"));
  assert.equal(anchor.parentElement,list);
  assert.equal(anchor.offsetTop-list.scrollTop,before,"scroll replacement must preserve visible content");
};
const seen = new Set();
for(const down of [true,false]){
  for(let step=0;step<180;step++){
    const first=checkWindow();
    for(const entry of order()) seen.add(entry);
    if(down ? first+rows().length===full.items.length : first===0) break;
    scrollEdge(down);
    assert.ok(down?checkWindow()>first:checkWindow()<first,"must reach the entire playlist");
  }
}
assert.equal(seen.size,926);
assert.equal(checkWindow(),0);
const boundary=rows().length-1;
press(full.items[boundary].entryId,"ArrowDown");
assert.deepEqual(currentOrder(), Queue.move(full,boundary,boundary+1).items.map(x=>x.entryId));
assert.equal(document.activeElement.dataset.queueDrag,full.items[boundary].entryId);
checkWindow();
render(full);
const dragged=rows().at(-3);
const origin=Number(dragged.dataset.queueIndex);
document.elementFromPoint=()=>list.lastElementChild;
pointer(dragged,"pointerdown",40);
pointer(sheet,"pointermove",450);flushFrames();
scrollEdge(true);
assert.equal(dragged.parentElement,list,"keep the held occurrence through edge scrolling");
const destination=Number(list.lastElementChild.dataset.queueIndex);
pointer(sheet,"pointermove",480);pointer(document,"pointerup",480);
assert.deepEqual(currentOrder(), Queue.move(full,origin,destination).items.map(x=>x.entryId));
checkWindow();
assert.deepEqual(eventErrors,[]);
console.log("Mobile playlist stays bounded across 926 occurrences, scrolling, keyboard and drag transitions");
