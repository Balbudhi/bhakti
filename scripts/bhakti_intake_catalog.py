"""Explicitly select accepted intake decisions for the existing local catalog.

A model's ready result is not catalog adjudication. This post-build operation
checks the installed reader, then promotes only an agent's explicit selection.
It never changes the reader, authoring pair, media, or original evidence.
"""
from __future__ import annotations
import copy
import re
from pathlib import Path

import audit_bhakti_contract as contract
import bhakti_intake as intake
import bhakti_intake_candidate as staging
import bhakti_song_editor as editor
import bhakti_translation_catalog as catalog
import bhakti_translation_decisions as decisions
import bhakti_pipeline as pipeline
import editorial_baselines


def _accepted_path(result, field, accepted):
    path = Path(result[field]).resolve()
    if accepted.get(str(path)) != editor._hash(path):
        raise ValueError('Accepted editorial artifact is missing or changed: ' + field)
    return path


def _catalog_packet(root, run_dir, slug):
    if not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', slug):
        raise ValueError('Invalid song slug')
    journal_path = run_dir/'staging'/slug/'state.json'
    if not journal_path.is_file():
        raise ValueError('Stage the accepted intake candidate before catalog selection')
    staged = intake.read(journal_path)
    if staged.get('slug') != slug or staged.get('status') != 'complete':
        raise ValueError('Catalog selection requires this song\'s completed staging receipt')
    staging._verify(staged, root, run_dir, complete=True)
    state = intake.read(run_dir/'editorial'/slug/'state.json')
    acceptance = state.get('accepted', {})
    result = acceptance.get('result', {})
    if acceptance.get('input_sha256') != staged['input_sha256'] or result.get('status') != 'ready-for-release':
        raise ValueError('Staged handoff does not match accepted editor result')
    accepted = staged['accepted_artifacts']
    if not result.get('decision_record_json'):
        return {'slug': slug, 'status': 'legacy-unrecorded', 'issues': ['This completed intake predates recorded sense decisions.']}
    record_path = _accepted_path(result, 'decision_record_json', accepted)
    record = intake.read(record_path)
    if record.get('schema_version') != 2 or record.get('status') != 'recorded':
        return {'slug': slug, 'status': 'legacy-unrecorded', 'issues': ['Legacy review does not certify recorded sense decisions.']}
    validation_path = _accepted_path(result, 'validation_json', accepted)
    review_path = _accepted_path(result, 'review_json', accepted)
    candidate_path = _accepted_path(result, 'candidate_song_txt', accepted)
    validation = intake.read(validation_path); review = intake.read(review_path)['packet']
    rows = record['sense_decisions']
    if (validation.get('status') != 'valid' or record['candidate_sha256'] != editor._hash(candidate_path)
            or record['input_sha256'] != staged['input_sha256']
            or record['compiled_words_sha256'] != editor._digest(validation['compiled']['lines'])
            or record['sense_decisions_sha256'] != editor._digest(rows)
            or review.get('schema_version') != 2 or review.get('status') != 'ready'
            or review.get('findings') or review.get('unresolved')
            or review.get('input_sha256') != staged['input_sha256']
            or review.get('candidate_sha256') != record['candidate_sha256']
            or review.get('sense_decisions_sha256') != record['sense_decisions_sha256']):
        raise ValueError('Decision record does not bind the accepted compiled reader and review')
    reader_path = root/'songs'/slug/'data.js'
    if not reader_path.is_file():
        raise ValueError('Build the staged song with song.py before catalog selection')
    reader_hash = editor._hash(reader_path)
    reader = contract.load_data(reader_path)
    if editor._hash(reader_path) != reader_hash:
        raise ValueError('Reader changed while loading catalog packet')
    compiled = validation['compiled']
    for key, field in (('SONG_LINES','lines'),('SONG_SEQUENCE','sequence'),('SONG_TIMINGS','timings')):
        if reader.get(key) != compiled[field]:
            raise ValueError('Adopted reader differs from accepted compiler: ' + key)
    # song.py build adds only these mechanical metadata fields to compile_song.
    # Validate actual current media routing rather than treating it as translation.
    metadata = copy.deepcopy(compiled['meta'])
    media = intake.read(root/'data/media.json').get('songs', {}).get(slug)
    metadata['audioSources'] = ([{'src': row['src'], 'type': row['type']} for row in media] if media
                                else pipeline.listener_audio_sources(root/'songs'/slug))
    metadata.update(timingStatus='start-only-reviewed', translationStatus='gloss-derived literal', sourceStatus='reviewed')
    if reader.get('SONG_META') != metadata:
        raise ValueError('Adopted reader metadata differs from the accepted compiler and build')
    editorial_baselines.assert_english_preserved(slug, reader['SONG_LINES'], root=root)
    packet = {'version': 1, 'status': 'catalog-selection-required', 'slug': slug,
        'reader_path': str(reader_path), 'reader_sha256': reader_hash,
        'decision_record_path': str(record_path), 'decision_record_sha256': editor._hash(record_path),
        'review_sha256': editor._hash(review_path), 'staging_sha256': editor._hash(journal_path),
        'candidate': reader, 'sense_decisions': rows,
        # Preserve original editor custody while adapting only JSON serialization
        # to the native bridge's canonical digest over the unchanged row values.
        'editor_sense_decisions_sha256': record['sense_decisions_sha256'],
        'sense_decisions_sha256': catalog._digest(rows), 'decision_evidence': record['evidence'],
        'catalog_rules': decisions.catalog_rules(),
        'owner_baseline_sha256': catalog._digest(editorial_baselines.load_baselines(root).get(slug)),
        'notice': 'Select useful reusable decisions explicitly. Author claims remain claims; untyped references need real native witnesses before catalog adoption.'}
    packet['packet_sha256'] = catalog._digest(packet)
    return packet


def catalog_packet(root: Path, run_dir: Path, slug: str) -> dict:
    """Read-only exact post-build review packet; no catalog or reader writes."""
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    with staging._lock(run_dir/'.workflow.lock'), staging._lock(run_dir/'.execution.lock'):
        return _catalog_packet(root, run_dir, slug)


def _proposals(packet, adjudication):
    if (not isinstance(adjudication, dict) or set(adjudication) != {
            'status', 'packet_sha256', 'reader_sha256', 'decision_record_sha256', 'review_sha256',
            'catalog_decision_indices', 'reviewer', 'reason', 'witnesses'}
            or adjudication['status'] != 'accepted'
            or any(not isinstance(adjudication[key], str) or not adjudication[key].strip() for key in ('reviewer','reason'))):
        raise ValueError('Explicit agent adjudication and selected indices are required')
    for key in ('packet_sha256','reader_sha256','decision_record_sha256','review_sha256'):
        if adjudication[key] != packet[key]:
            raise ValueError('Adjudication differs from exact post-build packet: ' + key)
    selected = adjudication['catalog_decision_indices']
    rows = packet['sense_decisions']
    if (not isinstance(selected, list) or any(type(i) is not int or not 0 <= i < len(rows) for i in selected)
            or selected != sorted(set(selected))):
        raise ValueError('Select sorted unique decision indices')
    refs = {ref for index in selected for ref in rows[index]['evidence_ids']}
    available = packet['decision_evidence']
    if not refs <= available.keys():
        raise ValueError('Selected decision references unknown original evidence')
    native = {ref: copy.deepcopy(available[ref]['record']) for ref in refs if available[ref]['kind'] == 'catalog_witness'}
    witnesses = adjudication['witnesses']
    if not isinstance(witnesses, list):
        raise ValueError('Witness attachments must be a list')
    seen = set()
    for witness in witnesses:
        if not isinstance(witness, dict) or not isinstance(witness.get('id'), str):
            raise ValueError('Invalid native witness attachment')
        ref = witness['id']
        if ref not in refs or ref in seen or (ref in native and witness != native[ref]):
            raise ValueError('Witness must bind one selected original reference without replacing admitted evidence')
        seen.add(ref); native[ref] = copy.deepcopy(witness)
    if refs != native.keys():
        raise ValueError('Untyped research, lookup or artifact reference requires an explicit file-backed native witness')
    exported = {**packet, 'sense_decision_evidence': [native[ref] for ref in sorted(native)]}
    return decisions.build_proposals(exported, selected)


def adopt_decisions(root: Path, run_dir: Path, slug: str, adjudication: dict) -> dict:
    """Explicit catalog-only adoption; partial native writes resume idempotently."""
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    with staging._lock(run_dir/'.workflow.lock'), staging._lock(run_dir/'.execution.lock'):
        packet = _catalog_packet(root, run_dir, slug)
        directory = run_dir/'catalog'/slug
        if packet['status'] != 'catalog-selection-required':
            raise ValueError('Legacy intake has no recorded decisions to adopt')
        proposals = _proposals(packet, adjudication)
        manifest = {'version': 1, 'root': str(root), 'run_dir': str(run_dir), 'slug': slug,
            'packet': packet, 'adjudication': adjudication, 'proposals': proposals,
            'catalog_root': str(catalog.catalog_root(root)),
            'bridge_sha256': editor._hash(Path(__file__)),
            'projection_sha256': editor._hash(Path(decisions.__file__))}
        manifest_path = directory/'manifest.json'; state_path = directory/'state.json'
        if manifest_path.exists():
            if intake.read(manifest_path) != manifest:
                raise ValueError('Existing catalog journal belongs to a different packet or adjudication')
            state = intake.read(state_path)
            if state and state.get('manifest_sha256') != editor._hash(manifest_path):
                raise ValueError('Catalog journal manifest changed')
            if state.get('status') == 'catalog-adopted':
                if state.get('decision_ids') != [catalog._digest(proposal) for proposal in proposals]:
                    raise ValueError('Catalog completion decisions differ from adjudicated proposals')
                for proposal, record_id in zip(proposals, state['decision_ids']):
                    checked = catalog.check(catalog.catalog_root(root), record_id, query=proposal['query'])
                    if not checked['current']:
                        raise ValueError('Adopted catalog decision is no longer current')
                if len(state['decision_ids']) != len(proposals):
                    raise ValueError('Catalog completion population changed')
                return {**state, 'cached': True}
        else:
            # Preflight all selections and witnesses before the first catalog write.
            intake.write(manifest_path, manifest)
        state = {'slug': slug, 'status': 'catalog-pending', 'manifest_sha256': editor._hash(manifest_path),
                 'decision_ids': [], 'receipt_json': str(state_path), 'cached': False}
        intake.write(state_path, state)
        try:
            ids = decisions.promote(root, proposals, adjudication) if proposals else []
            # An external non-cooperating writer cannot turn drift into acceptance.
            if _catalog_packet(root, run_dir, slug)['packet_sha256'] != packet['packet_sha256']:
                raise ValueError('Adopted reader or evidence changed during catalog promotion')
            state.update(status='catalog-adopted', decision_ids=ids)
        except Exception as error:
            state['issues'] = [type(error).__name__ + ': ' + str(error)]
        intake.write(state_path, state)
        return state
