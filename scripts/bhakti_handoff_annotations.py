"""Source-bound language review for the private authoring handoff only.

Raw audit, timing, glosses, source words, and performance order stay immutable.
The annotation is independent editorial metadata, never provider evidence.
"""
import copy
import hashlib
import json
from pathlib import Path

import bhakti_model_routes as routes

PACKETS = ('source.json', 'intake-job.json', 'pipeline/02-transcript-audit.json',
           'pipeline/03-timing.json', 'pipeline/04-glosses.json')
REVIEW = 'handoff-language-review.json'
LANGUAGES = {'hi', 'mr', 'pa', 'bra', 'kn', 'sa', 'te', 'ta', 'or', 'gu', 'awa', 'bn', 'raj', 'ur', 'mai'}


def handoff_input_paths(song_dir):
    private = Path(song_dir) / '.transcription'
    paths = {name: private / name for name in PACKETS}
    if (private / REVIEW).exists():
        paths[REVIEW] = private / REVIEW
    return paths


def _validated(song_dir, audit, declaration):
    path = Path(song_dir) / '.transcription/pipeline/02-transcript-audit.json'
    raw = path.read_bytes()
    if json.loads(raw) != audit:
        raise ValueError('Language handoff requires the exact canonical audit')
    if (not isinstance(declaration, dict) or set(declaration) != {'version', 'audit_sha256', 'corrections'}
            or type(declaration['version']) is not int or declaration['version'] != 1
            or declaration['audit_sha256'] != hashlib.sha256(raw).hexdigest()
            or not isinstance(declaration['corrections'], list) or not declaration['corrections']):
        raise ValueError('Language handoff review differs from exact audited source')
    result = copy.deepcopy(audit)
    rows = {row['id']: row for row in result['packet']['verified_lines']}
    seen = set()
    for correction in declaration['corrections']:
        if not isinstance(correction, dict) or set(correction) != {'line_id', 'before', 'language', 'reason', 'reviewer'}:
            raise ValueError('Language handoff permits only explicit language metadata')
        key = correction['line_id']
        if not isinstance(key, str) or key not in rows or key in seen:
            raise ValueError('Language handoff has unknown or repeated line')
        seen.add(key); row = rows[key]
        if (correction['before'] != {field: row.get(field) for field in ('language', 'sourceLanguage')}
                or not isinstance(correction['language'], str) or correction['language'] not in LANGUAGES
                or row.get('kind') == 'instrumental'
                or any(not isinstance(correction[field], str) or not correction[field].strip() for field in ('reason', 'reviewer'))):
            raise ValueError('Language handoff has stale fields or unsupported classification')
        row.update(language=correction['language'], sourceLanguage=correction['language'])
    return result


def project_audit(song_dir, audit):
    path = Path(song_dir) / '.transcription' / REVIEW
    return _validated(song_dir, audit, json.loads(path.read_text())) if path.exists() else copy.deepcopy(audit)


def review_language(song_dir, line_id, language, reason, reviewer='Codex'):
    """Record an explicit language-only decision; callers own the run lock."""
    private = Path(song_dir) / '.transcription'
    raw = (private / 'pipeline/02-transcript-audit.json').read_bytes()
    audit = json.loads(raw)
    row = next((row for row in audit['packet']['verified_lines'] if row['id'] == line_id), None)
    if row is None:
        raise ValueError('Language review line is absent from audited source')
    path = private / REVIEW
    declaration = json.loads(path.read_text()) if path.exists() else {
        'version': 1, 'audit_sha256': hashlib.sha256(raw).hexdigest(), 'corrections': []}
    if path.exists():
        _validated(song_dir, audit, declaration)
    correction = {'line_id': line_id, 'before': {field: row.get(field) for field in ('language', 'sourceLanguage')},
                  'language': language, 'reason': reason, 'reviewer': reviewer}
    updated = {**declaration, 'corrections': [r for r in declaration['corrections'] if r['line_id'] != line_id] + [correction]}
    _validated(song_dir, audit, updated)
    if updated != declaration:
        if path.exists():
            history = private / 'handoff-language-review-history' / (hashlib.sha256(path.read_bytes()).hexdigest() + '.json')
            if not history.exists():
                routes.atomic_json(history, declaration)
        routes.atomic_json(path, updated)
    return updated
