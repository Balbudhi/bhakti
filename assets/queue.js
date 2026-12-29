(() => {
  "use strict";

  const VERSION = 1;
  const SHARE_VERSION = 2;
  const SHUFFLE_DELTA_VERSION = 3;
  const PACKED_VERSION = 4;
  const EXACT_VERSION = 6;
  const SHUFFLE_ALL_CODE = 3;
  const MAX_PAYLOAD_CHARACTERS = 90000;
  // Occurrences include repeats and history, so this limit is independent of
  // the number of distinct songs in the catalogue.
  const MAX_SHARE_ENTRIES = 16384;
  const MODES = new Set(["standalone", "custom", "shuffle"]);
  const MODE_TO_CODE = Object.freeze({
    standalone: 0,
    custom: 1,
    shuffle: 2,
  });
  const CODE_TO_MODE = Object.freeze(
    Object.fromEntries(Object.entries(MODE_TO_CODE).map(([mode, code]) => [code, mode])),
  );
  let entrySequence = 0;
  const newEntryId = () => globalThis.crypto?.randomUUID?.()
    || `entry-${Date.now().toString(36)}-${(entrySequence += 1).toString(36)}`;

  const freezeItem = item => {
    if (!item || typeof item !== "object") throw new TypeError("queue item must be an object");
    const slug = String(item.slug || "").trim();
    const queueId = String(item.queueId || "").trim();
    const entryId = String(item.entryId || "").trim() || newEntryId();
    if (!slug) throw new TypeError("queue item slug must be non-empty");
    if (!queueId) throw new TypeError("queue item queueId must be non-empty");
    const audioSources = Object.freeze((item.audioSources || []).map(source => Object.freeze({
      src: String(source?.src || ""),
      type: String(source?.type || ""),
    })));
    return Object.freeze({
      slug,
      queueId,
      entryId,
      title: String(item.title || slug),
      credit: String(item.credit || ""),
      audioSources,
    });
  };

  const create = ({ mode, items, currentIndex, sessionId, shuffleSeed = null, shuffleAll = false, repeat = "off", recipe = null }) => {
    if (!MODES.has(mode)) throw new TypeError("queue mode is unsupported");
    if (!["off", "one", "all"].includes(repeat)) throw new TypeError("queue repeat is unsupported");
    if (!Array.isArray(items) || !items.length) throw new TypeError("queue items must be non-empty");
    const frozenItems = items.map(freezeItem);
    const entryIds = new Set(frozenItems.map(item => item.entryId));
    if (entryIds.size !== frozenItems.length) {
      throw new TypeError("queue entry IDs must be unique");
    }
    if (!Number.isInteger(currentIndex) || currentIndex < 0 || currentIndex >= frozenItems.length) {
      throw new RangeError("queue currentIndex is out of range");
    }
    if (!String(sessionId || "").trim()) throw new TypeError("queue sessionId must be non-empty");
    if (mode === "standalone" && frozenItems.length !== 1) {
      throw new TypeError("standalone queue must contain exactly one song");
    }
    const hasCompactShuffle = mode === "shuffle"
      && shuffleAll === true
      && Number.isInteger(shuffleSeed)
      && shuffleSeed >= 0
      && shuffleSeed <= 0xffffffff;
    return Object.freeze({
      version: VERSION,
      mode,
      items: Object.freeze(frozenItems),
      currentIndex,
      sessionId: String(sessionId),
      repeat,
      shuffleSeed: hasCompactShuffle ? shuffleSeed >>> 0 : null,
      shuffleAll: hasCompactShuffle,
      recipe,
    });
  };

  const standalone = (item, sessionId) => create({
    mode: "standalone",
    items: [item],
    currentIndex: 0,
    sessionId,
  });

  const rebuild = (state, items, currentIndex = state.currentIndex, mode = state.mode, preserveShuffle = false) => create({
    mode,
    items,
    currentIndex,
    sessionId: state.sessionId,
    repeat: state.repeat,
    shuffleSeed: preserveShuffle ? state.shuffleSeed : null,
    shuffleAll: preserveShuffle ? state.shuffleAll : false,
    recipe: state.recipe,
  });

  const removeExistingEntry = (state, item) => {
    const index = item.entryId
      ? state.items.findIndex(candidate => candidate.entryId === item.entryId)
      : -1;
    if (index < 0) return { items: [...state.items], currentIndex: state.currentIndex, index };
    const items = [...state.items];
    items.splice(index, 1);
    return {
      items,
      currentIndex: state.currentIndex - (index < state.currentIndex ? 1 : 0),
      index,
    };
  };

  const playNow = (state, item) => {
    if (!state) return standalone(item, globalThis.crypto?.randomUUID?.() || `queue-${Date.now()}`);
    if (item.entryId && state.items[state.currentIndex].entryId === item.entryId) return state;
    if (!item.entryId && state.items[state.currentIndex].slug === item.slug) return state;
    const next = removeExistingEntry(state, item);
    if (next.index < 0 && next.items.length >= MAX_SHARE_ENTRIES) throw new RangeError("Playlist holds up to 16384 songs");
    const insertionIndex = next.currentIndex + 1;
    next.items.splice(insertionIndex, 0, item);
    return rebuild(state, next.items, insertionIndex, state.mode === "standalone" ? "custom" : state.mode, state.shuffleAll);
  };

  const append = (state, item, sessionId) => {
    if (!state) return create({ mode: "custom", items: [item], currentIndex: 0, sessionId });
    if (state.items.length >= MAX_SHARE_ENTRIES) throw new RangeError("Playlist holds up to 16384 songs");
    return rebuild(state, [...state.items, {...item, entryId: ""}], state.currentIndex, "custom");
  };

  const playNext = (state, item, sessionId) => {
    if (!state) return append(null, item, sessionId);
    if (state.items.length >= MAX_SHARE_ENTRIES) throw new RangeError("Playlist holds up to 16384 songs");
    const items = [...state.items];
    items.splice(state.currentIndex + 1, 0, {...item, entryId: ""});
    return rebuild(state, items, state.currentIndex, "custom");
  };

  const clearUpcoming = state => !state || state.currentIndex === state.items.length - 1
    ? state
    : rebuild(state, state.items.slice(0, state.currentIndex + 1), state.currentIndex, "custom");

  const previous = state => state && state.currentIndex > 0
    ? { state: rebuild(state, state.items, state.currentIndex - 1, state.mode, true), moved: true }
    : { state, moved: false };

  const assertIndex = (state, index) => {
    if (!Number.isInteger(index) || index < 0 || index >= state.items.length) {
      throw new RangeError("queue index is out of range");
    }
  };

  const selectHistory = (state, index) => {
    assertIndex(state, index);
    if (index >= state.currentIndex) throw new RangeError("only played queue entries may be selected");
    return rebuild(state, state.items, index, state.mode, true);
  };

  const move = (state, fromIndex, toIndex) => {
    assertIndex(state, fromIndex);
    assertIndex(state, toIndex);
    if (fromIndex === state.currentIndex) {
      throw new RangeError("current queue item cannot be moved");
    }
    if (fromIndex === toIndex) return state;
    const items = [...state.items];
    const [item] = items.splice(fromIndex, 1);
    items.splice(toIndex, 0, item);
    const currentId = state.items[state.currentIndex].entryId;
    return rebuild(state, items, items.findIndex(item => item.entryId === currentId), state.mode, state.shuffleAll);
  };

  const reorder = (state, orderedEntryIds) => {
    if (!Array.isArray(orderedEntryIds) || orderedEntryIds.length !== state.items.length
      || new Set(orderedEntryIds).size !== state.items.length) {
      throw new TypeError("queue order must contain every occurrence exactly once");
    }
    const byId = new Map(state.items.map(item => [item.entryId, item]));
    const items = orderedEntryIds.map(id => byId.get(id));
    if (items.some(item => !item)) throw new TypeError("queue order contains an unknown occurrence");
    const currentId = state.items[state.currentIndex].entryId;
    return rebuild(state, items, orderedEntryIds.indexOf(currentId), state.mode, state.shuffleAll);
  };

  const remove = (state, index) => {
    assertIndex(state, index);
    if (index === state.currentIndex) throw new RangeError("current song cannot be removed");
    const items = [...state.items];
    items.splice(index, 1);
    return rebuild(state, items, state.currentIndex - (index < state.currentIndex ? 1 : 0));
  };

  const reorderUpcoming = (state, orderedEntryIds) => {
    const upcoming = state.items.slice(state.currentIndex + 1);
    if (!Array.isArray(orderedEntryIds)
      || orderedEntryIds.length !== upcoming.length
      || new Set(orderedEntryIds).size !== orderedEntryIds.length) {
      throw new TypeError("upcoming order must contain every upcoming entry exactly once");
    }
    const byEntryId = new Map(upcoming.map(item => [item.entryId, item]));
    const reordered = orderedEntryIds.map(entryId => byEntryId.get(entryId));
    if (reordered.some(item => !item)) {
      throw new TypeError("upcoming order contains an entry outside the upcoming queue");
    }
    return rebuild(state, [
      ...state.items.slice(0, state.currentIndex + 1),
      ...reordered,
    ], state.currentIndex, state.mode, state.shuffleAll);
  };

  // Repeat is a session preference, independent of playlist construction mode.
  // Completion reuses occurrence IDs; failures never wrap back to failed audio.
  const cycleRepeat = state => create({
    ...state,
    repeat: { off: "one", one: "all", all: "off" }[state.repeat],
  });

  const advance = (state, { reason = "next" } = {}) => {
    if (reason === "ended" && state.repeat === "one") return { state, advanced: true };
    if (state.currentIndex + 1 < state.items.length) {
      return { state: rebuild(state, state.items, state.currentIndex + 1, state.mode, true), advanced: true };
    }
    if (reason !== "failed" && state.repeat === "all") {
      return { state: rebuild(state, state.items, 0, state.mode, true), advanced: true };
    }
    return { state, advanced: false };
  };

  const fisherYates = (items, random) => {
    const shuffled = [...items];
    for (let index = shuffled.length - 1; index > 0; index -= 1) {
      const swapIndex = Math.floor(random() * (index + 1));
      [shuffled[index], shuffled[swapIndex]] = [shuffled[swapIndex], shuffled[index]];
    }
    return shuffled;
  };

  const seededRandom = seed => {
    let value = seed >>> 0;
    return () => {
      value = (value + 0x6d2b79f5) >>> 0;
      let mixed = value;
      mixed = Math.imul(mixed ^ (mixed >>> 15), mixed | 1);
      mixed ^= mixed + Math.imul(mixed ^ (mixed >>> 7), mixed | 61);
      return ((mixed ^ (mixed >>> 14)) >>> 0) / 0x100000000;
    };
  };

  const applyShuffleOrder = (items, fixedPrefix, order) => {
    const result = order(items, fixedPrefix);
    const occurrences = new Set(items);
    if (!Array.isArray(result) || result.length !== items.length
      || new Set(result).size !== items.length
      || result.some(item => !occurrences.has(item))) {
      throw new TypeError("shuffle order must preserve every occurrence unchanged");
    }
    if (items.slice(0, fixedPrefix).some((item, index) => result[index] !== item)) {
      throw new TypeError("shuffle order must preserve the fixed prefix");
    }
    return result;
  };

  const shuffle = (items, random, sessionId, order) => {
    if (order !== undefined) {
      const initial = create({ mode: "shuffle", items, currentIndex: 0, sessionId });
      return rebuild(initial, applyShuffleOrder(initial.items, 0, order));
    }
    const fullCatalogue = isFullCatalogue(items);
    if (!fullCatalogue) return create({
      mode: "shuffle",
      items: fisherYates(items, random),
      currentIndex: 0,
      sessionId,
    });
    const sample = Math.max(0, Math.min(0.9999999999999999, Number(random()) || 0));
    const shuffleSeed = Math.floor(sample * 0x1000000) >>> 0;
    return create({
      mode: "shuffle",
      items: fisherYates(activeCatalogue(), seededRandom(shuffleSeed)),
      currentIndex: 0,
      sessionId,
      shuffleSeed,
      shuffleAll: true,
    });
  };

  const shuffleRemaining = (state, random, order) => {
    if (order !== undefined) {
      return rebuild(state, applyShuffleOrder(state.items, state.currentIndex + 1, order));
    }
    return rebuild(state, [
      ...state.items.slice(0, state.currentIndex + 1),
      ...fisherYates(state.items.slice(state.currentIndex + 1), random),
    ], state.currentIndex, state.mode, state.shuffleAll);
  };

  // Only inbound lookups know retired identities. Shared queues keep their
  // original occurrences, while new selections see one canonical song.
  const catalogueMap = catalogue => {
    const map = catalogue instanceof Map ? new Map(catalogue)
      : new Map((catalogue || []).map(item => [item.queueId, item]));
    for (const item of map.values()) {
      for (const alias of item.queueAliases || []) map.set(alias.queueId, item);
    }
    return map;
  };

  const activeCatalogue = catalogue => {
    if (catalogue instanceof Map) return [...catalogue.values()];
    if (Array.isArray(catalogue) && catalogue.length) return catalogue;
    const live = globalThis.window?.BHAKTI_SONGS || globalThis.BHAKTI_SONGS || [];
    return Array.isArray(live) ? live : [];
  };

  const isFullCatalogue = items => {
    const songs = activeCatalogue();
    if (!songs.length || items.length !== songs.length) return false;
    const queueIds = new Set(items.map(item => item.queueId));
    return queueIds.size === songs.length && songs.every(song => queueIds.has(song.queueId));
  };

  const catalogueFingerprint = songs => {
    let hash = 0x811c9dc5;
    for (const song of songs) {
      for (const character of String(song.queueId || "")) {
        hash ^= character.charCodeAt(0);
        hash = Math.imul(hash, 0x01000193) >>> 0;
      }
      hash ^= 0xff;
      hash = Math.imul(hash, 0x01000193) >>> 0;
    }
    return ((hash >>> 16) ^ hash) & 0xffff;
  };

  const catalogueIndexMap = catalogue => new Map(
    activeCatalogue(catalogue).map((item, index) => [item.queueId, index]),
  );

  /* Share v4 (and exact-copy v6) address songs by permanent catalogue number rather than
     by position. A position shifts whenever a song is published ahead of it,
     which is why v2 had to carry a fingerprint of the whole catalogue and
     refuse the link once anything changed. A number is assigned once in
     data/queue_numbers.json and never reused, so a link stays valid for good
     and needs no fingerprint. */
  const numberToItem = catalogue => {
    const map = new Map();
    for (const item of activeCatalogue(catalogue)) {
      const number = item?.queueNumber;
      if (Number.isInteger(number) && number >= 0) map.set(number, item);
      for (const alias of item?.queueAliases || []) map.set(alias.queueNumber, item);
    }
    return map;
  };
  const queueIdToNumber = catalogue => {
    const map = new Map();
    for (const item of activeCatalogue(catalogue)) {
      const number = item?.queueNumber;
      if (Number.isInteger(number) && number >= 0) map.set(item.queueId, number);
    }
    return map;
  };
  const bitsFor = maxValue => {
    let bits = 1;
    while (maxValue >= 2 ** bits) bits += 1;
    return bits;
  };
  /* Fixed-width big-endian bit stream. A varint spends 7 usable bits per byte
     and doubles at 128, so a 229-song catalogue paid 8 or 16 bits for an index
     that needs 8. Packing at exactly the catalogue's width lands within one
     percent of the information-theoretic floor at any size. */
  const packBits = (values, bits) => {
    const bytes = [];
    let accumulator = 0;
    let held = 0;
    for (const value of values) {
      accumulator = (accumulator * (2 ** bits)) + value;
      held += bits;
      while (held >= 8) {
        held -= 8;
        const divisor = 2 ** held;
        const byte = Math.floor(accumulator / divisor);
        bytes.push(byte & 0xff);
        accumulator -= byte * divisor;
      }
    }
    if (held) bytes.push((accumulator * (2 ** (8 - held))) & 0xff);
    return bytes;
  };
  const unpackBits = (bytes, offset, count, bits) => {
    const needed = Math.ceil((count * bits) / 8);
    if (offset + needed !== bytes.length) return null;
    const values = [];
    let accumulator = 0;
    let held = 0;
    let index = offset;
    while (values.length < count) {
      if (held < bits) {
        if (index >= bytes.length) return null;
        accumulator = (accumulator * 256) + bytes[index];
        index += 1;
        held += 8;
        continue;
      }
      held -= bits;
      const divisor = 2 ** held;
      const value = Math.floor(accumulator / divisor);
      accumulator -= value * divisor;
      values.push(value);
    }
    return values;
  };

  const base64UrlEncodeBytes = bytes => {
    if (typeof Buffer !== "undefined") return Buffer.from(bytes).toString("base64url");
    let binary = "";
    bytes.forEach(byte => { binary += String.fromCharCode(byte); });
    return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/g, "");
  };

  const base64UrlEncode = text => {
    if (typeof Buffer !== "undefined") return Buffer.from(text, "utf8").toString("base64url");
    const bytes = new TextEncoder().encode(text);
    return base64UrlEncodeBytes(bytes);
  };

  const base64UrlDecodeBytes = payload => {
    if (!/^[A-Za-z0-9_-]+$/.test(payload)) throw new TypeError("invalid base64url payload");
    if (typeof Buffer !== "undefined") return Uint8Array.from(Buffer.from(payload, "base64url"));
    const padded = payload.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(payload.length / 4) * 4, "=");
    const binary = atob(padded);
    return Uint8Array.from(binary, character => character.charCodeAt(0));
  };

  const base64UrlDecode = payload => {
    const bytes = base64UrlDecodeBytes(payload);
    if (typeof Buffer !== "undefined") return Buffer.from(bytes).toString("utf8");
    return new TextDecoder().decode(bytes);
  };

  const encodeLegacy = state => base64UrlEncode(JSON.stringify({
    v: VERSION,
    m: state.mode,
    q: state.items.map(item => item.queueId),
    i: state.currentIndex,
  }));

  const writeVarint = (value, bytes) => {
    if (!Number.isInteger(value) || value < 0) throw new RangeError("varint value must be a non-negative integer");
    let remaining = value;
    while (remaining >= 0x80) {
      bytes.push((remaining & 0x7f) | 0x80);
      remaining >>>= 7;
    }
    bytes.push(remaining);
  };

  const readVarint = (bytes, offsetRef) => {
    let value = 0;
    let shift = 0;
    while (offsetRef.index < bytes.length) {
      const byte = bytes[offsetRef.index++];
      value |= (byte & 0x7f) << shift;
      if ((byte & 0x80) === 0) return value;
      shift += 7;
      if (shift > 28) throw new RangeError("varint is too large");
    }
    throw new RangeError("truncated varint");
  };

  const writeUint32 = (value, bytes) => {
    bytes.push((value >>> 24) & 0xff, (value >>> 16) & 0xff, (value >>> 8) & 0xff, value & 0xff);
  };

  const readUint32 = (bytes, offsetRef) => {
    if (offsetRef.index + 4 > bytes.length) throw new RangeError("truncated uint32");
    const value = ((bytes[offsetRef.index] << 24) >>> 0)
      | (bytes[offsetRef.index + 1] << 16)
      | (bytes[offsetRef.index + 2] << 8)
      | bytes[offsetRef.index + 3];
    offsetRef.index += 4;
    return value >>> 0;
  };

  const writeUint24 = (value, bytes) => {
    bytes.push((value >>> 16) & 0xff, (value >>> 8) & 0xff, value & 0xff);
  };

  const readUint24 = (bytes, offsetRef) => {
    if (offsetRef.index + 3 > bytes.length) throw new RangeError("truncated uint24");
    const value = (bytes[offsetRef.index] << 16)
      | (bytes[offsetRef.index + 1] << 8)
      | bytes[offsetRef.index + 2];
    offsetRef.index += 3;
    return value >>> 0;
  };

  // A recipe describes only deterministic ordering work. Current metadata and
  // playback preferences remain outside it; permanent edition files supply the
  // original engine inputs. Net edits are calculated from the last generated
  // order, so moving a song back removes its instructions entirely.
  const RECIPE_VERSION = 5;
  const EXTENDED_VERSION = 7;
  const MAX_RECIPE_STEPS = 8;
  // Preserve the historical worst case of nine orders of 4096 occurrences.
  const MAX_REPLAY_WORK = 36864;
  const MAX_RECIPE_EDITS = MAX_SHARE_ENTRIES * 2;
  const uint = (value, maximum = 0xffffffff) => Number.isInteger(value) && value >= 0 && value <= maximum;
  const sameNumbers = (left, right) => left.length === right.length && left.every((value, i) => value === right[i]);
  const freezeTree = value => {
    if (value && typeof value === 'object' && !Object.isFrozen(value)) {
      Object.values(value).forEach(freezeTree);
      Object.freeze(value);
    }
    return value;
  };
  const validEdition = edition => edition && uint(edition.id, 65535) && edition.id > 0
    && Array.isArray(edition.numbers) && edition.numbers.length > 0 && edition.numbers.length <= MAX_SHARE_ENTRIES
    && Array.isArray(edition.queueIds) && edition.queueIds.length === edition.numbers.length
    && edition.numbers.every(number => uint(number))
    && edition.queueIds.every(id => typeof id === 'string' && id.length > 0 && id.length <= 128)
    && new Set(edition.numbers).size === edition.numbers.length
    && new Set(edition.queueIds).size === edition.queueIds.length;

  const writeNumbers = (numbers, bytes) => {
    let maximum = 0;
    for (const number of numbers) maximum = Math.max(maximum, number);
    const bits = Math.max(1, Math.ceil(Math.log2(maximum + 1)));
    bytes.push(bits);
    writeVarint(numbers.length, bytes);
    for (const byte of packBits(numbers, bits)) bytes.push(byte);
  };
  const readRecipeInteger = (bytes, offset, maximum = 0xffffffff) => {
    let value = 0;
    let multiplier = 1;
    for (let i = 0; i < 5; i += 1) {
      if (offset.index >= bytes.length) throw new RangeError('truncated recipe integer');
      const byte = bytes[offset.index++];
      value += (byte & 127) * multiplier;
      if (value > maximum) throw new RangeError('recipe integer exceeds limit');
      if (!(byte & 128)) {
        if (i && byte === 0) throw new RangeError('noncanonical recipe integer');
        return value;
      }
      multiplier *= 128;
    }
    throw new RangeError('recipe integer exceeds limit');
  };
  const readNumbers = (bytes, offset, maximum = MAX_SHARE_ENTRIES) => {
    const bits = bytes[offset.index++];
    if (!uint(bits, 32) || bits === 0) throw new RangeError('invalid recipe number width');
    const count = readRecipeInteger(bytes, offset, maximum);
    const end = offset.index + Math.ceil(count * bits / 8);
    if (end > bytes.length) throw new RangeError('truncated recipe numbers');
    const result = unpackBits(bytes.slice(offset.index, end), 0, count, bits);
    offset.index = end;
    if (!result) throw new RangeError('invalid recipe numbers');
    return result;
  };
  const writeEdits = (edits, bytes) => {
    writeVarint(edits.length, bytes);
    for (const edit of edits) {
      bytes.push(edit[0]);
      writeVarint(edit[1], bytes);
      if (edit[0] === 2) writeNumbers(edit.slice(2), bytes);
      else writeVarint(edit[2], bytes);
    }
  };
  const readEdits = (bytes, offset, budget) => {
    const count = readRecipeInteger(bytes, offset, MAX_RECIPE_EDITS);
    budget.edits += count;
    if (budget.edits > MAX_RECIPE_EDITS) throw new RangeError('too many recipe edits');
    const edits = [];
    for (let i = 0; i < count; i += 1) {
      const kind = bytes[offset.index++];
      const at = readRecipeInteger(bytes, offset, MAX_SHARE_ENTRIES);
      if (kind === 2) {
        const inserted = readNumbers(bytes, offset);
        budget.inserted += inserted.length;
        if (!inserted.length || budget.inserted > MAX_RECIPE_EDITS) throw new RangeError('too many recipe insertions');
        edits.push([kind, at, ...inserted]);
      } else if (kind === 0 || kind === 1) {
        const value = readRecipeInteger(bytes, offset, MAX_SHARE_ENTRIES);
        if (kind === 1 && value === 0) throw new RangeError('empty recipe deletion');
        edits.push([kind, at, value]);
      } else throw new RangeError('invalid recipe edit');
    }
    return edits;
  };
  const editBytes = edits => { const result = []; writeEdits(edits, result); return result; };

  // Pair equal numbers in occurrence order. An increasing subsequence of
  // source positions is exactly a set we can keep in place relative to one
  // another. A longest one minimizes moves for that pairing (duplicates can
  // have other pairings). No drag history or session IDs enter the link.
  const netEdits = (base, wanted) => {
    if (sameNumbers(base, wanted)) return [];
    let start = 0, end = base.length, stop = wanted.length;
    while (start < end && base[start] === wanted[start]) start++;
    while (end > start && stop > start && base[end - 1] === wanted[stop - 1]) { end--; stop--; }
    const before = base.slice(start, end), after = wanted.slice(start, stop);
    const replacement = [];
    if (before.length) replacement.push([1, start, before.length]);
    if (after.length) replacement.push([2, start, ...after]);
    if (replacement.length === 1) return replacement;

    const positions = new Map();
    for (let i = before.length - 1; i >= 0; i--) {
      if (!positions.has(before[i])) positions.set(before[i], []);
      positions.get(before[i]).push(i);
    }
    const source = after.map(number => positions.get(number)?.pop() ?? -1);
    const retained = new Uint8Array(before.length);
    const previous = new Int32Array(after.length), tails = [];
    for (let i = 0; i < source.length; i++) {
      if (source[i] < 0) continue;
      retained[source[i]] = 1;
      let low = 0, high = tails.length;
      while (low < high) {
        const mid = (low + high) >>> 1;
        if (source[tails[mid]] < source[i]) low = mid + 1;
        else high = mid;
      }
      previous[i] = low ? tails[low - 1] : -1;
      tails[low] = i;
    }
    if (!tails.length) return replacement;

    // A Fenwick tree counts occurrences by original position. Moving an item
    // immediately before the processed suffix puts it in the bucket of the
    // next retained anchor. The final bucket (before.length) needs no update.
    // This gives current splice indices in O(log n) per edit without rescans.
    const tree = new Int32Array(before.length + 1);
    const add = (index, delta) => {
      for (let i = index + 1; i < tree.length; i += i & -i) tree[i] += delta;
    };
    const rank = index => {
      let at = start;
      for (let i = index; i > 0; i -= i & -i) at += tree[i];
      return at;
    };
    const edits = [];
    // Remove excess occurrences first, even at queue capacity.
    for (let i = before.length - 1; i >= 0; i--) {
      if (retained[i]) { add(i, 1); continue; }
      const last = i;
      while (i > 0 && !retained[i - 1]) i--;
      edits.push([1, start + i, last - i + 1]);
    }
    let anchor = tails[tails.length - 1], next = before.length;
    for (let i = source.length - 1; i >= 0; i--) {
      if (i === anchor) {
        next = source[i];
        anchor = previous[i];
      } else if (source[i] < 0) {
        const last = i;
        while (i > 0 && source[i - 1] < 0) i--;
        edits.push([2, rank(next), ...after.slice(i, last + 1)]);
        add(next, last - i + 1);
      } else {
        const from = rank(source[i]);
        add(source[i], -1);
        edits.push([0, from, rank(next)]);
        add(next, 1);
      }
    }
    // Dense changes can be cheaper as one replacement of the changed span.
    // Two headers plus count and at least one bit per inserted number.
    const size = editBytes(edits).length;
    if (size <= 8 + Math.ceil(after.length / 8)) return edits;
    return size <= editBytes(replacement).length ? edits : replacement;
  };
  const applyEdits = (numbers, edits) => {
    const result = [...numbers];
    for (const edit of edits) {
      const [kind, at, count] = edit;
      if (kind === 0) {
        if (at >= result.length || count >= result.length) throw new RangeError('recipe move outside queue');
        result.splice(count, 0, result.splice(at, 1)[0]);
      } else if (kind === 1) {
        if (at >= result.length || at + count > result.length) throw new RangeError('recipe deletion outside queue');
        result.splice(at, count);
      } else {
        if (at > result.length || result.length + edit.length - 2 > MAX_SHARE_ENTRIES) throw new RangeError('recipe insertion outside queue');
        result.splice(at, 0, ...edit.slice(2));
      }
    }
    return result;
  };

  // A facet names an immutable set of edition positions. Combining hints is
  // optional. The encoder proves equality with the actual input before use.
  const extended = selection => ['facets', 'gaps'].includes(selection?.kind);
  const validGroups = groups => Array.isArray(groups) && groups.length > 0 && groups.length <= 16
    && groups.every(row => Array.isArray(row) && row.length > 0 && row.length <= 256
      && row.every((v,i) => uint(v) && (!i || v > row[i-1])));
  const facetPositions = (groups, edition) => {
    let result;
    for (const group of groups) {
      const positions = new Set();
      for (const id of group) {
        const members = edition.facets?.[id];
        if (!Array.isArray(members)) return [];
        for (const pos of members) positions.add(pos);
      }
      result = result ? result.filter(i => positions.has(i)) : [...positions].sort((a,b) => a-b);
    }
    return result;
  };

  // Rice-code the gaps between successive selected positions. The quotient
  // is unary, the remainder has a fixed width. Bound each scan by the maximum
  // catalogue size and reject truncated or nonzero padding bits.
  const writeGaps = ({indices, width}, bytes) => {
    if (!uint(width,14)) throw new RangeError('invalid membership width');
    bytes.push(width);
    writeVarint(indices.length, bytes);
    let previous = -1, held = 0, byte = 0;
    const bit = value => {
      byte = (byte << 1) | value;
      if (++held === 8) { bytes.push(byte); byte = held = 0; }
    };
    for (const index of indices) {
      if (!uint(index,MAX_SHARE_ENTRIES-1) || index <= previous) throw new RangeError('invalid membership gap');
      const gap = index - previous - 1;
      for (let n = gap >>> width; n > 0; n--) bit(1);
      bit(0);
      for (let i = width - 1; i >= 0; i--) bit((gap >>> i) & 1);
      previous = index;
    }
    if (held) bytes.push(byte << (8-held));
  };
  const readGaps = (bytes, offset) => {
    const width = bytes[offset.index++];
    const count = readRecipeInteger(bytes, offset, MAX_SHARE_ENTRIES);
    if (!count || !uint(width,14)) throw new RangeError('invalid gap header');
    let remaining = 0, index = -1;
    const bit = () => {
      if (!remaining) {
        if (offset.index >= bytes.length) throw new RangeError('truncated membership');
        offset.index++;
        remaining = 8;
      }
      return (bytes[offset.index-1] >>> --remaining) & 1;
    };
    const indices = [];
    for (let i = 0; i < count; i++) {
      let gap = 0;
      while (bit()) if (++gap >= MAX_SHARE_ENTRIES) throw new RangeError('gap outside catalogue');
      for (let j = 0; j < width; j++) gap = gap * 2 + bit();
      index += gap + 1;
      if (index >= MAX_SHARE_ENTRIES) throw new RangeError('position outside catalogue');
      indices.push(index);
    }
    if (bytes[offset.index-1] & ((1 << remaining)-1)) throw new RangeError('invalid membership padding');
    return {kind:'gaps',indices,width};
  };

  const writeSelection = (selection, bytes) => {
    if (selection.kind === 'gaps') {
      bytes.push(4);
      writeGaps(selection, bytes);
    } else {
      const {groups} = selection;
      if (groups.length === 1 && groups[0].length === 1 && groups[0][0] <= 250) {
        bytes.push(5 + groups[0][0]);
      } else {
        bytes.push(3, groups.length);
        for (const group of groups) {
          writeVarint(group.length, bytes);
          for (const id of group) writeVarint(id, bytes);
        }
      }
    }
  };
  const readSelection = (kind, bytes, offset) => {
    if (kind === 4) return readGaps(bytes, offset);
    if (kind >= 5) return {kind:'facets',groups:[[kind-5]]};
    const count = readRecipeInteger(bytes, offset, 16);
    const groups = [];
    for (let i=0; i<count; i++) {
      const size = readRecipeInteger(bytes, offset, 256);
      groups.push(Array.from({length:size}, () => readRecipeInteger(bytes, offset)));
    }
    if (!validGroups(groups)) throw new RangeError('invalid playlist filters');
    return {kind:'facets',groups};
  };

  // A reshuffle depends on the fixed prefix and remaining occurrences, never
  // the accidental order in which those remaining occurrences used to play.
  const canonicalTail = (items, prefix, edition) => {
    const positions = new Map(edition.queueIds.map((id,i) => [id,i]));
    if (!items.every(item => positions.has(item.queueId))) return items;
    return items.slice(0,prefix).concat(items.slice(prefix).sort((a,b) =>
      positions.get(a.queueId) - positions.get(b.queueId)));
  };
  const baselineOrder = (items, seed, prefix) =>
    items.slice(0,prefix).concat(fisherYates(items.slice(prefix), seededRandom(seed)));

  const recipeBytes = plan => {
    const version = plan.pinned || plan.baseline || extended(plan.selection) || plan.steps.some(step => step.baseline || step.canonical)
      ? EXTENDED_VERSION : RECIPE_VERSION;
    const bytes = [version, plan.editionId >>> 8, plan.editionId & 255];
    writeUint32(plan.seed, bytes);
    const hasInput = plan.input !== null || !!plan.selection;
    const flags = (plan.currentIndex ? 1 : 0) | (hasInput ? 2 : 0) | (plan.steps.length ? 4 : 0)
      | (plan.edits.length ? 8 : 0) | (plan.mode === 'custom' ? 16 : 0)
      | (plan.fixedPrefix ? 32 : 0) | (plan.mode === 'standalone' ? 64 : 0) | (plan.baseline ? 128 : 0);
    if (!flags) return bytes;
    bytes.push(flags);
    if (flags & 1) writeVarint(plan.currentIndex, bytes);
    if (flags & 2) {
      if (!plan.selection) { bytes.push(0); writeNumbers(plan.input, bytes); }
      else if (extended(plan.selection)) writeSelection(plan.selection, bytes);
      else if (plan.selection.kind === 'except') { bytes.push(1); writeNumbers(plan.selection.indices, bytes); }
      else {
        bytes.push(2);
        writeVarint(plan.selection.size, bytes);
        bytes.push(...plan.selection.mask);
      }
    }
    if (flags & 32) {
      writeVarint(version === RECIPE_VERSION ? plan.fixedPrefix : 2 * plan.fixedPrefix + (plan.pinned ? 1 : 0), bytes);
      if (plan.pinned) writeNumbers(plan.pinned, bytes);
    }
    if (flags & 4) {
      writeVarint(plan.steps.length, bytes);
      for (const step of plan.steps) {
        writeEdits(step.edits, bytes);
        const code = version === RECIPE_VERSION ? step.fixedPrefix
          : 4 * step.fixedPrefix + (step.baseline ? 1 : 0) + (step.canonical ? 2 : 0);
        writeVarint(code, bytes);
        writeUint32(step.seed, bytes);
      }
    }
    if (flags & 8) writeEdits(plan.edits, bytes);
    return bytes;
  };
  const parseRecipe = payload => {
    if (typeof payload !== 'string' || !payload.length || payload.length > MAX_PAYLOAD_CHARACTERS) return null;
    try {
      const bytes = base64UrlDecodeBytes(payload);
      if (bytes.length < 7 || ![RECIPE_VERSION,EXTENDED_VERSION].includes(bytes[0]) || base64UrlEncodeBytes(bytes) !== payload) return null;
      const offset = {index:3};
      const v7 = bytes[0] === EXTENDED_VERSION;
      if (v7 && bytes.length === 7) return null;
      const plan = {version:bytes[0],editionId:(bytes[1] << 8) | bytes[2],seed:readUint32(bytes, offset),
        input:null,selection:null,fixedPrefix:0,steps:[],edits:[],currentIndex:0,mode:'shuffle'};
      if (!plan.editionId) return null;
      if (bytes.length > 7) {
        const flags = bytes[offset.index++];
        if (!flags || (!v7 && (flags & 128)) || ((flags & 16) && (flags & 64))) return null;
        if (flags & 128) plan.baseline = true;
        if (flags & 1) plan.currentIndex = readRecipeInteger(bytes, offset, MAX_SHARE_ENTRIES - 1);
        if (flags & 2) {
          const kind = bytes[offset.index++];
          if (kind === 0) {
            plan.input = readNumbers(bytes, offset);
            if (!plan.input.length) return null;
          } else if (kind === 1) {
            const indices = readNumbers(bytes, offset);
            if (indices.some((value, i) => value >= MAX_SHARE_ENTRIES || (i > 0 && value <= indices[i - 1]))) return null;
            plan.selection = {kind:'except',indices};
          } else if (kind === 2) {
            const size = readRecipeInteger(bytes, offset, MAX_SHARE_ENTRIES);
            const end = offset.index + Math.ceil(size / 8);
            if (!size || end > bytes.length) return null;
            const mask = Array.from(bytes.slice(offset.index, end));
            if (size % 8 && (mask[mask.length - 1] >>> (size % 8))) return null;
            plan.selection = {kind:'members',size,mask};
            offset.index = end;
          } else if (v7 && kind >= 3) plan.selection = readSelection(kind, bytes, offset);
          else return null;
        }
        if (flags & 32) {
          const code = readRecipeInteger(bytes, offset, v7 ? MAX_SHARE_ENTRIES * 2 + 1 : MAX_SHARE_ENTRIES);
          plan.fixedPrefix = v7 ? code >>> 1 : code;
          if (v7 && (code & 1)) {
            plan.pinned = readNumbers(bytes, offset);
            if (!plan.fixedPrefix || plan.pinned.length !== plan.fixedPrefix) return null;
          }
        }
        const budget = {edits:0,inserted:0};
        if (flags & 4) {
          const count = readRecipeInteger(bytes, offset, MAX_RECIPE_STEPS);
          if (!count) return null;
          for (let i = 0; i < count; i += 1) {
            const edits = readEdits(bytes, offset, budget);
            const code = readRecipeInteger(bytes, offset, v7 ? MAX_SHARE_ENTRIES * 4 + 3 : MAX_SHARE_ENTRIES);
            const fixedPrefix = v7 ? code >>> 2 : code;
            const seed = readUint32(bytes, offset);
            plan.steps.push({edits,fixedPrefix,seed,baseline:v7 && !!(code & 1),canonical:v7 && !!(code & 2)});
          }
        }
        if (flags & 8) plan.edits = readEdits(bytes, offset, budget);
        if (flags & 16) plan.mode = 'custom';
        if (flags & 64) plan.mode = 'standalone';
      }
      return offset.index === bytes.length ? freezeTree(plan) : null;
    } catch (_) { return null; }
  };
  const selectMembers = (plan, edition) => {
    if (plan.input) return [...plan.input];
    if (!plan.selection) return [...edition.numbers];
    if (extended(plan.selection)) {
      const positions = plan.selection.kind === 'facets'
        ? facetPositions(plan.selection.groups, edition) : plan.selection.indices;
      return positions.map(index => edition.numbers[index]);
    }
    if (plan.selection.kind === 'except') {
      if (plan.selection.indices.some(index => index >= edition.numbers.length)) throw new RangeError('invalid edition selection');
      const excluded = new Set(plan.selection.indices);
      return edition.numbers.filter((_, i) => !excluded.has(i));
    }
    if (plan.selection.size !== edition.numbers.length) throw new RangeError('edition membership mismatch');
    return edition.numbers.filter((_, i) => plan.selection.mask[i >>> 3] & (1 << (i & 7)));
  };
  const selectInput = (plan, edition) => {
    const members = selectMembers(plan, edition);
    if (!plan.pinned) return members;
    const head = new Set(plan.pinned);
    const rest = members.filter(number => !head.has(number));
    if (head.size !== plan.fixedPrefix || new Set(members).size !== members.length
      || rest.length + head.size !== members.length) throw new RangeError('invalid playlist prefix');
    return plan.pinned.concat(rest);
  };
  const withinReplayBudget = (plan, length) => {
    let work = length;
    for (const step of plan.steps) {
      for (const edit of step.edits) {
        if (edit[0] === 1) length -= edit[2];
        if (edit[0] === 2) length += edit.length - 2;
      }
      work += length;
    }
    return work <= MAX_REPLAY_WORK;
  };
  const replayRecipe = (plan, edition, order) => {
    try {
      // Roundtrip validates callers as strictly as URL parsing, before running
      // any engine work; a worker message is still untrusted external data.
      if (!plan || ![RECIPE_VERSION,EXTENDED_VERSION].includes(plan.version) || !validEdition(edition)
        || plan.editionId !== edition.id || !uint(plan.seed) || typeof order !== 'function'
        || !Array.isArray(plan.steps) || plan.steps.length > MAX_RECIPE_STEPS
        || !Array.isArray(plan.edits) || !uint(plan.currentIndex, MAX_SHARE_ENTRIES - 1)
        || !uint(plan.fixedPrefix, MAX_SHARE_ENTRIES) || !MODES.has(plan.mode)) return null;
      if (plan.pinned && (!Array.isArray(plan.pinned) || plan.pinned.length !== plan.fixedPrefix
        || !plan.pinned.every(number => uint(number)))) return null;
      if (plan.input !== null && (!Array.isArray(plan.input) || !plan.input.length
        || plan.input.length > MAX_SHARE_ENTRIES || !plan.input.every(number => uint(number)))) return null;
      if (plan.selection && (plan.input !== null || !['except','members','facets','gaps'].includes(plan.selection.kind))) return null;
      if (plan.selection?.kind === 'facets' && !validGroups(plan.selection.groups)) return null;
      if (plan.selection?.kind === 'gaps' && (!uint(plan.selection.width,14)
        || !Array.isArray(plan.selection.indices) || !plan.selection.indices.length
        || plan.selection.indices.length > MAX_SHARE_ENTRIES
        || !plan.selection.indices.every((v,i,a) => uint(v,MAX_SHARE_ENTRIES-1) && (!i || v > a[i-1])))) return null;
      if (plan.selection?.kind === 'except' && (!Array.isArray(plan.selection.indices)
        || plan.selection.indices.length > MAX_SHARE_ENTRIES
        || !plan.selection.indices.every(index => uint(index, MAX_SHARE_ENTRIES - 1)))) return null;
      if (plan.selection?.kind === 'members' && (!uint(plan.selection.size, MAX_SHARE_ENTRIES)
        || !Array.isArray(plan.selection.mask) || plan.selection.mask.length !== Math.ceil(plan.selection.size / 8)
        || !plan.selection.mask.every(byte => uint(byte,255)))) return null;
      let totalEdits = 0, totalInserted = 0;
      for (const step of [...plan.steps,{edits:plan.edits,seed:plan.seed,fixedPrefix:plan.fixedPrefix}]) {
        if (!step || !uint(step.seed) || !uint(step.fixedPrefix,MAX_SHARE_ENTRIES) || !Array.isArray(step.edits)) return null;
        totalEdits += step.edits.length;
        if (totalEdits > MAX_RECIPE_EDITS) return null;
        for (const edit of step.edits) {
          if (!Array.isArray(edit) || !uint(edit[0],2) || !uint(edit[1],MAX_SHARE_ENTRIES)) return null;
          if (edit[0] === 2) {
            totalInserted += edit.length - 2;
            if (edit.length < 3 || totalInserted > MAX_RECIPE_EDITS || !edit.slice(2).every(number => uint(number))) return null;
          } else if (edit.length !== 3 || !uint(edit[2],MAX_SHARE_ENTRIES) || (edit[0] === 1 && !edit[2])) return null;
        }
      }
      const checked = parseRecipe(base64UrlEncodeBytes(recipeBytes(plan)));
      if (!checked) return null;
      const byNumber = new Map(edition.numbers.map((number, i) => [number, edition.queueIds[i]]));
      // Validate edits and sizes against positional placeholders before any
      // expensive shuffle callback. Shuffling cannot change these lengths.
      const initial = selectInput(checked, edition);
      if (!withinReplayBudget(checked, initial.length)) return null;
      let shape = initial;
      if (!shape.length || shape.length > MAX_SHARE_ENTRIES || checked.fixedPrefix > shape.length
        || shape.some(number => !byNumber.has(number))) return null;
      for (const step of checked.steps) {
        shape = applyEdits(shape, step.edits);
        if (!shape.length || step.fixedPrefix > shape.length || shape.some(number => !byNumber.has(number))) return null;
      }
      shape = applyEdits(shape, checked.edits);
      if (!shape.length || checked.currentIndex >= shape.length || (checked.mode === 'standalone' && shape.length !== 1)) return null;
      const generate = (numbers, {seed, fixedPrefix, baseline, canonical}) => {
        const items = numbers.map(number => ({queueNumber:number,queueId:byNumber.get(number)}));
        const input = canonical ? canonicalTail(items, fixedPrefix, edition) : items;
        return applyShuffleOrder(input, fixedPrefix, list => baseline
          ? baselineOrder(list, seed, fixedPrefix) : order(list, {seed,fixedPrefix})).map(item => item.queueNumber);
      };
      let numbers = generate(initial, checked);
      for (const step of checked.steps) numbers = generate(applyEdits(numbers, step.edits), step);
      const base = [...numbers];
      numbers = applyEdits(numbers, checked.edits);
      const provenance = freezeTree({edition:{id:edition.id,numbers:[...edition.numbers],queueIds:[...edition.queueIds]},
        plan:{...checked,edits:[],currentIndex:0},base});
      return {numbers,provenance};
    } catch (_) { return null; }
  };
  const fromRecipe = (plan, replayed, catalogue, sessionId) => {
    try {
      if (!plan || !replayed || !Array.isArray(replayed.numbers) || !replayed.numbers.length
        || replayed.numbers.length > MAX_SHARE_ENTRIES) return null;
      const byNumber = numberToItem(catalogue);
      const items = replayed.numbers.map(number => byNumber.get(number));
      if (items.some(item => !item)) return null;
      return create({mode:plan.mode,items,currentIndex:plan.currentIndex,sessionId,recipe:freezeTree(replayed.provenance)});
    } catch (_) { return null; }
  };
  const inputPlan = (numbers, edition, groups) => {
    if (sameNumbers(numbers, edition.numbers)) return {input:null,selection:null};
    const candidates = [{input:numbers,selection:null}];
    const present = new Set(numbers);
    const selected = edition.numbers.filter(number => present.has(number));
    if (sameNumbers(selected, numbers)) {
      const positions = edition.numbers.flatMap((number,i) => present.has(number) ? [i] : []);
      const single = edition.facets?.findIndex(row => sameNumbers(row, positions)) ?? -1;
      if (single >= 0) return {input:null,selection:{kind:'facets',groups:[[single]]}};
      if (validGroups(groups) && sameNumbers(positions, facetPositions(groups,edition))) {
        candidates.push({input:null,selection:{kind:'facets',groups:groups.map(row=>row.slice())}});
      }
      const width = Math.max(0, Math.floor(Math.log2(edition.numbers.length / positions.length)));
      candidates.push({input:null,selection:{kind:'gaps',indices:positions,width}});
      const indices = edition.numbers.flatMap((number, i) => present.has(number) ? [] : [i]);
      const mask = Array(Math.ceil(edition.numbers.length / 8)).fill(0);
      edition.numbers.forEach((number, i) => { if (present.has(number)) mask[i >>> 3] |= 1 << (i & 7); });
      candidates.push({input:null,selection:{kind:'except',indices}},
        {input:null,selection:{kind:'members',size:edition.numbers.length,mask}});
    }
    const skeleton = {editionId:edition.id,seed:0,currentIndex:0,mode:'shuffle',steps:[],edits:[],fixedPrefix:0};
    return candidates.sort((a,b) => recipeBytes({...skeleton,...a}).length - recipeBytes({...skeleton,...b}).length)[0];
  };
  const recordShuffle = (state, {previous = null,input,seed,fixedPrefix = 0,edition,groups,baseline = false,canonical = false} = {}) => {
    if (!validEdition(edition) || !uint(seed) || !Array.isArray(input)
      || !input.length || input.length > MAX_SHARE_ENTRIES || !uint(fixedPrefix, input.length)
      || state.items.length !== input.length) return state;
    const byId = new Map(edition.queueIds.map((id, i) => [id,edition.numbers[i]]));
    const numbers = input.map(item => byId.get(item.queueId));
    const output = state.items.map(item => byId.get(item.queueId));
    if (numbers.some(number => number === undefined) || output.some(number => number === undefined)) return state;
    const counts = new Map();
    numbers.forEach(number => counts.set(number, (counts.get(number) || 0) + 1));
    output.forEach(number => counts.set(number, (counts.get(number) || 0) - 1));
    if ([...counts.values()].some(count => count !== 0) || numbers.slice(0, fixedPrefix).some((number,i) => number !== output[i])) return state;
    const prior = previous?.recipe;
    let plan;
    if (prior?.edition.id === edition.id && fixedPrefix > 0) {
      const original = previous.items.map(item => byId.get(item.queueId));
      const steps = prior.plan.steps.slice();
      const last = steps.at(-1);
      // A fresh seed supersedes any earlier shuffle of the very same suffix.
      // Keep edits that preceded it. A moved cursor or intervening edit starts
      // a new step, preserving the history the listener actually heard.
      const replace = canonical && last?.canonical && last.fixedPrefix === fixedPrefix
        && sameNumbers(original, prior.base);
      if (replace || steps.length < MAX_RECIPE_STEPS) {
        const edits = replace ? steps.pop().edits : netEdits(prior.base,original);
        steps.push({edits,seed,fixedPrefix,baseline,canonical});
        plan = {...prior.plan,steps,edits:[],currentIndex:0,mode:state.mode};
      }
    }
    const root = {editionId:edition.id,seed,fixedPrefix,baseline,steps:[],edits:[],currentIndex:0,mode:state.mode};
    if (plan && !withinReplayBudget(plan, selectMembers(plan,edition).length)) plan = null;
    // A literal order, old edition or expensive replay chain can start again
    // from membership plus only the part whose order is already fixed.
    if (canonical && fixedPrefix && new Set(numbers).size === numbers.length) {
      const present = new Set(numbers);
      const selected = edition.numbers.filter(n => present.has(n));
      const hint = prior?.plan.selection?.groups;
      const checkpoint = {...root,...inputPlan(selected,edition,hint),pinned:numbers.slice(0,fixedPrefix)};
      if (sameNumbers(selectInput(checkpoint,edition),numbers)
        && (!plan || recipeBytes(checkpoint).length < recipeBytes(plan).length)) plan = checkpoint;
    }
    if (!plan) plan = {...root,...inputPlan(numbers,edition,groups)};
    // Do not attach an oversized/unreadable provenance chain. Exact explicit
    // state remains available to encode; later shuffles can start a checkpoint.
    plan = parseRecipe(base64UrlEncodeBytes(recipeBytes(plan)));
    if (!plan) return state;
    const recipe = freezeTree({edition:{id:edition.id,numbers:[...edition.numbers],queueIds:[...edition.queueIds]},plan,base:output});
    return create({...state,recipe});
  };
  const encodeRecipe = (state, numberByQueueId) => {
    if (!state.recipe) return null;
    const numbers = state.items.map(item => numberByQueueId.get(item.queueId));
    if (numbers.some(number => number === undefined)) return null;
    const plan = {...state.recipe.plan,edits:netEdits(state.recipe.base,numbers),currentIndex:state.currentIndex,mode:state.mode};
    const payload = base64UrlEncodeBytes(recipeBytes(plan));
    return parseRecipe(payload) ? payload : null;
  };
  const restoreRecipe = recipe => {
    try {
      if (!recipe || !validEdition(recipe.edition) || !Array.isArray(recipe.base)
        || !recipe.base.length || recipe.base.length > MAX_SHARE_ENTRIES || !recipe.base.every(number => uint(number))) return null;
      const plan = parseRecipe(base64UrlEncodeBytes(recipeBytes(recipe.plan)));
      if (!plan || plan.editionId !== recipe.edition.id || plan.edits.length) return null;
      return freezeTree({edition:recipe.edition,plan,base:recipe.base});
    } catch (_) { return null; }
  };

  const encodePacked = (state, songs, numberByQueueId) => {
    const payload = [EXACT_VERSION, MODE_TO_CODE[state.mode]];
    writeVarint(state.currentIndex, payload);
    let highest = 0;
    const numbers = [];
    for (const item of state.items) {
      const number = numberByQueueId.get(item.queueId);
      if (!Number.isInteger(number) || number < 0) return null;
      if (number > highest) highest = number;
      numbers.push(number);
    }
    const bits = bitsFor(highest);
    payload.push(bits);
    writeVarint(numbers.length, payload);
    for (const byte of packBits(numbers, bits)) payload.push(byte);
    return base64UrlEncodeBytes(payload);
  };

  const decodePacked = (bytes, catalogue, sessionId, maximum, strict = false) => {
    const songs = activeCatalogue(catalogue);
    if (!songs.length || bytes.length < 3) return null;
    const offsetRef = { index: 2 };
    const currentIndex = readVarint(bytes, offsetRef);
    if (!Number.isInteger(maximum) || maximum < 1) return null;
    if (bytes[1] === SHUFFLE_ALL_CODE) {
      if (strict) return null;
      const seed = readUint32(bytes, offsetRef);
      if (offsetRef.index !== bytes.length || songs.length > maximum) return null;
      const items = fisherYates(songs, seededRandom(seed));
      return create({
        mode: "shuffle",
        items,
        currentIndex: Math.min(currentIndex, items.length - 1),
        sessionId,
        shuffleSeed: seed,
        shuffleAll: true,
      });
    }
    const mode = CODE_TO_MODE[bytes[1]];
    if (!mode) return null;
    const bits = bytes[offsetRef.index];
    offsetRef.index += 1;
    if (!Number.isInteger(bits) || bits < 1 || bits > 32) return null;
    const count = readVarint(bytes, offsetRef);
    if (count < 1 || count > maximum || count > MAX_SHARE_ENTRIES) return null;
    if (strict && !uint(currentIndex, count - 1)) return null;
    const numbers = unpackBits(bytes, offsetRef.index, count, bits);
    if (!numbers) return null;
    /* A number the reader does not know is a song this build has not got —
       an older client opening a newer link, or a withdrawn song. Drop it and
       keep the rest playable rather than rejecting the whole playlist. */
    const byNumber = numberToItem(songs);
    if (strict && numbers.some(number => !byNumber.has(number))) return null;
    const items = [];
    let adjustedIndex = currentIndex;
    numbers.forEach((number, position) => {
      const item = byNumber.get(number);
      if (item) items.push(item);
      else if (position < currentIndex) adjustedIndex -= 1;
    });
    if (!items.length) return null;
    if (mode === "standalone" && items.length !== 1) return null;
    return create({
      mode,
      items,
      currentIndex: Math.max(0, Math.min(adjustedIndex, items.length - 1)),
      sessionId,
    });
  };

  const encode = state => {
    if (state.items.length > MAX_SHARE_ENTRIES) throw new RangeError("playlist exceeds 16384 entries");
    const songs = activeCatalogue();
    const numberByQueueId = queueIdToNumber(songs);
    /* Every song carries a permanent number, so emit exact v6 or a smaller
       immutable v5 recipe. A catalogue that
       predates the registry falls through to the older formats below. */
    if (numberByQueueId.size === songs.length && songs.length) {
      const packed = encodePacked(state, songs, numberByQueueId);
      const recipe = encodeRecipe(state, numberByQueueId);
      if (recipe && (!packed || recipe.length < packed.length)) return recipe;
      if (packed) return packed;
    }
    const indexByQueueId = catalogueIndexMap(songs);
    if (!indexByQueueId.size) return encodeLegacy(state);
    const fingerprint = catalogueFingerprint(songs);
    // Share v2 is binary: version, mode, catalogue fingerprint, current index,
    // count, then catalogue-index varints. A full-library shuffle stores its
    // reproducible 32-bit seed instead of all 229 shuffled indices.
    if (state.mode === "shuffle" && state.shuffleAll && Number.isInteger(state.shuffleSeed)) {
      const baseItems = fisherYates(songs, seededRandom(state.shuffleSeed));
      const working = baseItems.map(item => item.queueId);
      const target = state.items.map(item => item.queueId);
      const moves = [];
      for (let targetIndex = 0; targetIndex < target.length; targetIndex += 1) {
        const fromIndex = working.indexOf(target[targetIndex], targetIndex);
        if (fromIndex < 0) return encodeLegacy(state);
        if (fromIndex === targetIndex) continue;
        const [queueId] = working.splice(fromIndex, 1);
        working.splice(targetIndex, 0, queueId);
        moves.push([fromIndex, targetIndex]);
      }
      if (state.shuffleSeed > 0xffffff) {
        if (moves.length) return encodeLegacy(state);
        const payload = [SHARE_VERSION, SHUFFLE_ALL_CODE, fingerprint >>> 8, fingerprint & 0xff];
        writeVarint(state.currentIndex, payload);
        writeVarint(songs.length, payload);
        writeUint32(state.shuffleSeed, payload);
        return base64UrlEncodeBytes(payload);
      }
      const payload = [SHUFFLE_DELTA_VERSION, fingerprint >>> 8, fingerprint & 0xff];
      writeVarint(state.currentIndex, payload);
      writeUint24(state.shuffleSeed, payload);
      writeVarint(moves.length, payload);
      moves.forEach(([fromIndex, toIndex]) => {
        writeVarint(fromIndex, payload);
        writeVarint(toIndex, payload);
      });
      return base64UrlEncodeBytes(payload);
    }
    const payload = [SHARE_VERSION, MODE_TO_CODE[state.mode], fingerprint >>> 8, fingerprint & 0xff];
    writeVarint(state.currentIndex, payload);
    writeVarint(state.items.length, payload);
    for (const item of state.items) {
      const catalogueIndex = indexByQueueId.get(item.queueId);
      if (!Number.isInteger(catalogueIndex) || catalogueIndex < 0) return encodeLegacy(state);
      writeVarint(catalogueIndex, payload);
    }
    return base64UrlEncodeBytes(payload);
  };

  const decodeShuffleAll = (bytes, songs, sessionId, maximum, offsetRef) => {
    const currentIndex = readVarint(bytes, offsetRef);
    const count = readVarint(bytes, offsetRef);
    const shuffleSeed = readUint32(bytes, offsetRef);
    if (offsetRef.index !== bytes.length
      || !Number.isInteger(maximum)
      || maximum < 1
      || count !== songs.length
      || count > maximum) return null;
    return create({
      mode: "shuffle",
      items: fisherYates(songs, seededRandom(shuffleSeed)),
      currentIndex,
      sessionId,
      shuffleSeed,
      shuffleAll: true,
    });
  };

  const decodeShuffleDelta = (bytes, songs, sessionId, maximum) => {
    if (bytes.length < 3 || ((bytes[1] << 8) | bytes[2]) !== catalogueFingerprint(songs)) return null;
    const offsetRef = { index: 3 };
    const currentIndex = readVarint(bytes, offsetRef);
    const shuffleSeed = readUint24(bytes, offsetRef);
    const moveCount = readVarint(bytes, offsetRef);
    if (!Number.isInteger(maximum) || maximum < 1 || songs.length > maximum || moveCount > songs.length) return null;
    const items = fisherYates(songs, seededRandom(shuffleSeed));
    for (let index = 0; index < moveCount; index += 1) {
      const fromIndex = readVarint(bytes, offsetRef);
      const toIndex = readVarint(bytes, offsetRef);
      if (fromIndex >= items.length || toIndex >= items.length) return null;
      const [item] = items.splice(fromIndex, 1);
      items.splice(toIndex, 0, item);
    }
    if (offsetRef.index !== bytes.length) return null;
    return create({
      mode: "shuffle",
      items,
      currentIndex,
      sessionId,
      shuffleSeed,
      shuffleAll: true,
    });
  };

  const decodeCompact = (bytes, catalogue, sessionId, maximum) => {
    const songs = activeCatalogue(catalogue);
    if (!songs.length) return null;
    if (bytes.length < 4 || ((bytes[2] << 8) | bytes[3]) !== catalogueFingerprint(songs)) return null;
    const offsetRef = { index: 4 };
    if (bytes[1] === SHUFFLE_ALL_CODE) return decodeShuffleAll(bytes, songs, sessionId, maximum, offsetRef);
    const mode = CODE_TO_MODE[bytes[1]];
    if (!mode) return null;
    const currentIndex = readVarint(bytes, offsetRef);
    const count = readVarint(bytes, offsetRef);
    if (!Number.isInteger(maximum) || maximum < 1 || count < 1 || count > maximum) return null;
    const items = [];
    for (let index = 0; index < count; index += 1) {
      const catalogueIndex = readVarint(bytes, offsetRef);
      if (!Number.isInteger(catalogueIndex) || catalogueIndex < 0 || catalogueIndex >= songs.length) return null;
      items.push(songs[catalogueIndex]);
    }
    if (offsetRef.index !== bytes.length) return null;
    return create({ mode, items, currentIndex, sessionId });
  };

  const decodeLegacy = (payload, catalogue, sessionId, maximum) => {
    const value = JSON.parse(base64UrlDecode(payload));
    if (value?.v !== VERSION || !MODES.has(value?.m) || !Array.isArray(value?.q)) return null;
    if (!Number.isInteger(maximum) || maximum < 1 || !value.q.length || value.q.length > maximum) return null;
    if (!value.q.every(queueId => typeof queueId === "string" && queueId)) return null;
    const byId = catalogueMap(catalogue);
    const items = value.q.map(queueId => byId.get(queueId));
    if (items.some(item => !item)) return null;
    return create({ mode: value.m, items, currentIndex: value.i, sessionId });
  };

  const decode = (payload, catalogue, sessionId, maximum = MAX_SHARE_ENTRIES) => {
    if (typeof payload !== "string" || !payload.length || payload.length > MAX_PAYLOAD_CHARACTERS) return null;
    try {
      const bytes = base64UrlDecodeBytes(payload);
      if (bytes[0] === EXACT_VERSION) return decodePacked(bytes, catalogue, sessionId, maximum, true);
      if (bytes[0] === PACKED_VERSION) return decodePacked(bytes, catalogue, sessionId, maximum);
      if (bytes[0] === SHUFFLE_DELTA_VERSION) return decodeShuffleDelta(bytes, activeCatalogue(catalogue), sessionId, maximum);
      if (bytes[0] === SHARE_VERSION) return decodeCompact(bytes, catalogue, sessionId, maximum);
      return decodeLegacy(payload, catalogue, sessionId, maximum);
    } catch (_) {
      return null;
    }
  };

  // Restore already resolves titles, credits and media from the receiving
  // catalogue. Persist only occurrence identities, not thousands of URLs.
  const serialize = state => JSON.stringify({...state,
    items:state.items.map(({queueId,entryId}) => ({queueId,entryId}))});
  const restore = (serialized, catalogue) => {
    try {
      const value = JSON.parse(serialized);
      if (value?.version !== VERSION || !Array.isArray(value?.items) || value.items.length > MAX_SHARE_ENTRIES) return null;
      const byId = catalogueMap(catalogue);
      const items = value.items.map(item => {
        const catalogueItem = byId.get(item?.queueId);
        return catalogueItem ? {...catalogueItem, entryId: item?.entryId} : null;
      });
      if (items.some(item => !item)) return null;
      return create({
        mode: value.mode,
        items,
        currentIndex: value.currentIndex,
        sessionId: value.sessionId,
        shuffleSeed: value.shuffleSeed,
        shuffleAll: value.shuffleAll,
        repeat: value.repeat,
        recipe: restoreRecipe(value.recipe),
      });
    } catch (_) {
      return null;
    }
  };

  const api = Object.freeze({
    VERSION,
    MAX_SHARE_ENTRIES,
    MAX_PAYLOAD_CHARACTERS,
    canonicalTail,
    baselineOrder,
    MAX_RECIPE_STEPS,
    recordShuffle,
    parseRecipe,
    replayRecipe,
    fromRecipe,
    create,
    standalone,
    playNow,
    append,
    playNext,
    clearUpcoming,
    previous,
    selectHistory,
    move,
    remove,
    reorderUpcoming,
    reorder,
    advance,
    cycleRepeat,
    shuffle,
    shuffleRemaining,
    encode,
    decode,
    serialize,
    restore,
  });

  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (typeof window !== "undefined") window.BHAKTI_QUEUE = api;
})();
