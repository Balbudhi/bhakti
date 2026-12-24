/* Existing shuffle algorithm runs unchanged, with only verified matching public
 * profiles. Return indices rather than cloned occurrences to preserve identity.
 */
'use strict';
self.window = self; // Public profile bundle uses the browser's window namespace.
let current = null;
let archive = null;
let archivedEngine = null;
// Ranking and replay use the very same immutable input. A page may outlive
// a release even when no service worker controls its lazy asset requests.
const loadEdition = (id, base) => {
  if (!Number.isSafeInteger(id) || id < 1 || id > 65535) throw new Error('Invalid edition');
  if (archive?.id !== id) {
    importScripts(new URL(`${id}.js`, base).href);
    archive = self.BHAKTI_SHUFFLE_ARCHIVE;
    archivedEngine = self.BHAKTI_SHUFFLE;
  }
  if (archive?.id !== id || !archive.profiles) throw new Error('Playlist edition unavailable');
};
self.onmessage = event => {
  const request = event.data;
  const id = request?.id;
  try {
    if (!Number.isSafeInteger(id) || id < 1) throw new Error('invalid shuffle request');
    if (request.kind === 'replay') {
      if (!self.BHAKTI_QUEUE) importScripts(request.queueUrl);
      const plan = self.BHAKTI_QUEUE.parseRecipe(request.payload);
      if (!plan) throw new Error('Invalid playlist recipe');
      loadEdition(plan.editionId, request.editionBase);
      const replayed = self.BHAKTI_QUEUE.replayRecipe(plan, archive, (items, options) =>
        archivedEngine.order(items, {...options, profiles:archive.profiles}).items);
      if (!replayed) throw new Error('Invalid playlist order');
      self.postMessage({id, plan, replayed});
      return;
    }
    let engine, profiles;
    if (request.editionId !== undefined) {
      loadEdition(request.editionId, request.editionBase);
      engine = archivedEngine;
      profiles = archive.profiles;
      if (request.items.some(item => !Object.hasOwn(profiles, item.queueId))) throw new Error('Song outside edition');
    } else {
      // Legacy clients have no edition field.
      if (!current) {
        importScripts(request.engineUrl, request.profilesUrl);
        current = {engine:self.BHAKTI_SHUFFLE, bundle:self.BHAKTI_SHUFFLE_PROFILES};
      }
      const bundle = current.bundle;
      if (bundle?.schemaVersion !== 1 || bundle.taxonomyVersion !== 1
        || typeof request.revision !== 'string' || !request.revision || bundle.revision !== request.revision
        || !bundle.profiles || typeof bundle.profiles !== 'object') {
        throw new Error('Shuffle profile revision or schema mismatch');
      }
      engine = current.engine;
      profiles = bundle.profiles;
    }
    const items = request.items;
    const result = engine.order(items, {fixedPrefix:request.fixedPrefix,
      seed:request.seed, profiles});
    const positions = new Map(items.map((item,index) => [item,index]));
    self.postMessage({id, editionId:request.editionId, indices:result.items.map(item => positions.get(item))});
  } catch (error) {
    self.postMessage({id, error:error?.message || 'Shuffle worker failed'});
  }
};
