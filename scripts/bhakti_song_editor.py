"""Bounded subscription-Codex author/reviewer for private Bhakti song drafts.

Audio providers supply evidence. A fresh author writes the English and a fresh
reviewer checks the complete proposed reader. Neither receives a publishing tool.
Acceptance binds exact evidence, policy, manual input, candidate, and review bytes.
"""
from __future__ import annotations

import contextlib
import fcntl
import hashlib
import io
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
CODE_ROOT = ROOT
VERSION = 1
PACKETS = ('source.json', 'intake-job.json', 'pipeline/02-transcript-audit.json',
           'pipeline/03-timing.json', 'pipeline/04-glosses.json')
POLICIES = ('docs/ADD_A_SONG.md', 'AGENTS.md', 'data/editorial_baselines.json',
            'data/song_tag_overrides.json', 'data/preserved_terms.json',
            'data/translation_conventions.json')


def run_codex(workspace, prompt, output_schema, **kwargs):
    from bhakti_codex import run_codex as transport
    return transport(workspace, prompt, output_schema, **kwargs)


def _json(path):
    return json.loads(Path(path).read_text())


def _write(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
    temporary.replace(path)


def _hash(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _object(properties):
    return {'type': 'object', 'properties': properties, 'required': list(properties), 'additionalProperties': False}


TEXT = {'type': 'string'}
UNRESOLVED = _object({'stage': {'type': 'string', 'enum': ['source', 'timing', 'gloss', 'editorial']},
                      'line_id': TEXT, 'problem': TEXT})
AUTHOR_SCHEMA = _object({'song_txt': TEXT, 'research': {'type': 'array', 'items': _object({name: TEXT for name in ('issue', 'claim', 'reference', 'reason')})},
                         'unresolved': {'type': 'array', 'items': UNRESOLVED}})
FINDING = _object({'line_id': TEXT, 'word_indices': {'type': 'array', 'items': {'type': 'integer'}},
                  'kind': {'type': 'string', 'enum': ['meaning', 'english', 'mapping', 'metadata', 'source', 'timing', 'gloss']},
                  'problem': TEXT, 'required_correction': TEXT, 'evidence': {'type': 'array', 'items': TEXT}})
REVIEW_SCHEMA = _object({'candidate_sha256': TEXT, 'input_sha256': TEXT,
                         'status': {'type': 'string', 'enum': ['ready', 'needs_revision', 'source_hold']},
                         'covered_line_ids': {'type': 'array', 'items': TEXT},
                         'covered_occurrence_ids': {'type': 'array', 'items': TEXT},
                         'findings': {'type': 'array', 'items': FINDING},
                         'unresolved': {'type': 'array', 'items': UNRESOLVED}})


def _schema_errors(value, schema, name='response'):
    """Validate the small explicit output vocabulary even with a broken transport."""
    kind = schema['type']
    if kind == 'object':
        if not isinstance(value, dict):
            return [f'{name}: expected object']
        if set(value) != set(schema['properties']):
            return [f'{name}: fields differ from required schema']
        return [problem for key, child in schema['properties'].items() for problem in _schema_errors(value[key], child, name + '.' + key)]
    if kind == 'array':
        if not isinstance(value, list):
            return [f'{name}: expected array']
        return [problem for i, item in enumerate(value) for problem in _schema_errors(item, schema['items'], f'{name}[{i}]')]
    if kind == 'string' and not isinstance(value, str) or kind == 'integer' and type(value) is not int:
        return [f'{name}: expected {kind}']
    return [f'{name}: invalid value'] if 'enum' in schema and value not in schema['enum'] else []


def _inputs(song_dir, model):
    slug = song_dir.name
    if not slug or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in slug):
        raise ValueError('invalid song slug')
    draft = ROOT / '.transcription/songs' / slug
    input_hashes = {name: _hash(song_dir / '.transcription' / name) for name in PACKETS}
    selected = None
    receipts = sorted(draft.glob('intake-handoff-*.json'), key=lambda path: int(path.stem.rsplit('-', 1)[1]), reverse=True)
    for path in receipts:
        receipt = _json(path)
        if (Path(receipt.get('source_directory', '')).resolve() == song_dir.resolve()
                and receipt.get('input_hashes') == input_hashes):
            selected = receipt.get('generated_paths') or {'song_txt': str(draft / 'song.txt'), 'align_json': str(draft / 'align.json')}
            selected['receipt'] = str(path)
            break
    if not selected:
        raise ValueError('No exported authoring pair matches current evidence; export the prepared song first.')
    paths = {'evidence/' + name: song_dir / '.transcription' / name for name in PACKETS}
    paths.update({'policy/' + name: ROOT / name for name in POLICIES})
    paths.update({'draft/song.txt': Path(selected['song_txt']), 'draft/align.json': Path(selected['align_json']), 'draft/receipt.json': Path(selected['receipt'])})
    for name in ('bhakti_song_editor.py', 'song.py', 'audit_bhakti_contract.py', 'source_word_map.py', 'editorial_baselines.py', 'bhakti_translation_policy.py'):
        paths['engine/' + name] = CODE_ROOT / 'scripts' / name
    media = [p for p in sorted(song_dir.glob('audio.*')) if p.suffix in {'.m4a', '.mp3', '.wav', '.webm', '.opus', '.ogg', '.flac', '.aac', '.aif', '.aiff'}]
    if not media:
        raise ValueError('prepared original audio is missing')
    paths.update({'audio/' + path.name: path for path in media})
    # The private compiler must see the same ordered originals, derivatives,
    # and trim transaction as the eventual reader build.
    custody = {}
    for name in ('source.json', 'trim-review.json', 'trim-originals.json', 'trim-applied.json'):
        path = song_dir / '.transcription' / name
        if path.is_file():
            custody[name] = path
    originals = song_dir / '.transcription/original-audio'
    if originals.is_dir():
        custody.update({'original-audio/' + path.name: path for path in originals.iterdir() if path.is_file()})
    paths.update({'custody/' + name: path for name, path in custody.items()})
    hashes = {name: _hash(path) for name, path in paths.items()}
    identity = {'version': VERSION, 'model': model, 'files': hashes}
    evidence = {name: _json(song_dir / '.transcription' / name) for name in PACKETS}
    return {'identity': identity, 'input_sha256': _digest(identity), 'paths': paths, 'evidence': evidence,
            'draft': paths['draft/song.txt'].read_text(), 'align': _json(paths['draft/align.json']),
            'media': media, 'custody': custody}


def _expected(inputs):
    packet = inputs['evidence']['pipeline/02-transcript-audit.json']['packet']
    timing = inputs['evidence']['pipeline/03-timing.json']
    if packet.get('uncertainties') or timing.get('validation_errors') or timing.get('uncertain_occurrence_ids'):
        raise ValueError('source or timing packet contains unresolved evidence')
    lines = packet['verified_lines']
    sequence = timing['sequence']
    if not lines or not sequence:
        raise ValueError('source or timing has no performed lines')
    refs = [row['line_id'] for row in packet['performance_order']]
    expanded = [row['ref'] for row in sequence for _ in range(row['repeats'])]
    if refs != expanded:
        raise ValueError('audited order and timing occurrences differ')
    order = [f"{row['ref']}*{row['repeats']}" for row in sequence]
    if inputs['align']['order'] != order:
        raise ValueError('exported alignment order differs from source timing')
    starts = inputs['align']['starts']
    measured = [row['start'] for row in sequence]
    if (len(starts) != len(measured) or any(type(start) not in (int, float) or not math.isfinite(start) for start in starts)
            or [max(0, round(start - .02, 2)) for start in starts] != [round(start, 2) for start in measured]):
        raise ValueError('exported alignment would change measured first-syllable starts')
    return {'lines': lines, 'sequence': sequence, 'starts': [round(start, 2) for start in measured],
            'languages': packet.get('metadata', {}).get('languages', [])}


def _validate_worker(expected_path, slug, output_path):
    """Executed in an independent private Git root, never by changing globals."""
    import song
    import editorial_baselines
    import audit_bhakti_contract
    expected = _json(expected_path)
    result = {'status': 'held', 'issues': [], 'compiled': {}}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            meta, lines, sequence = song.compile_song(slug)
        result['compiled'] = {'meta': meta, 'lines': lines, 'sequence': sequence}
        from bhakti_intake_export import LANGUAGES
        expected_lines = {row['id']: row for row in expected['lines']}
        if set(lines) != set(expected_lines):
            result['issues'].append('source line population changed')
        for key, original in expected_lines.items():
            actual = lines.get(key, {})
            language = original.get('sourceLanguage') or original.get('language') or expected['languages'][0]
            for field, value in [('source', original['source_text']), ('roman', original['roman']), ('sourceLanguage', LANGUAGES.get(language, language))]:
                if actual.get(field) != value:
                    result['issues'].append(f'{key}: verified {field} changed')
        expected_sequence = [{key: row[key] for key in ('ref', 'repeats', 'section')} for row in expected['sequence']]
        if sequence != expected_sequence:
            result['issues'].append('performed order, section, or repeat count changed')
        if not result['issues']:
            editorial_baselines.assert_english_preserved(slug, lines, root=ROOT)
            with contextlib.redirect_stdout(io.StringIO()):
                song.build(slug)
            directory = ROOT / 'songs' / slug
            report = audit_bhakti_contract.audit_song(directory)
            result['issues'].extend(report['problems'])
            built = audit_bhakti_contract.load_data(directory / 'data.js')
            if [row['start'] for row in built['SONG_TIMINGS']] != expected['starts']:
                result['issues'].append('build changed first-syllable starts')
                result['needs_refresh'] = {'stage': 'timing', 'reason': result['issues'][-1]}
            result['compiled']['timings'] = built['SONG_TIMINGS']
            if not result['issues']:
                result['status'] = 'valid'
    except (Exception, SystemExit) as error:
        result['issues'].append(str(error))
    _write(output_path, result)


def _validate(candidate, inputs, expected, attempt_dir, timeout_seconds):
    sandbox = attempt_dir / 'sandbox'
    scripts = sandbox / 'scripts'
    scripts.mkdir(parents=True)
    for path in (CODE_ROOT / 'scripts').glob('*.py'):
        shutil.copy2(path, scripts / path.name)
    (sandbox / 'data').mkdir()
    for name in ('editorial_baselines.json', 'song_tag_overrides.json', 'preserved_terms.json'):
        shutil.copy2(ROOT / 'data' / name, sandbox / 'data' / name)
    _write(sandbox / 'data/media.json', {'songs': {}})
    subprocess.run(['git', 'init', '-q', str(sandbox)], check=True, capture_output=True, timeout=30)
    slug = expected['slug']
    draft = sandbox / '.transcription/songs' / slug
    draft.mkdir(parents=True)
    shutil.copy2(candidate, draft / 'song.txt')
    _write(draft / 'align.json', inputs['align'])
    reader = sandbox / 'songs' / slug
    reader.mkdir(parents=True)
    for media in inputs['media']:
        (reader / media.name).symlink_to(media.resolve())
    for name, path in inputs['custody'].items():
        destination = reader / '.transcription' / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        if name.startswith('original-audio/'):
            destination.symlink_to(path.resolve())
        else:
            shutil.copy2(path, destination)
    expected_path = attempt_dir / 'expected.json'
    _write(expected_path, expected)
    result_path = attempt_dir / 'validation.json'
    child = subprocess.run([sys.executable, str(scripts / 'bhakti_song_editor.py'), '--validate',
                            str(expected_path), slug, str(result_path)], capture_output=True, text=True,
                           timeout=max(.01, timeout_seconds))
    if child.returncode or not result_path.exists():
        _write(result_path, {'status': 'held', 'issues': ['Private validator failed: ' + (child.stderr or child.stdout)[-4000:]], 'compiled': {}})
    return _json(result_path), result_path


def _prompt(role, inputs, payload):
    from bhakti_translation_policy import resolve_naming_conventions
    slug = inputs['evidence']['intake-job.json']['slug']
    baselines = _json(inputs['paths']['policy/data/editorial_baselines.json'])
    protected = baselines['songs'].get(slug)
    source = inputs['evidence']['pipeline/02-transcript-audit.json']['packet']
    conventions = resolve_naming_conventions(slug, source['verified_lines'],
        source.get('metadata', {}).get('languages', []), full_source=source['verified_lines'])
    if conventions['conflicts']:
        raise ValueError('Naming convention source conflict: ' + ', '.join(
            row['line_id'] for row in conventions['conflicts']))
    contract = inputs['paths']['policy/docs/ADD_A_SONG.md'].read_text()
    task = (
        'You are the author. Write source-faithful, natural, rhythmic English AFTER reviewing the contextual word meanings. '
        'Correct word meanings where grammar and the whole passage warrant it. Preserve exact source/IAST/language, '
        'performed order and timing. Resolve blank native pieces using the exact source; do not invent or drop letters. '
        'Keep protected English exactly. Complete reviewed title, roles, and subjects; omit unknown roles. '
        'Preserve existing English that already conveys the source well. On revision, correct the concrete findings '
        'and their affected context; do not rewrite sound lines merely to vary the wording. '
        'Return complete song_txt plus concise private research records and genuine unresolved passages. Do not write files.'
        if role == 'author' else
        'You are an independent reviewer in a fresh context. Read the COMPLETE song in performed order and compare '
        'each source line, adjacent lines, word meanings/popups, and linked English. Check agency, negation, modality, '
        'names/relationships, concrete imagery, grammar, repetitions, omissions, and intelligible English. '
        'Preserve the literal image and supported figurative layers without inventing allegory. '
        'Check every unique line and every displayed occurrence. Structural validation is not semantic proof. '
        'Do not change files. Return concrete findings or ready only after complete coverage. Copy exact input/candidate hashes. '
        'Use meaning, mapping, or english findings for incorrect contextual glosses or English that the author can repair. '
        'Use source, timing, or gloss findings only for an upstream evidence defect requiring that stage to be refreshed; '
        'state exactly what evidence is missing or unreliable and why editorial correction cannot resolve it. '
        'An audio-evidence defect must identify source/timing/gloss and a specific refresh reason; do not claim you listened.'
    )
    research = ('Use tools for focused read-only research only when a word is uncertain, rare, regional, or doctrinally loaded. '
                'Resolve ordinary lexical or imagery ambiguity through that research and contextual editing. '
                'If a needed local tool, file, or research source is unavailable, report unresolved stage editorial. '
                'An unsettled word sense or derivation also remains editorial when the supplied words and per-word evidence are intact. '
                'Use unresolved stage gloss only for an identifiable defect in the upstream per-word evidence that requires '
                'a new gloss-stage request, not as a substitute for your own lexical research; explain why editorial repair is insufficient. '
                'Use source or timing only when the performed words, order, or onsets need new recording evidence. '
                'For Sanskrit only, consult local Prakriya using python3 /Users/eeshan/Dev/prakriya/scripts/lookup/lookup.py kosha WORD --dict ap90. '
                'When a Sanskrit derivation or traditional meaning needs primary support, use the focused sources/README and clean_witnesses manifest '
                'under Prakriya to locate the paired primary/raw passage. Dictionary output or the unfinished interpreter is not authority. '
                'For other languages use a language-appropriate dictionary. Local reviewed material first; a commentary is comparison, not authority. '
                'Do not explore provider internals, run another pipeline, call a paid API, change files, publish, or perform a broad repository audit. '
                'Cite research privately with the supported sense and contextual reason. Reviewers must inspect cited references for decisive claims. '
                'Ordinary clear words require no lookup. '
                'Fresh source evidence requiring a changed lyric/order must be returned as unresolved, never silently adopted.')
    project_rules = inputs['paths']['policy/AGENTS.md'].read_text()
    return task + '\n' + research + '\nPROJECT CONTRACT\n' + contract + '\nAPPLICABLE PROJECT RULES\n' + project_rules + '\nCONTEXT_JSON\n' + json.dumps(
        {'role': role, 'input_sha256': inputs['input_sha256'], 'evidence': inputs['evidence'],
         'protected_english': {'version': baselines['version'], 'songs': {slug: protected} if protected else {}},
         'translation_conventions': {'version': 1, 'occurrences': conventions['matches']},
         'alignment': inputs['align'], **payload}, ensure_ascii=False)


def _refresh(findings):
    for finding in findings:
        if isinstance(finding, dict):
            stage = finding.get('stage') or finding.get('kind')
            if stage in {'source', 'timing', 'gloss'}:
                return {'stage': stage, 'reason': finding.get('problem') or finding.get('required_correction') or 'Evidence unresolved'}
    return None


def edit_song(song_dir: Path, author_dir: Path, *, model='gpt-6-astra', max_rounds=3, timeout_seconds=1800) -> dict:
    """Return a private reviewed candidate or a specific hold; never publish/install.

    Rounds and the absolute deadline persist across refreshes, restarts, errors,
    and requested limit increases. Each author/reviewer call starts fresh context.
    """
    song_dir, author_dir = Path(song_dir).resolve(), Path(author_dir).resolve()
    author_dir.mkdir(parents=True, exist_ok=True)
    with (author_dir / '.editor.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _edit_locked(song_dir, author_dir, model, max_rounds, timeout_seconds)


def current_status(song_dir: Path, author_dir: Path, *, model='gpt-6-astra') -> dict:
    """Read-only freshness check; never dispatch, mutate, or renew an allowance."""
    song_dir, author_dir = Path(song_dir).resolve(), Path(author_dir).resolve()
    path = author_dir / 'result.json'
    if not path.is_file():
        return {'slug': song_dir.name, 'status': 'pending', 'issues': []}
    result = _json(path)
    if result.get('status') != 'ready-for-release':
        return result
    try:
        inputs = _inputs(song_dir, model)
        _expected(inputs)
        accepted = _json(author_dir / 'state.json')['accepted']
        if (accepted['input_sha256'] == inputs['input_sha256']
                and result.get('input_sha256') == inputs['input_sha256']
                and all(_hash(path) == digest for path, digest in accepted['artifacts'].items())):
            return {**result, 'current': True}
        reason = 'Editorial acceptance is stale: evidence, policy, draft, or reviewed artifact changed.'
    except (OSError, ValueError, KeyError, TypeError) as error:
        reason = 'Editorial acceptance cannot be verified: ' + str(error)
    return {**result, 'status': 'held', 'current': False, 'issues': [reason]}


def _edit_locked(song_dir, author_dir, model, max_rounds, timeout_seconds):
    if type(max_rounds) is not int or max_rounds < 1 or type(timeout_seconds) not in (int, float) or not math.isfinite(timeout_seconds) or timeout_seconds < 0:
        raise ValueError('positive max_rounds and finite nonnegative timeout_seconds required')
    state_path = author_dir / 'state.json'
    state = _json(state_path) if state_path.exists() else {'version': VERSION, 'rounds_used': 0, 'max_rounds': max_rounds,
        'deadline_at': time.time() + timeout_seconds, 'issues': [], 'attempts': []}
    if state.get('version') != VERSION:
        raise ValueError('unsupported editor state')
    state['max_rounds'] = min(state['max_rounds'], max_rounds)
    _write(state_path, state)
    result = {'slug': song_dir.name, 'status': 'held', 'issues': state['issues'], 'input_sha256': '',
              'candidate_song_txt': state.get('candidate_song_txt'), 'validation_json': state.get('validation_json'),
              'review_json': state.get('review_json')}

    def finish():
        result['issues'] = list(state['issues'])
        result['rounds_used'] = state['rounds_used']
        if state.get('needs_refresh'):
            result['needs_refresh'] = state['needs_refresh']
        _write(state_path, state)
        _write(author_dir / 'result.json', result)
        return result

    if state.get('transport_hold'):
        return finish()
    if state['attempts'] and state['attempts'][-1].get('status') in {'author-started', 'reviewer-started'}:
        phase = state['attempts'][-1]['status']
        reason = f'Interrupted {phase} dispatch has an unknown outcome; reconcile its receipt before retrying.'
        state['issues'] = [reason]
        state['transport_hold'] = {'reason': reason}
        return finish()
    try:
        inputs = _inputs(song_dir, model)
        result['input_sha256'] = inputs['input_sha256']
        expected = {**_expected(inputs), 'slug': song_dir.name}
    except (OSError, ValueError, KeyError, TypeError) as error:
        state['issues'] = [str(error)]
        return finish()
    accepted = state.get('accepted')
    if accepted and accepted['input_sha256'] == inputs['input_sha256']:
        try:
            if all(_hash(path) == digest for path, digest in accepted['artifacts'].items()):
                result.update(accepted['result'], cached=True)
                state['issues'] = []
                return finish()
        except OSError:
            pass
    while state['rounds_used'] < state['max_rounds'] and time.time() < state['deadline_at']:
        prior = Path(state['candidate_song_txt']).read_text() if state.get('candidate_song_txt') and Path(state['candidate_song_txt']).is_file() else inputs['draft']
        try:
            author_prompt = _prompt('author', inputs, {'song_txt': prior, 'findings': state['issues']})
        except (ValueError, OSError, KeyError, TypeError) as error:
            state['issues'] = [str(error)]
            break  # Local input failure: no round or external dispatch occurred.
        state['rounds_used'] += 1
        attempt = author_dir / f"attempt-{state['rounds_used']:03d}"
        attempt.mkdir()
        state['attempts'].append({'directory': str(attempt), 'input_sha256': inputs['input_sha256'], 'status': 'author-started'})
        state.pop('needs_refresh', None)
        _write(state_path, state)  # Charge the round before an uncertain external effect.
        try:
            answer = run_codex(author_dir, author_prompt,
                               AUTHOR_SCHEMA, model=model, timeout_seconds=min(1800, max(.01, state['deadline_at'] - time.time())))
            _write(attempt / 'author.json', answer)
            state['attempts'][-1]['status'] = 'author-completed'
            _write(state_path, state)
            packet = answer['packet']
            errors = _schema_errors(packet, AUTHOR_SCHEMA)
            if errors:
                state['issues'] = errors
                continue
            candidate = attempt / 'song.txt'
            candidate.write_text(packet['song_txt'])
            state['candidate_song_txt'] = result['candidate_song_txt'] = str(candidate)
            if packet['unresolved']:
                state['issues'] = packet['unresolved']
                needs = _refresh(packet['unresolved'])
                if needs:
                    state['needs_refresh'] = needs
                    break
                continue
            if _inputs(song_dir, model)['input_sha256'] != inputs['input_sha256']:
                state['issues'] = ['Inputs changed during authoring; rerun against current evidence.']
                break
            validation, validation_path = _validate(candidate, inputs, expected, attempt, state['deadline_at'] - time.time())
            state['validation_json'] = result['validation_json'] = str(validation_path)
            if validation['status'] != 'valid':
                state['issues'] = validation['issues']
                if validation.get('needs_refresh'):
                    state['needs_refresh'] = validation['needs_refresh']
                    break
                continue
            if time.time() >= state['deadline_at']:
                break
            candidate_hash = _hash(candidate)
            reviewer_prompt = _prompt('reviewer', inputs,
                {'song_txt': candidate.read_text(), 'candidate_sha256': candidate_hash,
                 'compiled': validation['compiled'], 'research': packet['research']})
            state['attempts'][-1]['status'] = 'reviewer-started'
            _write(state_path, state)
            review_answer = run_codex(author_dir, reviewer_prompt,
                REVIEW_SCHEMA, model=model, timeout_seconds=min(1800, max(.01, state['deadline_at'] - time.time())))
            review_path = attempt / 'review.json'
            _write(review_path, review_answer)
            state['attempts'][-1]['status'] = 'reviewer-completed'
            _write(state_path, state)
            state['review_json'] = result['review_json'] = str(review_path)
            review = review_answer['packet']
            errors = _schema_errors(review, REVIEW_SCHEMA)
            if not errors:
                expected_ids = [line['id'] for line in expected['lines']]
                occurrence_ids = [row['occurrence_id'] for row in expected['sequence']]
                if (review['candidate_sha256'] != candidate_hash or review['input_sha256'] != inputs['input_sha256']):
                    errors.append('review hashes do not bind this candidate and evidence')
                if sorted(review['covered_line_ids']) != sorted(expected_ids) or review['covered_occurrence_ids'] != occurrence_ids:
                    errors.append('review lacks exact full line and occurrence coverage')
                errors.extend(review['findings'])
                errors.extend(review['unresolved'])
                if review['status'] != 'ready' and not errors:
                    errors.append('review is not ready and supplied no concrete correction')
            state['issues'] = errors
            needs = _refresh(errors)
            if needs:
                state['needs_refresh'] = needs
                break
            if errors:
                continue
            if (_inputs(song_dir, model)['input_sha256'] != inputs['input_sha256'] or _hash(candidate) != candidate_hash):
                state['issues'] = ['Evidence or candidate changed during review; acceptance refused.']
                break
            if time.time() >= state['deadline_at']:
                break
            result['status'] = 'ready-for-release'
            state['attempts'][-1]['status'] = 'accepted'
            state['accepted'] = {'input_sha256': inputs['input_sha256'],
                                 'artifacts': {str(path): _hash(path) for path in (candidate, validation_path, review_path)},
                                 'result': dict(result)}
            return finish()
        except Exception as error:
            state['issues'] = [str(error)]
            receipt_path = getattr(error, 'receipt_path', None)
            if receipt_path:
                state['attempts'][-1]['failure_receipt'] = str(receipt_path)
            receipt = getattr(error, 'receipt', {})
            if (receipt.get('status') == 'unknown-outcome'
                    or not receipt and state['attempts'][-1]['status'] in {'author-started', 'reviewer-started'}):
                state['transport_hold'] = {'reason': str(error), 'receipt_path': str(receipt_path or '')}
            state['attempts'][-1]['status'] = 'failed'
            # Transport failures have unknown partial work; never retry blindly.
            break
        finally:
            _write(state_path, state)
    if time.time() >= state['deadline_at']:
        state['issues'] = [*state['issues'], 'Editorial deadline reached; candidate remains unaccepted.']
    elif state['rounds_used'] >= state['max_rounds']:
        state['issues'] = [*state['issues'], 'Editorial round limit reached; candidate remains unaccepted.']
    return finish()


if __name__ == '__main__':
    if len(sys.argv) == 5 and sys.argv[1] == '--validate':
        _validate_worker(Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]))
    else:
        raise SystemExit('Internal validator only; use the intake editor command.')
