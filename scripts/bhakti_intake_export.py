"""Export private intake evidence to a manual song.txt draft; never write English.

The caller owns media adoption and publication. This bridge only writes private
authoring files. Any ambiguous mapping, unresolved evidence, or existing manual
file yields a visible hold, never a guessed word division or an overwrite.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any

import source_word_map
from bhakti_handoff_annotations import handoff_input_paths, project_audit

LANGUAGES = {"Hindi": "hi", "Marathi": "mr", "Punjabi": "pa", "Braj": "bra", "Kannada": "kn",
             "Sanskrit": "sa", "Telugu": "te", "Tamil": "ta", "Odia": "or", "Gujarati": "gu",
             "Awadhi": "awa", "Bengali": "bn", "Rajasthani": "raj", "Urdu": "ur", "Maithili": "mai"}
SECTIONS = {"invocation", "refrain", "verse", "bridge", "closing", "spoken", "instrumental"}


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"{path.name}: expected an object")
    return value


def _scalar(value: Any, label: str) -> str:
    if not isinstance(value, str) or any(c in value for c in '\r\n|'):
        raise ValueError(f"{label}: expected one text row without a pipe")
    return value.strip()


def _list(value: Any, label: str) -> list[str]:
    if not isinstance(value, list):
        raise ValueError(f"{label}: expected a list")
    return [_scalar(item, label) for item in value]


def _indexed(rows: Any, label: str) -> dict[str, dict]:
    if not isinstance(rows, list) or not rows:
        raise ValueError(f"{label}: missing rows")
    result = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError(f"{label}: invalid row")
        key = row.get('id')
        if not isinstance(key, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', key) or key in result:
            raise ValueError(f"{label}: invalid or repeated line id {key!r}")
        result[key] = row
    return result


def _draft(source: dict, job: dict, audit: dict, timing: dict, gloss: dict, review: dict) -> tuple[str, dict]:
    packet = audit['packet']
    if packet.get('uncertainties') or audit.get('validation_errors'):
        raise ValueError(f"source uncertainties: {packet.get('uncertainties') or audit.get('validation_errors')}")
    if timing.get('validation_errors') or timing.get('uncertain_occurrence_ids'):
        raise ValueError(f"timing unresolved: {timing.get('validation_errors') or timing.get('uncertain_occurrence_ids')}")
    lines = _indexed(packet.get('verified_lines'), 'source')
    glosses = _indexed(gloss.get('packet', {}).get('glosses'), 'glosses')
    if set(lines) != set(glosses):
        raise ValueError('source and gloss line IDs differ')
    languages = _list(job.get('languages') or packet.get('metadata', {}).get('languages'), 'languages')
    languages = [next((name for name, code in LANGUAGES.items() if lang == code), lang) for lang in languages]
    if not languages or any(lang not in LANGUAGES for lang in languages):
        raise ValueError('languages require a supported reviewed language')
    title = _scalar(job.get('displayTitle') or job.get('title') or '', 'title')
    subjects = _list(job.get('subjectTags', []), 'subjects')
    # URL-only jobs are usable handoffs: the agent supplies reviewed display
    # metadata alongside English. Never promote an upload title or guess tags.
    review['manual_metadata_fields'] = [field for field, value in [('title', title), ('subjects', subjects)] if not value]
    metadata = {'title': title}
    for field in ('writer', 'singer', 'composer', 'musicDirector', 'ensemble'):
        metadata[field] = _scalar(job.get(field) or '', field)
        if 'traditional' in metadata[field].lower():
            raise ValueError(f'{field}: name a supported person or leave this role blank')
    metadata.update(languages=', '.join(languages), subjects=', '.join(subjects),
                    aliases=', '.join(_list(job.get('searchAliases', []), 'aliases')),
                    source=_scalar(source.get('source_url') or job.get('sourceUrl') or '', 'source URL'))
    text = ['# Intake draft: review source, word meanings, credits, and timing; write the English yourself.',
            '# Empty en: fields intentionally prevent building or publishing this draft.']
    text.extend(f'{key}: {value}' for key, value in metadata.items())
    for key, line in lines.items():
        row = glosses[key]
        if row.get('uncertainty'):
            raise ValueError(f"{key}: gloss uncertainty: {row['uncertainty']}")
        if line.get('kind') == 'instrumental':
            if (line.get('source_text', '').strip() or line.get('roman', '').strip()
                    or row.get('word_glosses') != []):
                raise ValueError(f'{key}: instrumental row contains performed words')
            review['source_maps'][key] = []
            review['semantic_frames'][key] = row.get('semantic_frame', {})
            text.extend(['', f'[{key} instrumental lang=und]', 'en:', 'src:', 'rom:', 'note:'])
            continue
        words = row.get('word_glosses')
        if not isinstance(words, list) or not words or any(not isinstance(word, dict) for word in words):
            raise ValueError(f'{key}: missing word glosses')
        native = _scalar(line.get('source_text'), f'{key} source')
        roman = _scalar(line.get('roman'), f'{key} roman')
        if not native or not roman:
            raise ValueError(f'{key}: empty source or roman text')
        for word in words:
            for field in ('roman', 'gloss'):
                if not _scalar(word.get(field), f'{key} {field}'):
                    raise ValueError(f'{key}: blank {field}')
        # Preserve a model's verified lexical subdivision, but never align it by
        # whitespace zip when a native compound covers several roman words.
        try:
            mapped = source_word_map.build_source_words(native, words)
        except RuntimeError as error:
            mapped = []
            review['issues'].append(f'{key}: source mapping needs reviewed native pieces: {error}')
        review['source_maps'][key] = mapped
        errors = source_word_map.validate_source_words(native, words, mapped)
        directly_representable = not errors and len(mapped) == len(words) and all(item['wordIndices'] == [i] for i, item in enumerate(mapped))
        if not directly_representable:
            review['issues'].append(f'{key}: source compound division requires reviewed native pieces; see source_maps')
        # A gloss must not silently replace or omit a romanized word.
        actual = source_word_map.lexical_tokens(' '.join(word['roman'] for word in words))
        expected = source_word_map.lexical_tokens(roman)
        lexical = line.get('lexical_tokens')
        if lexical is not None:
            if not isinstance(lexical, list) or any(not isinstance(token, str) for token in lexical):
                raise ValueError(f'{key}: invalid source lexical_tokens')
            expected = source_word_map.lexical_tokens(' '.join(lexical))
        if actual != expected:
            raise ValueError(f'{key}: gloss roman tokens differ from audited text')
        kind = line.get('kind', 'verse')
        source_language = line.get('sourceLanguage')
        declared_language = line.get('language')
        if (source_language and declared_language
                and LANGUAGES.get(source_language, source_language) != LANGUAGES.get(declared_language, declared_language)):
            raise ValueError(f'{key}: conflicting sourceLanguage and language')
        language = source_language or declared_language or languages[0]
        code = LANGUAGES.get(language, language)
        if kind not in SECTIONS or code not in LANGUAGES.values():
            raise ValueError(f'{key}: unresolved section or language')
        text.extend(['', f'[{key} {kind} lang={code}]'])
        for index, word in enumerate(words):
            piece = mapped[index]['text'] if directly_representable else ''
            text.append(f"{word['roman']} | {word['gloss']} | {piece}")
        text.extend(['en:', f'src: {native}', f'rom: {roman}'])
        note = row.get('grammar_note') or ''
        if not isinstance(note, str):
            raise ValueError(f'{key}: invalid grammar note')
        text.append('note: ' + ' '.join(note.split()))
        review['semantic_frames'][key] = row.get('semantic_frame', {})

    blocks = []
    counts: dict[str, int] = {}
    order = packet.get('performance_order')
    if not isinstance(order, list) or not order:
        raise ValueError('missing performed order')
    for occurrence in order:
        if not isinstance(occurrence, dict) or occurrence.get('line_id') not in lines:
            raise ValueError('performed order references an unknown line')
        ref = occurrence['line_id']
        counts[ref] = counts.get(ref, 0) + 1
        if occurrence.get('occurrence') != counts[ref]:
            raise ValueError(f'{ref}: performed occurrence numbers are incomplete or unordered')
        if blocks and blocks[-1]['ref'] == ref:
            blocks[-1]['repeats'] += 1
        else:
            blocks.append({'ref': ref, 'repeats': 1})
    if set(counts) != set(lines):
        raise ValueError('source includes lines absent from the performed order')
    sequence = timing.get('sequence')
    if not isinstance(sequence, list) or len(sequence) != len(blocks):
        raise ValueError('timing does not cover every displayed occurrence')
    duration = timing.get('duration_seconds')
    if type(duration) not in (int, float) or not math.isfinite(duration) or duration <= 0:
        raise ValueError('timing lacks a valid audio duration')
    starts = []
    for i, (block, measured) in enumerate(zip(blocks, sequence)):
        if not isinstance(measured, dict) or any(measured.get(k) != block[k] for k in ('ref', 'repeats')):
            raise ValueError(f'timing occurrence {i}: source reference or repeat count differs')
        if measured.get('section') != lines[block['ref']].get('kind', 'verse'):
            raise ValueError(f'timing occurrence {i}: section differs')
        start = measured.get('start')
        if (type(start) not in (int, float) or not math.isfinite(start) or not 0 <= start < duration
                or starts and round(start, 2) <= round(starts[-1], 2)):
            raise ValueError(f'timing occurrence {i}: non-increasing or invalid first-syllable start')
        starts.append(start)
    refs = [f"{block['ref']}*{block['repeats']}" for block in blocks]
    text.extend(['', 'order: ' + ' '.join(refs), ''])
    # song.py build subtracts 20 ms from local alignment positions. These packet
    # starts already denote first syllables; compensate exactly once at export.
    # Quantize before compensation: otherwise floating-point addition/subtraction
    # can flip a half-centisecond onset across build's final rounding boundary.
    align = {'order': refs, 'starts': [round(round(start, 2) + .02, 2) for start in starts],
             'intake_measured_starts': starts, 'intake_note': 'Includes +0.02 seconds to compensate song.py build; public starts rounded to 0.01 second.'}
    return '\n'.join(text), align


def _write_new(path: Path, content: str) -> None:
    with path.open('x') as handle:
        handle.write(content)


def _hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export_song(song_dir: Path, output_dir: Path) -> dict[str, Any]:
    """Export reviewed packets for manual English; preserve every existing draft.

    Returns status, issues, and private paths. A held result is not publishable.
    Existing manual files produce uniquely named candidates, never replacement.
    Metadata comes from .transcription/intake-job.json, not upload credit guesses.
    """
    song_dir, output_dir = Path(song_dir), Path(output_dir)
    private = song_dir / '.transcription'
    packets = private / 'pipeline'
    output_dir.mkdir(parents=True, exist_ok=True)
    review: dict[str, Any] = {'source_directory': str(song_dir.resolve()), 'source_maps': {}, 'semantic_frames': {}, 'issues': []}
    result: dict[str, Any] = {'status': 'held', 'issues': review['issues']}
    try:
        inputs = handoff_input_paths(song_dir)
        review['input_hashes'] = {name: _hash(path) for name, path in inputs.items()}
        audited = project_audit(song_dir, _read(packets / '02-transcript-audit.json'))
        for previous in output_dir.glob('intake-handoff-*.json'):
            try:
                receipt = _read(previous)
                if (receipt.get('status') == 'manual-translation-required'
                        and receipt.get('source_directory') == review['source_directory']
                        and receipt.get('input_hashes') == review['input_hashes']
                        and receipt.get('generated_hashes') == {name: _hash(output_dir / name) for name in ('song.txt', 'align.json')}):
                    cached = _read(output_dir / 'align.json')
                    measured = _read(packets / '03-timing.json')['sequence']
                    if ([max(0, round(start - .02, 2)) for start in cached['starts']]
                            != [round(row['start'], 2) for row in measured]):
                        continue  # Old compensation may drift at a rounding boundary.
                    return {'status': 'manual-translation-required', 'issues': [], 'cached': True,
                            'song_txt': str(output_dir / 'song.txt'), 'align_json': str(output_dir / 'align.json'),
                            'review_json': str(previous), 'manual_metadata_fields': receipt.get('manual_metadata_fields', [])}
            except (OSError, ValueError, KeyError, TypeError):
                continue  # A broken or edited old receipt cannot authorize reuse.
        text, align = _draft(_read(private / 'source.json'), _read(private / 'intake-job.json'),
                             audited, _read(packets / '03-timing.json'),
                             _read(packets / '04-glosses.json'), review)
        result['manual_metadata_fields'] = review['manual_metadata_fields']
        song_path, align_path = output_dir / 'song.txt', output_dir / 'align.json'
        if song_path.exists() or align_path.exists():
            review['issues'].append('Existing manual authoring files preserved; review the candidates before adoption.')
            index = 1
            while (output_dir / f'song.candidate-{index}.txt').exists() or (output_dir / f'align.candidate-{index}.json').exists():
                index += 1
            song_path, align_path = output_dir / f'song.candidate-{index}.txt', output_dir / f'align.candidate-{index}.json'
            result.update(candidate_song_txt=str(song_path), candidate_align_json=str(align_path))
        else:
            result.update(status='held' if review['issues'] else 'manual-translation-required', song_txt=str(song_path), align_json=str(align_path))
        _write_new(song_path, text)
        _write_new(align_path, json.dumps(align, ensure_ascii=False, indent=2) + '\n')
        review['generated_hashes'] = {path.name: _hash(path) for path in (song_path, align_path)}
        review['generated_paths'] = {'song_txt': str(song_path.resolve()), 'align_json': str(align_path.resolve())}
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as error:
        result['status'] = 'held'
        review['issues'].append(str(error))
    review['status'] = result['status']
    index = 1
    while (output_dir / f'intake-handoff-{index}.json').exists():
        index += 1
    review_path = output_dir / f'intake-handoff-{index}.json'
    _write_new(review_path, json.dumps(review, ensure_ascii=False, indent=2) + '\n')
    result['review_json'] = str(review_path)
    return result
