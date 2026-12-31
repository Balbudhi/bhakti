"""Reviewed shuffle metadata, independent feature freshness and publication gates.

The public projection is optional ranking input, never song eligibility. Reviewed
summaries are repository editorial records, not cryptographic proof a model was
correct; raw extraction and independent review remain in private assessment caches.
"""
from __future__ import annotations

from contextlib import contextmanager
import copy
import hashlib
import song_moves
from functools import cache
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile

SCHEMA_VERSION = 1
POLICY = 'data/shuffle-profile-policy.json'
REVIEWS = 'data/shuffle-profile-reviews.json'
TAXONOMY = 'data/shuffle-taxonomy.json'
PUBLIC = 'data/shuffle-profiles.js'
TEXT_REPAIRS = 'data/translation-repair-reviews.json'
# Inclusive ranges cover all accepted slug initials, including digits.
REPAIR_GROUPS = ('0-c', 'd-g', 'h-i', 'j-l', 'm-o', 'p-r', 's', 't-z')
REPAIR_TABLES = tuple(f'data/translation-repair-reviews-{group}.json' for group in REPAIR_GROUPS)
LANGUAGE_REVISIONS = 'data/song-language-revisions.json'


def digest(value) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def file_hash(path: Path) -> str:
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def meaning(field, value):
    """Word-link markers are presentation; the assessment never receives them."""
    return re.sub(r'\{[^:{}]*:([^{}]*)\}', r'\1', value) if field == 'english' and isinstance(value, str) else value


def semantic_input_hash(reader: dict, taxonomy: dict) -> str:
    """Hash consumed meaning, not transport URLs, onset timings or presentation."""
    sequence = reader.get('SONG_SEQUENCE', [])
    ids = list(dict.fromkeys(row['ref'] for row in sequence))
    lines = reader.get('SONG_LINES', {})
    fields = ('source', 'roman', 'sourceLanguage', 'english', 'words', 'grammarNote')
    projection = {
        'version': 2,
        'lines': {key: {field: meaning(field, lines[key].get(field)) for field in fields} for key in ids},
        'sequence': [{key: row.get(key) for key in ('ref', 'section', 'repeats')} for row in sequence],
        'languages': reader['SONG_META'].get('languages', []),
        'subjectTags': reader['SONG_META'].get('subjectTags', []),
        'taxonomy': taxonomy,
    }
    return digest(projection)


def audio_input_hash(media_sha256: str) -> str:
    # Physical features consume retained bytes. Trim provenance is independently
    # checked by the existing boundary gate; changed retained bytes invalidate us.
    require_hash(media_sha256, 'audio media hash')
    return digest({'version': 1, 'retainedMediaSha256': media_sha256})


def require_hash(value, label):
    if not isinstance(value, str) or re.fullmatch(r'[0-9a-f]{64}', value) is None:
        raise ValueError(f'{label} must be a SHA-256 digest')


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f'duplicate profile key: {key}')
        result[key] = value
    return result


_read_once = None


@contextmanager
def reading_once():
    """Parse each unchanged registry file once inside this block. Its readers must not modify what they get."""
    global _read_once
    outer, _read_once = _read_once, {} if _read_once is None else _read_once
    try:
        yield
    finally:
        _read_once = outer


def _once(kind, paths, make):
    if _read_once is None:
        return make()
    key = (kind, *((str(p), (s := p.stat()).st_mtime_ns, s.st_size, s.st_ino) for p in paths))
    if key not in _read_once:
        _read_once[key] = make()
    return _read_once[key]


def read_json(path: Path):
    return _once('json', [Path(path)], lambda: _read_json(path))


def _read_json(path: Path):
    return json.loads(path.read_text(), object_pairs_hook=_unique_object,
                      parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f'nonfinite JSON: {value}')))


def atomic_text(path: Path, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=path.name + '.', dir=path.parent)
    try:
        with os.fdopen(descriptor, 'w') as stream:
            stream.write(text); stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


def enabled(root: Path) -> bool:
    root = Path(root)
    if (root / POLICY).is_file():
        return True
    installed = any((root / name).exists() for name in (REVIEWS, PUBLIC, 'assets/shuffle.js'))
    if not installed:
        for path in [root / 'index.html', *root.glob('songs/*/index.html')]:
            if path.is_file() and re.search(r'(?:shuffle-profiles|assets/shuffle)\.js', path.read_text()):
                installed = True; break
    if installed:
        raise ValueError('shuffle profile policy missing from installed feature')
    return False


def _review(record, *, expected_lines=None):
    if not isinstance(record, dict):
        raise ValueError('assessment review missing')
    require_hash(record.get('recordHash'), 'review record hash')
    if record.get('kind') == 'independent-model':
        extraction, review = record.get('extractionRequestIds'), record.get('reviewRequestIds')
        if (not isinstance(extraction, list) or not extraction or not isinstance(review, list) or not review
                or any(not isinstance(x, str) or not x.strip() for x in extraction + review)
                or set(extraction).intersection(review)):
            raise ValueError('independent review request identities missing or reused')
        if expected_lines is not None and record.get('coveredLineCount') != expected_lines:
            raise ValueError('independent review coverage differs from performed lines')
    elif record.get('kind') == 'human':
        if not isinstance(record.get('reason'), str) or not record['reason'].strip():
            raise ValueError('reviewed fallback needs its substantive disposition')
    else:
        raise ValueError('unsupported assessment review kind')


def _number(value, label, minimum=None, maximum=None, nullable=False):
    if value is None and nullable:
        return None
    if (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
            or minimum is not None and value < minimum or maximum is not None and value > maximum):
        raise ValueError(f'invalid {label}')
    return value


def _language_revision(root, slug, lines, sequence, registry_reader):
    """Match reviewed zero-based changes of language to exact performed sources."""
    if root is None or not slug:
        return None
    path = Path(root) / LANGUAGE_REVISIONS
    if not path.is_file():
        return None
    registry = registry_reader(path)
    if (not isinstance(registry, dict) or type(registry.get('version')) is not int
            or registry['version'] != 1 or not isinstance(registry.get('songs'), dict)):
        raise ValueError('invalid language revision registry')
    if slug not in registry['songs']:
        return None
    row = registry['songs'][slug]
    refs = [event['ref'] for event in sequence]
    if (not isinstance(row, dict) or not isinstance(row.get('reason'), str) or not row['reason'].strip()
            or row.get('sourceHash') != digest([[key, lines[key]['source']] for key in refs])):
        raise ValueError(f'{slug}: language revision needs its exact performed sources and review')

    def assignments(starts):
        if (not isinstance(starts, list) or not starts or not refs
                or any(not isinstance(item, list) or len(item) != 2 or type(item[0]) is not int
                       or not isinstance(item[1], str) for item in starts)
                or starts[0][0] != 0 or starts[-1][0] >= len(refs)
                or any(a[0] >= b[0] for a, b in zip(starts, starts[1:]))):
            raise ValueError(f'{slug}: invalid language boundaries')
        result = {}
        for (start, code), (stop, _) in zip(starts, starts[1:] + [[len(refs), None]]):
            for key in refs[start:stop]:
                if result.setdefault(key, code) != code:
                    raise ValueError(f'{slug}: conflicting language assignments for {key}')
        return result

    from bhakti_pipeline import language_code
    current = assignments(row['starts'])
    prior = assignments(row['priorStarts'])
    names = row['languages']
    if (not isinstance(names, list) or not names or len(set(names)) != len(names)
            or not isinstance(row['priorLanguages'], list) or not row['priorLanguages']
            or not all(language_code(name) for name in names)
            or (prior == current and row['priorLanguages'] == names)):
        raise ValueError(f'{slug}: language revision must match performed language codes')
    # A label-only review may omit the interpreter without relabelling any
    # lines. Check every occurrence, including a spoken line repeated in song.
    labels = {language_code(name) for name in names}
    performed = set(current.values())
    if labels != performed:
        sung = {current[event['ref']] for event in sequence if event.get('section') != 'spoken'}
        if (current != prior or labels != sung
                or performed != {language_code(name) for name in row['priorLanguages']}):
            raise ValueError(f'{slug}: language revision must match performed language codes')
    return row, current, prior


def apply_reviewed_languages(root, slug, meta, lines, sequence) -> bool:
    """Apply reviewed labels to final display lines. Return whether a review applies."""
    review = _language_revision(root, slug, lines, sequence, read_json)
    if not review:
        return False
    row, current, _ = review
    meta['languages'] = list(row['languages'])
    for key, code in current.items():
        lines[key]['sourceLanguage'] = code
    return True


def _before_language_revision(root, slug, reader, part, registry_reader=read_json):
    """Reconstruct only the labels in force at the last semantic/text review.

    Never edit or replace the historical assessment. Unchanged evidence still
    has to pass all text, subject, taxonomy, qualification and audio checks.
    """
    lines = reader['SONG_LINES']
    review = _language_revision(root, slug, lines, reader['SONG_SEQUENCE'], registry_reader)
    if not review:
        return reader
    row, current, prior = review
    evidence = {key: value for key, value in row.items() if key != 'reviewHash'}
    if (row.get('reviewHash') != digest([evidence, part['inputHash'], part['features']])
            or reader['SONG_META'].get('languages') != row['languages']
            or any(lines[key].get('sourceLanguage') != code for key, code in current.items())):
        raise ValueError(f'{slug}: language labels or reviewed assessment changed')
    restored = copy.deepcopy(reader)
    restored['SONG_META']['languages'] = list(row['priorLanguages'])
    for key, code in prior.items():
        restored['SONG_LINES'][key]['sourceLanguage'] = code
    return restored


def _qualified_reader(root, slug, reader, part, policy, *, taxonomy=None, registry_reader=read_json):
    """Always qualify the full assessed performance, including interpreted speech."""
    assessed = _before_language_revision(root, slug, reader, part, registry_reader)
    _qualified(part, 'semantic', assessed, policy, slug=slug, taxonomy=taxonomy)
    if assessed is not reader:
        # Only a reviewed omission of spoken labels leaves the language scope intact.
        labels_only = (set(reader['SONG_META']['languages']) < set(assessed['SONG_META']['languages'])
                       and reader['SONG_LINES'] == assessed['SONG_LINES'])
        if not labels_only:
            _qualified(part, 'semantic', reader, policy, slug=slug, taxonomy=taxonomy)
    return assessed


def _subject_tag_revision(part, reader, taxonomy, *, root, slug, evidence_reader=None):
    """Validate a public name-reference correction, not a new model assessment.

    The original model input and features stay authoritative for the semantic
    dimensions. Only subjectTags may differ, and the real reviewed registry must
    produce those tags from the original tags with still-performed evidence.
    """
    from tag_taxonomy import apply_reviewed_subject_tags
    revision = part.get('subjectTagRevision')
    fields = {'version', 'priorTags', 'originalInputHash', 'inputHash', 'evidenceHash'}
    if (root is None or not slug or not isinstance(revision, dict)
            or set(revision) != fields or type(revision.get('version')) is not int
            or revision['version'] != 1):
        raise ValueError('subject tag revision requires its repository and supported binding')
    prior_tags = revision['priorTags']
    if (not isinstance(prior_tags, list)
            or any(not isinstance(tag, str) or not tag.strip() for tag in prior_tags)
            or len(set(prior_tags)) != len(prior_tags)):
        raise ValueError('subject tag revision prior tags invalid')
    for key in ('originalInputHash', 'inputHash', 'evidenceHash'):
        require_hash(revision[key], f'subject tag revision {key}')
    current_hash = semantic_input_hash(reader, taxonomy)
    original_reader = copy.deepcopy(reader)
    original_reader['SONG_META']['subjectTags'] = list(prior_tags)
    if (revision['originalInputHash'] != part.get('inputHash')
            or semantic_input_hash(original_reader, taxonomy) != part.get('inputHash')
            or revision['inputHash'] != current_hash
            or prior_tags == reader['SONG_META'].get('subjectTags', [])):
        raise ValueError('subject tag revision is stale or changes assessed meaning')
    try:
        registry = read_json(Path(root) / 'data/song_tag_overrides.json')
        evidence = registry['songs'][slug]
    except (OSError, KeyError, TypeError) as exc:
        raise ValueError('subject tag revision reviewed registry record missing') from exc
    if digest(evidence) != revision['evidenceHash']:
        raise ValueError('subject tag revision evidence changed; review required')
    source_reader = reader if evidence_reader is None else evidence_reader
    apply_reviewed_subject_tags(original_reader['SONG_META'], slug,
        source_reader['SONG_LINES'], source_reader['SONG_SEQUENCE'], root=Path(root))
    if original_reader['SONG_META']['subjectTags'] != reader['SONG_META'].get('subjectTags', []):
        raise ValueError('subject tag revision includes unreviewed tag changes')


def reviewed_subject_tag_revision(root, slug, reader, record, *, prior_tags):
    """Prepare an amendment from the stored assessment without changing it.

    Callers supply the original assessed tags, retain every existing assessment
    field, and store only this returned object as semantic.subjectTagRevision.
    A previous amendment may be replaced when the registry review changes; the
    original tags/hash still anchor all non-tag meaning to the model assessment.
    """
    root = Path(root)
    policy, reviews, taxonomy = _configuration(root)
    queue_id = song_moves.queue_id(slug)
    if (not isinstance(record, dict) or record.get('slug') != slug
            or record != reviews['profiles'].get(queue_id)):
        raise ValueError('subject tag revision must retain the stored assessment record')
    part = copy.deepcopy(record.get('semantic'))
    if not isinstance(part, dict):
        raise ValueError('subject tag revision requires an existing semantic assessment')
    reader = _qualified_reader(root, slug, reader, part, policy)
    if 'editorialTextRevision' in part:
        # An already-current combined amendment is an idempotent retag. New tag
        # changes need the combined text receipt reviewed, not an implicit rebase.
        if part.get('subjectTagRevision', {}).get('priorTags') != prior_tags:
            raise ValueError('subject tag revision original tags differ from the text amendment')
        _qualified(part, 'semantic', reader, policy)
        _semantic(part, reader, taxonomy, root=root, slug=slug)
        return copy.deepcopy(part['subjectTagRevision'])
    original_reader = copy.deepcopy(reader)
    original_reader['SONG_META']['subjectTags'] = copy.deepcopy(prior_tags)
    part.pop('subjectTagRevision', None)
    _qualified(part, 'semantic', original_reader, policy)
    _semantic(part, original_reader, taxonomy)
    try:
        evidence = read_json(root / 'data/song_tag_overrides.json')['songs'][slug]
    except (OSError, KeyError, TypeError) as exc:
        raise ValueError('subject tag revision reviewed registry record missing') from exc
    revision = {'version': 1, 'priorTags': copy.deepcopy(prior_tags),
                'originalInputHash': part['inputHash'],
                'inputHash': semantic_input_hash(reader, taxonomy), 'evidenceHash': digest(evidence)}
    part['subjectTagRevision'] = revision
    _subject_tag_revision(part, reader, taxonomy, root=root, slug=slug)
    return revision


def reviewed_retag_semantic(root, slug, reader, record, *, prior_tags):
    """Compose reviewed tags with a stored text amendment, preserving assessment.

    The tag binding uses original assessed text; its source witnesses use the
    corrected performed text. The text binding then covers the final reader.
    No receipt or original model field is rewritten. Returning to original tags
    removes the now-unnecessary tag binding, without undoing corrected English.
    """
    from tag_taxonomy import apply_reviewed_subject_tags
    root = Path(root)
    policy, reviews, taxonomy = _configuration(root)
    queue_id = song_moves.queue_id(slug)
    if (not isinstance(record, dict) or record.get('slug') != slug
            or record != reviews['profiles'].get(queue_id)):
        raise ValueError('retag must retain the stored assessment record')
    part = copy.deepcopy(record.get('semantic'))
    if not isinstance(part, dict):
        raise ValueError('retag requires the original semantic assessment')
    reader = _qualified_reader(root, slug, reader, part, policy)
    restored = copy.deepcopy(reader)
    text_revision = part.get('editorialTextRevision')
    if text_revision is not None:
        prior_lines = text_revision.get('priorLines')
        if not isinstance(prior_lines, dict):
            raise ValueError('text revision prior lines missing')
        restored['SONG_LINES'].update(copy.deepcopy(prior_lines))
        # All other receipt bindings remain intact and are checked below.
        text_revision['inputHash'] = semantic_input_hash(reader, taxonomy)
    original_meta = copy.deepcopy(reader['SONG_META'])
    original_meta['subjectTags'] = copy.deepcopy(prior_tags)
    apply_reviewed_subject_tags(original_meta, slug, reader['SONG_LINES'],
                               reader['SONG_SEQUENCE'], root=root)
    if original_meta.get('subjectTags', []) != reader['SONG_META'].get('subjectTags', []):
        raise ValueError('retag includes unreviewed tag changes')
    if prior_tags == reader['SONG_META'].get('subjectTags', []):
        part.pop('subjectTagRevision', None)
    else:
        evidence = read_json(root / 'data/song_tag_overrides.json')['songs'][slug]
        part['subjectTagRevision'] = {
            'version': 1, 'priorTags': copy.deepcopy(prior_tags),
            'originalInputHash': part.get('inputHash'),
            'inputHash': semantic_input_hash(restored, taxonomy),
            'evidenceHash': digest(evidence),
        }
    _qualified(part, 'semantic', reader, policy)
    _semantic(part, reader, taxonomy, root=root, slug=slug)
    return part


def _repair_table(value):
    return (isinstance(value, dict) and type(value.get('version')) is int
            and value['version'] == 1 and isinstance(value.get('songs'), dict))


def repair_path(index, slug):
    """Resolve a logical songs.<slug> receipt without accepting paths from the registry."""
    if _repair_table(index):
        return TEXT_REPAIRS
    if index != {'version': 2, 'groups': list(REPAIR_GROUPS)} or type(index['version']) is not int:
        raise ValueError('unsupported text repair registry')
    if not re.fullmatch('[a-z0-9][a-z0-9-]*', slug):
        raise ValueError('invalid text repair slug')
    return next(path for group, path in zip(REPAIR_GROUPS, REPAIR_TABLES)
                if group[0] <= slug[0] <= group[-1])


def repair_songs(root, slug, registry_reader=read_json):
    index = registry_reader(Path(root) / TEXT_REPAIRS)
    path = repair_path(index, slug)
    table = index if path == TEXT_REPAIRS else registry_reader(Path(root) / path)
    if not _repair_table(table):
        raise ValueError(f'invalid text repair table: {path}')
    return table['songs']


def _text_repair_evidence(root, slug, registry_reader=read_json):
    try:
        evidence = repair_songs(root, slug, registry_reader)[slug]
    except (OSError, KeyError, TypeError) as exc:
        raise ValueError('text revision reviewed repair receipt missing') from exc
    return evidence


def _editorial_text_revision(part, reader, taxonomy, *, root, slug, registry_reader):
    """Validate a source review, never claim the model assessed corrected text.

    Hashes bind the receipt to actual text; they do not prove its review is true.
    The reviewer must check every retained feature against the corrected meaning.
    Unsupported features may only be reduced, and unresolved changes stay blocked.
    """
    revision = part.get('editorialTextRevision')
    fields = {'version', 'priorLines', 'originalInputHash', 'inputHash',
              'evidenceHash', 'baseFeaturesHash'}
    if (root is None or not slug or not isinstance(revision, dict)
            or set(revision) != fields or type(revision.get('version')) is not int
            or revision['version'] != 1):
        raise ValueError('text revision requires its repository and supported binding')
    for key in ('originalInputHash', 'inputHash', 'evidenceHash', 'baseFeaturesHash'):
        require_hash(revision[key], f'text revision {key}')
    evidence = _text_repair_evidence(root, slug, registry_reader)
    if not isinstance(evidence, dict) or digest(evidence) != revision['evidenceHash']:
        raise ValueError('text revision evidence changed; review required')
    review = evidence.get('reviewer')
    if (not isinstance(review, dict) or review.get('kind') != 'assistant-source-review'
            or not isinstance(review.get('reason'), str) or not review['reason'].strip()):
        raise ValueError('text revision needs an explicit assistant source-review disposition')
    prior, after, line_evidence = (evidence.get(key) for key in ('beforeLines', 'afterLines', 'lineEvidence'))
    line_ids = {row['ref'] for row in reader['SONG_SEQUENCE']}
    if (not isinstance(prior, dict) or not prior or not isinstance(after, dict)
            or not isinstance(line_evidence, dict) or set(prior) != set(after)
            or set(prior) != set(line_evidence) or not set(prior).issubset(line_ids)
            or revision['priorLines'] != prior):
        raise ValueError('text revision needs exact reviewed performed before/after lines')
    restored = copy.deepcopy(reader)
    for key in prior:
        if (not isinstance(prior[key], dict) or not isinstance(after[key], dict)
                or prior[key] == after[key] or reader['SONG_LINES'].get(key) != after[key]
                or not isinstance(line_evidence[key], str) or not line_evidence[key].strip()):
            raise ValueError('text revision changed line differs from its reviewed source evidence')
        restored['SONG_LINES'][key] = copy.deepcopy(prior[key])
    if (revision['originalInputHash'] != part.get('inputHash')
            or revision['inputHash'] != semantic_input_hash(reader, taxonomy)
            or revision['baseFeaturesHash'] != digest(part.get('features'))):
        raise ValueError('text revision current input or original feature binding is stale')
    if 'subjectTagRevision' in part:
        # The tag binding covers original text with reviewed tags; the text
        # binding covers the final reader. Tag witnesses use corrected source.
        _subject_tag_revision(part, restored, taxonomy, root=root, slug=slug,
                              evidence_reader=reader)
        from tag_taxonomy import apply_reviewed_subject_tags
        meta = copy.deepcopy(reader['SONG_META'])
        meta['subjectTags'] = copy.deepcopy(part['subjectTagRevision']['priorTags'])
        apply_reviewed_subject_tags(meta, slug, reader['SONG_LINES'], reader['SONG_SEQUENCE'], root=Path(root))
        if meta.get('subjectTags', []) != reader['SONG_META'].get('subjectTags', []):
            raise ValueError('text revision invalidates current tag evidence')
    elif semantic_input_hash(restored, taxonomy) != part.get('inputHash'):
        raise ValueError('text revision does not reconstruct the original assessed reader')
    expected = {(facet, row['id'], row.get('role')) for facet in ('themes', 'actions', 'subjects')
                for row in part.get('features', {}).get(facet, [])}
    dispositions = evidence.get('featureDispositions')
    if not isinstance(dispositions, list):
        raise ValueError('text revision feature dispositions missing')
    seen = set()
    for row in dispositions:
        if not isinstance(row, dict):
            raise ValueError('text revision feature disposition invalid')
        identity = (row.get('facet'), row.get('id'), row.get('role'))
        if (identity not in expected or identity in seen
                or set(row) - {'facet', 'id', 'role', 'factor', 'disposition', 'reason', 'sourceLineIds'}
                or row.get('facet') != 'subjects' and 'role' in row):
            raise ValueError('text revision must review every original feature exactly once')
        seen.add(identity)
        factor = _number(row.get('factor'), 'text revision reduction factor', 0, 1)
        ids = row.get('sourceLineIds')
        if (row.get('disposition') != ('retain' if factor == 1 else 'reduce')
                or not isinstance(row.get('reason'), str) or not row['reason'].strip()
                or not isinstance(ids, list) or not ids or len(set(ids)) != len(ids)
                or any(not isinstance(key, str) or key not in line_ids for key in ids)):
            raise ValueError('text revision feature needs its explicit source-bound disposition')
    if seen != expected:
        raise ValueError('text revision must review every original feature exactly once')
    if not expected and (not isinstance(evidence.get('emptyFeatureDisposition'), str)
                         or not evidence['emptyFeatureDisposition'].strip()):
        raise ValueError('text revision must explicitly review an empty semantic classification')
    return dispositions


def reviewed_editorial_text_revision(root, slug, reader, record):
    """Prepare only an amendment from a real stored assessment and repair receipt."""
    root = Path(root)
    policy, reviews, taxonomy = _configuration(root)
    queue_id = song_moves.queue_id(slug)
    if (not isinstance(record, dict) or record.get('slug') != slug
            or record != reviews['profiles'].get(queue_id)):
        raise ValueError('text revision must retain the stored assessment record')
    part = copy.deepcopy(record.get('semantic'))
    if not isinstance(part, dict):
        raise ValueError('text revision requires the original semantic assessment')
    reader = _qualified_reader(root, slug, reader, part, policy)
    evidence = _text_repair_evidence(root, slug)
    revision = {'version': 1, 'priorLines': copy.deepcopy(evidence.get('beforeLines')),
                'originalInputHash': part.get('inputHash'),
                'inputHash': semantic_input_hash(reader, taxonomy),
                'baseFeaturesHash': digest(part.get('features')), 'evidenceHash': digest(evidence)}
    part['editorialTextRevision'] = revision
    _qualified(part, 'semantic', reader, policy)
    _semantic(part, reader, taxonomy, root=root, slug=slug)
    return revision


def _semantic(part, reader, taxonomy, *, root=None, slug=None, registry_reader=read_json):
    text_dispositions = []
    if 'editorialTextRevision' in part:
        text_dispositions = _editorial_text_revision(part, reader, taxonomy, root=root, slug=slug,
                                                    registry_reader=registry_reader)
    elif 'subjectTagRevision' in part:
        _subject_tag_revision(part, reader, taxonomy, root=root, slug=slug)
    elif part.get('inputHash') != semantic_input_hash(reader, taxonomy):
        raise ValueError('semantic profile stale; reassess current reader')
    if part.get('assessment') != 'reviewed' or part.get('outcome') not in {'known', 'unknown'}:
        raise ValueError('semantic assessment is not completed and reviewed')
    method = part.get('method', {})
    if not method.get('id') or not method.get('version'):
        raise ValueError('semantic assessment method missing')
    line_ids = {row['ref'] for row in reader['SONG_SEQUENCE']}
    count = sum(bool(reader['SONG_LINES'][key].get('source', '').strip()) for key in line_ids)
    _review(part.get('review'), expected_lines=count)
    allowed = {row['id']: row.get('facet') for row in taxonomy.get('concepts', [])}
    entities = taxonomy.get('entities', [])
    allowed_entities = set(entities) if isinstance(entities, dict) else {row['id'] for row in entities}
    features = part.get('features', {})
    result = {'status': 'accepted'}
    for facet, key in [('theme', 'themes'), ('action', 'actions'), ('entity', 'subjects')]:
        rows = features.get(key)
        if not isinstance(rows, list):
            raise ValueError(f'semantic {key} must be an array')
        seen = set(); output = []
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('id'), str):
                raise ValueError(f'invalid semantic {key} entry')
            concept = row['id']
            if facet == 'entity':
                if concept not in allowed_entities or row.get('role') not in {'worship_focus', 'narrative_subject'}:
                    raise ValueError('semantic subject identity or role unknown')
                identity = (concept, row['role'])
            else:
                if allowed.get(concept) != facet:
                    raise ValueError('semantic concept outside its taxonomy facet')
                identity = concept
            if identity in seen:
                raise ValueError('duplicate semantic feature')
            seen.add(identity)
            weight = _number(row.get('weight'), 'semantic weight', 0, 1)
            output.append({'id': concept, **({'role': row['role']} if facet == 'entity' else {}), 'weight': weight})
        if sum(row['weight'] for row in output) > 1.000000001:
            raise ValueError('semantic facet mass exceeds one')
        result[key] = output
    present = any(result[key] for key in ('themes', 'actions', 'subjects'))
    if (part['outcome'] == 'known') != present:
        raise ValueError('semantic outcome contradicts accepted features')
    if not present and not str(part.get('reason', '')).strip():
        raise ValueError('semantic unknown needs an assessment reason')
    _apply_editorial_reductions(part, result, line_ids)
    for disposition in text_dispositions:
        rows = result[disposition['facet']]
        for row in list(rows):
            if (row['id'], row.get('role')) == (disposition['id'], disposition.get('role')):
                if disposition['factor'] == 0:
                    rows.remove(row)
                else:
                    row['weight'] *= disposition['factor']
    return result


def _apply_editorial_reductions(part, result, line_ids):
    """Apply separately reviewed reductions without changing model evidence."""
    if not any(key in part for key in ('editorialReview', 'editorialAdjustments')):
        return
    review, adjustments = part.get('editorialReview'), part.get('editorialAdjustments')
    if (not isinstance(review, dict) or review.get('kind') != 'independent-assistant'
            or review.get('inputHash') != part['inputHash']
            or review.get('baseFeaturesHash') != digest(part['features'])):
        raise ValueError('editorial review source or base feature binding invalid; review required')
    require_hash(review.get('evidenceHash'), 'editorial evidence hash')
    if not isinstance(adjustments, list):
        raise ValueError('editorial adjustments must be an array paired with review')
    seen = set()
    for adjustment in adjustments:
        if not isinstance(adjustment, dict):
            raise ValueError('editorial adjustment must be an object')
        facet, identity, role = adjustment.get('facet'), adjustment.get('id'), adjustment.get('role')
        if (facet not in {'themes', 'actions', 'subjects'} or not isinstance(identity, str)
                or set(adjustment) - {'facet', 'id', 'role', 'factor', 'reason', 'sourceLineIds'}
                or facet != 'subjects' and 'role' in adjustment):
            raise ValueError('editorial feature target invalid')
        target = (facet, identity, role)
        if target in seen:
            raise ValueError('duplicate editorial adjustment')
        seen.add(target)
        matching = [row for row in result[facet] if row['id'] == identity and row.get('role') == role]
        if len(matching) != 1:
            raise ValueError('editorial adjustment must target an existing feature and exact role')
        reason, evidence_lines = adjustment.get('reason'), adjustment.get('sourceLineIds')
        if (not isinstance(reason, str) or not reason.strip() or not isinstance(evidence_lines, list)
                or not evidence_lines or any(not isinstance(key, str) or key not in line_ids for key in evidence_lines)
                or len(set(evidence_lines)) != len(evidence_lines)):
            raise ValueError('editorial adjustment requires a reason and current performed source line IDs')
        factor = _number(adjustment.get('factor'), 'editorial reduction factor', 0, 1)
        row = matching[0]
        if factor == 0:
            result[facet].remove(row)
        else:
            row['weight'] *= factor


def _audio(part, media_hash):
    if part.get('mediaSha256') != media_hash or part.get('inputHash') != audio_input_hash(media_hash):
        raise ValueError('audio profile stale; reassess retained listener bytes')
    require_hash(part.get('methodFingerprint'), 'audio method fingerprint')
    assessment, outcome = part.get('assessment'), part.get('outcome')
    if assessment not in {'measured', 'reviewed'} or outcome not in {'known', 'unknown', 'unmetered'}:
        raise ValueError('audio assessment is incomplete')
    if assessment == 'reviewed':
        _review(part.get('review'))
    elif outcome != 'known':
        raise ValueError('unknown audio requires reviewed disposition')
    result = {'status': 'accepted'}
    if outcome == 'known':
        physical = part.get('physical')
        if not isinstance(physical, dict) or not isinstance(physical.get('whole'), dict):
            raise ValueError('audio known outcome lacks measured physical features')
        whole = {}
        for key in ('integratedLufs', 'truePeakDbfs', 'rmsDbfs', 'centroidHz'):
            whole[key] = _number(physical['whole'].get(key), f'audio {key}',
                                 minimum=0 if key == 'centroidHz' else -200,
                                 maximum=200000 if key == 'centroidHz' else 30, nullable=True)
        if not any(value is not None for value in whole.values()):
            raise ValueError('audio known outcome has no physical measurement')
        windows = {}
        for key, row in physical.get('profiles', {}).items():
            if key not in {'beginning', 'body', 'end'} or not isinstance(row, dict):
                raise ValueError('audio physical window invalid')
            clean = {name: _number(row.get(name), f'audio {name}', 0) for name in ('startSeconds', 'endSeconds')}
            if clean['endSeconds'] <= clean['startSeconds']:
                raise ValueError('audio window interval invalid')
            for name in ('rmsDbfs', 'centroidHz'):
                clean[name] = _number(row.get(name), f'audio {name}', 0 if name == 'centroidHz' else -200,
                                      200000 if name == 'centroidHz' else 30, nullable=True)
            windows[key] = clean
        result['physical'] = {'whole': whole, 'profiles': windows}
    elif part.get('physical'):
        raise ValueError('unknown audio outcome cannot carry claimed physical features')
    return result



def semantic_text_bytes(reader):
    ids = list(dict.fromkeys(row['ref'] for row in reader['SONG_SEQUENCE']))
    return len(json.dumps({key: {field: meaning(field, reader['SONG_LINES'][key].get(field))
        for field in ('source', 'roman', 'sourceLanguage', 'english', 'words', 'grammarNote')} for key in ids},
                          ensure_ascii=False, separators=(',', ':')).encode())


def _language_case(rule, languages, key, slug):
    """Outside the general language domain, require a whole-input source review.

    Store cases inline so retag and release snapshots carry the same evidence.
    To qualify another mixed reader, review its complete cached assessment, then
    add one languageSupplements[inputHash] entry like the Prakrit example. Use
    the ordered language vector, raw recordHash and digest of the stamped summary.
    A changed input needs a new case, even when just one language is unfamiliar.
    """
    cases = rule.get('languageSupplements', {})
    require_hash(key, 'qualification language input')
    case = cases.get(key) if isinstance(cases, dict) else None
    if (not isinstance(case, dict) or not case.get('slug')
            or (slug is not None and case['slug'] != slug)
            or case.get('languages') != languages):
        raise ValueError('qualification language outside supported domain')
    review = case.get('review')
    if (not isinstance(review, dict) or review.get('kind') != 'assistant-source-review'
            or review.get('verdict') != 'accept-exact-input'
            or not isinstance(review.get('reason'), str) or not review['reason'].strip()):
        raise ValueError('qualification language case lacks an accepted source review')
    for field in ('recordHash', 'summaryHash'):
        require_hash(case.get(field), 'qualification language ' + field)
    return case


def _qualified(part, kind, reader, qualification, *, slug=None, taxonomy=None, preflight=False):
    """A targeted preflight permits cache reuse only. Adoption binds the complete summary."""
    targeted = _method_domain(part, kind, reader, qualification)
    if targeted:
        rule = qualification['methods'][kind]
        actual = semantic_input_hash(reader, taxonomy) if taxonomy is not None else None
        revision = part.get('editorialTextRevision')
        if revision is not None and not preflight:
            # A language exception stays bound to the exact original assessment.
            # A separate review must bind both the new input and its full receipt.
            key = part.get('inputHash')
            case = _language_case(rule, reader['SONG_META']['languages'], key, slug)
            approval = case.get('textReview')
            if (not isinstance(revision, dict) or not isinstance(approval, dict)
                    or revision.get('originalInputHash') != key
                    or not isinstance(approval.get('reason'), str) or not approval['reason'].strip()
                    or (actual is not None and actual != revision.get('inputHash'))):
                raise ValueError('qualification language text review required for this input')
            for field in ('inputHash', 'evidenceHash'):
                require_hash(approval.get(field), 'qualification language text ' + field)
                if revision.get(field) != approval[field]:
                    raise ValueError('qualification language text review differs from amendment')
            part = {k: v for k, v in part.items() if k != 'editorialTextRevision'}
        else:
            key = actual if actual is not None else part.get('inputHash')
            case = _language_case(rule, reader['SONG_META']['languages'], key, slug)
        review = part.get('review', {})
        if not preflight and (part.get('inputHash') != key or review.get('kind') != 'independent-model'
                              or review.get('recordHash') != case['recordHash']
                              or digest(part) != case['summaryHash']):
            raise ValueError('qualification language assessment differs from reviewed evidence')
    return targeted


def _method_domain(part, kind, reader, qualification):
    """Check all non-language limits. True means an additional language review is required."""
    if not isinstance(qualification, dict):
        raise ValueError('qualification policy missing')
    if part.get('qualificationVersion') != qualification.get('qualificationVersion'):
        raise ValueError('qualification version differs')
    rule = qualification.get('methods', {}).get(kind)
    if not isinstance(rule, dict) or rule.get('qualified') is not True or not rule.get('evidenceRevision'):
        raise ValueError('qualification method has no accepted evidence revision')
    if part.get('evidenceRevision') != rule['evidenceRevision']:
        raise ValueError('qualification evidence revision differs')
    review = part.get('review', {})
    languages = reader['SONG_META'].get('languages', []) if kind == 'semantic' else []
    targeted = kind == 'semantic' and not set(languages).issubset(rule.get('languages', []))
    if (not targeted and part.get('assessment') == 'reviewed' and part.get('outcome') in {'unknown', 'unmetered'}
            and review.get('kind') in qualification.get('fallbackKinds', [])):
        _review(review)
        return
    method = part.get('method', {})
    if any(method.get(key) != rule.get(key) for key in ('id', 'version')):
        raise ValueError('qualification method differs')
    if kind == 'semantic':
        if method.get('fingerprint') != rule.get('fingerprint'):
            raise ValueError('qualification semantic recipe differs')
        if method.get('model') != rule.get('model'):
            raise ValueError('qualification model differs')
        projection_fields = ('projectionVersion', 'projectionFingerprint')
        if any(key in side for side in (method, rule) for key in projection_fields):
            version = method.get('projectionVersion')
            if (type(version) is not int or version < 1 or type(rule.get('projectionVersion')) is not int or
                    any(not rule.get(key) or method.get(key) != rule[key] for key in projection_fields)):
                raise ValueError('qualification semantic projection contract differs')
            require_hash(method.get('projectionFingerprint'), 'qualification semantic projection fingerprint')
        if not languages:
            raise ValueError('qualification language outside supported domain')
        if len({row['ref'] for row in reader['SONG_SEQUENCE']}) > rule.get('maxLines', 0):
            raise ValueError('qualification line count outside supported domain')
        if semantic_text_bytes(reader) > rule.get('maxTextBytes', 0):
            raise ValueError('qualification text size outside supported domain')
        for field in ('sourceStatus', 'translationStatus'):
            if field in rule and reader['SONG_META'].get(field) not in rule[field]:
                raise ValueError('qualification reviewed-text status outside supported domain')
        return targeted
    else:
        if rule.get('fingerprint'):
            if method.get('fingerprint') != rule['fingerprint']:
                raise ValueError('qualification audio method signature differs')
        elif part.get('methodFingerprint') not in rule.get('recipeFingerprints', []):
            raise ValueError('qualification audio recipe differs')
        domain = part.get('domain', {})
        if domain.get('codec') not in rule.get('codecs', []) or domain.get('sampleRate') not in rule.get('sampleRates', []):
            raise ValueError('qualification audio codec or sample rate outside supported domain')
        _number(domain.get('channels'), 'qualification channels', 1, rule.get('maxChannels', 0))
        if 'channels' in rule and domain.get('channels') not in rule['channels']:
            raise ValueError('qualification channels outside supported domain')
        _number(domain.get('durationSeconds'), 'qualification duration',
                rule.get('minDurationSeconds', 0.001), rule.get('maxDurationSeconds', 0))


def _before_repeat_review(record, reader, taxonomy):
    """Restore one undercounted occurrence for the original assessment only.

    The reviewer checked all retained features against the extra performances.
    The binding covers that disposition, the complete prior record (including
    audio), today's semantic input and the measured interval. Neither a changed
    line nor another occurrence can be reversed here.
    """
    review = record['repeatReview']
    fields = {'position', 'ref', 'priorCount', 'starts', 'reason', 'reviewHash'}
    if not isinstance(review, dict) or set(review) != fields:
        raise ValueError('repeat review requires exact occurrence evidence')
    i, prior, starts = review['position'], review['priorCount'], review['starts']
    seq, times = reader['SONG_SEQUENCE'], reader['SONG_TIMINGS']
    if (type(i) is not int or not 0 <= i < len(seq) or len(seq) != len(times)
            or seq[i]['ref'] != review['ref'] or not reader['SONG_LINES'][review['ref']]['source'].strip()
            or not isinstance(starts, list) or type(prior) is not int or not 0 < prior < len(starts)
            or type(seq[i]['repeats']) is not int or seq[i]['repeats'] != len(starts)
            or not isinstance(review['reason'], str) or not review['reason'].strip()):
        raise ValueError('repeat review needs a single increased count and its reason')
    cue = _number(times[i]['start'], 'repeat cue', 0)
    duration = _number(record['audio']['domain']['durationSeconds'], 'recording duration', 0)
    end = _number(times[i]['end'], 'repeat end', cue, duration)
    if ((i > 0 and times[i - 1]['end'] > cue)
            or (i + 1 < len(times) and times[i + 1]['start'] < end)):
        raise ValueError('repeat interval overlaps another occurrence')
    for start in starts:
        _number(start, 'repeat onset', cue, end)
    if (starts[0] - cue > .050001 or starts[-1] >= end
            or any(a >= b for a, b in zip(starts, starts[1:]))):
        raise ValueError('repeat starts must follow the cue in performance order')
    evidence = {k: v for k, v in review.items() if k != 'reviewHash'}
    original = {k: v for k, v in record.items() if k != 'repeatReview'}
    if review['reviewHash'] != digest([evidence, original, semantic_input_hash(reader, taxonomy), times[i]]):
        raise ValueError('repeat evidence, reader or assessment changed; review required')
    restored = seq.copy()
    restored[i] = dict(seq[i], repeats=prior)
    return dict(reader, SONG_SEQUENCE=restored)


def project_song_profile(queue_id, slug, reader, taxonomy, media_hash, record, *, required, qualification=None,
                         root=None, registry_reader=read_json):
    """Reject incomplete new intake; unavailable legacy dimensions remain neutral."""
    if record and record.get('slug') != slug:
        raise ValueError(f'{slug}: profile belongs to another song')
    if record and 'repeatReview' in record:
        # A stale review always blocks, even for a legacy profile.
        if queue_id != song_moves.queue_id(slug):
            raise ValueError('repeat review belongs to another song')
        try:
            # An exact-input language exception cannot transfer to a different count.
            _qualified_reader(root, slug, reader, record['semantic'], qualification,
                              taxonomy=taxonomy, registry_reader=registry_reader)
            reader = _before_repeat_review(record, reader, taxonomy)
        except (KeyError, TypeError, AttributeError) as exc:
            raise ValueError(f'{slug}: incomplete repeat evidence') from exc
        required = True
    output = {}
    for key in ('semantic', 'audio'):
        try:
            part = record.get(key) if isinstance(record, dict) else None
            if not isinstance(part, dict):
                raise ValueError(f'{key} profile missing')
            if key == 'semantic':
                assessed = _qualified_reader(root, slug, reader, part, qualification,
                                             taxonomy=taxonomy, registry_reader=registry_reader)
                output[key] = _semantic(part, assessed, taxonomy, root=root, slug=slug,
                                        registry_reader=registry_reader)
            else:
                _qualified(part, key, reader, qualification, slug=slug, taxonomy=taxonomy)
                output[key] = _audio(part, media_hash)
        except (ValueError, KeyError, TypeError) as exc:
            if required:
                raise ValueError(f'{slug}: {key} profile publication blocked: {exc}') from exc
            output[key] = {'status': 'unavailable'}
    return output


def _configuration(root):
    root = Path(root)
    return _once('configuration', [root / path for path in (POLICY, REVIEWS, TAXONOMY)], lambda: _read_configuration(root))


def _read_configuration(root):
    policy, reviews, taxonomy = (read_json(root / path) for path in (POLICY, REVIEWS, TAXONOMY))
    if (policy.get('schemaVersion') != 1 or not isinstance(policy.get('legacySongs'), dict)
            or reviews.get('schemaVersion') != 1 or not isinstance(reviews.get('profiles'), dict)
            or taxonomy.get('schemaVersion') != 1):
        raise ValueError('shuffle profile configuration schema invalid')
    for queue_id, slug in policy['legacySongs'].items():
        if (not isinstance(slug, str) or Path(slug).name != slug
                or song_moves.queue_id(slug) != queue_id):
            raise ValueError('legacy policy song identity invalid')
    return policy, reviews, taxonomy


def recording_sha256(root, slug, reader):
    """Resolve the actual first listener source, never title/duration equivalence."""
    from urllib.parse import urlparse
    sources = reader.get('SONG_META', {}).get('audioSources', [])
    if not sources or not isinstance(sources[0], dict):
        raise ValueError(f'{slug}: listener source missing')
    src = sources[0].get('src', '')
    parsed = urlparse(src)
    if not parsed.scheme and not parsed.netloc:
        if Path(src).name != src or not src.startswith('audio.'):
            raise ValueError(f'{slug}: invalid local listener path')
        return file_hash(root / 'songs' / slug / src)
    manifest_path = root / 'data/media.json'
    manifest = read_json(manifest_path) if manifest_path.is_file() else {}
    matching = [row for row in manifest.get('songs', {}).get(slug, []) if row.get('src') == src]
    if len(matching) != 1:
        raise ValueError(f'{slug}: listener source lacks one exact media-manifest identity')
    fingerprint = matching[0].get('sha256'); require_hash(fingerprint, 'listener media hash')
    if 'masterSha256' in matching[0]:
        import playback_levels
        fingerprint = playback_levels.master_digest(matching[0], read_json(root / playback_levels.MANIFEST))
    local = root / 'songs' / slug / ('audio' + Path(parsed.path).suffix)
    if local.is_file() and file_hash(local) != fingerprint:
        raise ValueError(f'{slug}: local listener bytes differ from published media identity')
    return fingerprint


def require_song_profile(root, slug, reader):
    root = Path(root)
    if not enabled(root):
        return None
    policy, reviews, taxonomy = _configuration(root)
    queue_id = song_moves.queue_id(slug)
    required = policy['legacySongs'].get(queue_id) != slug
    try:
        media_hash = recording_sha256(root, slug, reader)
    except (ValueError, OSError):
        if required: raise
        media_hash = None
    return project_song_profile(queue_id, slug, reader, taxonomy, media_hash,
                                reviews['profiles'].get(queue_id, {}), required=required, qualification=policy, root=root)


def parse_javascript_sources(sources):
    """Parse the exact supplied bytes once, with the real JS reader consumer."""
    program = """const fs=require('fs'),vm=require('vm');const input=JSON.parse(fs.readFileSync(0,'utf8'));let out={};for(const [name,source] of Object.entries(input)){let ctx={window:{}};vm.runInNewContext(source,ctx,{filename:name,timeout:1000});out[name]=ctx.window;}process.stdout.write(JSON.stringify(out));"""
    result = subprocess.run(['node', '-e', program], input=json.dumps(sources),
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def load_catalogue(root):
    path = Path(root) / 'data/songs.js'
    return parse_javascript_sources({'catalogue': path.read_text()})['catalogue']


def build_public_profiles(root, catalogue):
    root = Path(root)
    if not enabled(root): return None
    policy, reviews, taxonomy = _configuration(root)
    ids = [row['queueId'] for row in catalogue]
    slugs = [row['slug'] for row in catalogue]
    if len(set(ids)) != len(ids) or len(set(slugs)) != len(slugs):
        raise ValueError('duplicate catalogue profile identity')
    if any(song_moves.queue_id(row['slug']) != row['queueId'] for row in catalogue):
        raise ValueError('catalogue profile identity differs from song')
    actual_slugs = {path.parent.name for path in (root / 'songs').glob('*/data.js')}
    if set(slugs) != actual_slugs:
        raise ValueError('catalogue profile population differs from published readers')
    # Retained reviews for withdrawn songs are allowed but never projected.
    raw = {slug: (root / 'songs' / slug / 'data.js').read_bytes() for slug in slugs}
    readers = parse_javascript_sources({slug: value.decode('utf-8') for slug, value in raw.items()})
    # A build validates every song against one immutable snapshot. Keep this
    # cache local so that a subsequent build always checks the current file.
    registry_reader = cache(read_json)
    if (root / TEXT_REPAIRS).is_file():
        index = registry_reader(root / TEXT_REPAIRS)
        if not _repair_table(index):
            for group, path in zip(REPAIR_GROUPS, REPAIR_TABLES):
                songs = repair_songs(root, group[0], registry_reader)
                if any(repair_path(index, slug) != path for slug in songs):
                    raise ValueError(f'text repair in wrong group: {path}')
    projected, dependencies = {}, {}
    for row in catalogue:
        slug, queue_id = row['slug'], row['queueId']; reader = readers[slug]
        required = policy['legacySongs'].get(queue_id) != slug
        try:
            media_hash = recording_sha256(root, slug, reader)
        except (ValueError, OSError):
            if required: raise
            media_hash = None
        projected[queue_id] = project_song_profile(queue_id, slug, reader, taxonomy, media_hash,
            reviews['profiles'].get(queue_id, {}), required=required, qualification=policy, root=root,
            registry_reader=registry_reader)
        dependencies[queue_id] = {'slug': slug, 'readerSha256': hashlib.sha256(raw[slug]).hexdigest(),
                                  'mediaSha256': media_hash}
    document = {'schemaVersion': 1, 'taxonomyVersion': taxonomy.get('vocabularyVersion'), 'profiles': projected}
    document['revision'] = digest({'projection': document, 'dependencies': dependencies})
    return document


def public_javascript(document):
    return 'window.BHAKTI_SHUFFLE_PROFILES = ' + json.dumps(document, ensure_ascii=False, separators=(',', ':'), allow_nan=False) + ';\n'


def validate_public_profiles(root, *, required=True):
    root = Path(root)
    if not enabled(root):
        if required: raise ValueError('shuffle profile policy required')
        return None
    loaded = load_catalogue(root)
    expected = build_public_profiles(root, loaded.get('BHAKTI_SONGS', []))
    public_path = root / PUBLIC
    if not public_path.is_file(): raise ValueError('shuffle profile public projection missing')
    actual = parse_javascript_sources({'profiles': public_path.read_text()})['profiles'].get('BHAKTI_SHUFFLE_PROFILES')
    if actual != expected or loaded.get('BHAKTI_SHUFFLE_REVISION') != expected['revision']:
        raise ValueError('shuffle profile snapshot or catalogue revision stale; regenerate paired catalogue/profiles')
    return expected


def publish_catalogue(root, catalogue):
    """Prepare both strings first. Assembly rejects any interrupted paired write."""
    root = Path(root)
    document = build_public_profiles(root, catalogue)
    text = 'window.BHAKTI_SONGS = ' + json.dumps(catalogue, ensure_ascii=False, indent=2) + ';\n'
    if document is not None:
        text += 'window.BHAKTI_SHUFFLE_REVISION = ' + json.dumps(document['revision']) + ';\n'
        atomic_text(root / PUBLIC, public_javascript(document))
    atomic_text(root / 'data/songs.js', text)
    if (root / 'assets/shuffle-edition.js').is_file():
        from build_shuffle_editions import build
        build(root)
    return document


def stamp_qualification(part, kind, policy):
    """Attach an approved policy identity; callers still validate its domain."""
    part = copy.deepcopy(part)
    part['qualificationVersion'] = policy.get('qualificationVersion')
    part['evidenceRevision'] = policy.get('methods', {}).get(kind, {}).get('evidenceRevision')
    return part


def store_reviewed_profile(root, slug, reader, media_hash, record):
    """Merge one validated summary without losing another song worker's result."""
    from bhakti_boundary_timebase import boundary_transaction
    root = Path(root)
    with boundary_transaction(root / 'data'):
        policy, reviews, taxonomy = _configuration(root)
        queue_id = song_moves.queue_id(slug)
        record = copy.deepcopy(record)
        previous = reviews['profiles'].get(queue_id, {})
        incoming, existing = record.get('semantic'), previous.get('semantic')
        editorial_fields = ('editorialReview', 'editorialAdjustments')
        if (previous.get('slug') == slug and isinstance(incoming, dict) and isinstance(existing, dict)
                and incoming.get('inputHash') == existing.get('inputHash')
                and not any(key in incoming for key in editorial_fields)):
            for key in editorial_fields:
                if key in existing:
                    incoming[key] = copy.deepcopy(existing[key])
        project_song_profile(queue_id, slug, reader, taxonomy, media_hash, record,
                             required=True, qualification=policy, root=root)
        reviews['profiles'][queue_id] = record
        atomic_text(root / REVIEWS, json.dumps(reviews, ensure_ascii=False, indent=2, allow_nan=False) + '\n')


def anticipated_semantic(policy, model):
    """Bind a preflight to the recipe that will actually run."""
    import bhakti_shuffle_semantics as semantics
    return stamp_qualification({'assessment': 'reviewed', 'outcome': 'known', 'method': {
        'id': 'source-grounded-semantic-review', 'version': semantics.METHOD_VERSION,
        'model': model, 'fingerprint': semantics.semantic_method_fingerprint(model),
        'projectionVersion': semantics.PROJECTION_VERSION,
        'projectionFingerprint': semantics.projection_fingerprint()}}, 'semantic', policy)


def assess_song_profiles(root, slug, reader, audio_path, options, snapshot):
    """Run only the new assessment stages; caller provides a frozen input snapshot.

    The intake coordinator already owns provider spending/deadline/concurrency.
    This function is deliberately absent from all generation-only code paths.
    """
    from bhakti_boundary_timebase import boundary_transaction, require_boundary_snapshot
    import bhakti_shuffle_audio as audio
    import bhakti_shuffle_semantics as semantics
    root = Path(root); song_dir = root / 'songs' / slug
    policy, _, taxonomy = _configuration(root)
    model = options.model
    anticipated = anticipated_semantic(policy, model)
    cached_only = _qualified(anticipated, 'semantic', reader, policy, slug=slug,
                             taxonomy=taxonomy, preflight=True)
    cache = song_dir / '.transcription/pipeline/shuffle'
    media_hash = file_hash(Path(audio_path))
    audio_receipt = audio.analyze_audio(Path(audio_path), expected_sha256=media_hash, cache_path=cache / 'audio.json')
    audio_part = stamp_qualification(audio.audio_summary(audio_receipt), 'audio', policy)
    _qualified(audio_part, 'audio', reader, policy)
    semantic_options = semantics.SemanticOptions(model=model, allow_paid=not cached_only,
        timeout=getattr(options, 'timeout', 300), deadline_at=getattr(options, 'unit_deadline_at', None))
    semantic_record = semantics.assess_semantics(reader, taxonomy, options=semantic_options, cache_dir=cache / 'semantic')
    semantic_part = stamp_qualification(semantics.semantic_summary(reader, taxonomy, semantic_record), 'semantic', policy)
    record = {'slug': slug, 'semantic': semantic_part, 'audio': audio_part}
    with boundary_transaction(song_dir):
        require_boundary_snapshot(song_dir, snapshot)
        if file_hash(Path(audio_path)) != media_hash:
            raise ValueError('shuffle assessment recording changed before adoption')
        store_reviewed_profile(root, slug, reader, media_hash, record)
    return record
