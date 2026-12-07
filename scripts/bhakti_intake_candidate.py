"""Stage an accepted private editorial pair and its prepared media for song.py.

No reader, catalogue, Git commit, or publication is generated here. The workflow
lock surrounds execution-lock preflight, existing media adoption, and journaled
authoring-file installation. Adoption owns its own execution lock, so the outer
operation releases that lock and revalidates all frozen identities afterward.
"""
from __future__ import annotations

from contextlib import contextmanager
import fcntl
import hashlib
import os
from pathlib import Path
import shutil
import tempfile
import uuid

import bhakti_intake as intake
import bhakti_song_editor as editor


def _hash(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _existing_hash(path):
    path = Path(path)
    if path.is_symlink() or path.exists() and not path.is_file():
        raise ValueError(f'authoring destination is not a regular file: {path}')
    return _hash(path) if path.exists() else None


@contextmanager
def _lock(path):
    with Path(path).open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError('another operation owns this run; use status') from error
        yield


def _generated(path, digest):
    """Only exact bytes from an earlier generated handoff may be replaced."""
    for receipt_path in path.parent.glob('intake-handoff-*.json'):
        try:
            receipt = intake.read(receipt_path)
            declared = receipt.get('generated_paths', {})
            role = 'song_txt' if path.name == 'song.txt' else 'align_json'
            selected = Path(declared.get(role, path)).resolve()
            if selected == path.resolve() and receipt.get('generated_hashes', {}).get(path.name) == digest:
                return True
        except (OSError, ValueError, TypeError):
            continue
    return False


def _media_matches(destination, expected, *, allow_reader=False):
    if not destination.exists():
        return False
    actual = {str(path.relative_to(destination)): _hash(path) for path in destination.rglob('*') if path.is_file()}
    extra_audio = {name for name in actual.keys() - expected.keys() if Path(name).name.startswith('audio.')}
    if (allow_reader and not extra_audio and all(actual.get(name) == digest for name, digest in expected.items())) or actual == expected:
        return True
    raise ValueError('existing song media/files conflict with the accepted prepared recording')


def _preflight(root, run_dir, slug, directory):
    source_dir = intake._require_prepared(run_dir, slug).resolve()
    author_dir = run_dir / 'editorial' / slug
    workflow = intake.read(run_dir / 'workflow.json')
    model = workflow.get('editor', {}).get('model', 'gpt-6-astra')
    current = editor.current_status(source_dir, author_dir, model=model)
    if current.get('status') != 'ready-for-release' or not current.get('current'):
        raise ValueError('editorial acceptance is not current: ' + '; '.join(map(str, current.get('issues', []))))
    accepted = intake.read(author_dir / 'state.json')['accepted']
    # Share the editor's exact identity selection, including refreshed export
    # pairs, instead of guessing the latest filename or duplicating that logic.
    inputs = editor._inputs(source_dir, model)
    if inputs['input_sha256'] != current['input_sha256'] or accepted['input_sha256'] != current['input_sha256']:
        raise ValueError('editorial input identity changed during preflight')
    candidate = Path(current['candidate_song_txt']).resolve()
    if accepted['artifacts'].get(str(candidate)) != _hash(candidate):
        raise ValueError('accepted candidate hash is missing or changed')
    canonical = root / '.transcription/songs' / slug
    pairs = []
    for name, source in [('song.txt', candidate), ('align.json', inputs['paths']['draft/align.json'])]:
        destination = canonical / name
        before, after = _existing_hash(destination), _hash(source)
        if before is not None and before != after and not _generated(destination, before):
            raise ValueError(f'manual authoring file conflicts; preserved {destination}')
        pairs.append({'name': name, 'destination': str(destination), 'source': str(Path(source).resolve()),
                      'before_sha256': before, 'after_sha256': after})
    media = intake._media_identity(source_dir)
    _media_matches(root / 'songs' / slug, media)
    snapshot = {name: {'path': str(path.resolve()), 'sha256': _hash(path)} for name, path in inputs['paths'].items()}
    for name in ('intake.json', 'workflow.json'):
        if (run_dir / name).is_file():
            snapshot['run/' + name] = {'path': str(run_dir / name), 'sha256': _hash(run_dir / name)}
    return {'version': 1, 'status': 'pending', 'slug': slug, 'root': str(root), 'run_dir': str(run_dir),
            'source_dir': str(source_dir), 'input_sha256': inputs['input_sha256'], 'model': model,
            'input_files': snapshot, 'accepted_artifacts': accepted['artifacts'], 'pairs': pairs,
            'media': media, 'media_adopted': False, 'installed': [],
            'editorial_input_transition': 'Accepted candidate replaces only the exact generated canonical draft; the original editorial input fingerprint is retained here.'}


def _verify(state, root, run_dir, *, complete=False):
    if (state.get('version') != 1 or state.get('root') != str(root) or state.get('run_dir') != str(run_dir)
            or state.get('status') not in {'pending', 'complete'}):
        raise ValueError('invalid staging journal identity')
    source = intake._require_prepared(run_dir, state['slug']).resolve()
    if str(source) != state['source_dir'] or intake._media_identity(source) != state['media']:
        raise ValueError('prepared source/media identity changed during staging')
    transitions = {str(Path(item['destination']).resolve()): item for item in state['pairs']}
    historical_transfer = complete and state['status'] == 'complete'
    for name, item in state['input_files'].items():
        # Completed staging consumed the accepted handoff under the recorded
        # engine and policies. Maintenance cannot undo that transfer or replay
        # paid intake. Its exact source, artifacts and installed bytes remain
        # checked below; this is not a new current-policy translation approval.
        if historical_transfer and name.startswith(('engine/', 'policy/')):
            continue
        path = Path(item['path'])
        transition = transitions.get(str(path.resolve()))
        allowed = {item['sha256']}
        if transition:
            allowed = {transition['after_sha256']} if complete else {transition['before_sha256'], transition['after_sha256']}
        if not path.is_file() or _hash(path) not in allowed:
            raise ValueError(f'accepted input changed during staging: {path}')
    for path, digest in state['accepted_artifacts'].items():
        if not Path(path).is_file() or _hash(path) != digest:
            raise ValueError(f'accepted editorial artifact changed: {path}')
    for item in state['pairs']:
        current = _existing_hash(item['destination'])
        allowed = {item['after_sha256']} if complete else {item['before_sha256'], item['after_sha256']}
        if current not in allowed:
            raise ValueError(f'manual authoring file changed during staging: {item["destination"]}')
        if not Path(item['frozen']).is_file() or _hash(item['frozen']) != item['after_sha256']:
            raise ValueError('frozen authoring pair changed')
    destination = root / 'songs' / state['slug']
    if complete or state['media_adopted']:
        if not _media_matches(destination, state['media'], allow_reader=complete):
            raise ValueError('adopted media disappeared during staging')
    else:
        _media_matches(destination, state['media'])


def _freeze(state, directory):
    frozen = directory / uuid.uuid4().hex
    frozen.mkdir(parents=True)
    for item in state['pairs']:
        target = frozen / item['name']
        shutil.copy2(item['source'], target)
        if _hash(target) != item['after_sha256']:
            raise ValueError('accepted pair changed while being frozen')
        item['frozen'] = str(target)
        if item['before_sha256'] is not None:
            original = frozen / ('original-' + item['name'])
            shutil.copy2(item['destination'], original)
            if _hash(original) != item['before_sha256']:
                raise ValueError('manual authoring file changed during preflight')
            item['original'] = str(original)


def _install_one(item):
    destination = Path(item['destination'])
    current = _existing_hash(destination)
    if current == item['after_sha256']:
        return
    if current != item['before_sha256']:
        raise ValueError('manual authoring file changed before installation: ' + str(destination))
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=destination.parent, prefix='.accepted-', delete=False) as handle:
            temporary = Path(handle.name)
            with Path(item['frozen']).open('rb') as source:
                shutil.copyfileobj(source, handle)
            handle.flush()
            os.fsync(handle.fileno())
        if _hash(temporary) != item['after_sha256'] or _existing_hash(destination) != item['before_sha256']:
            raise ValueError('authoring pair changed before atomic installation')
        temporary.replace(destination)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def stage_candidate(root: Path, run_dir: Path, slug: str) -> dict:
    """Stage exact accepted authoring/media; resume only an intact pending journal."""
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    manifest = intake.read(run_dir / 'intake.json')
    if manifest.get('version') != 1:
        raise ValueError('not a supported intake run')
    jobs = manifest.get('jobs', [])
    if slug not in {job['slug'] for job in jobs}:
        raise ValueError('song is not in this run')
    directory = run_dir / 'staging' / slug
    journal = directory / 'state.json'
    with _lock(run_dir / '.workflow.lock'):
        with _lock(run_dir / '.execution.lock'):
            state = intake.read(journal)
            if state:
                if state.get('slug') != slug:
                    raise ValueError('staging journal slug differs from requested song')
                _verify(state, root, run_dir, complete=state['status'] == 'complete')
                if state['status'] == 'complete':
                    return _result(state, journal, cached=True)
            else:
                intake._load(root, run_dir)  # New staging still observes intake's public-reader/source guards.
                state = _preflight(root, run_dir, slug, directory)
                _freeze(state, directory)
                _verify(state, root, run_dir)
                intake.write(journal, state)  # Persist intent before any destination effect.
        # Existing adopt acquires the execution lock itself. Keep the workflow
        # lock, then revalidate all identities after this independently locked step.
        if not state['media_adopted']:
            intake.adopt(root, run_dir, slug)
        with _lock(run_dir / '.execution.lock'):
            _verify(state, root, run_dir)
            state['media_adopted'] = True
            intake.write(journal, state)
            for item in state['pairs']:
                _install_one(item)
                if item['name'] not in state['installed']:
                    state['installed'].append(item['name'])
                intake.write(journal, state)
            _verify(state, root, run_dir, complete=True)
            state['status'] = 'complete'
            intake.write(journal, state)
            return _result(state, journal)


def _result(state, journal, *, cached=False):
    root, slug = Path(state['root']), state['slug']
    return {'slug': slug, 'status': 'staged', 'cached': cached, 'receipt_json': str(journal),
            'song_txt': str(root / '.transcription/songs' / slug / 'song.txt'),
            'align_json': str(root / '.transcription/songs' / slug / 'align.json'),
            'song_dir': str(root / 'songs' / slug), 'input_sha256': state['input_sha256'],
            'editorial_input_transition': state['editorial_input_transition'],
            'verification_scope': 'Completed handoff transfer integrity; no renewed translation or current-policy certification.',
            'next_command': f'python3 scripts/song.py build {slug}'}


def staging_status(root: Path, run_dir: Path, slug: str) -> dict:
    """Inspect handoff transfer integrity without renewing editorial approval."""
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    journal = run_dir / 'staging' / slug / 'state.json'
    if not journal.is_file():
        return {'slug': slug, 'status': 'pending', 'current': False, 'issues': []}
    try:
        state = intake.read(journal)
        if state.get('slug') != slug:
            raise ValueError('staging journal slug differs')
        complete = state.get('status') == 'complete'
        _verify(state, root, run_dir, complete=complete)
        if complete:
            return {**_result(state, journal, cached=True), 'current': True, 'issues': []}
        return {'slug': slug, 'status': 'pending', 'current': False, 'receipt_json': str(journal),
                'issues': ['Accepted handoff is pending; rerun stage to complete it.']}
    except (OSError, ValueError, KeyError, TypeError) as error:
        return {'slug': slug, 'status': 'held', 'current': False, 'receipt_json': str(journal), 'issues': [str(error)]}
