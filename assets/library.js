(() => {
  "use strict";

  const IAST_TO_COMMON = {
    ā: "a", ī: "i", ū: "u", ṛ: "r", ṝ: "r", ḷ: "l", ḹ: "l",
    ṅ: "ng", ñ: "ny", ṇ: "n", ṃ: "m", ṁ: "m", ḥ: "h",
    ś: "sh", ṣ: "sh", ṭ: "t", ḍ: "d", ḻ: "l",
    Ā: "A", Ī: "I", Ū: "U", Ṛ: "R", Ṝ: "R", Ḷ: "L", Ḹ: "L",
    Ṅ: "Ng", Ñ: "Ny", Ṇ: "N", Ṃ: "M", Ṁ: "M", Ḥ: "H",
    Ś: "Sh", Ṣ: "Sh", Ṭ: "T", Ḍ: "D", Ḻ: "L",
  };

  const searchKey = value => String(value || "")
    .toLocaleLowerCase()
    .replace(/[’‘`]/g, "'")
    .replace(/[^\p{L}\p{M}\p{N}]+/gu, " ")
    .trim()
    .replace(/\s+/g, " ");

  const iastLetters = new RegExp(`[${Object.keys(IAST_TO_COMMON).join("")}]`, "gu");
  const searchForms = value => {
    const source = String(value || "");
    const common = source.replace(iastLetters, character => IAST_TO_COMMON[character])
      .replace(/ngg/g, "ng").replace(/Ngg/g, "Ng")
      .replace(/\b(?:krshna|krsna|krisna)\b/gi, "krishna");
    const unaccented = source.normalize("NFKD").replace(/(\p{Script=Latin})\p{M}+/gu, "$1");
    const forms = [source];
    if (common !== source) forms.push(common);
    if (unaccented !== source && unaccented !== common) forms.push(unaccented);
    return [...new Set(forms.map(searchKey).filter(Boolean))];
  };

  const sortKey = value => searchKey(value).normalize("NFKD").replace(/\p{M}/gu, "");
  // A loaded release owns immutable catalogue objects. Weak keys let a replaced
  // catalogue be collected without retaining another full set of search data.
  const songSearchFields = new WeakMap();
  // Other names listeners type for a subject.
  const TAG_SEARCH_NAMES = { "Alakh Nirañjana": ["Alekha Niranjana", "Alak Niranjan"], "Śānti": ["Peace"] };
  const fieldsForSong = song => {
    if (!songSearchFields.has(song)) {
      const { title, writer, singer, composer, ensemble, credit, subtitle, slug } = song;
      const fields = [
        [title], [writer, singer, composer, ensemble, credit, song.musicDirector, song.vocalist, song.translator, song.originalPoet,
          ...(song.sectionPoets || [])],
        [subtitle, slug, ...(song.searchAliases || []), ...(song.passageCredits || []).map(work => work.title)],
        [...(song.subjectTags || []), ...(song.languageTags || []),
          ...(song.subjectTags || []).flatMap(tag => TAG_SEARCH_NAMES[tag] || [])],
      ].map(values => values.filter(Boolean).flatMap(searchForms));
      const tie = {
        title: sortKey(title), person: sortKey(singer || writer || credit || title || slug), slug: sortKey(slug),
      };
      songSearchFields.set(song, { fields, all: fields.flat(), tie });
    }
    return songSearchFields.get(song);
  };
  // Fold names and tag lists once outside the sort comparisons.
  // Getting the tie keys also indexes every song before the first input.
  const sortNames = names => Array.from(names, name => ({ name, key: sortKey(name) }))
    .sort((a, b) => a.key.localeCompare(b.key)).map(row => row.name);
  const sortSongs = songs => songs.map(song => ({
    song, tie: fieldsForSong(song).tie,
    subjects: sortKey(song.subjectTags?.join(" ")), languages: sortKey(song.languageTags?.join(" ")),
  })).sort((a, b) => a.tie.person.localeCompare(b.tie.person)
    || a.subjects.localeCompare(b.subjects)
    || a.languages.localeCompare(b.languages)
    || a.tie.title.localeCompare(b.tie.title)
    || a.tie.slug.localeCompare(b.tie.slug)).map(row => row.song);
  const formsForSong = song => fieldsForSong(song).all;
  // Each immutable lyric list gets a 1 KiB filter after the first search.
  // A missing three-character sequence rules out a match. Collisions and
  // field boundaries still go through the exact substring check.
  const lyricBits = new WeakMap();
  const trigram = (text, i) =>
    (text.charCodeAt(i - 2) * 961 + text.charCodeAt(i - 1) * 31 + text.charCodeAt(i)) & 8191;
  const indexLyricsWhenIdle = songs => {
    if (!window.requestIdleCallback) return;
    const lists = Object.values(songs);
    let next = 0;
    const prepare = deadline => {
      const stop = Math.min(next + 64, lists.length);
      while (next < stop) {
        const forms = lists[next++];
        const bits = new Uint32Array(256);
        for (const form of forms) for (let i = 2; i < form.length; i++) {
          const bit = trigram(form, i);
          bits[bit >>> 5] |= 1 << (bit & 31);
        }
        lyricBits.set(forms, bits);
        if (deadline.timeRemaining() < 2) break;
      }
      if (next < lists.length) window.requestIdleCallback(prepare);
    };
    window.requestIdleCallback(prepare);
  };
  const includesLyric = (forms, term) => {
    if (!forms?.length) return false;
    const bits = lyricBits.get(forms);
    if (bits) for (let i = term.length - 1; i >= 2; i--) {
      const bit = trigram(term, i);
      if (!(bits[bit >>> 5] & (1 << (bit & 31)))) return false;
    }
    return forms.some(form => form.includes(term));
  };
  const matchesTerms = (song, queryTerms, lyricIndex = null) => {
    const songForms = formsForSong(song);
    const lyricForms = lyricIndex?.[song.slug] || [];
    return queryTerms.some(terms => terms.every(term =>
      songForms.some(songForm => songForm.includes(term)) || includesLyric(lyricForms, term)
    ));
  };
  const matchesSearch = (song, query) => {
    const queryForms = searchForms(query);
    return !queryForms.length || matchesTerms(song, queryForms.map(form => form.split(" ")));
  };

  // Approximation is a last resort. These forms never change exact search or
  // the published index, and apply only to Latin spellings remembered by ear.
  const phoneticKey = token => token.replace(/aa+/g, "a").replace(/ee+/g, "i")
    .replace(/oo+/g, "u").replace(/ng(?=[kg])/g, "n")
    .replace(/^(.{4,})a$/, "$1");
  const editDistance = (left, right, limit) => {
    if (Math.abs(left.length - right.length) > limit) return limit + 1;
    if (limit === 1) {
      if (left === right) return 0;
      let i = 0;
      while (i < left.length && left[i] === right[i]) i++;
      if (left.length === right.length) {
        if (left.slice(i + 1) === right.slice(i + 1)) return 1;
        return left[i] === right[i + 1] && left[i + 1] === right[i]
          && left.slice(i + 2) === right.slice(i + 2) ? 1 : 2;
      }
      return left.length < right.length
        ? (left.slice(i) === right.slice(i + 1) ? 1 : 2)
        : (left.slice(i + 1) === right.slice(i) ? 1 : 2);
    }
    let previous = Array.from({ length: right.length + 1 }, (_, i) => i);
    let older = previous;
    for (let i = 1; i <= left.length; i++) {
      const row = [i];
      let minimum = i;
      for (let j = 1; j <= right.length; j++) {
        row[j] = Math.min(row[j - 1] + 1, previous[j] + 1,
          previous[j - 1] + (left[i - 1] === right[j - 1] ? 0 : 1));
        if (i > 1 && j > 1 && left[i - 1] === right[j - 2] && left[i - 2] === right[j - 1]) {
          row[j] = Math.min(row[j], older[j - 2] + 1);
        }
        minimum = Math.min(minimum, row[j]);
      }
      if (minimum > limit) return limit + 1;
      older = previous;
      previous = row;
    }
    return previous[right.length];
  };
  const fallbackCaches = new WeakMap();
  const fallbackIndex = (songs, lyrics) => {
    let caches = fallbackCaches.get(songs);
    if (!caches) { caches = { metadata: null, lyrics: new WeakMap() }; fallbackCaches.set(songs, caches); }
    let index = lyrics ? caches.lyrics.get(lyrics) : caches.metadata;
    if (index) return index;
    const vocabulary = new Map();
    const add = (forms, songIndex, field) => {
      const tokens = new Set();
      for (const form of forms) for (const token of form.split(" ")) tokens.add(token);
      for (const token of tokens) {
        if (!/^[a-z0-9]+$/.test(token)) continue;
        let entry = vocabulary.get(token);
        if (!entry) {
          entry = { token, key: /^[a-z]+$/.test(token) ? phoneticKey(token) : null, metadata: [], lyrics: [] };
          vocabulary.set(token, entry);
        }
        entry[field].push(songIndex);
      }
    };
    songs.forEach((song, i) => {
      add(formsForSong(song), i, "metadata");
      if (lyrics) add(lyrics[song.slug] || [], i, "lyrics");
    });
    index = { vocabulary: [...vocabulary.values()], hits: new Map() };
    if (lyrics) caches.lyrics.set(lyrics, index); else caches.metadata = index;
    return index;
  };
  const fallbackSongs = (songs, queryTerms, lyrics) => {
    const index = fallbackIndex(songs, lyrics);
    const hitsFor = term => {
      if (index.hits.has(term)) return index.hits.get(term);
      const hits = {
        term, corrections: new Map(),
        all: new Uint8Array(songs.length).fill(255),
        metadata: new Uint8Array(songs.length).fill(255),
      };
      const key = /^[a-z]+$/.test(term) ? phoneticKey(term) : null;
      // Native/diacritic terms in a mixed query remain exact. They need no
      // duplicate token index alongside the already-normalized field strings.
      if (!/^[a-z0-9]+$/.test(term)) {
        const startsWord = form => form.startsWith(term) || form.includes(" " + term);
        songs.forEach((song, i) => {
          if (formsForSong(song).some(startsWord)) hits.metadata[i] = hits.all[i] = 0;
          else if ((lyrics?.[song.slug] || []).some(startsWord)) hits.all[i] = 0;
        });
      }
      for (const entry of /^[a-z0-9]+$/.test(term) ? index.vocabulary : []) {
        let cost = term.length < 3 ? (entry.token === term ? 0 : 255) : (entry.token.startsWith(term) ? 0 : 255);
        if (cost && key && entry.key && term.length >= 3) {
          if (key === entry.key) cost = 1;
          else if (key.length >= 4 && entry.key.length >= 4 && key.length <= 48 && entry.key.length <= 48) {
            const limit = Math.min(key.length, entry.key.length) >= 8 ? 2 : 1;
            const distance = editDistance(key, entry.key, limit);
            if (distance <= limit) cost = distance + 1;
          }
        }
        if (cost === 255) continue;
        if (cost) hits.corrections.set(entry.token, cost);
        for (const i of entry.metadata) { hits.metadata[i] = Math.min(hits.metadata[i], cost); hits.all[i] = Math.min(hits.all[i], cost); }
        for (const i of entry.lyrics) hits.all[i] = Math.min(hits.all[i], cost);
      }
      if (index.hits.size >= 64) index.hits.delete(index.hits.keys().next().value);
      index.hits.set(term, hits);
      return hits;
    };
    const ranked = new Map();
    for (const terms of queryTerms) {
      const hits = terms.map(hitsFor);
      songs.forEach((song, i) => {
        const metadataCost = fallbackCost(hits, i, "metadata", formsForSong(song));
        const metadata = Number.isFinite(metadataCost);
        const cost = metadata ? metadataCost : fallbackCost(hits, i, "all", lyrics?.[song.slug] || []);
        if (!Number.isFinite(cost)) return;
        const rank = { song, metadata, hits, cost };
        const previous = ranked.get(i);
        if (!previous || rank.metadata > previous.metadata || (rank.metadata === previous.metadata && rank.cost < previous.cost)) ranked.set(i, rank);
      });
    }
    return [...ranked.values()];
  };
  const fallbackCost = (hits, index, field, forms) => {
    let cost = 0, corrected = 0;
    for (const hit of hits) {
      const value = hit[field][index];
      if (value === 255) return Infinity;
      cost += value;
      if (value > 1) corrected++; // 1 is a vowel or nasal spelling variant.
    }
    // Several guesses must occur together. If no single field supports
    // them, adding the best costs from unrelated passages is misleading.
    return corrected < 2 ? cost : (approximateQuality(forms, hits)?.[1] ?? Infinity);
  };
  const hasPrefixes = (terms, forms, lyrics = []) => terms.every(term => {
    const startsWord = form => form.startsWith(term) || form.includes(" " + term);
    return forms.some(startsWord) || lyrics.some(startsWord);
  });
  const hasWordPrefixMatch = (song, queryTerms, lyrics) =>
    queryTerms.some(terms => hasPrefixes(terms, formsForSong(song), lyrics?.[song.slug]));

  const compareTuple = (left, right) => {
    for (let i = 0; i < left.length; i++) {
      const difference = left[i] - right[i];
      if (difference) return difference;
    }
    return 0;
  };
  const bestTuple = (left, right) => !left || compareTuple(right, left) < 0 ? right : left;

  // Smallest token window with multiplicity for unambiguous assignments;
  // overlapping prefixes have a conservative whole-field fallback below.
  const coveringWindow = (tokens, terms, prefixes) => {
    const need = new Map();
    for (const term of terms) need.set(term, (need.get(term) || 0) + 1);
    const longest = [...need.keys()].sort((a, b) => b.length - a.length);
    const labels = tokens.map(token => need.has(token) ? token : prefixes
      ? longest.find(term => token.startsWith(term)) : undefined);
    const counts = new Map();
    let left = 0, missing = terms.length, best = null;
    for (let right = 0; right < labels.length; right++) {
      const term = labels[right];
      if (term !== undefined) {
        const count = counts.get(term) || 0;
        if (count < need.get(term)) missing--;
        counts.set(term, count + 1);
      }
      while (!missing) {
        const rank = [right - left + 1 - terms.length, left];
        best = bestTuple(best, rank);
        const removed = labels[left++];
        if (removed !== undefined) {
          const count = counts.get(removed) - 1;
          counts.set(removed, count);
          if (count < need.get(removed)) missing++;
        }
      }
    }
    if (!best && prefixes) {
      // Overlapping prefixes can need a different assignment: in "rama
      // ramayana", query "ram rama" must use two distinct tokens. A bounded
      // augmenting match preserves eligibility; use the whole-field window
      // conservatively instead of claiming an optimal proximity bonus.
      const assigned = new Map();
      const assign = (termIndex, seen) => {
        for (let i = 0; i < tokens.length; i++) {
          if (seen.has(i) || !tokens[i].startsWith(terms[termIndex])) continue;
          seen.add(i);
          if (!assigned.has(i) || assign(assigned.get(i), seen)) {
            assigned.set(i, termIndex);
            return true;
          }
        }
        return false;
      };
      if (terms.every((_, i) => assign(i, new Set()))) best = [tokens.length - terms.length, 0];
    }
    return best;
  };
  const formQuality = (form, query, terms) => {
    if (form === query) return [0, 0, 0, 0, form.length];
    let position = form.indexOf(query);
    let firstPrefix = -1;
    while (position !== -1) {
      if (position === 0 || form[position - 1] === " ") {
        const end = position + query.length;
        if (end === form.length || form[end] === " ") {
          return [position === 0 ? 1 : 2, 0, 0, form.slice(0, position).split(" ").length - 1, form.length];
        }
        if (firstPrefix === -1) firstPrefix = position;
      }
      position = form.indexOf(query, position + 1);
    }
    // For one word the earliest prefix is final once we ruled out a whole
    // word. Only multiword queries need the more expensive covering window.
    if (terms.length === 1) {
      return firstPrefix === -1 ? null : [4, 0, 0, form.slice(0, firstPrefix).split(" ").length - 1, form.length];
    }
    if (!terms.every(term => form.includes(term))) return null;
    const tokens = form.split(" ");
    const whole = coveringWindow(tokens, terms, false);
    if (whole) return [3, 0, ...whole, form.length];
    const prefix = coveringWindow(tokens, terms, true);
    return prefix ? [4, 0, ...prefix, form.length] : null;
  };
  const qualityForForms = (forms, variants) => {
    let best = null;
    for (const { query, terms } of variants) for (const form of forms) {
      const rank = formQuality(form, query, terms);
      if (rank) best = bestTuple(best, rank);
    }
    return best;
  };
  // Only a multiword match can span fields. Never join fields to
  // manufacture a phrase or proximity bonus.
  const combinedQuality = (forms, variants, lyrics) =>
    variants.some(({ terms }) => terms.length > 1 && hasPrefixes(terms, forms, lyrics))
      ? [4, 0, 0, 0, 0] : null;
  // The vocabulary pass already priced every corrected token. Reuse
  // those costs for field ranking, rather than recomputing edit distances.
  const approximateQuality = (forms, hits) => {
    let best = null;
    for (const form of forms) {
      const tokens = form.split(" ");
      let cost = 0;
      for (const { term, corrections } of hits) {
        let minimum = Infinity;
        for (const token of tokens) {
          if (term.length < 3 ? token === term : token.startsWith(term)) { minimum = 0; break; }
          const correction = corrections.get(token);
          if (correction !== undefined && correction < minimum) minimum = correction;
        }
        cost += minimum;
        if (!Number.isFinite(cost)) break;
      }
      if (Number.isFinite(cost)) best = bestTuple(best, [5, cost, 0, 0, form.length]);
    }
    return best;
  };
  const relevance = (song, variants, lyrics, approximate) => {
    const { fields, all } = fieldsForSong(song);
    // Reliability, field, match kind, edit cost, gap, position, field length.
    // No amount of lyric repetition can cross a stronger field's tier.
    // Fallback runs only after ruling out every complete word-prefix
    // match. Its lyric and mixed matches share a tier, with no extra scan.
    if (approximate && !approximate.metadata) return [0, 6, 5, approximate.cost, 0, 0, 0];
    for (let field = 0; field < fields.length; field++) {
      const quality = approximate ? approximateQuality(fields[field], approximate.hits)
        : qualityForForms(fields[field], variants);
      if (quality) return [0, field, ...quality];
    }
    if (approximate) return [0, 4, 5, approximate.cost, 0, 0, 0];
    const metadata = combinedQuality(all, variants);
    if (metadata) return [0, 4, ...metadata];
    const lyricForms = lyrics?.[song.slug] || [];
    const lyric = qualityForForms(lyricForms, variants);
    if (lyric) return [0, 5, ...lyric];
    if (combinedQuality(all, variants, lyricForms)) return [0, 6, 4, 0, 0, 0, 0];
    return [1, 7, 6, 0, 0, 0, 0]; // Existing interior-substring recall, last.
  };
  const rankSongs = (songs, queryForms, lyrics, approximations) => {
    const variants = queryForms.map(query => ({ query, terms: query.split(" ") }));
    return songs.map(song => ({ song, rank: relevance(song, variants, lyrics, approximations.get(song)),
      tie: fieldsForSong(song).tie })).sort((a, b) => compareTuple(a.rank, b.rank)
        || a.tie.title.localeCompare(b.tie.title) || a.tie.person.localeCompare(b.tie.person)
        || a.tie.slug.localeCompare(b.tie.slug))
      .map(row => row.song);
  };

  // Split explicit joint credits only; retain each credited spelling as supplied.
  const splitNames = value => typeof value === "string" ? value
    .split(/\s*(?:·|;|&|,|\band\b)\s*/iu)
    .map(name => name.trim())
    .filter(name => name && !/^(?:others?|other poets|traditional)$/i.test(name)) : [];

  // Only the title work's poets belong in the byline. The filter also finds
  // performances containing another work, identified separately in results.
  const writersFor = song => [...new Set([...splitNames(song.writer), song.originalPoet].filter(Boolean))];
  const poetsFor = song => [...writersFor(song), ...(song.sectionPoets || [])];
  const singersFor = song => song.singers || (song.singer ? [song.singer] : []);

  // shuffleFacets(songs) supplies the edition builder and library with the same
  // numeric dictionary. Each row is a distinct nonempty set of catalogue positions
  // in increasing order, largest sets first, independent of labels and display sort.
  // The shuffle event carries OR groups of these indices, intersected across rows.
  // The actual visible songs remain authoritative, including after text search.
  // Test the event against reader credits, combinations, duplicate tags and search.
  const shuffleFacets = songs => {
    const byKind = {};
    const unique = new Map();
    const selectors = {
      language: song => song.languageTags || [], subject: song => song.subjectTags || [],
      singer: singersFor, poet: poetsFor,
    };
    for (const [kind, tagsFor] of Object.entries(selectors)) {
      const tags = new Map();
      songs.forEach((song, position) => {
        for (const tag of new Set(tagsFor(song))) {
          if (!tags.has(tag)) tags.set(tag, []);
          tags.get(tag).push(position);
        }
      });
      for (const positions of tags.values()) unique.set(positions.join(","), positions);
      byKind[kind] = tags;
    }
    const facets = [...unique.values()].sort((a, b) => {
      if (a.length !== b.length) return b.length - a.length;
      for (let i = 0; i < a.length; i++) if (a[i] !== b[i]) return a[i] - b[i];
      return 0;
    });
    const indices = new Map(facets.map((positions, i) => [positions.join(","), i]));
    for (const tags of Object.values(byKind)) {
      for (const [tag, positions] of tags) tags.set(tag, indices.get(positions.join(",")));
    }
    return { facets, byKind };
  };

  // Every credit uses one of four roles: Poet, Singer, Composer, Music. The reader
  // marks which passage a section poet wrote. Music repeats nobody named as Composer.
  const creditGroups = song => {
    const composers = splitNames(song.composer);
    const music = splitNames(song.musicDirector).filter(name => !composers.includes(name));
    return [["Poet", writersFor(song)], ["Singer", singersFor(song)],
      ["Composer", composers], ["Music", music]];
  };
  const nameList = names => names.length === 1 ? names[0]
    : names.slice(0, -1).join(", ") + (names.length > 2 ? ", and " : " and ") + names.at(-1);
  const creditLine = song => {
    const rows = new Map();
    for (const [role, names] of creditGroups(song)) {
      if (!names.length) continue;
      if (names.length > 1) {
        rows.set(names, { label: role === "Music" ? role : role + "s", text: nameList(names) });
      } else {
        const previous = rows.get(names[0]);
        rows.set(names[0], { label: previous ? previous.label + " · " + role : role, text: names[0] });
      }
    }
    return [...rows.values()].map(({ label, text }) => `${label} ${text}`).join(" · ");
  };
  const catalogueNames = song => [...new Set(creditGroups(song).flatMap(([, group]) => group))].join(" · ");

  const filterSongs = (songs, { languages = [], subjects = [], poets = [], singers = [], query = "", lyricIndex = null } = {}) => {
    const selectedLanguages = new Set(languages);
    const selectedSubjects = new Set(subjects);
    const selectedSingers = new Set(singers);
    const selectedPoets = new Set(poets);
    const queryForms = searchForms(query);
    // Prefer a known title/name phrase across the full catalogue before applying
    // facets. Otherwise unrelated credits can accidentally assemble a person's
    // name, or changing a facet can turn an exact name into such a false match.
    const phraseMatches = queryForms.length ? songs.filter(song => {
      const songForms = formsForSong(song);
      return queryForms.some(queryForm => songForms.some(songForm => songForm.includes(queryForm)));
    }) : songs;
    const queryTerms = queryForms.map(form => form.split(" "));
    const phraseSlugs = new Set(phraseMatches.map(song => song.slug));
    // Exact title/name phrases retain priority. Lyrics can add genuine phrase
    // matches, but cannot manufacture a person's name from scattered words.
    const lyricMatches = queryForms.length && phraseMatches.length ? songs.filter(song => !phraseSlugs.has(song.slug)
      && queryForms.some(queryForm => includesLyric(lyricIndex?.[song.slug], queryForm))) : [];
    let searchMatches = phraseMatches.length ? phraseMatches.concat(lyricMatches)
      : songs.filter(song => matchesTerms(song, queryTerms, lyricIndex));
    // Internal fragments such as hnad inside krshnadamodaram must not block a
    // remembered English "hand". Known metadata phrases remain authoritative.
    const approximations = new Map();
    if (queryForms.length && !phraseMatches.length
        && !searchMatches.some(song => hasWordPrefixMatch(song, queryTerms, lyricIndex))) {
      const exact = new Set(searchMatches);
      const fallback = fallbackSongs(songs, queryTerms, lyricIndex);
      for (const match of fallback) approximations.set(match.song, match);
      searchMatches = searchMatches.concat(fallback.map(match => match.song).filter(song => !exact.has(song)));
    }
    // Names and typo eligibility were settled across the full catalogue.
    // Ranking depends only on each song, so score only the survivors.
    const visible = searchMatches.filter(song =>
      (!selectedLanguages.size || song.languageTags.some(tag => selectedLanguages.has(tag)))
      && (!selectedSubjects.size || song.subjectTags.some(tag => selectedSubjects.has(tag)))
      && (!selectedSingers.size || singersFor(song).some(name => selectedSingers.has(name)))
      && (!selectedPoets.size || poetsFor(song).some(poet => selectedPoets.has(poet))));
    return queryForms.length ? rankSongs(visible, queryForms, lyricIndex, approximations) : visible;
  };

  const escapeHtml = value => String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");

  // A release has one deferred index. Failed requests retain metadata search;
  // a later input can retry. Strings have already been folded by assembly.
  const lyricSearch = { status: "idle", forms: null, pending: null };
  const loadLyrics = () => {
    if (lyricSearch.status === "ready") return Promise.resolve();
    if (lyricSearch.pending) return lyricSearch.pending;
    lyricSearch.status = "loading";
    const url = window.BHAKTI_ASSETS?.["/data/search-index.json"] || "/data/search-index.json";
    lyricSearch.pending = Promise.resolve().then(() => window.fetch(url)).then(response => {
      if (!response.ok) throw new Error("Lyric search unavailable");
      return response.json();
    }).then(index => {
      if (index?.schemaVersion !== 1 || !index.songs || typeof index.songs !== "object"
          || Array.isArray(index.songs) || !Object.values(index.songs).every(forms =>
            Array.isArray(forms) && forms.every(form => typeof form === "string"))
          || !(window.BHAKTI_SONGS || []).every(song => Object.hasOwn(index.songs, song.slug))) {
        throw new Error("Invalid lyric search index");
      }
      lyricSearch.forms = index.songs;
      lyricSearch.status = "ready";
      indexLyricsWhenIdle(index.songs);
    }).catch(() => { lyricSearch.status = "error"; })
      .finally(() => { lyricSearch.pending = null; });
    return lyricSearch.pending;
  };

  const controllers = new WeakMap();

  const wireAbout = root => {
    const toggle = root.querySelector("#aboutToggle");
    const panel = root.querySelector("#aboutPanel");
    const close = root.querySelector("#aboutClose");
    if (!toggle || !panel || !close) return;
    const dismiss = () => {
      panel.hidden = true;
      toggle.setAttribute("aria-expanded", "false");
    };
    const closeToToggle = () => {
      dismiss();
      toggle.focus();
    };
    toggle.addEventListener("click", () => {
      if (!panel.hidden) return closeToToggle();
      document.dispatchEvent(new Event("bhakti:clear-preface"));
      panel.hidden = false;
      toggle.setAttribute("aria-expanded", "true");
      close.focus();
    });
    close.addEventListener("click", closeToToggle);
    // The next control owns focus. Word taps can stop click propagation.
    const dismissOutside = event => {
      if (!panel.hidden && !panel.contains(event.target) && !toggle.contains(event.target)) dismiss();
    };
    document.addEventListener("click", dismissOutside, true);
    document.addEventListener("focusin", dismissOutside);
    document.addEventListener("keydown", event => {
      if (event.key === "Escape" && !panel.hidden) closeToToggle();
    });
    window.addEventListener("popstate", dismiss);
    window.addEventListener("bhakti:song-change", dismiss);
  };

  const wirePreface = root => {
    const preface = root.querySelector(".library-intro");
    const tooltip = root.querySelector("#prefaceTooltip");
    if (!preface || !tooltip) return;
    let sticky = null;
    const indicesFor = token => new Set(token.dataset.wordI.split(/\s+/).filter(Boolean));
    const linkedTokens = token => {
      const selected = indicesFor(token);
      return [...preface.querySelectorAll(".preface-token")].filter(candidate =>
        [...indicesFor(candidate)].some(index => selected.has(index))
      );
    };
    const words = [...preface.querySelectorAll(".preface-word")];
    const glossFor = token => {
      const selected = indicesFor(token);
      return [...new Set(words
        .filter(word => selected.has(word.dataset.wordI))
        .map(word => word.dataset.gloss)
        .filter(Boolean))].join(" · ");
    };
    for (const token of preface.querySelectorAll(".preface-token")) {
      token.setAttribute("aria-description", glossFor(token));
    }
    const show = token => {
      preface.querySelectorAll(".preface-token.is-hi").forEach(candidate => candidate.classList.remove("is-hi"));
      linkedTokens(token).forEach(candidate => candidate.classList.add("is-hi"));
      tooltip.textContent = token.getAttribute("aria-description");
      tooltip.hidden = false;
      const rect = token.getBoundingClientRect();
      const tipRect = tooltip.getBoundingClientRect();
      const margin = 8;
      const left = Math.max(margin, Math.min(
        window.innerWidth - tipRect.width - margin,
        rect.left + rect.width / 2 - tipRect.width / 2,
      ));
      const above = rect.top - tipRect.height - 8;
      tooltip.style.left = `${left}px`;
      tooltip.style.top = `${above >= margin ? above : rect.bottom + 8}px`;
    };
    const hide = () => {
      // Every scrolled frame of every scroller arrives here.
      if (!sticky && tooltip.hidden) return;
      sticky = null;
      preface.querySelectorAll(".preface-token.is-hi").forEach(candidate => candidate.classList.remove("is-hi"));
      tooltip.hidden = true;
    };
    // Revealing the library can send pointerover without any mouse motion.
    // Wait for a real move and only measure a new preview once.
    preface.addEventListener("pointermove", event => {
      if (sticky || event.pointerType === "touch") return;
      const token = event.target.closest(".preface-token");
      if (token && !token.classList.contains("is-hi")
          && window.matchMedia?.("(hover: hover) and (pointer: fine)").matches) show(token);
    });
    preface.addEventListener("pointerout", event => {
      const token = event.target.closest(".preface-token");
      if (token && !sticky && !token.contains(event.relatedTarget)) hide();
    });
    preface.addEventListener("focusin", event => {
      const token = event.target.closest(".preface-token");
      if (token?.matches(":focus-visible")) {
        hide();
        show(token);
      }
    });
    preface.addEventListener("focusout", event => {
      const token = event.target.closest(".preface-token");
      if (token) hide();
    });
    preface.addEventListener("click", event => {
      const token = event.target.closest(".preface-token");
      if (!token) return;
      event.stopPropagation();
      if (sticky === token) {
        hide();
        return;
      }
      if (sticky) hide();
      sticky = token;
      show(token);
    });
    preface.addEventListener("keydown", event => {
      const token = event.target.closest(".preface-token");
      if (token && (event.key === "Enter" || event.key === " ")) {
        event.preventDefault();
        token.click();
      }
    });
    document.addEventListener("click", event => {
      if (event.target.closest?.(".preface-token")) return;
      hide();
    });
    document.addEventListener("keydown", event => {
      if (event.key === "Escape") hide();
    });
    document.addEventListener("bhakti:clear-preface", hide);
    window.addEventListener("scroll", hide, { capture: true, passive: true });
    window.addEventListener("resize", hide);
    window.addEventListener("popstate", hide);
  };

  // Return one card for each song. An imported library may be newer than
  // this reader. Matching slugs alone cannot establish its titles or controls.
  const mountCards = (listRoot, orderedSongs) => {
    const indexCards = () => new Map(Array.from(listRoot.querySelectorAll(".song-card"),
      card => [card.dataset.songSlug, card]));
    const catalogue = window.BHAKTI_ASSETS?.["/data/songs.js"];
    const renderer = window.BHAKTI_ASSETS?.["/assets/library.js"];
    if (catalogue && renderer && listRoot.dataset.libraryInputs === `${catalogue} ${renderer}`
        && listRoot.childElementCount === orderedSongs.length + 2
        && listRoot.querySelector(".library-empty") && listRoot.querySelector(".song-queue-actions")) {
      const existing = indexCards();
      if (orderedSongs.every(song => existing.has(song.slug))) return existing;
    }

    listRoot.innerHTML = orderedSongs.map(song => {
      const names = catalogueNames(song);
      const label = escapeHtml([song.title, names].filter(Boolean).join(", "));
      const title = escapeHtml(song.title);
      const slug = escapeHtml(song.slug);
      const credit = names ? `<span class="credit">${escapeHtml(names)}</span>` : "";
      const subjects = song.subjectTags || [];
      const languages = song.languageTags || [];
      const tags = escapeHtml([...subjects, ...languages].join(", "));
      // No formatting nodes between elements. This markup is repeated for
      // every song in the initial document and in the offline fallback.
      return `<article class="song-card" data-song-slug="${slug}">`
        + `<a class="song-card-link" href="/songs/${encodeURIComponent(song.slug)}/" aria-label="Open ${label}">`
        + `<span class="song-copy"><span class="library-song-title">${title}</span>${credit}</span>`
        + `<span class="tags" aria-label="${tags}">`
        + subjects.map(tag => `<span class="subject-tag">${escapeHtml(tag)}</span>`).join("")
        + languages.map(tag => `<span class="language-tag">${escapeHtml(tag)}</span>`).join("")
        + `</span></a>`
        + `<button class="song-actions-trigger" type="button" data-queue-choices="${slug}"`
        + ` aria-haspopup="menu" aria-expanded="false" aria-controls="library-queue-choices"`
        + ` aria-label="Playlist options for ${label}" title="Playlist options"></button></article>`;
    }).join("") + `<p class="library-empty" hidden>No songs match. Try changing your search or filters.</p>
          <div class="song-queue-actions" role="menu" aria-label="Playlist options" id="library-queue-choices" hidden>
            <button class="song-queue-choice" role="menuitem" tabindex="-1" type="button" data-add-to-queue="" data-queue-position="next"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 5 10 7-10 7zM19 5v14"/></svg>Play next</button>
            <button class="song-queue-choice" role="menuitem" tabindex="-1" type="button" data-add-to-queue="" data-queue-position="end"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" aria-hidden="true"><path d="M4 6h16M4 11h12M4 16h7M17 14v7M13.5 17.5h7"/></svg>Add to end</button>
          </div>`;
    return indexCards();
  };

  // Keep a longest increasing subsequence of the desired ranks in DOM order.
  // Those cards can stay put, and every other visible card moves exactly once.
  const updateCards = (list, cardsBySlug, visibleSongs, end) => {
    const cards = visibleSongs.map(song => cardsBySlug.get(song.slug));
    const ranks = new Map(cards.map((card, rank) => [card, rank]));
    for (const card of cardsBySlug.values()) {
      const hidden = !ranks.has(card);
      if (card.hidden !== hidden) card.hidden = hidden;
    }
    if (cards.length < 2) return;

    // tails[i] is the smallest final rank for a subsequence of length i+1.
    // Save its predecessor before a later card replaces that tail.
    const tails = [], previous = [];
    for (let card = list.firstElementChild; card; card = card.nextElementSibling) {
      const rank = ranks.get(card);
      if (rank === undefined) continue;
      let low = 0, high = tails.length;
      while (low < high) {
        const mid = (low + high) >>> 1;
        if (tails[mid] < rank) low = mid + 1;
        else high = mid;
      }
      previous[rank] = tails[low - 1];
      tails[low] = rank;
    }
    if (tails.length === cards.length) return;
    let keep = tails.at(-1);
    for (let rank = cards.length - 1; rank >= 0; rank--) {
      if (rank === keep) keep = previous[rank];
      else list.insertBefore(cards[rank], cards[rank + 1] || end);
    }
  };

  const mount = (root = document) => {
    if (controllers.has(root)) return controllers.get(root);
    const listRoot = root.querySelector?.("#songList");
    const filters = root.querySelector?.("#tagFilters");
    const search = root.querySelector?.("#songSearch");
    if (!listRoot || !filters || !search) return null;

    // If the data script failed, leave the static song links usable.
    const songs = window.BHAKTI_SONGS;
    if (!Array.isArray(songs)) return null;
    const selectedLanguages = new Set();
    const selectedSubjects = new Set();
    const selectedSingers = new Set();
    const selectedPoets = new Set();
    const { byKind } = shuffleFacets(songs);
    const languages = [...byKind.language.keys()].sort();
    const subjects = [...byKind.subject.keys()].sort();
    const singers = sortNames(byKind.singer.keys());
    const poets = sortNames(byKind.poet.keys());
    const orderedSongs = sortSongs(songs);
    const shuffleButton = root.querySelector("#shuffleVisible");
    const filterToggle = root.querySelector("#filterToggle");
    const filterCount = root.querySelector("#filterCount");
    const resultsStatus = root.querySelector("#songResultsStatus");
    const skip = root.querySelector("#skipToSearch");
    if (skip) {
      skip.hidden = false;
      skip.addEventListener("click", () => search.focus());
    }
    const aboutHeading = root.querySelector("#aboutHeading");
    if (aboutHeading) aboutHeading.textContent = `About these ${songs.length} songs`;

    let visibleSongs = [];
    const filterButton = (tag, kind, selected, label = tag) => `<button type="button" class="tag-filter" aria-pressed="${selected}" data-kind="${kind}" data-tag="${escapeHtml(tag)}"><span>${escapeHtml(label)}</span></button>`;
    const facets = [
      { kind: "subject", all: "all-subjects", label: "Subjects", tags: subjects, selected: selectedSubjects },
      { kind: "language", all: "all-languages", label: "Languages", tags: languages, selected: selectedLanguages },
      { kind: "poet", all: "all-poets", label: "Poets", tags: poets, selected: selectedPoets },
      { kind: "singer", all: "all-singers", label: "Singers", tags: singers, selected: selectedSingers },
    ];
    // Keep the actual controls mounted: replacing a scrolled row moves another
    // tag underneath the finger and discards keyboard focus after selection.
    filters.innerHTML = facets.map(facet => `
      <div class="tag-row" role="group" aria-label="${facet.label}">${filterButton("All", facet.all, true, `All ${facet.label.toLowerCase()}`)}${facet.tags.map(tag => filterButton(tag, facet.kind, false)).join("")}</div>`).join("");

    const cardsBySlug = mountCards(listRoot, orderedSongs);
    // Keep the default row and its accessible label free of passage credits.
    // A filter or name search can explain the match without changing playback.
    const passages = orderedSongs.filter(song => song.passageCredits?.length).map(song => {
      const card = cardsBySlug.get(song.slug);
      const link = card.querySelector(".song-card-link");
      const label = link.getAttribute("aria-label");
      const main = [song.title, catalogueNames(song)].flatMap(searchForms);
      const groups = new Map();
      for (const {title, poets} of song.passageCredits) {
        const key = nameList(poets);
        if (!groups.has(key)) groups.set(key, { poets, names: poets.flatMap(searchForms), titles: [] });
        groups.get(key).titles.push(title);
      }
      const works = [...groups].map(([by, {poets, names, titles}]) => ({
        poets, names, titles: titles.flatMap(searchForms),
        text: nameList(titles.map(title => `“${title}”`)) + " by " + by,
      }));
      const detail = document.createElement("span");
      detail.className = "credit";
      return (phrases, terms) => {
        // A shared word such as “Svāmī” or “Gurū” in the main credit must
        // not bring in every other poet when searching for a specific person.
        const matches = works.filter(work => work.poets.some(name => selectedPoets.has(name))
          || phrases.some(q => work.names.some(name => name.includes(q))
            || work.titles.some(title => title === q))
          || terms.some(term => !main.some(field => field.includes(term))
            && (work.names.some(name => name.includes(term)) || work.titles.some(title => title.includes(term)))));
        const text = matches.length ? "Includes " + matches.map(work => work.text).join(" · ") : "";
        if (detail.textContent === text) return;
        detail.textContent = text;
        if (text) link.querySelector(".song-copy").append(detail);
        else detail.remove();
        link.setAttribute("aria-label", text ? label + ", " + text : label);
      };
    });
    const emptyMessage = listRoot.querySelector(".library-empty");
    const queueMenu = listRoot.querySelector(".song-queue-actions");
    const queueChoices = [...queueMenu.querySelectorAll("[role=menuitem]")];
    let menuTrigger = null;

    // The initial markup already has the right pressed states. Index a row
    // only when a selection needs it, then reuse its mounted buttons.
    const controlsFor = facet => {
      if (!facet.controls) {
        const row = filters.children[facets.indexOf(facet)];
        const [reset, ...choices] = row.querySelectorAll(".tag-filter");
        const buttons = new Map(choices.map(button => [button.dataset.tag, button]));
        facet.controls = { reset, buttons };
      }
      return facet.controls;
    };
    const renderFilters = (changed = facets) => {
      for (const facet of changed) {
        const { selected } = facet;
        const { reset, buttons } = controlsFor(facet);
        const all = String(!selected.size);
        if (reset.getAttribute("aria-pressed") !== all) reset.setAttribute("aria-pressed", all);
        for (const [tag, button] of buttons) {
          const pressed = String(selected.has(tag));
          if (button.getAttribute("aria-pressed") !== pressed) button.setAttribute("aria-pressed", pressed);
        }
      }
      const selections = facets.flatMap(facet => [...facet.selected]);
      if (filterCount) {
        filterCount.textContent = String(selections.length);
        filterCount.hidden = !selections.length;
      }
      if (filterToggle) filterToggle.title = selections.length
        ? `Filters: ${selections.join(" · ")}` : "Filter by subject, language, poet or singer";
    };

    const render = () => {
      const query = search.value.trim();
      visibleSongs = filterSongs(orderedSongs, {
        languages: selectedLanguages,
        subjects: selectedSubjects,
        singers: selectedSingers,
        poets: selectedPoets,
        query,
        lyricIndex: lyricSearch.forms,
      });
      closeQueueChoices();

      const phrases = searchForms(query);
      const terms = phrases.flatMap(form => form.split(" ")).filter(term => term.length >= 3);
      for (const update of passages) update(phrases, terms);
      const focused = listRoot.contains(document.activeElement) ? document.activeElement : null;
      updateCards(listRoot, cardsBySlug, visibleSongs, emptyMessage);
      if (focused?.closest(".song-card")?.hidden) {
        // An exact lyric match can replace a focused spelling suggestion.
        search.focus({preventScroll: true});
      } else if (focused && document.activeElement !== focused) {
        focused.focus({preventScroll: true});
      }
      const count = visibleSongs.length;
      if (emptyMessage.hidden !== (count > 0)) emptyMessage.hidden = count > 0;
      const message = query && lyricSearch.status === "loading"
        ? "No songs match your search or filters yet. Searching lyrics…"
        : query && lyricSearch.status === "error"
          ? "No songs match your search or filters. Lyrics are unavailable; edit your search to retry."
          : "No songs match. Try changing your search or filters.";
      if (emptyMessage.textContent !== message) emptyMessage.textContent = message;
      if (resultsStatus) {
        const status = count ? (count === 1 ? "1 song" : `${count} songs`) : message;
        if (resultsStatus.textContent !== status) resultsStatus.textContent = status;
      }

      if (shuffleButton) {
        const label = count ? `Shuffle ${count} visible songs` : "No visible songs to shuffle";
        if (shuffleButton.disabled !== !count) shuffleButton.disabled = !count;
        if (shuffleButton.getAttribute("aria-label") !== label) shuffleButton.setAttribute("aria-label", label);
        if (shuffleButton.title !== label) shuffleButton.title = label;
      }
      root.dispatchEvent(new CustomEvent("bhakti:visible-songs", {
        bubbles: true,
        detail: { songs: [...visibleSongs] },
      }));
    };

    filters.addEventListener("click", event => {
      const button = event.target.closest(".tag-filter");
      if (!button) return;
      const { kind, tag } = button.dataset;
      const facet = facets.find(item => item.kind === kind || item.all === kind);
      if (!facet) return;
      if (kind === facet.all) facet.selected.clear();
      else facet.selected.has(tag) ? facet.selected.delete(tag) : facet.selected.add(tag);
      renderFilters([facet]);
      render();
    });
    let awaitingLyrics = false;
    const searchChanged = () => {
      if (search.value.trim() && lyricSearch.status !== "ready" && !awaitingLyrics) {
        awaitingLyrics = true;
        loadLyrics().then(() => {
          awaitingLyrics = false;
          render(); // Read the current input and facets, never the initiating query.
        });
      }
      render();
    };
    search.addEventListener("input", searchChanged);
    filterToggle?.addEventListener("click", () => {
      filters.hidden = !filters.hidden;
      filterToggle.setAttribute("aria-expanded", String(!filters.hidden));
    });
    shuffleButton?.addEventListener("click", () => root.dispatchEvent(new CustomEvent("bhakti:shuffle-request", {
      bubbles: true,
      detail: {
        songs: [...visibleSongs],
        groups: facets.filter(row => row.selected.size).map(({kind, selected}) =>
          [...new Set([...selected].map(tag => byKind[kind].get(tag)))].sort((a, b) => a - b)),
      },
    })));
    const closeQueueChoices = ({ returnFocus = false } = {}) => {
      const trigger = menuTrigger;
      if (!trigger) return;
      trigger.setAttribute("aria-expanded", "false");
      const menu = queueMenu;
      const restoreFocus = returnFocus || menu.contains(document.activeElement);
      menu.hidden = true;
      menuTrigger = null;
      if (restoreFocus) trigger.focus({preventScroll: true});
    };
    const openQueueChoices = (trigger, last = false) => {
      closeQueueChoices();
      const menu = queueMenu;
      menuTrigger = trigger;
      menu.setAttribute("aria-label", trigger.getAttribute("aria-label"));
      queueChoices.forEach(choice => { choice.dataset.addToQueue = trigger.dataset.queueChoices; });
      trigger.setAttribute("aria-expanded", "true");
      menu.hidden = false;
      const anchor = trigger.getBoundingClientRect();
      const box = menu.getBoundingClientRect();
      const player = document.getElementById("audioPlayer");
      const bottom = player && !player.hidden ? player.getBoundingClientRect().top : window.innerHeight;
      menu.style.left = `${Math.max(8, Math.min(anchor.right - box.width, window.innerWidth - box.width - 8))}px`;
      const top = anchor.bottom + box.height + 6 <= bottom - 8 ? anchor.bottom + 6 : anchor.top - box.height - 6;
      menu.style.top = `${Math.max(8, Math.min(top, bottom - box.height - 8))}px`;
      const choices = menu.querySelectorAll("[role=menuitem]");
      choices[last ? choices.length - 1 : 0].focus({preventScroll: true});
    };
    listRoot.addEventListener("click", event => {
      const trigger = event.target.closest("[data-queue-choices]");
      if (trigger) {
        const wasOpen = trigger.getAttribute("aria-expanded") === "true";
        closeQueueChoices();
        if (!wasOpen) openQueueChoices(trigger);
        return;
      }
      const button = event.target.closest("[data-add-to-queue]");
      if (!button) return;
      const selected = songs.find(song => song.slug === button.dataset.addToQueue);
      if (!selected) return;
      closeQueueChoices({ returnFocus: true });
      root.dispatchEvent(new CustomEvent("bhakti:add-to-queue", {
        bubbles: true,
        detail: { song: selected, position: button.dataset.queuePosition },
      }));
    });
    listRoot.addEventListener("keydown", event => {
      const trigger = event.target.closest("[data-queue-choices]");
      if (trigger && ["ArrowDown", "ArrowUp"].includes(event.key)) {
        event.preventDefault();
        openQueueChoices(trigger, event.key === "ArrowUp");
        return;
      }
      const menu = event.target.closest(".song-queue-actions");
      if (menu && ["ArrowDown", "ArrowUp", "Home", "End"].includes(event.key)) {
        event.preventDefault();
        const choices = [...menu.querySelectorAll("[role=menuitem]")];
        const index = choices.indexOf(event.target);
        const next = event.key === "Home" ? 0 : event.key === "End" ? choices.length - 1
          : (index + (event.key === "ArrowDown" ? 1 : -1) + choices.length) % choices.length;
        choices[next].focus();
      }
      if (menu && event.key === "Tab") closeQueueChoices({returnFocus: true});
      if (event.key === "Escape" && (menu || event.target.closest(".song-card"))) {
        event.preventDefault?.();
        closeQueueChoices({ returnFocus: true });
      }
    });
    const dismissOutside = event => {
      if (!event.target.closest?.(".song-queue-actions, [data-queue-choices]")) closeQueueChoices();
    };
    document.addEventListener("click", dismissOutside);
    document.addEventListener("focusin", dismissOutside);
    window.addEventListener("scroll", () => closeQueueChoices(), {capture: true, passive: true});
    window.addEventListener("resize", () => closeQueueChoices());
    window.addEventListener("popstate", () => closeQueueChoices());
    window.addEventListener("bhakti:song-change", () => closeQueueChoices());

    wireAbout(root);
    wirePreface(root);
    const controller = Object.freeze({
      render: searchChanged,
      selectFilter(kind, tag) {
        const facet = facets.find(item => item.kind === kind);
        const button = facet && controlsFor(facet).buttons.get(tag);
        if (!button) return;
        search.value = "";
        for (const item of facets) item.selected.clear();
        facet.selected.add(tag);
        filters.hidden = false;
        filterToggle?.setAttribute("aria-expanded", "true");
        renderFilters();
        render();
        button.focus({preventScroll: true});
        const row = button.parentElement;
        row.scrollLeft += button.getBoundingClientRect().left - row.getBoundingClientRect().left
          - (row.clientWidth - button.offsetWidth) / 2;
      },
      getVisibleSongs: () => [...visibleSongs],
    });
    controllers.set(root, controller);
    renderFilters([]);
    searchChanged();
    return controller;
  };

  window.BHAKTI_SEARCH = Object.freeze({ searchForms, matchesSearch, filterSongs, creditLine, shuffleFacets });
  window.BHAKTI_LIBRARY = Object.freeze({ mount });

  const autoMount = () => {
    if (typeof document.querySelector === "function") mount(document.querySelector("main") || document);
  };
  if (typeof document.addEventListener === "function") {
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", autoMount, { once: true });
    else autoMount();
  }
})();
