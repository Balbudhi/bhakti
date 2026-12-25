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

from bhakti_translation_catalog import rendering_schema, validate_rendering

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
LEGACY_AUTHOR_SCHEMA = _object({'song_txt': TEXT, 'research': {'type': 'array', 'items': _object({name: TEXT for name in ('issue', 'claim', 'reference', 'reason')})},
                         'unresolved': {'type': 'array', 'items': UNRESOLVED}})
FINDING = _object({'line_id': TEXT, 'word_indices': {'type': 'array', 'items': {'type': 'integer'}},
                  'kind': {'type': 'string', 'enum': ['meaning', 'english', 'mapping', 'metadata', 'source', 'timing', 'gloss']},
                  'problem': TEXT, 'required_correction': TEXT, 'evidence': {'type': 'array', 'items': TEXT}})
LEGACY_REVIEW_SCHEMA = _object({'candidate_sha256': TEXT, 'input_sha256': TEXT,
                         'status': {'type': 'string', 'enum': ['ready', 'needs_revision', 'source_hold']},
                         'covered_line_ids': {'type': 'array', 'items': TEXT},
                         'covered_occurrence_ids': {'type': 'array', 'items': TEXT},
                         'findings': {'type': 'array', 'items': FINDING},
                         'unresolved': {'type': 'array', 'items': UNRESOLVED}})


DECISION_SCHEMA = _object({
    'unit_kind': {'type': 'string', 'enum': ['word', 'name', 'compound', 'idiom']},
    'line_id': TEXT, 'word_indices': {'type': 'array', 'items': {'type': 'integer'}},
    'chosen_meaning': TEXT, 'grammatical_role': TEXT, 'contextual_reason': TEXT,
    'evidence_kind': {'type': 'string', 'enum': ['contextual-inference', 'dictionary-supported',
        'traditional-interpretation', 'unresolved']}, 'evidence_ids': {'type': 'array', 'items': TEXT},
    'rendering': rendering_schema()})
AUTHOR_SCHEMA = _object({**LEGACY_AUTHOR_SCHEMA['properties'],
    'schema_version': {'type': 'integer', 'enum': [2]},
    'sense_decisions': {'type': 'array', 'maxItems': 64, 'items': DECISION_SCHEMA}})
REVIEW_SCHEMA = _object({**LEGACY_REVIEW_SCHEMA['properties'],
    'schema_version': {'type': 'integer', 'enum': [2]}, 'sense_decisions_sha256': TEXT})


def _author_errors(packet, *, legacy=False):
    schema = LEGACY_AUTHOR_SCHEMA if legacy and isinstance(packet, dict) and 'schema_version' not in packet else AUTHOR_SCHEMA
    return _schema_errors(packet, schema)


def _saved_review_errors(packet):
    schema = LEGACY_REVIEW_SCHEMA if isinstance(packet, dict) and 'schema_version' not in packet else REVIEW_SCHEMA
    return _schema_errors(packet, schema)


def _decision_evidence(inputs, research=()):
    evidence = {'artifact:' + key.removeprefix('evidence/'): {'kind': 'supplied_artifact', 'sha256': value}
        for key, value in inputs.get('identity', {}).get('files', {}).items() if key.startswith('evidence/')}
    catalog = inputs.get('catalog', {})
    for row in catalog.get('evidence', []):
        evidence[row['id']] = {'kind': 'catalog_witness', 'record': row}
    for row in catalog.get('dictionary_entries', []):
        evidence[row['entry_id']] = {'kind': 'supplied_dictionary_entry', 'record': row}
    for index, row in enumerate(research):
        evidence[f'research:{index}'] = {'kind': 'author_claim', 'record': row}
    return evidence


def _decision_errors(packet, compiled, inputs):
    errors = _author_errors(packet, legacy=True)
    if errors or 'schema_version' not in packet:
        return errors
    known = _decision_evidence(inputs, packet['research'])
    seen = set()
    for row in packet['sense_decisions']:
        label = row['line_id']; indices = row['word_indices']
        words = compiled.get('lines', {}).get(label, {}).get('words', [])
        if (not indices or indices != sorted(set(indices)) or
                any(type(i) is not int or not 0 <= i < len(words) for i in indices)):
            errors.append(f'{label}: decision word_indices do not bind compiled words')
            continue
        identity = (label, tuple(indices))
        if identity in seen:
            errors.append(f'{label}: duplicate decision span')
        seen.add(identity)
        for key in ('chosen_meaning', 'grammatical_role', 'contextual_reason', 'evidence_kind'):
            if not row[key].strip():
                errors.append(f'{label}: decision {key} is empty')
        refs = row['evidence_ids']
        if len(refs) != len(set(refs)) or not set(refs) <= known.keys():
            errors.append(f'{label}: decision cites unknown or repeated evidence IDs')
        basis = row['evidence_kind']
        expected_kind = {'dictionary-supported': 'dictionary', 'traditional-interpretation': 'traditional'}.get(basis)
        if expected_kind:
            support = [known[ref] for ref in refs if ref in known]
            admitted = any((item['kind'] == 'catalog_witness' and item['record'].get('kind') == expected_kind)
                or (item['kind'] == 'supplied_dictionary_entry' and expected_kind == 'dictionary')
                or (item['kind'] == 'author_claim' and item['record']['reference'].strip()) for item in support)
            if not admitted:
                errors.append(f'{label}: decision {basis} requires matching supplied support or an inspectable research claim')
        if basis == 'unresolved':
            errors.append(f'{label}: unresolved decision requires editorial correction before acceptance')
        rendering = row['rendering']
        if (rendering['mode'] == 'form' or rendering['mode'] == 'retain' and row['unit_kind'] != 'name') and not rendering['candidates_checked']:
            errors.append(f'{label}: consequential rendering requires a serious alternative')
        try:
            validate_rendering(rendering, refs)
        except ValueError as error:
            errors.append(f'{label}: {error}')
    return errors


def _decision_record(packet, compiled, inputs, candidate_hash):
    evidence = _decision_evidence(inputs, packet['research'])
    references = {ref for row in packet.get('sense_decisions', []) for ref in row['evidence_ids']}
    return {'schema_version': packet.get('schema_version', 1),
        'status': 'recorded' if packet.get('schema_version') == 2 else 'legacy-unrecorded',
        'sense_decisions': packet.get('sense_decisions', []),
        'evidence': {ref: evidence[ref] for ref in sorted(references)},
        'sense_decisions_sha256': _digest(packet.get('sense_decisions', [])),
        'candidate_sha256': candidate_hash, 'input_sha256': inputs['input_sha256'],
        'compiled_words_sha256': _digest(compiled['lines'])}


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
        if len(value) < schema.get('minItems', 0) or len(value) > schema.get('maxItems', math.inf):
            return [f'{name}: array length outside allowed bounds']
        return [problem for i, item in enumerate(value) for problem in _schema_errors(item, schema['items'], f'{name}[{i}]')]
    if kind == 'string' and not isinstance(value, str) or kind == 'integer' and type(value) is not int:
        return [f'{name}: expected {kind}']
    return [f'{name}: invalid value'] if 'enum' in schema and value not in schema['enum'] else []


def _inputs(song_dir, model):
    from bhakti_handoff_annotations import handoff_input_paths, project_audit
    slug = song_dir.name
    if not slug or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-' for c in slug):
        raise ValueError('invalid song slug')
    draft = ROOT / '.transcription/songs' / slug
    handoff_paths = handoff_input_paths(song_dir)
    input_hashes = {name: _hash(path) for name, path in handoff_paths.items()}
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
    paths = {'evidence/' + name: path for name, path in handoff_paths.items()}
    paths.update({'policy/' + name: ROOT / name for name in POLICIES})
    paths.update({'draft/song.txt': Path(selected['song_txt']), 'draft/align.json': Path(selected['align_json']), 'draft/receipt.json': Path(selected['receipt'])})
    for name in ('bhakti_song_editor.py', 'song.py', 'audit_bhakti_contract.py', 'source_word_map.py', 'editorial_baselines.py', 'bhakti_translation_policy.py', 'bhakti_translation_catalog.py', 'search_song_subjects.py', 'tag_taxonomy.py', 'naming.py', 'bhakti_handoff_annotations.py', 'search_titles.js'):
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
    effective_audit = project_audit(song_dir, evidence['pipeline/02-transcript-audit.json'])
    from bhakti_translation_catalog import catalog_root, reader_context
    from bhakti_translation_policy import editorial_contract
    source = effective_audit['packet']
    glosses = {row['id']: row for row in evidence['pipeline/04-glosses.json']['packet']['glosses']}
    projected = {}
    for row in source['verified_lines']:
        line = dict(row)
        if row['id'] in glosses:
            line['words'] = glosses[row['id']]['word_glosses']
        projected[row['id']] = line
    projection = {'SONG_META': source.get('metadata', {}), 'SONG_LINES': projected,
                  'SONG_SEQUENCE': source['performance_order']}
    lexicon_path = ROOT / 'data/bhakti_lexicon.json'
    conventions = _json(paths['policy/data/translation_conventions.json'])
    catalog = reader_context(catalog_root(ROOT), slug, projection,
        rules={'contextual-translation': hashlib.sha256(editorial_contract().encode()).hexdigest()},
        lexicon=_json(lexicon_path) if lexicon_path.exists() else None,
        conventions=conventions or None)
    identity['selected_catalog_sha256'] = _digest(catalog)
    return {'identity': identity, 'input_sha256': _digest(identity), 'paths': paths, 'evidence': evidence,
            'effective_audit': effective_audit, 'catalog': catalog,
            'draft': paths['draft/song.txt'].read_text(), 'align': _json(paths['draft/align.json']),
            'media': media, 'custody': custody}


def _expected(inputs):
    packet = inputs.get('effective_audit', inputs['evidence']['pipeline/02-transcript-audit.json'])['packet']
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
            if original.get('kind') == 'instrumental' and not original['source_text'] and not original['roman']:
                if any(actual.get(field) for field in ('source', 'roman', 'english', 'words', 'sourceWords')):
                    result['issues'].append(f'{key}: empty instrumental acquired invented lyric content')
                if actual.get('sourceLanguage') != 'und':
                    result['issues'].append(f'{key}: empty instrumental must retain und language')
                continue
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
            import search_song_subjects
            candidates = search_song_subjects.screen_reader(slug, built, context=1)
            result['subject_candidates'] = {'mode': 'candidates', 'query': None, 'songsScanned': 1,
                'performedLinesScanned': len(search_song_subjects.performed_lines(built)),
                'resultCount': len(candidates), 'results': candidates,
                'notice': 'Review leads only; neither matches nor no matches certify subject classification.'}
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
    # song.py build prints the song's search title and requires its original script.
    shutil.copy2(CODE_ROOT / 'scripts/search_titles.js', scripts / 'search_titles.js')
    (sandbox / 'data').mkdir()
    shutil.copy2(CODE_ROOT / 'data/title-scripts.json', sandbox / 'data/title-scripts.json')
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


def _editorial_evidence(inputs):
    """Project settled evidence, retaining complete originals outside the prompt.

    Timing search/refinement traces are upstream diagnostics, not new editorial
    authority. The final sequence, uncertainty/error signals and source identity
    remain bound by the unchanged input files and compiler gates. Semantic packets
    remain whole: a verbose sense decision can contain a decisive distinction.
    """
    evidence = inputs['evidence']
    timing = evidence['pipeline/03-timing.json']
    return {
        'source.json': evidence['source.json'],
        'intake-job.json': evidence['intake-job.json'],
        'pipeline/02-transcript-audit.json': {
            'packet': inputs.get('effective_audit', evidence['pipeline/02-transcript-audit.json'])['packet']},
        'pipeline/03-timing.json': {key: timing[key] for key in (
            'input_fingerprint', 'duration_seconds', 'sequence', 'uncertain_occurrence_ids',
            'validation_errors', 'publication_status') if key in timing},
        'pipeline/04-glosses.json': {'packet': evidence['pipeline/04-glosses.json']['packet']},
    }


def _prompt(role, inputs, payload):
    from bhakti_translation_policy import editorial_contract, popup_output_guidance, resolve_naming_conventions
    slug = inputs['evidence']['intake-job.json']['slug']
    baselines = _json(inputs['paths']['policy/data/editorial_baselines.json'])
    protected = baselines['songs'].get(slug)
    source = inputs.get('effective_audit', inputs['evidence']['pipeline/02-transcript-audit.json'])['packet']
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
        'Preserve supplied intake-job credits unless concrete contrary evidence identifies a conflict; '
        'a missing embedded artist tag does not invalidate a supplied singer credit. '
        'Review subjects from the performed text. The compiler runs subject-candidate screening after building this private draft; '
        'do not run the canonical --slug command for this unpublished song. '
        'Preserve existing English that already conveys the source well. On revision, correct the concrete findings '
        'and their affected context; do not rewrite sound lines merely to vary the wording. '
        'Prior research is a saved author claim to verify and reuse where supported, not an authoritative conclusion. '
        'Record a nonblocking limit of lexical precision in research rather than unresolved when a broader contextual '
        'meaning fully preserves the source. Do not invent a precise physical identification, derivation, or extra detail. '
        'Return complete song_txt plus concise private research records and genuine unresolved passages. Do not write files.'
        if role == 'author' else
        'You are an independent reviewer in a fresh context. Read the COMPLETE song in performed order and compare '
        'each source line, adjacent lines, word meanings/popups, and linked English. Check agency, negation, modality, '
        'names/relationships, concrete imagery, grammar, repetitions, omissions, and intelligible English. '
        'Preserve the literal image and supported figurative layers without inventing allegory. '
        'Check every unique line and every displayed occurrence. Structural validation is not semantic proof. '
        'Use the supplied subject_candidates report from this exact private compiled reader, then review each lead in context. '
        'An empty report does not certify tags; do not repeat the canonical --slug check for an unpublished song. '
        'Check that supplied intake-job credits were retained unless a concrete conflict is documented. '
        'Do not change files. Return concrete findings or ready only after complete coverage. Copy exact input/candidate hashes. '
        'Use meaning, mapping, or english findings for incorrect contextual glosses or English that the author can repair. '
        'Use source, timing, or gloss findings only for an upstream evidence defect requiring that stage to be refreshed; '
        'state exactly what evidence is missing or unreliable and why editorial correction cannot resolve it. '
        'Independently adjudicate author_unresolved notes. A supported broader contextual reading may be sufficient: '
        'do not demand a narrower lexical or physical identification unless its absence loses meaning actually present '
        'in the source. Verify decisive references. Return ready only if the proposed words and English preserve all '
        'supported meaning and no material issue remains; retain nonblocking precision limits in the private research. '
        'An audio-evidence defect must identify source/timing/gloss and a specific refresh reason; do not claim you listened.'
    )
    research = ('Use tools for focused read-only research only when a word is uncertain, rare, regional, or doctrinally loaded. '
                'Resolve ordinary lexical or imagery ambiguity through that research and contextual editing. '
                'An unavailable dictionary or narrower historical identification alone is not an unresolved meaning. '
                'Use the best supported contextual reading; retain a specific editorial finding only when the meaning remains genuinely unsettled. '
                'An unsettled word sense or derivation also remains editorial when the supplied words and per-word evidence are intact. '
                'Use unresolved stage gloss only for an identifiable defect in the upstream per-word evidence that requires '
                'a new gloss-stage request, not as a substitute for your own lexical research; explain why editorial repair is insufficient. '
                'Use source or timing only when the performed words, order, or onsets need new recording evidence. '
                'For Sanskrit only, consult local Prakriya using python3 ~/Dev/vidya/projects/prakriya/scripts/lookup/lookup.py kosha WORD --dict ap90. '
                'When a Sanskrit derivation or traditional meaning needs primary support, use the focused sources/README and clean_witnesses manifest '
                'under Prakriya to locate the paired primary/raw passage. Dictionary output or the unfinished interpreter is not authority. '
                'For other languages use a language-appropriate dictionary. Local reviewed material first; a commentary is comparison, not authority. '
                'Do not explore provider internals, run another pipeline, call a paid API, change files, publish, or perform a broad repository audit. '
                'Cite research privately with the supported sense and contextual reason. Reviewers must inspect cited references for decisive claims. '
                'Ordinary clear words require no lookup. '
                'Fresh source evidence requiring a changed lyric/order must be returned as unresolved, never silently adopted.')
    research += (' Empty instrumental entries retain their IDs, section, order and timings but have no lyric words, '
                 'source, romanization, or English; keep them empty and never translate an instrumentation description. '
                 'The effective_line_languages map is a source-bound language-classification correction; use it '
                 'without changing the raw performed text or importing another language sense.')
    popup_fields = (
        'Word meanings in song_txt become reader popups. Put supporting analysis in research.claim and research.reason.'
        if role == 'author' else
        'Review reader popups as meanings. Put actionable review rationale in findings.problem and findings.required_correction.'
    )
    decision_guidance = (
        'For consequential contextual sense or translate/form/retain choices, record at most 64 sense_decisions; '
        'clear ordinary words need no record and an empty list is valid. Bind each to actual zero-based word_indices '
        'in the final song_txt word rows, with unit_kind, chosen_meaning, grammatical_role and contextual_reason. '
        'Reuse good English and unaffected choices; revise only where the passage warrants it. '
        'Use the shared rendering shape for active meanings and serious alternatives; do not invent losses. '
        'Formations and retention of non-names require at least one serious English alternative; clear translations '
        'and proper names may leave alternatives empty. Use evidence_kind contextual-inference, dictionary-supported, '
        'traditional-interpretation or unresolved. Supported bases require a matching supplied source or an inspectable '
        'research reference; contextual artifacts alone do not establish dictionary or traditional support. '
        'Evidence IDs must name supplied decision_evidence, or research:N for the zero-based research array. '
        'A research:N entry is an author claim, not a verified dictionary witness. Distinguish contextual inference '
        'from supplied source support and cited-but-unverified research; no lookup is required for ordinary clear words. '
        'On revision, preserve or correct the supplied prior_sense_decisions against the final compiled word divisions.'
        if role == 'author' else
        'Independently assess ALL supplied decision_record.sense_decisions against compiled source words, neighboring '
        'lines, popups and linked English. Check the chosen sense, grammar, active meanings, alternative losses and '
        'translate/form/retain choice. Report defects through existing line_id/word_indices findings. Copy the exact '
        'decision_record.sense_decisions_sha256 into your response. A matching hash is custody, not semantic proof. '
        'A legacy-unrecorded record does not certify the new decision-recording procedure. Research:N references '
        'are author claims, not independently verified dictionary witnesses; inspect decisive cited support. '
        'For dictionary-supported or traditional-interpretation choices citing new research, inspect the actual '
        'reference and report a concrete finding when it is unavailable or does not support the claim. '
    )
    project_rules = inputs['paths']['policy/AGENTS.md'].read_text()
    return task + '\n' + decision_guidance + '\n' + research + '\n' + editorial_contract() + '\n' + popup_output_guidance() + '\n' + popup_fields + '\nPROJECT CONTRACT\n' + contract + '\nAPPLICABLE PROJECT RULES\n' + project_rules + '\nCONTEXT_JSON\n' + json.dumps(
        {'role': role, 'input_sha256': inputs['input_sha256'], 'evidence': _editorial_evidence(inputs),
         'evidence_artifact_hashes': {key.removeprefix('evidence/'): value
             for key, value in inputs['identity']['files'].items() if key.startswith('evidence/')},
         'effective_line_languages': {row['id']: row.get('sourceLanguage') or row.get('language')
                                     for row in source['verified_lines']},
         'protected_english': {'version': baselines['version'], 'songs': {slug: protected} if protected else {}},
         'translation_conventions': {'version': 1, 'occurrences': conventions['matches']},
         'contextual_catalog': inputs.get('catalog', {}),
         'decision_evidence': _decision_evidence(inputs, payload.get('research', [])),
         'alignment': inputs['align'], **payload}, ensure_ascii=False)


def _refresh(findings):
    for finding in findings:
        if isinstance(finding, dict):
            stage = finding.get('stage') or finding.get('kind')
            if stage in {'source', 'timing', 'gloss'}:
                return {'stage': stage, 'reason': finding.get('problem') or finding.get('required_correction') or 'Evidence unresolved'}
    return None


def _prior_author(candidate_path):
    """Recover prior research only alongside its known complete candidate text."""
    if not candidate_path:
        return {'prior_research': [], 'prior_author_unresolved': [], 'prior_sense_decisions': []}
    path = Path(candidate_path)
    try:
        packet = _json(path.parent / 'author.json')['packet']
        if not _author_errors(packet, legacy=True) and packet['song_txt'] == path.read_text():
            return {'prior_research': packet['research'], 'prior_author_unresolved': packet['unresolved'],
                    'prior_sense_decisions': packet.get('sense_decisions', [])}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return {'prior_research': [], 'prior_author_unresolved': [], 'prior_sense_decisions': []}


def _review_errors(review, candidate_hash, inputs, expected, decision_record):
    errors = _schema_errors(review, REVIEW_SCHEMA)
    if errors:
        return errors
    if review['candidate_sha256'] != candidate_hash or review['input_sha256'] != inputs['input_sha256']:
        errors.append('review hashes do not bind this candidate and evidence')
    if (sorted(review['covered_line_ids']) != sorted(line['id'] for line in expected['lines'])
            or review['covered_occurrence_ids'] != [row['occurrence_id'] for row in expected['sequence']]):
        errors.append('review lacks exact full line and occurrence coverage')
    if review['sense_decisions_sha256'] != decision_record['sense_decisions_sha256']:
        errors.append('review decision hash does not bind the supplied decisions')
    errors.extend(review['findings'])
    errors.extend(review['unresolved'])
    if review['status'] != 'ready' and not errors:
        errors.append('review is not ready and supplied no concrete correction')
    return errors


def _pending_review_phase(author_dir):
    for path in sorted((Path(author_dir) / 'review-phases').glob('*/phase.json')):
        phase = _json(path)
        if phase.get('status') in {'author-started', 'reviewer-started', 'unknown-outcome'}:
            return str(path)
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

    pending_phase = _pending_review_phase(author_dir)
    if pending_phase:
        state['transport_hold'] = {'reason': 'A prior review phase has an unknown outcome.', 'phase': pending_phase}
        state['issues'] = [state['transport_hold']['reason']]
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
            author_prompt = _prompt('author', inputs, {'song_txt': prior, 'findings': state['issues'],
                                                      **_prior_author(state.get('candidate_song_txt'))})
        except (ValueError, OSError, KeyError, TypeError) as error:
            state['issues'] = [str(error)]
            break  # Local input failure: no round or external dispatch occurred.
        state['rounds_used'] += 1
        attempt = author_dir / f"attempt-{state['rounds_used']:03d}"
        attempt.mkdir()
        _write(attempt / 'input-identity.json', inputs['identity'])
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
                upstream = [row for row in packet['unresolved'] if row['stage'] in {'source', 'timing'}]
                needs = _refresh(upstream)
                if needs:
                    state['issues'] = packet['unresolved']
                    state['needs_refresh'] = needs
                    break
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
            errors = _decision_errors(packet, validation['compiled'], inputs)
            if errors:
                state['issues'] = errors
                continue
            if time.time() >= state['deadline_at']:
                break
            candidate_hash = _hash(candidate)
            decision_record = _decision_record(packet, validation['compiled'], inputs, candidate_hash)
            decision_path = attempt / 'decisions.json'
            _write(decision_path, decision_record)
            result['decision_record_json'] = str(decision_path)
            decision_artifacts = {path: _hash(path) for path in (attempt / 'author.json', decision_path)}
            reviewer_prompt = _prompt('reviewer', inputs,
                {'song_txt': candidate.read_text(), 'candidate_sha256': candidate_hash,
                 'compiled': validation['compiled'], 'research': packet['research'],
                 'decision_record': decision_record,
                 'subject_candidates': validation['subject_candidates'],
                 'author_unresolved': packet['unresolved']})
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
            errors = _review_errors(review, candidate_hash, inputs, expected, decision_record)
            state['issues'] = errors
            needs = _refresh(errors)
            if needs:
                state['needs_refresh'] = needs
                break
            if errors:
                continue
            if any(_hash(path) != digest for path, digest in decision_artifacts.items()):
                state['issues'] = ['Author or decision record changed during review; acceptance refused.']
                break
            if (_inputs(song_dir, model)['input_sha256'] != inputs['input_sha256'] or _hash(candidate) != candidate_hash):
                state['issues'] = ['Evidence or candidate changed during review; acceptance refused.']
                break
            if time.time() >= state['deadline_at']:
                break
            result['status'] = 'ready-for-release'
            state['attempts'][-1]['status'] = 'accepted'
            state['accepted'] = {'input_sha256': inputs['input_sha256'],
                                 'artifacts': {str(path): _hash(path) for path in (candidate, validation_path, review_path, attempt / 'author.json', decision_path)},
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


def review_candidate(song_dir: Path, author_dir: Path, candidate_path: Path, *, reason: str,
                     model='gpt-6-astra', timeout_seconds=600, max_revision_rounds=0) -> dict:
    """Explicit bounded CURRENT-evidence review of a known completed proposal.

    The original author allowance is unchanged. Reason/timeout do not identify a
    phase: the same candidate plus current evidence and any completed prior
    review can dispatch one reviewer. A returned review-only proposal can be
    continued with that saved review's findings without reopening its old phase.
    Explicit max_revision_rounds=1 permits one compiler/reviewer-directed repair
    within that same phase deadline; it never replenishes a saved allowance.
    A policy/tool correction may require a new current-policy review; no claim
    is made that the prior author's evidence or policy was identical.
    """
    if (not isinstance(reason, str) or not reason.strip() or type(timeout_seconds) not in (int, float)
            or not math.isfinite(timeout_seconds) or not 0 < timeout_seconds <= 1800):
        raise ValueError('review reason and a timeout in (0, 1800] are required')
    if type(max_revision_rounds) is not int or max_revision_rounds not in (0, 1):
        raise ValueError('max_revision_rounds must be 0 or 1')
    song_dir, author_dir, candidate_path = Path(song_dir).resolve(), Path(author_dir).resolve(), Path(candidate_path).resolve()
    with (author_dir / '.editor.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _review_candidate_locked(song_dir, author_dir, candidate_path, reason, model, timeout_seconds, max_revision_rounds)


def _review_candidate_locked(song_dir, author_dir, candidate_path, reason, model, timeout_seconds, max_revision_rounds):
    state_path = author_dir / 'state.json'
    state = _json(state_path)
    if state.get('version') != VERSION:
        raise ValueError('unsupported editor state')
    if (state.get('transport_hold') or _pending_review_phase(author_dir)
            or any(row.get('status') in {'author-started', 'reviewer-started'} for row in state['attempts'])):
        raise ValueError('an author/reviewer outcome is unknown; reconcile it before starting a review phase')
    origin = next((row for row in state['attempts'] if Path(row['directory']).resolve() == candidate_path.parent), None)
    prior_review_path = None
    if origin is None:
        repaired = candidate_path.parent.name == 'repair'
        prior_dir = candidate_path.parent.parent if repaired else candidate_path.parent
        recorded = any(Path(row['directory']).resolve() == prior_dir for row in state.get('review_phases', []))
        if recorded and prior_dir.parent == author_dir / 'review-phases':
            prior = _json(prior_dir / 'phase.json')
            prior_request = _json(prior_dir / 'request.json')
            prior_candidate_hash = prior.get('repair_sha256') if repaired else prior.get('candidate_sha256')
            prior_author_hash = prior.get('repair_author_sha256') if repaired else prior_request.get('author_packet_sha256')
            if (prior.get('status') not in {'held', 'accepted'} or prior.get('phase_key') != prior_dir.name
                    or prior_request.get('phase_key') != prior_dir.name
                    or prior_request.get('input_sha256') != prior.get('input_sha256')
                    or _hash(candidate_path) != prior_candidate_hash
                    or _hash(candidate_path.parent / 'author.json') != prior_author_hash):
                raise ValueError('recorded repair candidate or author identity changed')
            origin = {'directory': str(candidate_path.parent), 'input_sha256': prior['input_sha256']}
            prior_review_path = prior_dir / 'review.json'
            review_answer = _json(prior_review_path)
            review = review_answer.get('packet')
            prior_expected = _json(prior_dir / 'expected.json')
            if (review_answer.get('receipt', {}).get('status') != 'completed' or _saved_review_errors(review)
                    or review['candidate_sha256'] != prior_candidate_hash
                    or review['input_sha256'] != prior['input_sha256']
                    or sorted(review['covered_line_ids']) != sorted(row['id'] for row in prior_expected['lines'])
                    or review['covered_occurrence_ids'] != [row['occurrence_id'] for row in prior_expected['sequence']]):
                raise ValueError('prior review does not bind the complete recorded repair candidate')
            if prior.get('review_sha256'):
                if _hash(prior_review_path) != prior['review_sha256']:
                    raise ValueError('prior review content changed')
            else:
                # Older completed phases predate the review hash. Their original
                # transport result and receipt supply independent saved evidence;
                # never manufacture a hash or completion receipt to admit them.
                receipt_path = Path(review_answer.get('receipt_path', '')).resolve()
                transport_dir = receipt_path.parent
                if (transport_dir.parent != author_dir / '.bhakti-codex' or receipt_path.name != 'receipt.json'
                        or _json(receipt_path) != review_answer.get('receipt')
                        or _json(transport_dir / 'result.json') != review
                        or review_answer['receipt'].get('completed') is not True
                        or review_answer['receipt'].get('turn_status') != 'completed'):
                    raise ValueError('prior review lacks unchanged completed transport evidence')
    if not origin or candidate_path.name != 'song.txt':
        raise ValueError('candidate must belong to a known completed author attempt')
    author_path = candidate_path.parent / 'author.json'
    author = _json(author_path)
    packet = author.get('packet')
    if (author.get('receipt', {}).get('status') != 'completed' or _author_errors(packet, legacy=True)
            or candidate_path.read_text() != packet['song_txt']):
        raise ValueError('candidate bytes do not match a completed saved author packet')
    inputs = _inputs(song_dir, model)
    expected = {**_expected(inputs), 'slug': song_dir.name}
    candidate_hash = _hash(candidate_path)
    key_identity = {'candidate_sha256': candidate_hash, 'input_sha256': inputs['input_sha256']}
    if prior_review_path:
        key_identity['prior_review_sha256'] = _hash(prior_review_path)
    key = _digest(key_identity)
    phase_dir = author_dir / 'review-phases' / key
    phase_path = phase_dir / 'phase.json'
    phase = _json(phase_path) if phase_path.exists() else None
    if phase and phase['status'] in {'accepted', 'held', 'unknown-outcome'}:
        saved = _json(phase_dir / 'result.json')
        if phase['status'] == 'accepted' and current_status(song_dir, author_dir, model=model).get('current') is not True:
            return {**saved, 'status': 'held', 'issues': ['Previously reviewed artifacts changed; acceptance is no longer current.']}
        return {**saved, 'cached': True}
    if phase is None:
        phase_dir.mkdir(parents=True)
        _write(phase_dir / 'previous-state.json', state)
        if (author_dir / 'result.json').is_file():
            shutil.copy2(author_dir / 'result.json', phase_dir / 'previous-result.json')
        shutil.copy2(candidate_path, phase_dir / 'song.txt')
        shutil.copy2(author_path, phase_dir / 'author.json')
        prior_review_identity = {}
        if prior_review_path:
            shutil.copy2(prior_review_path, phase_dir / 'prior-review.json')
            prior_review_identity = {'prior_review_path': str(prior_review_path), 'prior_review_sha256': _hash(prior_review_path)}
        phase = {'version': VERSION, 'phase_key': key,
                 'mode': 'current-evidence-repair' if max_revision_rounds else 'current-evidence-review', 'status': 'prepared',
                 'reason': reason.strip(), 'original_attempt_directory': origin['directory'],
                 'original_input_sha256': origin['input_sha256'], 'input_sha256': inputs['input_sha256'],
                 'candidate_sha256': candidate_hash, 'deadline_at': time.time() + timeout_seconds,
                 'reviewer_calls': 0, 'author_calls': 0, 'max_revision_rounds': max_revision_rounds, 'model': model}
        _write(phase_dir / 'request.json', {**phase, 'current_identity': inputs['identity'],
            'original_candidate': str(candidate_path), 'author_packet_sha256': _hash(author_path), **prior_review_identity})
        _write(phase_path, phase)
        state.setdefault('review_phases', []).append({'directory': str(phase_dir), **phase})
        _write(state_path, state)
    request = _json(phase_dir / 'request.json')
    if (request['input_sha256'] != inputs['input_sha256'] or request['candidate_sha256'] != candidate_hash
            or _hash(phase_dir / 'author.json') != request['author_packet_sha256']
            or _hash(author_path) != request['author_packet_sha256']):
        raise ValueError('saved author proposal or review-phase identity changed')
    packet = _json(phase_dir / 'author.json')['packet']
    if _author_errors(packet, legacy=True) or packet['song_txt'] != (phase_dir / 'song.txt').read_text():
        raise ValueError('frozen author proposal differs from its candidate')
    prior_findings = []
    if request.get('prior_review_sha256'):
        if (_hash(phase_dir / 'prior-review.json') != request['prior_review_sha256']
                or _hash(request['prior_review_path']) != request['prior_review_sha256']):
            raise ValueError('prior review context changed')
        prior_review = _json(phase_dir / 'prior-review.json')['packet']
        prior_findings = [*prior_review['findings'], *prior_review['unresolved']]
    if not any(row.get('phase_key') == key for row in state.setdefault('review_phases', [])):
        state['review_phases'].append({'directory': str(phase_dir), **phase})
        _write(state_path, state)
    candidate = phase_dir / 'song.txt'
    if phase.get('repair_sha256'):
        candidate = phase_dir / 'repair/song.txt'
        repair_author = phase_dir / 'repair/author.json'
        if _hash(candidate) != phase['repair_sha256'] or _hash(repair_author) != phase['repair_author_sha256']:
            raise ValueError('saved compiler repair artifacts changed')
        packet = _json(repair_author)['packet']
        if _author_errors(packet, legacy=True) or packet['song_txt'] != candidate.read_text():
            raise ValueError('saved compiler repair differs from its author packet')
        candidate_hash = phase['repair_sha256']
    result = {'slug': song_dir.name, 'status': 'held', 'issues': [], 'input_sha256': inputs['input_sha256'],
              'candidate_song_txt': str(candidate), 'validation_json': str(phase_dir / 'validation.json'),
              'review_json': str(phase_dir / 'review.json'), 'review_phase_json': str(phase_path),
              'rounds_used': state['rounds_used']}

    def finish(status='held'):
        phase['status'] = status
        if result['issues']:
            needs = _refresh(result['issues'])
            if needs:
                result['needs_refresh'] = needs
        state['issues'] = result['issues']
        state.pop('needs_refresh', None)
        if result.get('needs_refresh'):
            state['needs_refresh'] = result['needs_refresh']
        for field in ('candidate_song_txt', 'validation_json', 'review_json'):
            state[field] = result[field]
        state['review_phases'] = [({'directory': str(phase_dir), **phase} if row['phase_key'] == key else row)
                                  for row in state['review_phases']]
        if result['status'] == 'ready-for-release':
            artifacts = [candidate, phase_dir / 'validation.json', phase_dir / 'review.json',
                         phase_dir / 'request.json', phase_dir / 'author.json', phase_dir / 'song.txt', phase_dir / 'decisions.json']
            if phase.get('repair_sha256'):
                artifacts.append(phase_dir / 'repair/author.json')
            if request.get('prior_review_sha256'):
                artifacts.append(phase_dir / 'prior-review.json')
            state['accepted'] = {'input_sha256': inputs['input_sha256'],
                'artifacts': {str(path): _hash(path) for path in artifacts},
                'result': dict(result)}
        _write(phase_dir / 'result.json', result)
        _write(state_path, state)
        _write(author_dir / 'result.json', result)
        _write(phase_path, phase)
        return result

    def save_dispatch():
        _write(phase_path, phase)
        state['review_phases'] = [({'directory': str(phase_dir), **phase} if row['phase_key'] == key else row)
                                  for row in state['review_phases']]
        _write(state_path, state)

    if phase['status'] in {'author-started', 'reviewer-started'}:
        result['issues'] = ['Interrupted review-only dispatch has an unknown outcome; no automatic retry.']
        state['transport_hold'] = {'reason': result['issues'][0], 'phase': str(phase_path)}
        return finish('unknown-outcome')
    try:
        if _hash(candidate) != candidate_hash:
            raise ValueError('frozen candidate changed before review')
        upstream = [row for row in packet['unresolved'] if row['stage'] in {'source', 'timing'}]
        upstream.extend(row for row in prior_findings if row.get('stage', row.get('kind')) in {'source', 'timing', 'gloss'})
        if upstream:
            result['issues'] = upstream
            return finish()
        if time.time() >= phase['deadline_at']:
            result['issues'] = ['Explicit review phase deadline exhausted; original author allowance remains unchanged.']
            return finish()
        validation_path = phase_dir / 'validation.json'
        if phase.get('validation_sha256'):
            if _hash(validation_path) != phase['validation_sha256']:
                raise ValueError('private validation artifact changed')
            validation = _json(validation_path)
        else:
            if (phase_dir / 'sandbox').exists():
                shutil.rmtree(phase_dir / 'sandbox')  # Only this phase's interrupted deterministic scratch build.
            validation, _ = _validate(candidate, inputs, expected, phase_dir, phase['deadline_at'] - time.time())
            phase['validation_sha256'] = _hash(validation_path)
            phase['status'] = 'validated'
            _write(phase_path, phase)
        decision_issues = _decision_errors(packet, validation['compiled'], inputs) if validation['status'] == 'valid' else []
        repair_findings = [*validation['issues'], *decision_issues, *prior_findings]
        if (repair_findings and not validation.get('needs_refresh')
                and phase.get('author_calls', 0) < phase.get('max_revision_rounds', 0)):
            if time.time() >= phase['deadline_at']:
                result['issues'] = [*validation['issues'], 'Explicit phase deadline exhausted before compiler repair.']
                return finish()
            if _inputs(song_dir, model)['input_sha256'] != inputs['input_sha256']:
                raise ValueError('evidence changed before compiler repair')
            repair_prompt = _prompt('author', inputs, {'song_txt': candidate.read_text(),
                'findings': repair_findings, 'prior_research': packet['research'],
                'prior_author_unresolved': packet['unresolved'],
                'prior_sense_decisions': packet.get('sense_decisions', []),
                'repair_scope': 'Correct only the concrete compiler or prior reviewer findings and their necessary dependencies. '
                    'Preserve good English and all unaffected word glosses. Preserve exact verified source, '
                    'romanization, languages, order and onsets. Research only affected meanings or word divisions as needed. '
                    'Preserve linguistic units and legal native grapheme boundaries; at sandhi a native-piece '
                    'boundary may differ from its IAST boundary, as ADD_A_SONG explains. Never leave a '
                    'dependent vowel mark at a piece start or invent a new lyric to fix a character cut. '
                    'If compound tokens must be joined, retain the meanings of every member. '
                    'Prior research is supplied as claims to verify, not authority.'})
            phase.update(status='author-started', author_calls=1)
            save_dispatch()
            answer = run_codex(author_dir, repair_prompt, AUTHOR_SCHEMA, model=model,
                timeout_seconds=min(1800, max(.01, phase['deadline_at'] - time.time())))
            repair_dir = phase_dir / 'repair'
            _write(repair_dir / 'author.json', answer)
            phase['status'] = 'author-completed'
            _write(phase_path, phase)
            packet = answer['packet']
            errors = _schema_errors(packet, AUTHOR_SCHEMA)
            if errors:
                result['issues'] = errors
                return finish()
            candidate = repair_dir / 'song.txt'
            candidate.write_text(packet['song_txt'])
            candidate_hash = _hash(candidate)
            phase.update(repair_sha256=candidate_hash, repair_author_sha256=_hash(repair_dir / 'author.json'))
            phase.pop('validation_sha256', None)
            _write(phase_path, phase)
            result['candidate_song_txt'] = str(candidate)
            upstream = [row for row in packet['unresolved'] if row['stage'] in {'source', 'timing'}]
            if upstream:
                result['issues'] = upstream
                return finish()
            if _inputs(song_dir, model)['input_sha256'] != inputs['input_sha256']:
                raise ValueError('evidence changed during compiler repair')
            if time.time() >= phase['deadline_at']:
                result['issues'] = ['Explicit phase deadline exhausted after compiler repair.']
                return finish()
            shutil.copy2(validation_path, phase_dir / 'original-validation.json')
            shutil.rmtree(phase_dir / 'sandbox')
            validation, _ = _validate(candidate, inputs, expected, phase_dir, phase['deadline_at'] - time.time())
            phase.update(validation_sha256=_hash(validation_path), status='validated')
            _write(phase_path, phase)
        if validation['status'] != 'valid':
            result['issues'] = validation['issues']
            return finish()
        decision_issues = _decision_errors(packet, validation['compiled'], inputs)
        if decision_issues:
            result['issues'] = decision_issues
            return finish()
        decision_record = _decision_record(packet, validation['compiled'], inputs, candidate_hash)
        decision_path = phase_dir / 'decisions.json'
        if decision_path.exists() and _json(decision_path) != decision_record:
            raise ValueError('Frozen decision record changed')
        _write(decision_path, decision_record)
        result['decision_record_json'] = str(decision_path)
        decision_artifacts = {path: _hash(path) for path in (candidate.parent / 'author.json', decision_path)}
        prompt = _prompt('reviewer', inputs, {'decision_record': decision_record,
            'song_txt': candidate.read_text(), 'candidate_sha256': candidate_hash,
            'compiled': validation['compiled'], 'research': packet['research'], 'author_unresolved': packet['unresolved'],
            'subject_candidates': validation['subject_candidates'],
            'prior_findings': prior_findings,
            'proposal_context': {'mode': 'untrusted prior author proposal under current evidence and policy',
                                 'original_input_sha256': origin['input_sha256'], 'reason': phase['reason']}})
        if any(_hash(path) != digest for path, digest in decision_artifacts.items()):
            result['issues'] = ['Author or decision record changed during review; acceptance refused.']
            return finish()
        if (_inputs(song_dir, model)['input_sha256'] != inputs['input_sha256'] or _hash(candidate) != candidate_hash):
            raise ValueError('evidence or candidate changed before review dispatch')
        if time.time() >= phase['deadline_at']:
            result['issues'] = ['Explicit review phase deadline exhausted before reviewer dispatch.']
            return finish()
        if phase['status'] != 'reviewer-completed':
            phase.update(status='reviewer-started', reviewer_calls=1)
            save_dispatch()
            answer = run_codex(author_dir, prompt, REVIEW_SCHEMA, model=model,
                timeout_seconds=min(1800, max(.01, phase['deadline_at'] - time.time())))
            _write(phase_dir / 'review.json', answer)
            phase['review_sha256'] = _hash(phase_dir / 'review.json')
            phase['status'] = 'reviewer-completed'
            _write(phase_path, phase)
        review = _json(phase_dir / 'review.json')['packet']
        result['issues'] = _review_errors(review, candidate_hash, inputs, expected, decision_record)
        if result['issues']:
            return finish()
        if any(_hash(path) != digest for path, digest in decision_artifacts.items()):
            result['issues'] = ['Author or decision record changed during review; acceptance refused.']
            return finish()
        if (_inputs(song_dir, model)['input_sha256'] != inputs['input_sha256'] or _hash(candidate) != candidate_hash):
            raise ValueError('evidence or candidate changed during review; acceptance refused')
        if time.time() >= phase['deadline_at']:
            result['issues'] = ['Explicit review phase deadline exhausted; candidate remains unaccepted.']
            return finish()
        result['status'] = 'ready-for-release'
        return finish('accepted')
    except Exception as error:
        result['issues'] = [str(error)]
        if phase['status'] in {'author-started', 'reviewer-started'}:
            receipt = getattr(error, 'receipt', {})
            if not receipt or receipt.get('status') == 'unknown-outcome':
                state['transport_hold'] = {'reason': str(error), 'phase': str(phase_path)}
                return finish('unknown-outcome')
        return finish()


if __name__ == '__main__':
    if len(sys.argv) == 5 and sys.argv[1] == '--validate':
        _validate_worker(Path(sys.argv[2]), sys.argv[3], Path(sys.argv[4]))
    else:
        raise SystemExit('Internal validator only; use the intake editor command.')
