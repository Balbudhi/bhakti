#!/usr/bin/env node
'use strict';
// A filtered recipe must survive a release and recover the exact old order,
// even when a plausible but different live filter would produce a valid list.
const assert = require('node:assert/strict');
const Queue = require('../assets/queue.js');
const Engine = require('../assets/shuffle.js');
const songs = Array.from({length:726}, (_, i) => ({
  queueId:'s'+i, slug:'song-'+i, queueNumber:734-i,
}));
global.window = {BHAKTI_SONGS:songs};
const indices = predicate => songs.flatMap((_, i) => predicate(i) ? [i] : []);
const edition = {id:57, numbers:songs.map(s=>s.queueNumber), queueIds:songs.map(s=>s.queueId),
  facets:[indices(i=>i%10===0), indices(i=>i%3===0), indices(i=>i%5===1), indices(i=>i<500)]};
const seed = 0xdeadbeef;
const ids = s => s.items.map(x=>x.queueId);
const order = (items, options) => Engine.order(items,options).items;
const start = (input, groups, baseline=false) => {
  const state = Queue.shuffle(input,()=>0,'session',items=>order(items,{seed}));
  return Queue.recordShuffle(state,{input,seed,edition,groups,baseline});
};
function check(state, max, archive=edition, rank=order) {
  const token = Queue.encode(state);
  assert.ok(token.length <= max, 'excessive token length '+token.length+' > '+max);
  const plan = Queue.parseRecipe(token);
  assert.ok(plan,'must have a replayable recipe');
  const replay = Queue.replayRecipe(plan,archive,rank);
  assert.ok(replay);
  const received = Queue.fromRecipe(plan,replay,songs.slice().reverse(),'other');
  assert.deepEqual(ids(received),ids(state));
  assert.equal(received.currentIndex,state.currentIndex);
  assert.equal(received.mode,state.mode);
  assert.equal(Queue.encode(received),token);
  const saved = Queue.restore(JSON.stringify(received),songs);
  assert.equal(Queue.encode(saved),token);
  return plan;
}
const facet = songs.filter((_,i)=>i%10===0);
const simple = start(facet);
check(simple,12);
const progressed = Queue.create({...simple,currentIndex:18});
const plan = check(progressed,14);
assert.equal(Queue.replayRecipe(plan,{...edition,facets:[]},order),null);
assert.equal(Queue.replayRecipe(plan,{...edition,id:58},order),null);
const combo = songs.filter((_,i)=>(i%3===0||i%5===1)&&i<500);
check(start(combo,[[1,2],[3]]),22);
check(start(facet,[[1]]),12); // stale hint cannot broaden the exact input
const scattered = songs.filter((_,i)=>((i*367+31)%727)<73);
check(start(scattered,[[0]]),85);
check(start(songs.slice(12)),38);
check(Queue.playNext(Queue.move(progressed,3,42),songs[0]),32);
const noScoring = () => assert.fail('random baseline cannot be replayed as Smart Shuffle');
check(start(facet,undefined,true),12,edition,noScoring);
check(start(songs,undefined,true),11,edition,noScoring);
// Repeated suffix shuffles at the same cursor reuse the same canonical pool.
let current = progressed;
for(let i=1;i<=16;i++) {
  const previous=current, fixedPrefix=current.currentIndex+1;
  let input;
  const result=Queue.shuffleRemaining(previous,()=>0,items=>{
    input=Queue.canonicalTail(items,fixedPrefix,edition);
    return order(input,{seed:i,fixedPrefix});
  });
  current=Queue.recordShuffle(result,{input,previous,seed:i,fixedPrefix,edition,canonical:true,baseline:i%2===1});
  assert.deepEqual(ids(current).slice(0,fixedPrefix),ids(progressed).slice(0,fixedPrefix));
  check(current,27);
}
// A received literal order or another edition has no usable seed. Keep the
// heard prefix verbatim and recover the tail from the selected membership.
const literal = Queue.create({...progressed,recipe:null});
let input;
const again = Queue.shuffleRemaining(literal,()=>0,(items,fixedPrefix)=>{
  input=Queue.canonicalTail(items,fixedPrefix,edition);
  return order(input,{seed,fixedPrefix});
});
const checkpoint=Queue.recordShuffle(again,{previous:literal,input,seed,fixedPrefix:19,edition,canonical:true});
check(checkpoint,52);
const restored = Queue.restore(Queue.serialize(checkpoint),songs);
assert.deepEqual(restored.items,checkpoint.items);
assert.equal(Queue.encode(restored),Queue.encode(checkpoint));
assert.ok(!Queue.serialize(checkpoint).includes('audioSources'));
const raw=Buffer.from(Queue.encode(simple),'base64url');
for(let i=0;i<raw.length;i++) assert.equal(Queue.parseRecipe(raw.subarray(0,i).toString('base64url')),null);
assert.equal(Queue.parseRecipe(Buffer.concat([raw,Buffer.of(0)]).toString('base64url')),null);
// A catalogue beyond the former 4096 guard and the widest legal permanent IDs.
assert.ok(Queue.MAX_SHARE_ENTRIES>=16384);
const huge=Array.from({length:Queue.MAX_SHARE_ENTRIES},(_,i)=>({...songs[0],queueId:'h'+i,slug:'h'+i,queueNumber:0xffffffff-i}));
global.window.BHAKTI_SONGS=huge;
const exact=Queue.create({mode:'custom',items:huge,currentIndex:huge.length-1,sessionId:'huge'});
const decoded=Queue.decode(Queue.encode(exact),huge,'new');
assert.deepEqual(ids(decoded),ids(exact));
assert.equal(decoded.currentIndex,huge.length-1);
const bigEdition={id:501,numbers:huge.map(x=>x.queueNumber),queueIds:huge.map(x=>x.queueId)};
const overBudget={...plan,editionId:501,selection:null,steps:[1,2].map(seed=>({seed,fixedPrefix:1,edits:[],canonical:true}))};
let calls=0;
assert.equal(Queue.replayRecipe(overBudget,bigEdition,items=>{calls++;return items;}),null);
assert.equal(calls,0);
console.log('Playlist scaling, selectors, interrupted and repeated shuffle, and wide permanent numbers passed');
