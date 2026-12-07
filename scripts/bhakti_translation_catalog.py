"""Local evidence and passage-bound translation decisions, never automatic rewrites.

The catalog owns proposal/review custody. Dictionary corpora and the existing
name-convention registry retain their authority. No operation calls a model or
network service, and a reviewed record is not certification of a new passage.
"""
from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import subprocess

from bhakti_lexical_retrieval import LANGUAGES, exact_entries, line_language, lookup_tables, token, word_tokens

VERSION = 1
QUERY_FIELDS = {'source_slug', 'language', 'line_id', 'source_text', 'roman',
                'tokens', 'word_indices', 'neighbors', 'rules'}
PROPOSAL_FIELDS = {'query', 'unit_kind', 'meaning', 'popup', 'english', 'basis',
                   'reason', 'rule_ids', 'evidence'}
OPTIONAL_FIELDS = {'components', 'relations', 'identity', 'contextual_relationship', 'rendering'}
REVIEWED = {'reviewed', 'owner_approved'}



RENDERING_MODES = ('translate', 'form', 'retain')
MAX_RENDERING_CANDIDATES = 4


def catalog_root(repo_root: Path) -> Path:
    """Use the main checkout's private catalog across linked worktrees, without writes.

    Explicit configuration must name an existing directory; exports outside Git
    use their local private directory. Unsupported Git layouts require configuration.
    Existing witness paths remain untouched.
    """
    configured = os.environ.get('BHAKTI_TRANSLATION_CATALOG_ROOT')
    if configured is not None:
        path = Path(configured).expanduser()
        _require(bool(configured.strip()) and path.is_absolute() and path.is_dir(),
                 'BHAKTI_TRANSLATION_CATALOG_ROOT must name an existing absolute directory')
        return path.resolve()
    root = Path(repo_root).resolve()
    _require(root.is_dir(), 'repository directory unavailable')
    result = subprocess.run(['git', '-C', str(root), 'rev-parse', '--path-format=absolute',
                             '--is-bare-repository', '--git-common-dir'],
                            capture_output=True, text=True, env={**os.environ, 'LC_ALL': 'C'})
    if result.returncode:
        if 'not a git repository' in result.stderr and not (root / '.git').exists():
            return root / '.transcription/translation-catalog'
        raise ValueError('Cannot resolve shared catalog Git directory')
    rows = result.stdout.strip().splitlines()
    _require(len(rows) == 2 and rows[0] == 'false', 'Unsupported bare Git catalog layout')
    common = Path(rows[1]).resolve()
    _require(common.name == '.git' and common.is_dir(),
             'Unsupported Git catalog layout; configure BHAKTI_TRANSLATION_CATALOG_ROOT')
    return common.parent / '.transcription/translation-catalog'


def rendering_schema() -> dict:
    """Shared optional private decision shape; no duplicate chosen meaning/reason."""
    text = {'type': 'string'}
    refs = {'type': 'array', 'items': text}
    def obj(fields):
        return {'type': 'object', 'properties': fields, 'required': list(fields),
                'additionalProperties': False}
    return obj({'mode': {'type': 'string', 'enum': list(RENDERING_MODES)},
        'active_meanings': {'type': 'array', 'minItems': 1, 'items': obj(
            {'id': text, 'text': text, 'evidence_ids': refs})},
        'candidates_checked': {'type': 'array', 'maxItems': MAX_RENDERING_CANDIDATES,
            'items': obj({'english': text, 'lacks': refs, 'adds_or_misleads': text,
                          'evidence_ids': refs})}})


def validate_rendering(value: dict, evidence_ids) -> None:
    """Validate structure/reference custody only; reviewers judge meaning and losses.

    Empty candidates are valid for clear translations and retained names. The
    editorial policy determines when a consequential choice needs comparison.
    """
    _require(isinstance(value, dict) and set(value) ==
             {'mode', 'active_meanings', 'candidates_checked'}, 'invalid rendering decision fields')
    _require(value['mode'] in RENDERING_MODES, 'invalid rendering mode')
    meanings, candidates = value['active_meanings'], value['candidates_checked']
    _require(isinstance(meanings, list) and meanings, 'rendering requires active meanings')
    _require(isinstance(candidates, list) and len(candidates) <= MAX_RENDERING_CANDIDATES,
             'too many rendering candidates')
    known_evidence, active = set(evidence_ids), set()
    def refs(items, known):
        _require(isinstance(items, list) and all(_text(x) for x in items)
                 and len(items) == len(set(items)) and set(items) <= known,
                 'unresolved or duplicated rendering reference')
    for row in meanings:
        _require(isinstance(row, dict) and set(row) == {'id', 'text', 'evidence_ids'}
                 and _text(row['id']) and _text(row['text']) and row['id'] not in active,
                 'invalid or duplicate active meaning')
        active.add(row['id']); refs(row['evidence_ids'], known_evidence)
    for row in candidates:
        _require(isinstance(row, dict) and set(row) ==
                 {'english', 'lacks', 'adds_or_misleads', 'evidence_ids'}
                 and _text(row['english']) and isinstance(row['adds_or_misleads'], str),
                 'invalid rendering candidate')
        refs(row['lacks'], active); refs(row['evidence_ids'], known_evidence)


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _json(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(',', ':'))


def _digest(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def _validate_query(query):
    _require(isinstance(query, dict) and QUERY_FIELDS <= query.keys()
             and query.keys() <= QUERY_FIELDS | {'tradition'}, 'invalid catalog query fields')
    _require(all(_text(query[k]) for k in ('source_slug', 'language', 'line_id',
                                          'source_text', 'roman')), 'query text missing')
    _require(query['language'] in LANGUAGES.values(), 'unsupported query language')
    _require('tradition' not in query or _text(query['tradition']), 'invalid tradition')
    tokens = query['tokens']
    _require(isinstance(tokens, list) and tokens and all(_text(x) for x in tokens),
             'invalid query tokens')
    word_tokens({'roman': query['roman'], 'lexical_tokens': tokens})
    indices = query['word_indices']
    _require(isinstance(indices, list) and indices
             and all(type(i) is int and 0 <= i < len(tokens) for i in indices)
             and indices == sorted(set(indices)), 'invalid source word indices')
    neighbors = query['neighbors']
    _require(isinstance(neighbors, list), 'neighbors must be a list')
    for row in neighbors:
        _require(isinstance(row, dict)
                 and {'id', 'language', 'source_text', 'roman'} <= row.keys()
                 and row.keys() <= {'id', 'language', 'source_text', 'roman', 'side', 'context'}
                 and all(_text(row[k]) for k in ('id', 'language', 'source_text', 'roman'))
                 and row['language'] in set(LANGUAGES.values()) | {'und'}, 'invalid source neighbor')
        _require('side' not in row or row['side'] in {'before', 'after'}, 'invalid neighbor side')
        _require('context' not in row or (type(row['context']) is int and row['context'] >= 0),
                 'invalid neighbor context')
    _require(isinstance(query['rules'], dict)
             and all(_text(k) and _text(v) for k, v in query['rules'].items()),
             'invalid rule fingerprints')


def _validate_proposal(proposal):
    _require(isinstance(proposal, dict) and PROPOSAL_FIELDS <= proposal.keys()
             and proposal.keys() <= PROPOSAL_FIELDS | OPTIONAL_FIELDS,
             'invalid proposal fields; authors cannot set review status')
    _validate_query(proposal['query'])
    _require(proposal['unit_kind'] in {'word', 'name', 'compound', 'idiom'},
             'invalid semantic unit kind')
    _require(all(_text(proposal[k]) for k in ('meaning', 'popup', 'english', 'reason')),
             'proposal meaning, rendering and reason required')
    _require(proposal['basis'] in {'dictionary_supported', 'traditional_interpretation',
                                  'contextual_inference', 'unresolved'}, 'invalid meaning basis')
    ids = proposal['rule_ids']
    _require(isinstance(ids, list) and ids and all(_text(x) for x in ids)
             and len(ids) == len(set(ids)) and set(ids) <= proposal['query']['rules'].keys(),
             'selected rule fingerprints missing or duplicated')
    evidence = proposal['evidence']
    _require(isinstance(evidence, list), 'evidence must be a list')
    seen = set()
    for item in evidence:
        _require(isinstance(item, dict)
                 and set(item) == {'id', 'kind', 'path', 'sha256', 'locus', 'claim'}
                 and all(_text(v) for v in item.values()), 'invalid evidence record')
        _require(item['kind'] in {'dictionary', 'traditional', 'contextual'}, 'invalid evidence kind')
        _require(item['id'] not in seen, 'duplicate evidence ID')
        seen.add(item['id'])
        _require(Path(item['path']).is_absolute()
                 and re.fullmatch(r'[0-9a-f]{64}', item['sha256']), 'invalid witness identity')
    if 'rendering' in proposal:
        validate_rendering(proposal['rendering'], seen)
    kinds = {item['kind'] for item in evidence}
    _require(proposal['basis'] != 'dictionary_supported' or 'dictionary' in kinds,
             'dictionary support requires dictionary evidence')
    _require(proposal['basis'] != 'traditional_interpretation' or 'traditional' in kinds,
             'traditional interpretation requires traditional evidence')
    for field in ('components', 'relations'):
        _require(field not in proposal or (isinstance(proposal[field], list)
                 and all(isinstance(x, dict) and x for x in proposal[field])),
                 'invalid structured ' + field)
    for field in ('identity', 'contextual_relationship'):
        _require(field not in proposal or _text(proposal[field]), 'invalid ' + field)
    _json(proposal)  # Reject non-JSON state and nonfinite values before mutation.


def _evidence_errors(record, cache=None):
    errors = []
    for item in record['evidence']:
        try:
            if cache is not None and item['path'] in cache:
                actual = cache[item['path']]
            else:
                actual = hashlib.sha256(Path(item['path']).read_bytes()).hexdigest()
                if cache is not None:
                    cache[item['path']] = actual
        except OSError:
            actual = None
            if cache is not None:
                cache[item['path']] = None
        if actual is None:
            errors.append('witness unavailable: ' + item['id'])
            continue
        if actual != item['sha256']:
            errors.append('witness changed: ' + item['id'])
    return errors


def _atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name + '-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            stream.write(_json(value) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _proposal_of(record):
    return {k: v for k, v in record.items() if k in PROPOSAL_FIELDS | OPTIONAL_FIELDS}


def _load_record(record):
    _require(isinstance(record, dict), 'invalid catalog record')
    proposal = _proposal_of(record)
    _validate_proposal(proposal)
    _require(record.get('id') == _digest(proposal), 'catalog proposal identity changed')
    _require(record.get('status') in REVIEWED | {'proposed'}, 'invalid catalog status')
    if record['status'] in REVIEWED:
        review = record.get('review')
        _require(isinstance(review, dict) and _text(review.get('reviewer'))
                 and _text(review.get('reason')), 'review evidence missing')
        if record['status'] == 'owner_approved':
            _validate_owner(review.get('owner_approval'))
    return record


def _registry(root):
    path = Path(root) / 'decisions.json'
    if not path.exists():
        return {'version': VERSION, 'decisions': {}}
    result = json.loads(path.read_text())
    _require(isinstance(result, dict) and result.get('version') == VERSION
             and isinstance(result.get('decisions'), dict), 'invalid catalog registry')
    for key, record in result['decisions'].items():
        _load_record(record)
        _require(key == record['id'] and record['status'] in REVIEWED,
                 'registry contains an unreviewed or misidentified record')
    _validate_supersessions(result)
    return result



def _validate_supersessions(registry):
    relations = registry.get('supersessions', {})
    records = registry['decisions']
    _require(isinstance(relations, dict), 'invalid supersession registry')
    for old_id, event in relations.items():
        _require(old_id in records and isinstance(event, dict) and set(event) ==
                 {'replacement_id', 'reviewer', 'reason'} and _text(event['reviewer'])
                 and _text(event['reason']), 'invalid supersession event')
        new_id = event['replacement_id']
        _require(isinstance(new_id, str) and new_id in records and new_id != old_id,
                 'supersession references missing or identical record')
        old, new = records[old_id], records[new_id]
        _require(old['status'] != 'owner_approved', 'owner-approved decision cannot be superseded')
        _require(old['query'] == new['query'] and old['unit_kind'] == new['unit_kind'],
                 'supersession requires identical source context and unit kind')
    for start in relations:
        seen, node = set(), start
        while node in relations:
            _require(node not in seen, 'cyclic supersession')
            seen.add(node); node = relations[node]['replacement_id']


def supersede(root: Path, decision_id: str, replacement_id: str, *, reviewer: str, reason: str) -> dict:
    """Record an explicit reviewed occurrence correction without altering old records.

    Both records must share their complete query and unit kind. Owner-approved
    records require a separate owner-authorized policy change, outside this API.
    """
    _require(_text(reviewer) and _text(reason), 'supersession reviewer and reason required')
    root = Path(root)
    _require(root.is_dir(), 'catalog unavailable')
    event = {'replacement_id': replacement_id, 'reviewer': reviewer, 'reason': reason}
    with (root / '.catalog.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        registry = _registry(root)
        relations = registry.setdefault('supersessions', {})
        if decision_id in relations:
            _require(relations[decision_id] == event, 'conflicting supersession')
            return copy.deepcopy(event)
        _require(replacement_id in registry['decisions'], 'replacement has not been reviewed')
        _require(replacement_id not in relations, 'replacement is already superseded')
        errors = _evidence_errors(registry['decisions'][replacement_id])
        _require(not errors, '; '.join(errors))
        relations[decision_id] = event
        _validate_supersessions(registry)
        _atomic(root / 'decisions.json', registry)
    return copy.deepcopy(event)


def propose(root: Path, proposal: dict) -> dict:
    """Persist a separate, unreviewed proposal after checking exact witness bytes."""
    _validate_proposal(proposal)
    errors = _evidence_errors(proposal)
    _require(not errors, '; '.join(errors))
    record = {**copy.deepcopy(proposal), 'id': _digest(proposal), 'status': 'proposed'}
    path = Path(root) / 'proposals' / (record['id'] + '.json')
    if path.exists():
        _require(json.loads(path.read_text()) == record, 'saved proposal changed')
    else:
        _atomic(path, record)
    return record


def _validate_owner(owner):
    _require(isinstance(owner, dict) and set(owner) == {'reference', 'statement'}
             and all(_text(v) for v in owner.values()), 'explicit owner approval evidence required')


def review(root: Path, proposal_id: str, *, reviewer: str, reason: str,
           owner_approval: dict | None = None) -> dict:
    """Promote a checked proposal atomically; ordinary reviews never imply owner approval."""
    _require(isinstance(proposal_id, str) and re.fullmatch(r'[0-9a-f]{64}', proposal_id),
             'invalid proposal ID')
    _require(_text(reviewer) and _text(reason), 'reviewer and review reason required')
    if owner_approval is not None:
        _validate_owner(owner_approval)
    root = Path(root)
    record = _load_record(json.loads((root / 'proposals' / (proposal_id + '.json')).read_text()))
    _require(record['id'] == proposal_id and record['status'] == 'proposed', 'invalid stored proposal')
    _require(record['basis'] != 'unresolved', 'unresolved meaning cannot be promoted')
    with (root / '.catalog.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        errors = _evidence_errors(record)
        _require(not errors, '; '.join(errors))
        registry = _registry(root)
        _require(owner_approval is None or proposal_id not in registry.get('supersessions', {}),
                 'cannot grant owner approval to a superseded decision')
        previous = registry['decisions'].get(proposal_id)
        if previous and (owner_approval is None or previous['status'] == 'owner_approved'):
            if owner_approval is not None:
                _require(previous['review']['owner_approval'] == owner_approval,
                         'conflicting owner approval record')
            return copy.deepcopy(previous)
        record['status'] = 'owner_approved' if owner_approval is not None else 'reviewed'
        record['review'] = {'reviewer': reviewer, 'reason': reason}
        if owner_approval is not None:
            record['review']['owner_approval'] = copy.deepcopy(owner_approval)
        registry['decisions'][proposal_id] = record
        _atomic(root / 'decisions.json', registry)
    return copy.deepcopy(record)


def _dependency_errors(record, query, cache=None):
    errors = _evidence_errors(record, cache)
    for key in record['rule_ids']:
        if query['rules'].get(key) != record['query']['rules'][key]:
            errors.append('operative rule changed or missing: ' + key)
    return errors


def _context_errors(record, query):
    return ['passage context changed: ' + key for key in sorted(QUERY_FIELDS - {'rules'} | {'tradition'})
            if record['query'].get(key) != query.get(key)]


def check(root: Path, decision_id: str, *, query: dict) -> dict:
    """Check exact reuse against current context and local evidence; never modify history."""
    _validate_query(query)
    registry = _registry(root)
    record = registry['decisions'].get(decision_id)
    if record is None:
        return {'current': False, 'reasons': ['decision has not been reviewed']}
    if decision_id in registry.get('supersessions', {}):
        return {'current': False, 'reasons': ['decision explicitly superseded'],
                'replacement_id': registry['supersessions'][decision_id]['replacement_id']}
    reasons = _dependency_errors(record, query) + _context_errors(record, query)
    return {'current': not reasons, 'reasons': reasons}


def _surfaces(query):
    return [query['tokens'][i] for i in query['word_indices']]


def _conventions(query, registry):
    """Project the existing exact-occurrence naming authority without copying it."""
    result = {'matches': [], 'conflicts': []}
    if registry is None:
        return result
    _require(isinstance(registry, dict) and registry.get('version') == 1
             and isinstance(registry.get('occurrences'), list), 'invalid naming registry')
    for record in registry['occurrences']:
        _require(isinstance(record, dict), 'invalid naming record')
        if (record.get('source_slug'), record.get('line_id')) != (query['source_slug'], query['line_id']):
            continue
        indices = record.get('word_indices')
        _require(isinstance(indices, list) and indices and all(type(i) is int and i >= 0 for i in indices),
                 'invalid naming token indices')
        if indices != query['word_indices']:
            continue
        if (record.get('source_language') == query['language']
                and record.get('source_text') == query['source_text']
                and record.get('roman_surfaces') == _surfaces(query)):
            result['matches'].append(copy.deepcopy(record))
        else:
            result['conflicts'].append({'line_id': query['line_id'], 'word_indices': indices[:],
                'reason': 'registered name differs from current source/language/token scope',
                'convention': copy.deepcopy(record)})
    return result


def lookup(root: Path, query: dict, *, lexicon: dict | None = None,
           conventions: dict | None = None) -> dict:
    """Return local candidates and reviewed precedents; analogies still need contextual review."""
    _validate_query(query)
    registry = _registry(root)
    return _lookup_records(registry['decisions'].values(), query, lexicon, conventions,
                           supersessions=registry.get('supersessions', {}))


def _lookup_records(records, query, lexicon=None, conventions=None, *, witness_cache=None, supersessions=None):
    result = {'exact': [], 'analogies': [], 'stale': [], 'superseded': [], 'dictionary_candidates': [],
              'conventions': _conventions(query, conventions)}
    for record in records:
        prior = record['query']
        same_line = (prior['source_slug'], prior['line_id']) == (query['source_slug'], query['line_id'])
        same_location = same_line and (prior['word_indices'] == query['word_indices']
            or any(prior[key] != query[key] for key in ('source_text', 'roman', 'tokens')))
        same_surface = prior['language'] == query['language'] and _surfaces(prior) == _surfaces(query)
        if not same_location and not same_surface:
            continue
        if record['id'] in (supersessions or {}):
            result['superseded'].append({'id': record['id'], **supersessions[record['id']]})
            continue
        errors = _dependency_errors(record, query, witness_cache)
        if same_location:
            errors += _context_errors(record, query)
        if errors:
            result['stale'].append({**copy.deepcopy(record), 'reasons': errors})
        else:
            result['exact' if same_location else 'analogies'].append(copy.deepcopy(record))
    if lexicon is not None:
        seen = set()
        surfaces = _surfaces(query)
        for surface in dict.fromkeys([' '.join(surfaces)] + surfaces):
            for entry in exact_entries(surface, query['language'], lexicon):
                if entry['entry_id'] not in seen:
                    result['dictionary_candidates'].append(copy.deepcopy(entry))
                    seen.add(entry['entry_id'])
    return result


def _reader_state(reader):
    _require(isinstance(reader, dict) and isinstance(reader.get('SONG_LINES'), dict)
             and isinstance(reader.get('SONG_SEQUENCE'), list), 'reader lines and sequence required')
    meta = reader.get('SONG_META') or {}
    views, skipped = {}, []
    for line_id, line in reader['SONG_LINES'].items():
        _require(isinstance(line, dict), 'invalid reader line')
        source, roman = line.get('source', line.get('source_text', '')), line.get('roman', '')
        if not source or not roman:
            skipped.append({'line_id': line_id, 'reason': 'empty instrumental or incomplete source'})
            continue
        adapted = dict(line)
        if 'sourceLanguage' not in adapted and 'language' in adapted:
            adapted['sourceLanguage'] = adapted['language']
        language = line_language(adapted, meta.get('languages', []))
        views[line_id] = {'id': line_id, 'language': language or 'und',
                          'source_text': source, 'roman': roman, 'tokens': word_tokens(line)}
        if not language:
            skipped.append({'line_id': line_id, 'reason': 'unknown target language; no catalog choice inferred'})
    order = []
    for occurrence in reader['SONG_SEQUENCE']:
        _require(isinstance(occurrence, dict), 'invalid performed occurrence')
        ref = occurrence.get('ref', occurrence.get('line_id'))
        _require(ref in reader['SONG_LINES'], 'unknown performed line')
        if ref in views and (not order or order[-1] != ref):
            order.append(ref)
    neighborhoods = {line_id: [] for line_id in views}
    seen = {line_id: set() for line_id in views}
    for i, ref in enumerate(order):
        pair = (order[i - 1] if i else None, order[i + 1] if i + 1 < len(order) else None)
        if pair in seen[ref]:
            continue
        seen[ref].add(pair)
        context = len(seen[ref]) - 1
        for side, neighbor in zip(('before', 'after'), pair):
            if neighbor is not None:
                row = {k: v for k, v in views[neighbor].items() if k != 'tokens'}
                neighborhoods[ref].append({**row, 'side': side, 'context': context})
    return views, neighborhoods, skipped


def _reader_query(slug, reader, line_id, word_indices, rules, state):
    views, neighborhoods, _ = state
    if line_id not in views or views[line_id]['language'] == 'und':
        return None
    row = views[line_id]
    query = {k: copy.deepcopy(row[k]) for k in ('language', 'source_text', 'roman', 'tokens')}
    query.update(source_slug=slug, line_id=line_id, word_indices=list(word_indices),
                 neighbors=copy.deepcopy(neighborhoods[line_id]), rules=copy.deepcopy(rules))
    tradition = reader.get('SONG_META', {}).get('tradition')
    if _text(tradition):
        query['tradition'] = tradition
    _validate_query(query)
    return query


def reader_query(slug: str, reader: dict, line_id: str, word_indices: list[int], *, rules: dict) -> dict | None:
    """Build the same source/performed-context identity used by reader_context and seeding."""
    return _reader_query(slug, reader, line_id, word_indices, rules, _reader_state(reader))


def _compact_dictionary(entry):
    citation = entry['dictionary']
    result = {k: copy.deepcopy(entry[k]) for k in ('entry_id', 'language', 'register', 'lemma') if k in entry}
    result['dictionary'] = {k: citation[k] for k in ('work', 'url', 'print_page', 'entry_locator',
                               'witness_sha256') if k in citation}
    result['senses'] = []
    for sense in entry['senses']:
        row = {'sense_id': sense['sense_id']}
        for field in ('context_hints', 'prohibitions'):
            if field in sense:
                row[field] = copy.deepcopy(sense[field])
        anchor = sense.get('dictionary_anchor')
        if isinstance(anchor, str) and len(anchor) <= 500:
            row['dictionary_anchor'] = anchor
        # Whole-entry fragments require reading their reference, not an arbitrary
        # shortened quotation masquerading as a complete definition.
        if sense.get('granularity') not in {'entry_context', 'source_fragment'} and len(sense['short_english']) <= 500:
            row['meaning'] = sense['short_english']
        else:
            row['requires_source_reading'] = True
        result['senses'].append(row)
    return result


def reader_context(root: Path, slug: str, reader: dict, *, rules: dict,
                   lexicon: dict | None = None, conventions: dict | None = None) -> dict:
    """Project only relevant local choices/candidates, with deduplicated evidence and no raw entries."""
    state = _reader_state(reader)
    views, _, skipped = state
    registry = _registry(root)
    records = list(registry['decisions'].values())
    by_location, by_first = {}, {}
    for record in records:
        query = record['query']
        by_location.setdefault((query['source_slug'], query['line_id']), []).append(record)
        by_first.setdefault((query['language'], _surfaces(query)[0]), []).append(record)
    native, roman, _ = lookup_tables(lexicon) if lexicon is not None else ({}, {}, {})
    naming = conventions.get('occurrences', []) if conventions else []
    bindings, decisions, evidence, entries, stale, names, conflicts = [], {}, {}, {}, {}, {}, {}
    witness_cache, superseded = {}, {}
    for line_id, view in views.items():
        if view['language'] == 'und':
            continue
        tokens = view['tokens']
        spans = {(i,) for i in range(len(tokens))}
        candidates = {r['id']: r for r in by_location.get((slug, line_id), [])}
        for i, surface in enumerate(tokens):
            for record in by_first.get((view['language'], surface), []):
                prior = record['query']
                offsets = [index - prior['word_indices'][0] for index in prior['word_indices']]
                indices = tuple(i + offset for offset in offsets)
                if indices[-1] < len(tokens) and [tokens[j] for j in indices] == _surfaces(prior):
                    spans.add(indices)
                    candidates[record['id']] = record
        for record in naming:
            if (record.get('source_slug'), record.get('line_id')) == (slug, line_id):
                indices = record.get('word_indices', [])
                if indices and all(type(i) is int and 0 <= i < len(tokens) for i in indices):
                    spans.add(tuple(indices))
        for indices in sorted(spans):
            query = _reader_query(slug, reader, line_id, indices, rules, state)
            found = _lookup_records(candidates.values(), query, conventions=conventions,
                                    witness_cache=witness_cache, supersessions=registry.get('supersessions', {}))
            entry_ids = []
            for surface in dict.fromkeys([' '.join(_surfaces(query))] + _surfaces(query)):
                key = (view['language'], token(surface))
                for entry in native.get(key, []) + roman.get(key, []):
                    entries[entry['entry_id']] = _compact_dictionary(entry)
                    if entry['entry_id'] not in entry_ids:
                        entry_ids.append(entry['entry_id'])
            for record in found['exact'] + found['analogies']:
                compact = {k: copy.deepcopy(record[k]) for k in
                    ('id', 'status', 'unit_kind', 'meaning', 'popup', 'english', 'basis', 'reason',
                     'components', 'relations', 'identity', 'contextual_relationship', 'rendering') if k in record}
                compact['passage'] = {k: record['query'][k] for k in ('source_slug', 'language', 'line_id', 'word_indices')}
                compact['evidence_ids'] = []
                evidence_map = {}
                for item in record['evidence']:
                    eid = _digest(item)
                    evidence[eid] = {**item, 'id': eid}
                    compact['evidence_ids'].append(eid)
                    evidence_map[item['id']] = eid
                if 'rendering' in compact:
                    for row in compact['rendering']['active_meanings'] + compact['rendering']['candidates_checked']:
                        row['evidence_ids'] = [evidence_map[eid] for eid in row['evidence_ids']]
                decisions[record['id']] = compact
            for record in found['superseded']:
                superseded[record['id']] = record
            for record in found['stale']:
                stale[record['id']] = {'id': record['id'], 'reasons': record['reasons']}
            for record in found['conventions']['matches']:
                names[_digest(record)] = {k: copy.deepcopy(record[k]) for k in
                    ('source_slug', 'source_language', 'line_id', 'word_indices', 'english_head',
                     'gloss_identity', 'reason', 'authority') if k in record}
            for conflict in found['conventions']['conflicts']:
                conflicts[_digest(conflict)] = conflict
            if found['exact'] or found['analogies'] or entry_ids:
                bindings.append({'line_id': line_id, 'word_indices': list(indices),
                    'exact': [x['id'] for x in found['exact']],
                    'analogies': [x['id'] for x in found['analogies']], 'dictionary_entry_ids': entry_ids})
    return {'version': VERSION, 'bindings': bindings, 'decisions': list(decisions.values()),
            'evidence': list(evidence.values()), 'dictionary_entries': list(entries.values()),
            'conventions': {'matches': list(names.values()), 'conflicts': list(conflicts.values())},
            'stale': list(stale.values()), 'superseded': list(superseded.values()), 'skipped': skipped}
