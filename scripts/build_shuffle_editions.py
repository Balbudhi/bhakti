#!/usr/bin/env python3
"""Freeze shared Smart Shuffle inputs so seed links outlive catalogue changes.

Archives and registry entries are append-only. The small current manifest is a
mutable pointer. Build explicitly after catalogue publication; check at release.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
from pathlib import Path
import re
import tempfile

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = 'data/shuffle-editions.json'
MANIFEST = 'assets/shuffle-edition.js'
ARCHIVES = 'assets/shuffle-editions'
MARKER = '\n;window.BHAKTI_SHUFFLE_ARCHIVE = '


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(',', ':'), allow_nan=False)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def assignment(path, name):
    text = path.read_text()
    prefix = 'window.' + name + ' = '
    if not text.startswith(prefix):
        raise ValueError(f'invalid {name} assignment')
    return json.JSONDecoder().raw_decode(text[len(prefix):])[0]


def identities(numbers, queue_ids):
    if (not isinstance(numbers, list) or not numbers or len(numbers) > 4096
            or any(type(n) is not int or not 0 <= n <= 0xffffffff for n in numbers)
            or len(set(numbers)) != len(numbers)):
        raise ValueError('invalid shuffle edition numbers')
    if (not isinstance(queue_ids, list) or len(queue_ids) != len(numbers)
            or any(not isinstance(q, str) or not re.fullmatch('[0-9a-f]{8}', q) for q in queue_ids)
            or len(set(queue_ids)) != len(queue_ids)):
        raise ValueError('invalid shuffle edition identities')


def input_digest(engine, numbers, queue_ids, profiles):
    identities(numbers, queue_ids)
    if not isinstance(profiles, dict) or set(profiles) != set(queue_ids):
        raise ValueError('shuffle edition profiles must match catalogue identities')
    # Length framing avoids treating an engine suffix as JSON input bytes.
    return digest(len(engine).to_bytes(8, 'big') + engine + canonical(
        {'numbers': numbers, 'queueIds': queue_ids, 'profiles': profiles}).encode())


def inputs(root):
    songs = assignment(root / 'data/songs.js', 'BHAKTI_SONGS')
    bundle = assignment(root / 'data/shuffle-profiles.js', 'BHAKTI_SHUFFLE_PROFILES')
    if not isinstance(songs, list) or not all(isinstance(s, dict) for s in songs):
        raise ValueError('invalid shuffle catalogue')
    if bundle.get('schemaVersion') != 1 or bundle.get('taxonomyVersion') != 1:
        raise ValueError('unsupported shuffle profiles')
    numbers = [s.get('queueNumber') for s in songs]
    queue_ids = [s.get('queueId') for s in songs]
    profiles = bundle.get('profiles')
    engine = (root / 'assets/shuffle.js').read_bytes()
    fingerprint = input_digest(engine, numbers, queue_ids, profiles)
    return engine, numbers, queue_ids, profiles, fingerprint


def archive_bytes(engine, identifier, numbers, queue_ids, profiles):
    return engine + MARKER.encode() + canonical({'id': identifier, 'numbers': numbers,
        'queueIds': queue_ids, 'profiles': profiles}).encode() + b';\n'


def registry(root):
    path = root / REGISTRY
    if not path.exists():
        if (root / MANIFEST).exists() or list((root / ARCHIVES).glob('*.js')):
            raise ValueError('missing shuffle edition registry for installed feature')
        return {'schemaVersion': 1, 'editions': []}
    try:
        result = json.loads(path.read_text())
        entries = result['editions']
        if (set(result) != {'schemaVersion', 'editions'} or result['schemaVersion'] != 1
                or not isinstance(entries, list) or len(entries) > 65535
                or (not entries and (root / MANIFEST).exists())):
            raise ValueError()
        for identifier, entry in enumerate(entries, 1):
            if (not isinstance(entry, dict) or set(entry) != {'id', 'inputDigest', 'archiveSha256'}
                    or type(entry['id']) is not int or entry['id'] != identifier
                    or any(not re.fullmatch('[0-9a-f]{64}', entry[k]) for k in ('inputDigest', 'archiveSha256'))):
                raise ValueError()
        if len({entry['inputDigest'] for entry in entries}) != len(entries):
            raise ValueError()
    except (ValueError, TypeError, KeyError) as error:
        raise ValueError('invalid shuffle edition registry') from error
    expected = {f'{entry["id"]}.js' for entry in entries}
    actual = {p.name for p in (root / ARCHIVES).glob('*.js')}
    if actual - expected:
        raise ValueError('shuffle edition registry omits existing archives')
    if expected - actual:
        raise ValueError('missing shuffle edition archive')
    for entry in entries:
        raw = (root / ARCHIVES / f'{entry["id"]}.js').read_bytes()
        if digest(raw) != entry['archiveSha256']:
            raise ValueError(f'shuffle edition {entry["id"]} integrity failure')
        try:
            engine, marker, payload = raw.rpartition(MARKER.encode())
            if not marker or not payload.endswith(b';\n'):
                raise ValueError()
            archived = json.loads(payload[:-2])
            if archived['id'] != entry['id'] or set(archived) != {'id', 'numbers', 'queueIds', 'profiles'}:
                raise ValueError()
            actual_digest = input_digest(engine, archived['numbers'], archived['queueIds'], archived['profiles'])
            if actual_digest != entry['inputDigest']:
                raise ValueError()
        except (ValueError, TypeError, KeyError) as error:
            raise ValueError('shuffle edition registry input integrity failure') from error
    return result


def manifest(identifier, numbers, queue_ids):
    return {'id': identifier, 'numbers': numbers, 'queueIds': queue_ids}


def manifest_bytes(value):
    return ('window.BHAKTI_SHUFFLE_EDITION = ' + canonical(value) + ';\n').encode()


@contextmanager
def locked(root):
    # Independent build processes serialize without leaving a public/source file.
    lock = Path(tempfile.gettempdir()) / ('bhakti-editions-' + digest(str(root.resolve()).encode()) + '.lock')
    with lock.open('a') as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def replace(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        temporary.write(data)
        name = Path(temporary.name)
    try:
        name.replace(path)
    finally:
        name.unlink(missing_ok=True)


def check(root=ROOT):
    root = Path(root)
    with locked(root):
        entries = registry(root)['editions']
        if not entries or not (root / MANIFEST).is_file():
            raise ValueError('missing current shuffle edition; run build_shuffle_editions.py')
        _, numbers, queue_ids, _, fingerprint = inputs(root)
        entry = next((e for e in entries if e['inputDigest'] == fingerprint), None)
        if entry is None:
            raise ValueError('stale shuffle edition; run build_shuffle_editions.py')
        expected = manifest(entry['id'], numbers, queue_ids)
        if (root / MANIFEST).read_bytes() != manifest_bytes(expected):
            raise ValueError('shuffle edition manifest is stale or invalid')
        return expected


def build(root=ROOT):
    root = Path(root)
    with locked(root):
        records = registry(root)
        engine, numbers, queue_ids, profiles, fingerprint = inputs(root)
        entry = next((e for e in records['editions'] if e['inputDigest'] == fingerprint), None)
        if entry is None:
            identifier = len(records['editions']) + 1
            if identifier > 65535:
                raise ValueError('shuffle edition number space exhausted')
            content = archive_bytes(engine, identifier, numbers, queue_ids, profiles)
            archive = root / ARCHIVES / f'{identifier}.js'
            archive.parent.mkdir(parents=True, exist_ok=True)
            # Exclusive creation never overwrites a previously shared input set.
            with archive.open('xb') as handle:
                handle.write(content)
            entry = {'id': identifier, 'inputDigest': fingerprint, 'archiveSha256': digest(content)}
            records['editions'].append(entry)
            replace(root / REGISTRY, (json.dumps(records, indent=2) + '\n').encode())
        result = manifest(entry['id'], numbers, queue_ids)
        replace(root / MANIFEST, manifest_bytes(result))
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='validate without writing')
    args = parser.parse_args()
    result = check() if args.check else build()
    print(f'Shuffle edition {result["id"]}: {len(result["numbers"])} songs')
