#!/usr/bin/env node
'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const RealQueue=require('../assets/queue.js');
const source=fs.readFileSync(require.resolve('../assets/app.js'),'utf8');
const songs=['a','b','c'].map((slug,i)=>({slug,queueId:String(i),queueNumber:i,audioSources:[{src:`https://media.example/${slug}.m4a`,type:"audio/mp4"}]}));
const sharedState=RealQueue.create({mode:'shuffle',items:[songs[2],songs[0],songs[1]],currentIndex:1,sessionId:'shared'});
function setup({sourceAudio=false,staleAudio=false}={}) {
 let resolve,reject;
 const pending=new Promise((a,b)=>{resolve=a;reject=b;});
 const urls=[],messages=[],selected=[],shown=[];
 let sources=sourceAudio?[{src:staleAudio?"https://example.org/songs/c/audio.m4a":songs[2].audioSources[0].src,type:"audio/mp4"}]:[];
 const context=vm.createContext({URL,AbortController,console,
  Queue:{...RealQueue,parseRecipe:()=>({editionId:1}),fromRecipe:()=>sharedState},
  window:{BHAKTI_SHUFFLE_CLIENT:{replay:()=>pending}},location:{href:'https://example.org/songs/c/?queue=BQABB1vNFQ',origin:'https://example.org'},songPath:slug=>`/songs/${slug}/`,
  sessionStorage:{getItem:()=>null},SESSION_KEY:'x',byQueueId:new Map(songs.map(x=>[x.queueId,x])),bySlug:new Map(songs.map(x=>[x.slug,x])),
  queueState:null,currentSong:null,view:'song',pathSlug:()=> 'c',newSessionId:()=> 'new',
  sharedReplayRequest:null,unresolvedPlaylist:null,shuffleRequest:null,systemMedia:null,queueSheet:{hidden:true},
  persistQueue(){},hideStatus(){},showStatus:x=>messages.push(x),audio:{querySelector:()=>sources[0]||null,querySelectorAll:()=>sources,dataset:{}},
  selectAudioSong:x=>{selected.push(x);sources=x.audioSources;},player:{hidden:true},document:{body:{classList:{add(){}}}},
  renderQueuePill(){},updateViewToggle(){},replaceHistoryMarker:()=>urls.push(context.queueState),
  requestAnimationFrame(){},setPlayerHeight(){},hidePlayer(){},showSong:slug=>shown.push(slug),
 });
 vm.runInContext(source.slice(source.indexOf('  const cancelShuffle ='),source.indexOf('  const runShuffle =')),context);
 vm.runInContext(source.slice(source.indexOf('  const setQueueState ='),source.indexOf('  const resolvedSources =')),context);
 vm.runInContext(source.slice(source.indexOf('  const resolvedSources ='),source.indexOf('  const attemptPlay =')),context);
 vm.runInContext(source.slice(source.indexOf('  const initializeState ='),source.indexOf('  document.addEventListener("bhakti:add-to-queue"')),context);
 return {context,urls,messages,selected,shown,resolve,reject,start:()=>vm.runInContext('initializeState()',context)};
}
function installNavigation(test) {
 const roots=new Map();
 Object.assign(test.context,{
  viewRequest:0,libraryPlace:{top:0,link:null},readerScrollY:0,visibleSongSlug:'c',contentScrollY:()=>0,scrollContentTo(){},
  playback:{isPlaying:()=>false,isPending:()=>false},
  ensureSongRoot:slug=>new Promise(resolve=>roots.set(slug,resolve)),
  ensureLibraryRoot:()=>new Promise(resolve=>roots.set('library',resolve)),
  loadSongData:async slug=>({meta:{title:slug}}),transitionTo:async (root,direction,mount)=>mount(),cacheSongData(){},
  route(){},
 });
 test.context.window.BHAKTI_READER={setSong(){},setVisible(){}};
 test.context.window.BHAKTI_LIBRARY={mount(){return {selectFilter(){}};}};
 vm.runInContext(source.slice(source.indexOf('  const showLibrary ='),source.indexOf('  const addSongToPlaylist =')),test.context);
 return roots;
}
(async()=>{
 const ok=setup(),loading=ok.start();
 assert.equal(ok.urls.length,0,'must preserve incoming recipe URL while worker loads');
 ok.resolve({plan:{},replayed:{}});await loading;
 assert.equal(ok.context.queueState,sharedState,'shared order/cursor wins over mismatched pathname');
 assert.equal(ok.selected.at(-1).slug,'a');assert.equal(ok.shown.at(-1),'a');
 // The adapter can attach without a queue while shared replay is pending.
 const matching=setup({sourceAudio:true}),loadingMatching=matching.start();
 matching.context.Queue.fromRecipe=()=>({...sharedState,currentIndex:0});
 let refreshed;
 matching.context.systemMedia={refresh(){refreshed=matching.context.currentSong?.slug;}};
 matching.resolve({plan:{},replayed:{}});await loadingMatching;
 assert.deepEqual(matching.selected,[]);
 assert.equal(refreshed,'c','Native actions must be refreshed even if audio is already selected');
 const stale=setup(),waiting=stale.start();
 const newer=RealQueue.standalone(songs[1],'new');stale.context.queueState=newer;
 stale.resolve({plan:{},replayed:{}});await waiting;
 assert.equal(stale.context.queueState,newer,'late replay must not replace a newer user queue');
 const failed=setup(),failure=failed.start();failed.reject(new Error('offline'));await failure;
 assert.ok(failed.messages.some(x=>/load|open/i.test(x)&&/again|retry/i.test(x)),'failed replay gives retry guidance');
 assert.equal(failed.context.unresolvedPlaylist,'BQABB1vNFQ','failed replay keeps original link for retry');
 // Actual navigation callers must invalidate replay at the start of user
 // intent, even when their own reader fetch has not completed yet.
 const navigation=setup(),roots=installNavigation(navigation),navBoot=navigation.start();
 const navigated=vm.runInContext('showSong("b")',navigation.context);
 navigation.resolve({plan:{},replayed:{}});await navBoot;
 assert.equal(navigation.context.queueState,null,'replay cannot supersede pending reader navigation');
 assert.equal(roots.has('a'),false,'replay must not launch its own stale reader navigation');
 roots.get('b')({});await navigated;
 assert.equal(navigation.context.currentSong.slug,'b','user-selected reader establishes its standalone queue');
 assert.equal(navigation.context.unresolvedPlaylist,null);
 const library=setup(),libraryRoots=installNavigation(library),libBoot=library.start();
 const browsed=vm.runInContext('showLibrary()',library.context);
 library.resolve({plan:{},replayed:{}});await libBoot;
 libraryRoots.get('library')({});await browsed;
 assert.equal(library.context.view,'library');assert.equal(library.context.queueState,null);
 assert.equal(library.context.unresolvedPlaylist,null);
 // The original HTML audio can be played before worker loading completes.
 // Its early identity and production play handler give that action ownership.
 const playing=setup({sourceAudio:true}),audioHandlers=new Map();
 playing.context.audio.addEventListener=(name,fn)=>audioHandlers.set(name,fn);
 Object.assign(playing.context,{updateQueuePlayback(){},advanceQueue(){}});
 const audioStart=source.indexOf('  audio.addEventListener("bhakti:playback-state"');
 vm.runInContext(source.slice(audioStart,source.indexOf('  window.addEventListener("popstate"',audioStart)),playing.context);
 const playBoot=playing.start();
 assert.equal(playing.context.audio.dataset.songSlug,'c','initial audio identity must exist before replay yields');
 audioHandlers.get('play')();
 const userPlayback=playing.context.queueState;
 assert.equal(userPlayback.items[userPlayback.currentIndex].slug,'c');
 playing.resolve({plan:{},replayed:{}});await playBoot;
 assert.equal(playing.context.queueState,userPlayback);
 assert.deepEqual(playing.selected,[],'late replay must not select/reset already playing media');
 // A fresh direct entry with stale HTML sources must use the reviewed
 // catalogue before asynchronous playlist work yields to a user Play gesture.
 const outdated=setup({sourceAudio:true,staleAudio:true});
 outdated.context.location.href='https://example.org/songs/c/';
 await outdated.start();
 assert.equal(outdated.selected.length,1,'Stale initial HTML sources are replaced exactly once');
 assert.equal(outdated.selected[0].audioSources[0].src,'https://media.example/c.m4a');
 const valid=setup({sourceAudio:true});
 valid.context.location.href='https://example.org/songs/c/';
 await valid.start();
 assert.deepEqual(valid.selected,[],'Matching initial sources preserve native preload/playback');
 // Only a matching tab and link may reuse local playback state. Reloading
 // must not need network access or silently discard the local repeat preference.
 const reload=setup();
 const saved=RealQueue.cycleRepeat(sharedState);
 reload.context.history={state:{bhaktiSessionId:saved.sessionId}};
 reload.context.Queue.restore=()=>saved;
 reload.context.Queue.encode=()=> 'BQABB1vNFQ';
 reload.context.window.BHAKTI_SHUFFLE_CLIENT.replay=()=>{throw Error('offline');};
 await reload.start();
 assert.equal(reload.context.queueState,saved);
 assert.equal(reload.context.queueState.repeat,'one');
 const incoming=setup();
 incoming.context.history={state:{}};
 incoming.context.Queue.restore=()=>saved;
 incoming.context.Queue.encode=()=> 'BQABB1vNFQ';
 incoming.resolve({plan:{},replayed:{}});
 await incoming.start();
 assert.equal(incoming.context.queueState,sharedState,'an incoming link cannot inherit repeat');
 const changed=setup();
 changed.context.history={state:{bhaktiSessionId:saved.sessionId}};
 changed.context.Queue.restore=()=>saved;
 changed.context.Queue.encode=()=> 'different';
 changed.resolve({plan:{},replayed:{}});
 await changed.start();
 assert.equal(changed.context.queueState,sharedState,'a changed URL wins even in the same session');
 // Back/Forward retains the listening session, so its old URL must be updated
 // to that session's actual queue without adding another history entry.
 const historyWrites=[];
 const historyContext=vm.createContext({URL,Queue:{encode:()=> 'current-order'},queueState:sharedState,
  unresolvedPlaylist:null,queueIsVisible:()=>true,view:'song',songPath:slug=>`/songs/${slug}/`,
  location:{origin:'https://example.org',pathname:'/songs/a/'},
  history:{state:{},replaceState:(state,title,url)=>historyWrites.push(['replace',url]),
   pushState:()=>assert.fail('Back/Forward must not push history')},
 });
 vm.runInContext(source.slice(source.indexOf('  const playlistUrl ='),source.indexOf('  const setQueueState =')),historyContext);
 vm.runInContext(source.slice(source.indexOf('  const route ='),source.indexOf('  const showLibrary =')),historyContext);
 vm.runInContext('route("song","a","none")',historyContext);
 assert.deepEqual(historyWrites,[['replace','/songs/a/?queue=current-order']]);
 // Long links never send unbounded query strings to the static host.
 const long='a'.repeat(2400);
 historyContext.Queue.encode=()=>long;
 vm.runInContext('route("song","a","none")',historyContext);
 const href='https://example.org'+historyWrites.at(-1)[1];
 assert.equal(new URL(href).search,'');
 assert.equal(new URL(href).hash,'#queue='+long);
 const hash=setup();
 hash.context.location.href=href;
 let captured;
 hash.context.window.BHAKTI_SHUFFLE_CLIENT.replay=async token=>{captured=token;return {plan:{},replayed:{}};};
 await hash.start();
 assert.equal(captured,long);
 const reader=fs.readFileSync(require.resolve('../assets/song.js'),'utf8');
 const canonical=reader.slice(reader.indexOf('function canonicalSongUrl()'),reader.indexOf('let controlStatusTimer'));
 const copy=url=>vm.runInNewContext(canonical+';canonicalSongUrl()',{
   window:{location:new URL(url)},URL,PAGE_META:{slug:'a'}});
 assert.equal(copy(href),href);
 assert.equal(copy('https://example.org/?unrelated=x&queue=abc#other'),'https://example.org/songs/a/?queue=abc');
 // History can reject writes during frequent navigation. Share the current
 // snapshot even when the last address bar write was rate-limited.
 assert.equal(vm.runInNewContext(canonical+';canonicalSongUrl()',{
   window:{location:new URL(href),BHAKTI_APP:{playlistUrl:path=>path+'?queue=fresh'}},
   URL,PAGE_META:{slug:'a'}}),'https://example.org/songs/a/?queue=fresh');
 // A freshly pasted fragment on the same pathname must run bootstrap. The
 // existing Back/Forward entries above keep local ownership.
 const pop=source.slice(source.indexOf('  window.addEventListener("popstate"'),source.indexOf('  document.addEventListener("visibilitychange"',source.indexOf('  window.addEventListener("popstate"')));
 let handler,loads=0,routes=0;
 const fragment=setup({sourceAudio:true});
 const f=fragment.context;
 f.window.addEventListener=(name,fn)=>{handler=fn;};
 f.location={href,hash:'#queue='+long,reload:()=>loads++};
 f.showSong=()=>routes++;
 f.queueState=sharedState;f.currentSong=songs[0];f.audio.dataset.songSlug='a';
 f.pathSlug=()=> 'a';f.Queue.encode=()=>long;
 f.history={state:null};
 f.closeQueue=()=>{};
 vm.runInContext(pop,f);
 handler({state:null});
 assert.equal(loads,0,'a repeated fragment must never restart the page');
 assert.equal(fragment.selected.length,0);
 assert.equal(f.queueState,sharedState);
 handler({state:{bhaktiSessionId:'local'}});
 assert.equal(routes,1);
 f.location=new URL('https://example.org/songs/a/#queue=different');
 f.Queue.parseRecipe=()=>null;
 f.Queue.decode=()=>null;
 handler({state:null});
 assert.equal(f.queueState,sharedState,'invalid fragments preserve the playing queue');
 assert.equal(fragment.selected.length,0);
 const other=RealQueue.create({...sharedState,currentIndex:2,sessionId:'other'});
 f.Queue.decode=()=>other;
 handler({state:null});
 assert.equal(f.queueState,other,'pasted playlists load in place');
 assert.equal(fragment.selected.at(-1).slug,'b');
 assert.equal(loads,0);
 // A full playlist refuses additions before storage, URL or playback changes.
 const full=setup();
 full.context.queueState=RealQueue.create({mode:'custom',items:Array.from({length:RealQueue.MAX_SHARE_ENTRIES},()=>songs[0]),currentIndex:0,sessionId:'full'});
 const beforeFull=full.context.queueState;
 vm.runInContext(source.slice(source.indexOf('  const addSongToPlaylist ='),source.indexOf('  const playIcon =')),full.context);
 full.context.extra=songs[1];
 vm.runInContext('addSongToPlaylist(extra)',full.context);
 assert.equal(full.context.queueState,beforeFull);
 assert.equal(full.urls.length,0);
 assert.ok(full.messages.at(-1).includes('16,384'));
 const restoredFull=setup();
 restoredFull.context.location.href='https://example.org/songs/c/';
 restoredFull.context.Queue.restore=()=>beforeFull;
 await restoredFull.start();
 assert.equal(restoredFull.context.queueState,beforeFull,'capacity recovery must never discard the saved playlist');
 assert.equal(restoredFull.shown.at(-1),'a','reader aligns with preserved queue at capacity');
 console.log('playlist bootstrap: authoritative cursor, URL/retry retention, pending navigation/play ownership, and Back/Forward URL consistency passed');
})().catch(error=>{console.error(error);process.exitCode=1;});
