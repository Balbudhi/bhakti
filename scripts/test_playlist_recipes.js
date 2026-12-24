#!/usr/bin/env node
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const Queue = require('../assets/queue.js');
const Engine = require('../assets/shuffle.js');
const context = {window:{}};
vm.runInNewContext(fs.readFileSync('data/songs.js','utf8'),context);
vm.runInNewContext(fs.readFileSync('data/shuffle-profiles.js','utf8'),context);
const songs = JSON.parse(JSON.stringify(context.window.BHAKTI_SONGS));
const profiles = context.window.BHAKTI_SHUFFLE_PROFILES.profiles;
global.window = {BHAKTI_SONGS:songs};
const edition = {id:1,numbers:songs.map(s=>s.queueNumber),queueIds:songs.map(s=>s.queueId)};
const byId = new Map(songs.map(s=>[s.queueId,s]));
const ids = state => state.items.map(s=>s.queueId);
const order = (items,options) => Engine.order(items,{...options,profiles}).items;
function initial(input=songs,seed=123456789) {
  const state=Queue.shuffle(input,()=>0,'initial',(items,fixedPrefix)=>order(items,{seed,fixedPrefix}));
  return Queue.recordShuffle(state,{input,seed,fixedPrefix:0,edition});
}
function received(state,catalogue=songs) {
  const token=Queue.encode(state);
  const plan=Queue.parseRecipe(token);
  const result=plan?Queue.fromRecipe(plan,Queue.replayRecipe(plan,edition,order),catalogue,'recipient')
    :Queue.decode(token,catalogue,'recipient');
  assert.ok(result,`must read exact link ${token}`);
  assert.deepEqual(ids(result),ids(state),'same ordered occurrences');
  assert.equal(result.currentIndex,state.currentIndex,'same cursor');
  assert.equal(result.mode,state.mode,'same construction mode');
  assert.equal(new Set(result.items.map(s=>s.entryId)).size,result.items.length,'distinct duplicate occurrences');
  return result;
}
const base=initial();
assert.equal(Queue.encode(base),'BQABB1vNFQ','full smart shuffle is exactly seven bytes / ten characters');
received(base);
const baseBytes=JSON.stringify(base);
for(const [from,to] of [[5,300],[300,5]]) {
  const changed=Queue.move(base,from,to);
  assert.ok(Queue.encode(changed).length<=22,'one drag is compact in either direction');
  received(changed);
  assert.equal(Queue.encode(Queue.move(changed,to,from)),Queue.encode(base),'undo drops net edits');
}
assert.equal(JSON.stringify(base),baseBytes,'operations do not mutate provenance');
// Net changes live in the URL. Two drags in opposite directions must cost
// about two moves, even when their paths cross hundreds of untouched rows.
// Match retained occurrences by number, preserve a longest increasing
// subsequence of base positions and describe only the other occurrences.
// Dense changes can always use the explicit packed checkpoint.
const crossed=Queue.move(Queue.move(base,5,300),350,20);
assert.ok(Queue.encode(crossed).length<=28,'two crossing drags stay compact');
received(crossed);
assert.equal(Queue.encode(Queue.move(Queue.move(crossed,20,350),300,5)),Queue.encode(base),
  'undo both drags returns the original recipe');
let withCopies=crossed;
for(let i=0;i<12;i++) withCopies=Queue.append(withCopies,base.items[5]);
const copyWidth=Math.max(1,Math.ceil(Math.log2(byId.get(base.items[5].queueId).queueNumber+1)));
const packedCopyChars=Math.ceil(4*Math.ceil(12*copyWidth/8)/3);
assert.ok(Queue.encode(withCopies).length<=36+packedCopyChars,'contiguous repeated inserts remain compact');
received(withCopies);
const afterDuplicates=Queue.move(Queue.remove(Queue.remove(withCopies,22),22),withCopies.items.length-3,10);
received(afterDuplicates);
const dense=Queue.reorder(base,base.items.map(item=>item.entryId).reverse());
assert.ok(Queue.encode(dense).length<=Queue.encode(Queue.create({...dense,recipe:null})).length,
  'dense reversal is no larger than explicit order');
received(dense);
const advanced=Queue.advance(base).state;
received(advanced);
assert.ok(Queue.encode(advanced).length<=14,'cursor does not expand the playlist');
assert.equal(Queue.encode(Queue.previous(advanced).state),Queue.encode(base));
const restored=Queue.restore(JSON.stringify(Queue.move(advanced,5,100)),byId);
assert.equal(Queue.encode(restored),Queue.encode(Queue.move(advanced,5,100)),'session restore retains replay');
received(restored);
received(Queue.append(Queue.playNext(base,songs[5]),songs[5]));
received(Queue.remove(base,4));
received(Queue.clearUpcoming(advanced));
received(initial(songs.filter((_,i)=>i%3===0)));
const almostAll=initial(songs.filter((_,i)=>i!==30));
assert.ok(Queue.encode(almostAll).length<=20,'near-full filtered input encodes the omission');
received(almostAll);
received(initial([...songs.slice(4,40),songs[4],songs[8]]));
received(initial([...songs].reverse()));
// Old edition identity, metadata and membership remain independent of today's catalogue order.
const newer=[{...songs[0],slug:'new-song',queueId:'ffffffff',queueNumber:999999},...songs.slice().reverse()];
global.window.BHAKTI_SONGS=newer;
received(base,newer);
const parsed=Queue.parseRecipe(Queue.encode(base));
const replayed=Queue.replayRecipe(parsed,edition,order);
assert.equal(Queue.fromRecipe(parsed,replayed,songs.slice(1),'missing'),null,'missing song must not silently alter exact replay');
assert.equal(Queue.replayRecipe(parsed,{...edition,id:2},order),null,'wrong archive must fail');
global.window.BHAKTI_SONGS=songs;
let chained=Queue.move(Queue.advance(base).state,5,100);
for(let i=0;i<18;i++) {
  const previous=chained, seed=99+i, fixedPrefix=previous.currentIndex+1;
  const output=Queue.shuffleRemaining(previous,()=>0,(items)=>order(items,{seed,fixedPrefix}));
  chained=Queue.recordShuffle(output,{previous,input:previous.items,seed,fixedPrefix,edition});
  assert.ok(chained.recipe.plan.steps.length <= Queue.MAX_RECIPE_STEPS, "reshuffle work is checkpointed");
  received(chained);
}
// A prefix shuffle without previous recipe still reproduces history and duplicates.
const explicit=Queue.create({mode:'custom',items:[...songs.slice(0,20),songs[2],songs[3]],currentIndex:5,sessionId:'explicit'});
const suffix=Queue.shuffleRemaining(explicit,()=>0,items=>order(items,{seed:17,fixedPrefix:6}));
received(Queue.recordShuffle(suffix,{previous:explicit,input:explicit.items,seed:17,fixedPrefix:6,edition}));
// Played entries may cross the playing occurrence without restarting/moving that occurrence's identity.
const historical=Queue.create({mode:'custom',items:[songs[0],songs[1],songs[0],songs[2]],currentIndex:2,sessionId:'history'});
const playing=historical.items[2].entryId;
const moved=Queue.move(historical,0,3);
assert.deepEqual(ids(moved),[songs[1],songs[0],songs[2],songs[0]].map(s=>s.queueId));
assert.equal(moved.currentIndex,1);
assert.equal(moved.items[moved.currentIndex].entryId,playing);
const fullOrder=Queue.reorder(historical,[historical.items[1].entryId,historical.items[2].entryId,historical.items[3].entryId,historical.items[0].entryId]);
assert.deepEqual(ids(fullOrder),ids(moved));
assert.equal(fullOrder.items[fullOrder.currentIndex].entryId,playing);
assert.throws(()=>Queue.move(historical,2,3),/current/);
assert.throws(()=>Queue.reorder(historical,historical.items.map(()=>playing)),/order/);
// New explicit links have the same fixed-copy contract as recipes.
const exactState=Queue.create({mode:'custom',items:[songs[0],songs[1],songs[0]],currentIndex:1,sessionId:'strict'});
const exactToken=Queue.encode(exactState);
assert.equal(Buffer.from(exactToken,'base64url')[0],6,'explicit fixed copies use strict version 6');
assert.equal(Queue.decode(exactToken,songs.slice(1),'withdrawn'),null,'explicit fixed copy never drops a missing occurrence');
const outOfRange=Buffer.from(exactToken,'base64url');outOfRange[2]=3;
assert.equal(Queue.decode(outOfRange.toString('base64url'),songs,'cursor'),null,'explicit cursor must be in range');
const noSeed=Buffer.from([6,3,0,0,0,0,17]).toString('base64url');
assert.equal(Queue.decode(noSeed,songs,'seed'),null,'strict explicit format has no mutable seed shortcut');
// Maximum-size duplicate playlist remains shareable in the explicit checkpoint form.
const capacity=Queue.MAX_SHARE_ENTRIES;
const large=Queue.create({mode:'custom',items:Array.from({length:capacity},(_,i)=>songs[i%songs.length]),currentIndex:capacity-1,sessionId:'large'});
received(large);
assert.throws(()=>Queue.append(large,songs[0]),new RegExp(String(capacity)));
assert.throws(()=>Queue.playNext(large,songs[0]),new RegExp(String(capacity)));
const otherSong=songs.find(song=>song.slug!==large.items[large.currentIndex].slug);
assert.throws(()=>Queue.playNow(large,otherSong),new RegExp(String(capacity)));
assert.equal(Queue.playNow(large,large.items[0]).items.length,capacity,'moving an existing occurrence remains allowed at capacity');

const huge=Queue.create({mode:'custom',items:Array.from({length:capacity+1},()=>songs[0]),currentIndex:0,sessionId:'huge'});
assert.throws(()=>Queue.encode(huge),/limit|entries/);
assert.equal(Queue.restore(JSON.stringify(huge),byId),null,'oversize session rejected before adoption');
// Public decoder never executes callbacks for malformed input and bounds instruction work.
const bytes=Buffer.from(Queue.encode(base),'base64url');
for(let n=0;n<bytes.length;n++) assert.equal(Queue.parseRecipe(bytes.subarray(0,n).toString('base64url')),null);
for(const invalid of ['', '!', 'A'.repeat(32769), Buffer.concat([bytes,Buffer.from([255])]).toString('base64url'),
  Buffer.from([5,0,0,0,0,0,0]).toString('base64url'), Buffer.concat([bytes,Buffer.from([1,0x80])]).toString('base64url')]) {
  assert.equal(Queue.parseRecipe(invalid),null);
}
assert.equal(Queue.replayRecipe({...parsed,currentIndex:capacity},edition,order),null);
assert.equal(Queue.replayRecipe({...parsed,steps:Array(100).fill({edits:[],seed:1,fixedPrefix:0})},edition,order),null);
assert.equal(Queue.replayRecipe(parsed,edition,items=>items.slice(1)),null,'engine output must preserve occurrences');
assert.equal(Queue.replayRecipe(parsed,edition,items=>items.map(s=>({...s}))),null,'engine callback cannot substitute occurrence identity');
assert.equal(Queue.replayRecipe({...parsed,fixedPrefix:3},edition,items=>items.slice().reverse()),null,'valid permutation must retain fixed prefix');
let invalidCalls=0;
const forbiddenOrder=()=>{invalidCalls++;throw new Error('malformed recipe reached ordering');};
for(const invalidPlan of [
  {...parsed,edits:[[0,capacity,0]]}, {...parsed,edits:[[1,0,capacity]]},
  {...parsed,edits:[[2,capacity,1]]}, {...parsed,input:Array(capacity+1).fill(1)},
  {...parsed,edits:[[2,0,...Array(capacity).fill(1)]]},
  {...parsed,steps:[{edits:[],seed:-1,fixedPrefix:0}]},
]) assert.equal(Queue.replayRecipe(invalidPlan,edition,forbiddenOrder),null);
assert.equal(invalidCalls,0,'invalid indices, counts and values are rejected before engine work');
const legacySeed=Buffer.from([4,3,0,0,0,0,17]).toString('base64url');
const legacyState=Queue.decode(legacySeed,songs,'legacy');
assert.ok(legacyState.shuffleAll,'old v4 seed still opens');
const exactLegacy=Queue.encode(legacyState);
assert.notEqual(Buffer.from(exactLegacy,'base64url')[1],3,'re-sharing does not emit mutable library seed');
assert.deepEqual(ids(Queue.decode(exactLegacy,newer,'legacy-later')),ids(legacyState));
// Deterministic mixed edit sequences exercise duplicate association and diff direction.
let edited=base;
let randomState=1234;
const next=max=>{randomState=(Math.imul(randomState,1664525)+1013904223)>>>0;return randomState%max;};
for(let i=0;i<60;i++) {
  const operation=next(3);
  if(operation===0) {
    const from=1+next(edited.items.length-1);
    edited=Queue.move(edited,from,1+next(edited.items.length-1));
  } else if(operation===1) edited=Queue.append(edited,songs[next(songs.length)]);
  else if(edited.items.length>1) edited=Queue.remove(edited,1+next(edited.items.length-1));
  received(edited);
}
// Replacing at the maximum size cannot temporarily exceed its replay limit.
const wideSongs=Array.from({length:capacity},(_,i)=>({...songs[0],slug:`limit-${i}`,queueId:`limit-${i}`,queueNumber:i}));
const wideEdition={id:2,numbers:wideSongs.map(s=>s.queueNumber),queueIds:wideSongs.map(s=>s.queueId)};
global.window.BHAKTI_SONGS=wideSongs;
const wideInput=Queue.shuffle(wideSongs,()=>0,'wide',(items,fixedPrefix)=>order(items,{seed:22,fixedPrefix}));
let wideState=Queue.recordShuffle(wideInput,{input:wideSongs,seed:22,fixedPrefix:0,edition:wideEdition});
wideState=Queue.append(Queue.remove(wideState,1),wideSongs[0]);
wideState=Queue.move(Queue.move(wideState,5,capacity-5),capacity-3,20);
assert.ok(Queue.encode(wideState).length<=52,'distance does not inflate a sparse edit at capacity');
const widePlan=Queue.parseRecipe(Queue.encode(wideState));
assert.ok(widePlan,'small maximum-size edit stays compact');
const wideReplay=Queue.fromRecipe(widePlan,Queue.replayRecipe(widePlan,wideEdition,order),wideSongs,'wide-received');
assert.ok(wideReplay);
assert.deepEqual(ids(wideReplay),ids(wideState));
global.window.BHAKTI_SONGS=songs;
const corrupt=JSON.parse(JSON.stringify(base));
corrupt.recipe={};
assert.ok(Queue.restore(JSON.stringify(corrupt),byId),'bad provenance can fall back to exact stored items');
process.stdout.write(`playlist recipes: exact seed, edits, editions, history, chains and ${capacity} entries ok (${songs.length} real songs)\n`);
