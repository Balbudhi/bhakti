#!/usr/bin/env node
'use strict';
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const context={window:{}};
for(const file of ['data/songs.js','data/shuffle-profiles.js']) vm.runInNewContext(fs.readFileSync(file,'utf8'),context);
const ordinary=require('../assets/shuffle.js');
const portable={module:{exports:{}},Math:Object.assign(Object.create(Math),{log(){throw new Error('implementation-dependent logarithm');}})};
vm.runInNewContext(fs.readFileSync('assets/shuffle.js','utf8'),portable);
const songs=context.window.BHAKTI_SONGS,profiles=context.window.BHAKTI_SHUFFLE_PROFILES.profiles;
for(const seed of [0,1,123456789,4294967295]) {
 const expected=Array.from(ordinary.order(songs,{seed,profiles}).items,x=>x.queueId);
 const result=portable.module.exports.order(songs,{seed,profiles}).items;
 assert.deepEqual(Array.from(result,x=>x.queueId),expected);
}
console.log('portable seeded replay: actual catalogue works without implementation-dependent logarithms');

// Compare the existing logarithmic scale independently at clipping boundaries
// and interior measurement values; the ranking preference is unchanged.
const reference={module:{exports:{}}};
vm.runInNewContext(fs.readFileSync('assets/shuffle.js','utf8').replace(
  'logRatio(clamp(value / 20, 1, 1000)) / centroidScale',
  'clamp(Math.log(value / 20) / Math.log(1000), 0, 1)'),reference);
for(const centroid of [-1,0,1,20,20.00001,50,100,1000,10000,19999,20000,40000]) {
 const profiles={a:{audio:{status:'accepted',physical:{profiles:{end:{centroidHz:centroid}}}}},
   b:{audio:{status:'accepted',physical:{profiles:{beginning:{centroidHz:200}}}}}};
 const pair=[{queueId:'a'},{queueId:'b'}];
 assert.ok(Math.abs(ordinary.score(pair,{profiles})-reference.module.exports.score(pair,{profiles}))<1e-14);
}
