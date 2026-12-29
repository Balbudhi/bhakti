"""Private reviews of whole performed passages and their exceptional word senses.

One explicit reading covers the reader, including every edition and return.
A consequential decision locates its words within that context. The reader
hash binds the complete word map, links, outputs and neighboring lines without
copying lyrics. Re-open a stale decision against a fresh pending template.
No operation grants approval, edits a song or renews translation audit marks.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys

from bhakti_translation_catalog import _atomic, _digest, _require, _text
from reader_languages import LABELS, language, line_language

# Bump when an editorial rule changes what counts as an adequate review.
POLICY = 1
CONTEXT = ('languages', 'tradition', 'imageNotes', 'sectionNotices', 'lineLabels',
           'sourceNote', 'editionNote', 'originalPoet', 'writerAttribution',
           'structuralMarkers', 'adaptedSequenceIndices', 'editionDefault', 'editionVariants')


def _path(slug, work):
    _require(isinstance(slug, str) and re.fullmatch(r'[a-z0-9]+(-[a-z0-9]+)*', slug),
             'invalid review slug')
    directory = Path(work).resolve() / slug
    _require(not directory.is_symlink(), 'redirected private song directory')
    path = directory / 'passage-review.json'
    _require(not path.is_symlink(), 'redirected review record')
    return path


def reader_hash(reader: dict) -> str:
    """Only translation and reading context, stable through timing and release."""
    _require(isinstance(reader, dict), 'invalid review reader')
    meta, lines, seq = (reader.get(k) for k in ('SONG_META', 'SONG_LINES', 'SONG_SEQUENCE'))
    _require(isinstance(meta, dict) and isinstance(lines, dict) and lines
             and isinstance(seq, list) and seq, 'invalid review reader')
    _require(all(isinstance(row, dict) and _text(row.get('ref')) and row['ref'] in lines
                 and type(row.get('repeats')) is int and row['repeats'] > 0 for row in seq),
             'invalid passage reference or repeat count')
    _require(all(isinstance(line, dict) and isinstance(line.get('words'), list)
                 and all(isinstance(word, dict) and _text(word.get('roman'))
                         and _text(word.get('gloss')) for word in line['words'])
                 for line in lines.values()), 'invalid passage words')
    return _digest([{k: meta[k] for k in CONTEXT if k in meta}, lines, seq])


def load_reader(slug, root, *, draft=False):
    """Use the published reader or the same reviewed languages as song.py build."""
    if draft:
        import song
        from bhakti_shuffle_profiles import apply_reviewed_languages
        meta, lines, seq = song.compile_song(slug)
        apply_reviewed_languages(root, slug, meta, lines, seq)
        return dict(SONG_META=meta, SONG_LINES=lines, SONG_SEQUENCE=seq)
    from search_song_subjects import load_readers
    return load_readers(root, slugs=[slug])[slug]


def _unique_fields(pairs):
    fields = dict(pairs)
    _require(len(fields) == len(pairs), 'duplicate field in passage review')
    return fields


def _current(path):
    try:
        record = json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=_unique_fields)
    except FileNotFoundError:
        return None
    _require(isinstance(record, dict) and set(record) == {'id', 'decision', 'bindings'}
             and record['id'] == _digest([record['decision'], record['bindings']]),
             'invalid private review record')
    return record


def template(slug, reader, work) -> dict:
    """Read only. Never carry an old disposition into a fresh review."""
    current = _current(_path(slug, work))
    return dict(slug=slug, readerHash=reader_hash(reader), previous=current and current['id'],
                reviewer='', reading='', status='pending', passages=[])


def _strings(items, field):
    _require(isinstance(items, list) and all(_text(x) for x in items)
             and len(set(items)) == len(items), f'invalid or duplicate {field}')
    return items


def _indices(indices, size):
    return (isinstance(indices, list) and indices
            and all(type(i) is int and 0 <= i < size for i in indices)
            and indices == sorted(set(indices)))


def _locate(reader, use):
    """One edition, ordered adjacent references, all matching returns by default.

    A return is a 1-based sequence start. The count binds every contiguous
    repeat. Different meanings require different performed lines in the reader.
    """
    meta, seq = reader['SONG_META'], reader['SONG_SEQUENCE']
    variants = meta.get('editionVariants', {})
    edition = use.get('edition', meta.get('editionDefault', 'base'))
    _require(_text(edition) and (edition in variants if variants else edition == 'base'),
             'unknown edition')
    overrides = variants.get(edition, {}).get('lines', {})
    words = use['words']
    _require(isinstance(words, list) and words, 'expected [[line, [word indices]], ...]')
    refs, codes = [], []
    for pair in words:
        _require(isinstance(pair, list) and len(pair) == 2 and _text(pair[0])
                 and pair[0] in reader['SONG_LINES'], 'invalid passage line')
        ref, indices = pair
        line = reader['SONG_LINES'][ref]
        # lineForEdition edits fields and individual words, never their count.
        _require(_indices(indices, len(line['words'])), f'invalid word indices for {ref}')
        refs.append(ref)
        code = line_language({**line, **overrides.get(ref, {})}, meta.get('languages', []))
        codes.extend([code] * len(indices))
    _require(len(meta.get('languages', [])) <= 1 or 'languages' in use,
             'confirm selected word languages in a mixed song')
    languages = use.get('languages', codes)
    _require(isinstance(languages, list) and len(languages) == len(codes)
             and all(_text(code) and code in LABELS for code in languages),
             'supply one reviewed language code per selected word')
    # A matching roman spelling alone cannot transfer a Bengali sense to Hindi.
    # An explicit line identification outranks the song-level list.
    declared = {language(name) for name in meta.get('languages', [])} - {None}
    for label, chosen in zip(codes, languages):
        known = language(label)
        if chosen != known and (known or (declared and chosen not in declared)):
            _require(_text(use.get('codeSwitch')) and use.get('evidence'),
                     'language override needs a codeSwitch explanation and witness evidence')
    order = [row['ref'] for row in seq]
    matches = [i + 1 for i in range(len(seq)) if order[i:i + len(refs)] == refs]
    starts = use.get('positions', matches)
    _require(_indices(starts, len(seq) + 1) and set(starts) <= set(matches),
             'invalid or missing sequence positions for passage')
    returns = [[start, [row['repeats'] for row in seq[start-1:start-1+len(refs)]]]
               for start in starts]
    return dict(edition=edition, languages=languages, returns=returns)


def _surfaces(reader, use, location):
    """Contiguous same-language spans in the selected edition, with no gap folding."""
    from meaning_lookup import edition_lines, spellings
    meta = reader['SONG_META']
    edition = location['edition'] if meta.get('editionVariants') else None
    lines, _ = edition_lines(meta, reader['SONG_LINES'], edition)
    languages = iter(location['languages'])
    code, roman, native = None, [], []
    for ref, indices in use['words']:
        line = lines[ref]
        by_language = {}
        for i, word in enumerate(line['words']):
            current = next(languages) if i in indices else None
            if current != code:
                if roman:
                    yield code, roman, native
                code, roman, native = current, [], []
            if current:
                # A display fragment is not independent native evidence.
                if current not in by_language:
                    by_language[current] = list(spellings(line, current))
                pair = by_language[current][i]
                roman.append(word['roman'])
                native.append(pair[1] if len(pair) > 1 else '\0')
    if roman:
        yield code, roman, native


def _bind_senses(reader, use, location, senses):
    ids = _strings(use['senses'], 'senses')
    analysis = use.get('analysis', {})
    _require(isinstance(analysis, dict) and analysis.keys() <= set(ids)
             and all(_text(note) for note in analysis.values()), 'invalid form analysis')
    if not ids:
        return
    import sensebank
    found = {row.id for code, roman, native in _surfaces(reader, use, location)
             for forms in (roman, native) for row in sensebank.matches(code, forms)}
    for key in ids:
        if key not in senses:
            senses[key] = sensebank.digest(key)
        _require(key.partition('.')[0] in location['languages'],
                 f'{key}: language differs from the selected words')
        _require(key in found or key in analysis,
                 f'{key}: unmatched form, supply analysis for this sense')


def _bindings(slug, reader, decision):
    fields = {'slug', 'readerHash', 'previous', 'reviewer', 'reading', 'status', 'passages'}
    _require(isinstance(decision, dict) and set(decision) == fields and decision['slug'] == slug,
             'use the review template for this song')
    _require(decision['readerHash'] == reader_hash(reader), 'reader changed since review')
    _require(decision['status'] in ('reviewed', 'hold') and _text(decision['reviewer'])
             and _text(decision['reading']) and isinstance(decision['passages'], list),
             'supply reviewer, reading, passages and an explicit reviewed or hold decision')

    senses, witnesses, locations = {}, {}, []
    seen, displayed = set(), {}
    required = {'words', 'senses', 'mode', 'reason', 'alternative'}
    optional = {'evidence', 'edition', 'languages', 'positions', 'checkedBy', 'speaker',
                'tradition', 'analysis', 'codeSwitch'}
    for use in decision['passages']:
        _require(isinstance(use, dict) and required <= use.keys() <= required | optional
                 and use['mode'] in ('translate', 'retain', 'form', 'name')
                 and all(_text(use[k]) for k in ('reason', 'alternative', 'checkedBy',
                                                'speaker', 'tradition', 'codeSwitch') if k in use),
                 'invalid passage fields or missing reason and rival')
        if use['mode'] == 'retain' and decision['status'] == 'reviewed':
            _require('checkedBy' in use and use['checkedBy'].strip().casefold()
                     != decision['reviewer'].strip().casefold(),
                     'retaining a non-name needs an independent check')
        location = _locate(reader, use)
        target = _digest([location['edition'], use['words']])
        for start, _ in location['returns']:
            _require((target, start) not in seen,
                     'overlapping decisions for the same words, combine their supported senses')
            seen.add((target, start))
        _bind_senses(reader, use, location, senses)
        # Reader output is keyed by edition, line and word, not occurrence.
        # Even disjoint returns share the same popup. Assign a new line id
        # when their meanings differ, keeping the performance order intact.
        labels = iter(location['languages'])
        active = frozenset(use['senses'])
        for ref, indices in use['words']:
            for index in indices:
                key = (location['edition'], ref, index)
                value = (next(labels), use['mode'], active)
                _require(displayed.setdefault(key, value) == value,
                         f'overlapping decisions disagree for {ref}[{index}], split the line')
        locations.append(location)
        for filename in _strings(use.get('evidence', []), 'evidence'):
            if filename not in witnesses:
                path = Path(filename)
                _require(path.is_absolute() and path.is_file(), f'unavailable witness {path}')
                h = hashlib.sha256()
                with path.open('rb') as stream:
                    for chunk in iter(lambda: stream.read(1024*1024), b''):
                        h.update(chunk)
                witnesses[filename] = h.hexdigest()
        _require(use['senses'] or use.get('evidence') or decision['status'] == 'hold',
                 'cite a sense or witness for a consequential decision')
    return dict(policy=POLICY, locations=locations, senses=senses, evidence=witnesses)


def record(slug, reader, work, decision) -> None:
    """Commit one explicit decision, never replace a concurrent review."""
    path = _path(slug, work)
    bindings = _bindings(slug, reader, decision)
    path.parent.mkdir(parents=True, exist_ok=True)
    history = path.parent / 'passage-history'
    lockfile = path.with_suffix('.lock')
    _require(not history.is_symlink() and not lockfile.is_symlink(), 'redirected private review state')
    with os.fdopen(os.open(lockfile, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600), 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = _current(path)
        _require((current and current['id']) == decision['previous'],
                 'another review intervened, reopen the template')
        if current:
            archived = history / (current['id'] + '.json')
            _require(not archived.is_symlink(), 'redirected review history')
            _atomic(archived, current)
        _atomic(path, dict(id=_digest([decision, bindings]), decision=decision, bindings=bindings))


def _validated(slug, reader, work):
    """Read a single snapshot, so comparison and release enforce the same checks."""
    current = _current(_path(slug, work))
    if current:
        decision = current['decision']
        bindings = _bindings(slug, reader, decision)
        _require(bindings == current['bindings'], 'stale passage review (policy, sense or evidence changed)')
        _require(decision['status'] != 'hold', f"passage review on hold: {decision['reading']}")
    return current


_INVALID = (ValueError, OSError, TypeError, KeyError, ImportError)


def check(slug, reader, work, *, required=False) -> list[str]:
    """Blocking issues. Existing readers without private records stay untouched."""
    try:
        if not _validated(slug, reader, work) and required:
            return [f'{slug}: missing passage review']
    except _INVALID as exc:
        return [f'{slug}: review required: {exc}']
    return []


def comparisons(slug, reader, work, edition, ref, *, full=False):
    """Line-level comparisons only. Never treat an earlier choice as a dictionary entry."""
    try:
        current = _validated(slug, reader, work)
    except _INVALID:
        return ['  Passage review excluded. Check song.py review for details.']
    if not current:
        return []
    hints = []
    for use, location in zip(current['decision']['passages'], current['bindings']['locations']):
        if location['edition'] != (edition or 'base') or not any(r == ref for r, _ in use['words']):
            continue
        words = ' '.join(f"{r}[{','.join(map(str, indices))}]" for r, indices in use['words'])
        senses = ' '.join(use['senses'])
        hint = f"  Passage choice {words} · {use['mode']} {senses}".rstrip()
        if full:
            starts = ', '.join(f'#{start}' for start, _ in location['returns'])
            hint += f" · {starts} · {use['reason']} (alternative: {use['alternative']})"
        hints.append(hint)
    return hints


def run(args, root, work):
    parser = argparse.ArgumentParser(prog='song.py review')
    parser.add_argument('slug')
    parser.add_argument('--draft', action='store_true', help='use song.txt plus reviewed languages')
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--template', action='store_true', help='print a pending JSON template')
    action.add_argument('--record', metavar='FILE', help='record a reviewed or held template (- for stdin)')
    options = parser.parse_args(args)
    slug = options.slug
    _path(slug, work)
    reader = load_reader(slug, root, draft=options.draft)
    if options.template:
        print(json.dumps(template(slug, reader, work), ensure_ascii=False, indent=2))
        return
    if options.record is not None:
        raw = sys.stdin.read() if options.record == '-' else Path(options.record).read_text(encoding='utf-8')
        packet = json.loads(raw, object_pairs_hook=_unique_fields)
        record(slug, reader, work, packet)
        print(slug, 'recorded:', packet['status'])
        return
    errors = check(slug, reader, work, required=True)
    if errors:
        raise ValueError('\n'.join(errors))
    print(slug, 'passage review current')
