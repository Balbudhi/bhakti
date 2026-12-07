"""Bounded local recording parallels for source review, never source authority.

Read JSON-literal reader assignments without executing JavaScript. Matching is
lexical discovery only: another recording's words do not establish this audio.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import unicodedata


def _tokens(text):
    folded = []
    for char in unicodedata.normalize('NFC', text).casefold():
        if unicodedata.name(char, '').startswith('LATIN '):
            char = ''.join(c for c in unicodedata.normalize('NFKD', char) if not unicodedata.combining(c))
        folded.append(char if unicodedata.category(char[0])[0] in 'LMN' else ' ')
    return tuple(''.join(folded).split())


def _assignment(text, name):
    match = re.search(r'^\s*window\.' + name + r'\s*=\s*', text, re.MULTILINE)
    if not match:
        raise ValueError('missing literal reader assignment')
    value, end = json.JSONDecoder().raw_decode(text[match.end():])
    if not text[match.end() + end:].lstrip().startswith(';') or not isinstance(value, dict):
        raise ValueError('unsupported reader assignment')
    return value


def _similarity(query, candidate):
    shared = set(query) & set(candidate)
    if len(shared) < 3:
        return 0.
    coverage = len(shared) / max(3, min(len(set(query)), len(set(candidate))))
    bigrams = set(zip(query, query[1:])) & set(zip(candidate, candidate[1:]))
    if coverage < .6 or not bigrams:
        return 0.
    # A three-word devotional formula must not outrank a specific announcement
    # merely because every word of that short formula also occurs in it.
    return coverage * len(shared) / (len(shared) + 4)


def _excerpt(source, query_tokens, maximum):
    words = list(re.finditer(r'\S+', source))
    if len(words) <= maximum:
        return source, False
    # Choose the densest matching window; keep enough surrounding announcement
    # to resolve the phrase instead of returning isolated matching tokens.
    scores = [len(set(_tokens(word.group())) & query_tokens) for word in words]
    window = sum(scores[:maximum])
    best, begin = window, 0
    for start in range(1, len(words) - maximum + 1):
        window += scores[start + maximum - 1] - scores[start - 1]
        if window > best:
            best, begin = window, start
    return source[words[begin].start():words[begin + maximum - 1].end()], True


def source_context(root: Path, lines, singer=None, limit=5, *, exclude_slug=None) -> list[dict]:
    """Find at most five recordings and 1,000 source words of lexical context.

    ``lines`` are source/audit rows (source_text or source, optionally roman).
    Supply exclude_slug for the current recording. Return at most two unique
    passages per recording, each at most 120 whitespace words. Ranking is
    relevance first, same credited singer as a tie-breaker, then stable paths.
    Unsupported JS readers are skipped; nothing is executed or modified.
    """
    if type(limit) is not int or limit < 0:
        raise ValueError('limit must be a nonnegative integer')
    limit = min(limit, 5)
    if not limit:
        return []
    queries = []
    seen = set()
    for index, line in enumerate(lines):
        if len(queries) >= 64:
            break
        if not isinstance(line, dict):
            continue
        source = line.get('source_text') or line.get('source') or ''
        roman = line.get('roman') or ''
        variants = tuple(_tokens(text)[:160] for text in (source, roman) if isinstance(text, str) and text)
        if variants and variants not in seen:
            seen.add(variants)
            queries.append((str(line.get('id', index)), variants))
    if not queries:
        return []
    ranked = []
    for path in sorted((Path(root) / 'songs').glob('*/data.js')):
        if path.parent.name == exclude_slug:
            continue
        try:
            if path.stat().st_size > 4_000_000:
                continue
            raw = path.read_bytes()
            text = raw.decode('utf-8')
            meta, rows = _assignment(text, 'SONG_META'), _assignment(text, 'SONG_LINES')
        except (OSError, UnicodeError, ValueError):
            continue
        passages, seen_source = [], set()
        for line_id, row in rows.items():
            if not isinstance(row, dict) or not isinstance(row.get('source'), str):
                continue
            source = row['source']
            native = _tokens(source)
            if not native or native in seen_source:
                continue
            seen_source.add(native)
            variants = [native]
            if isinstance(row.get('roman'), str):
                variants.append(_tokens(row['roman']))
            matches = [(max(_similarity(q, c) for q in query for c in variants), key, query)
                       for key, query in queries]
            best = max(score for score, _, _ in matches)
            if not best:
                continue
            query_tokens = {token for score, _, query in matches if score for variant in query for token in variant}
            excerpt, truncated = _excerpt(source, query_tokens, 120)
            passages.append({'line_id': str(line_id), 'source': excerpt, 'source_truncated': truncated,
                'matched_query_ids': [key for score, key, _ in matches if score], 'similarity': round(best, 4)})
        if not passages:
            continue
        passages.sort(key=lambda row: (-row['similarity'], row['line_id']))
        credit = {field: str(meta.get(field) or '')[:200] for field in ('singer', 'credit')}
        ranked.append({'slug': path.parent.name, 'path': str(path.resolve()), 'sha256': hashlib.sha256(raw).hexdigest(),
                       'recording_credit': credit, 'similarity': passages[0]['similarity'], 'passages': passages[:2]})
    ranked.sort(key=lambda row: (-row['similarity'],
        not (singer and _tokens(str(singer)) == _tokens(row['recording_credit']['singer'])), row['slug']))
    result, remaining = [], 1000
    for row in ranked[:limit]:
        selected = []
        for passage in row['passages']:
            if remaining < 20:
                break
            if len(passage['source'].split()) > remaining:
                break  # Do not sever a useful passage merely to fill the quota.
            remaining -= len(passage['source'].split())
            selected.append(passage)
        if selected:
            result.append({**row, 'passages': selected})
    return result
