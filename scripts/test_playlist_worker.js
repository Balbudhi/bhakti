#!/usr/bin/env node
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const {Worker} = require('node:worker_threads');
const root = path.resolve(__dirname, '..');
const Queue = require('../assets/queue.js');
const engine = require('../assets/shuffle.js');
const data = {window:{}};
for (const file of ['data/songs.js','data/shuffle-profiles.js']) vm.runInNewContext(fs.readFileSync(path.join(root,file),'utf8'), data);
const songs = JSON.parse(JSON.stringify(data.window.BHAKTI_SONGS));
class Bridge {
  constructor() {
    this.thread = new Worker(`const {parentPort,workerData}=require('node:worker_threads');
      const fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
      globalThis.self=globalThis;globalThis.postMessage=value=>parentPort.postMessage(value);
      globalThis.importScripts=(...urls)=>urls.forEach(url=>vm.runInThisContext(
        new URL(url).pathname==='/assets/shuffle-editions/65535.js' ? workerData.archiveFixture :
        fs.readFileSync(path.join(workerData.root,new URL(url).pathname),'utf8')));
      vm.runInThisContext(fs.readFileSync(path.join(workerData.root,'assets/shuffle-worker.js'),'utf8'));
      parentPort.on('message',data=>globalThis.onmessage({data}));`, {eval:true,workerData:{root,archiveFixture:
      'globalThis.BHAKTI_SHUFFLE={order(items){return {items:items.slice().reverse()};}};window.BHAKTI_SHUFFLE_ARCHIVE='+
      JSON.stringify({id:65535,numbers:songs.slice(0,5).map(x=>x.queueNumber),queueIds:songs.slice(0,5).map(x=>x.queueId),profiles:{}})+';'}});
    this.thread.on('message',data=>this.onmessage?.({data}));
    this.thread.on('error',error=>this.onerror?.({message:error.message,preventDefault(){}}));
  }
  postMessage(value) { this.thread.postMessage(value); }
  terminate() { this.thread.terminate(); }
}
const context = {window:{Worker:Bridge,location:{href:'https://example.org/'}},URL,setTimeout,clearTimeout};
vm.runInNewContext(fs.readFileSync(path.join(root,'assets/shuffle-client.js'),'utf8'),context);
(async()=>{
 const client=context.window.BHAKTI_SHUFFLE_CLIENT;
 assert.equal(typeof client.replay,'function','client must expose asynchronous immutable recipe replay');
 vm.runInNewContext(fs.readFileSync(path.join(root,'assets/shuffle-edition.js'),'utf8'),data);
 const edition=data.window.BHAKTI_SHUFFLE_EDITION;
 const seed=123456789;
 const expected=engine.order(songs,{seed,profiles:data.window.BHAKTI_SHUFFLE_PROFILES.profiles}).items;
 const state=Queue.recordShuffle(Queue.create({mode:'shuffle',items:expected,currentIndex:0,sessionId:'source'}),
   {input:songs,seed,fixedPrefix:0,edition});
 global.window={BHAKTI_SONGS:songs};
 const token=Queue.encode(state);
 assert.equal(token.length,10);
 try {
   const decoded=await client.replay(token);
   const restored=Queue.fromRecipe(decoded.plan,decoded.replayed,songs,'recipient');
   assert.ok(restored);
   assert.deepEqual(restored.items.map(x=>x.queueId),expected.map(x=>x.queueId),'real worker replay must match exact source order');
   assert.equal(Queue.encode(restored),token,'opening the link must not change its representation');
   const historic=Buffer.from([5,255,255,0,0,0,1]).toString('base64url');
   const older=await client.replay(historic);
   assert.deepEqual(Array.from(older.replayed.numbers),songs.slice(0,5).reverse().map(x=>x.queueNumber),'old engine differs deliberately from current edition');
   const after=await client.order(songs,{seed:42,fixedPrefix:1,revision:data.window.BHAKTI_SHUFFLE_REVISION});
   assert.deepEqual(Array.from(after,x=>x.queueId),engine.order(songs,{seed:42,fixedPrefix:1,profiles:data.window.BHAKTI_SHUFFLE_PROFILES.profiles}).items.map(x=>x.queueId),'replay then current ordering must use correct engine/profile pair');
   const again=await client.replay(token);
   assert.deepEqual(Array.from(again.replayed.numbers),restored.items.map(x=>songs.find(s=>s.queueId===x.queueId).queueNumber));
   await assert.rejects(client.replay('not-a-recipe'));
   const abort=new AbortController();abort.abort();
   await assert.rejects(client.replay(token,{signal:abort.signal}),error=>error.name==='AbortError');
 } finally {client.dispose();delete global.window;}
 console.log('real worker: 10-character recipe, exact immutable replay, current/replay switching, invalid input and cancellation passed');
})().catch(error=>{context.window.BHAKTI_SHUFFLE_CLIENT.dispose();console.error(error);process.exitCode=1;});
