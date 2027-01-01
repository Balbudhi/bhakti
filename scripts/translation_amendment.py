"""Prepare source-reviewed translation amendments to existing assessed readers.

Inspect changed readers against HEAD. Rehearse private review files before
applying once per batch. See docs/ADD_A_SONG.md. Applies registry changes
only. Passage review and release remain separate.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import re
import subprocess
from pathlib import Path

import editorial_baselines
import bhakti_shuffle_profiles as p
import search_song_subjects as subjects
import song_moves
from bhakti_boundary_timebase import boundary_transaction

ROOT = Path(__file__).resolve().parents[1]
SPOKEN = 'data/spoken-passages.json'
SUBJECTS = 'data/subject-tag-review.json'
BASELINES = 'data/editorial_baselines.json'
COMMON = (p.TEXT_REPAIRS, SUBJECTS, p.POLICY, p.REVIEWS)
WRITABLE = (*COMMON, *p.REPAIR_TABLES)
INPUTS = (*COMMON, BASELINES, p.LANGUAGE_REVISIONS, p.TAXONOMY,
          'data/media.json', 'data/playback-levels.json', 'data/song_tag_overrides.json')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def reason(value):
    require(isinstance(value, str) and value.strip(), 'missing written reason')
    return value.strip()


def append(old, new):
    return (old + ' ' + reason(new)).strip()


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + '\n'


def git(*args):
    result = subprocess.run(['git', *args], cwd=ROOT, capture_output=True)
    if result.returncode:
        raise ValueError(result.stderr.decode().strip() or 'cannot read HEAD')
    return result.stdout.decode()


def spoken_hash(reader):
    """Same ordered performance and word links checked by test_all_line_seeks.js."""
    rows = [[row['ref'], row.get('repeats') or 1, line['source'], line['english']]
            for row in reader['SONG_SEQUENCE'] if row['section'] == 'spoken'
            for line in [reader['SONG_LINES'][row['ref']]]]
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def changes(old, new, *, spoken_review=None):
    """Only named translation fields on performed lines with the required reviews may differ.

    A line's question mark explains its English, so the two are corrected in one review.
    """
    def stable(row):
        meta = {k: v for k, v in row['SONG_META'].items() if k != 'imageNotes'}
        return {**{k: v for k, v in row.items() if k != 'SONG_LINES'}, 'SONG_META': meta}

    # JSON true and 1 must not compare equal in timings, tokens or sequence.
    require(p.digest(stable(old)) == p.digest(stable(new)), 'metadata, sequence or timings changed')
    a, b = old['SONG_LINES'], new['SONG_LINES']
    require(a.keys() == b.keys(), 'line ids changed')
    blocked = {x['ref'] for x in old['SONG_SEQUENCE'] if x['section'] == 'instrumental'}
    spoken = {x['ref'] for x in old['SONG_SEQUENCE'] if x['section'] == 'spoken'}
    if spoken_review is None:
        blocked.update(spoken)
    else:
        require(isinstance(spoken_review, dict) and spoken_review.get('sha256') == spoken_hash(new),
                'missing or stale separate spoken review')
        reason(spoken_review.get('reason'))
    performed = {x['ref'] for x in old['SONG_SEQUENCE']}
    out = {}
    for key, line in b.items():
        if p.digest(a[key]) == p.digest(line):
            continue
        require(key in performed and key not in blocked,
                f'{key} requires separate spoken, instrumental or unused line review')
        expected = copy.deepcopy(a[key])
        notes = {}

        def compare(was, now, fields, prefix=''):
            for field in fields:
                if field not in now or p.digest(was.get(field)) == p.digest(now[field]):
                    continue
                value = now[field]
                kind = bool if field == 'preserve_in_english' else str
                require(type(value) is kind, f'{key}: invalid {field}')
                if field in ('gloss', 'english'):
                    require(value.strip(), f'{key}: empty {field}')
                notes[prefix + field] = [was.get(field), value]
                was[field] = value

        compare(expected, line, ('english', 'grammarNote'))
        for i, (was, now) in enumerate(zip(expected['words'], line['words'])):
            compare(was, now, ('gloss', 'concept_key', 'preserve_in_english'), f'{i}/{now["roman"]}/')
        require(p.digest(expected) == p.digest(line),
                f'{key} changes source, tokenization or other unsupported fields')
        if line.get('nameTable') is True:
            # Each name has its own short visible gloss. The dots separate
            # table entries and are not sung words.
            display = ' · '.join('{' + str(i) + ':' + word['gloss'] + '}'
                                 for i, word in enumerate(line['words']))
            require(line['english'] == display, f'{key}: name table and visible glosses disagree')
        elif 'english' in notes:
            links = re.compile(r'\{([0-9]+(?:,[0-9]+)*):[^{}]*\}')
            groups = [set(map(int, ids.split(','))) for ids in links.findall(line['english'])]
            require(not links.sub('', line['english']).strip() and all(len(group) <= 3 for group in groups)
                    and set().union(*groups) == set(range(len(line['words'])))
                    and p.meaning('english', line['english']).strip(), f'{key}: invalid English word links')
        out[key] = {'source': line['source'], **notes}
    was, now = (row['SONG_META'].get('imageNotes', {}) for row in (old, new))
    for key in sorted(was.keys() | now.keys()):
        if p.digest(was.get(key)) == p.digest(now.get(key)):
            continue
        require(key in out, f'{key}: a question mark changes here only together with its line')
        out[key]['imageNote'] = [was.get(key), now.get(key)]
    if spoken_review is not None:
        require(spoken.intersection(out), 'use ordinary amendment for changes outside speech')
    require(out, 'no changed lines since HEAD')
    return out


def checked_list(item, name, allowed):
    keys = item.get(name, [])
    require(isinstance(keys, list) and len(keys) == len(set(keys)) and set(keys) <= set(allowed),
            f'{name} needs unique previously reviewed entries from {list(allowed)}')
    return keys


def merge(previous, old, new, diff, item):
    ev = copy.deepcopy(previous or {
        'reviewer': {'kind': 'assistant-source-review', 'reason': ''},
        'beforeLines': {}, 'afterLines': {}, 'lineEvidence': {}, 'featureDispositions': []})
    review = ev['reviewer']
    review['reason'] = append(review['reason'], item['reason'])
    evidence = item['lineEvidence']
    require(isinstance(evidence, dict) and set(evidence) == set(diff),
            f'lineEvidence must cover exactly {list(diff)}')
    for key in diff:
        before = ev['beforeLines'].setdefault(key, old['SONG_LINES'][key])
        after = new['SONG_LINES'][key]
        text = append(ev['lineEvidence'].get(key, ''), evidence[key])
        if before == after:
            for field in ('beforeLines', 'afterLines', 'lineEvidence'):
                ev[field].pop(key, None)
            review['reason'] += f' Reverted {key} to assessed wording. ' + reason(evidence[key])
        else:
            ev['afterLines'][key] = after
            ev['lineEvidence'][key] = text
    require(ev['beforeLines'], 'complete reversal requires separate removal review')
    prior = ev['featureDispositions']
    ids = [row['id'] for row in prior]
    keep = checked_list(item, 'confirmFeatures', [i for i in ids if ids.count(i) == 1])
    explicit = item.get('featureDispositions', [])
    require(isinstance(explicit, list), 'expected explicit feature disposition list')
    ev['featureDispositions'] = [r for r in prior if r['id'] in keep] + explicit
    if not ev['featureDispositions']:
        require('emptyFeatureDisposition' in item,
                'review all features or explain an empty classification in emptyFeatureDisposition')
        ev['emptyFeatureDisposition'] = reason(item['emptyFeatureDisposition'])
    else:
        require('emptyFeatureDisposition' not in item, 'features exist')
    return ev


def update_tags(tags, candidates, reader, item):
    confirmed = set(checked_list(item, 'confirmDismissals', tags))
    fresh = item.get('dismiss', {})
    require(isinstance(fresh, dict) and not confirmed.intersection(fresh)
            and confirmed.union(fresh) == set(candidates),
            f'review exactly these subject candidates: {list(candidates)}')
    for name in candidates:
        if name in confirmed:
            require(tags[name]['decision'] == 'dismiss', f'{name} not dismissed')
            reason(tags[name]['reason'])
            tags[name]['inputHash'] = subjects.subject_input_hash(reader, name)
        else:
            tags[name] = {'decision': 'dismiss', 'inputHash': subjects.subject_input_hash(reader, name),
                          'reason': reason(fresh[name])}


def review(slug, old, new, db, item=None):
    require(slug not in db[BASELINES]['songs'], 'protected editorial baseline')
    receipt = db[SPOKEN]['songs'].get(slug, {}) if SPOKEN in db else None
    diff = changes(old, new, spoken_review=receipt)
    queue = song_moves.queue_id(slug)
    record = db[p.REVIEWS]['profiles'].get(queue)
    require(record and 'semantic' in record, 'existing semantic assessment required')
    policy, taxonomy = db[p.POLICY], db[p.TAXONOMY]
    part = record['semantic']
    media = p.recording_sha256(ROOT, slug, new)

    def read_table(path):
        return db[str(path.relative_to(ROOT))]

    def validate(reader):
        public = p.project_song_profile(queue, slug, reader, taxonomy, media, record,
                                        required=True, qualification=policy, root=ROOT, registry_reader=read_table)
        require('editorialTextRevision' not in public['semantic'] and 'lineEvidence' not in public['semantic'],
                'private evidence in public profile')

    validate(old)
    receipts = p.repair_songs(ROOT, slug, read_table)
    prior = receipts.get(slug)
    require((slug in receipts) == ('editorialTextRevision' in part), 'unbound prior receipt')
    target = policy['methods']['semantic'].get('languageSupplements', {}).get(part['inputHash'])
    require(target is None or target.get('slug') == slug, 'language supplement belongs to another reader')
    registry = db[SUBJECTS]
    tags = registry['decisions'].get(slug, {})
    candidates = {row['candidateTag']: row['problem'] for row in
                  subjects.check_candidates({slug: new}, registry)['unresolved']}
    binding = p.digest([old, new, record, prior, tags, target])
    if receipt is not None:
        binding = p.digest([binding, receipt])
    if item is None:
        return {'binding': binding, 'changes': diff, 'features': part['features'],
                'priorDispositions': prior['featureDispositions'] if prior else [],
                'languageReasonRequired': target is not None,
                'subjectCandidates': {name: tags.get(name, {}).get('reason') for name in candidates}}
    extra = set(item) - {'binding', 'reason', 'lineEvidence', 'featureDispositions', 'confirmFeatures',
                         'emptyFeatureDisposition', 'dismiss', 'confirmDismissals', 'languageReason'}
    require(not extra, f'unknown review fields {extra}')
    require(item['binding'] == binding, 'stale evidence binding, inspect again')
    original = p._before_language_revision(ROOT, slug, old, part, read_table)
    corrected = p._before_language_revision(ROOT, slug, new, part, read_table)
    ev = merge(prior, original, corrected, diff, item)
    receipts[slug] = ev
    update_tags(tags, candidates, new, item)
    if tags:
        registry['decisions'][slug] = tags
    require(subjects.check_candidates({slug: new}, registry)['passed'], 'subject check failed')
    # Construct only the amendment checked by project_song_profile. Neither the
    # immutable original assessment nor a new external assessment is needed here.
    hashes = {'inputHash': p.semantic_input_hash(corrected, taxonomy), 'evidenceHash': p.digest(ev)}
    part['editorialTextRevision'] = {'version': 1, 'priorLines': ev['beforeLines'],
                                     'originalInputHash': part['inputHash'],
                                     'baseFeaturesHash': p.digest(part['features']), **hashes}
    if target is not None:
        target['textReview'] = {**hashes, 'reason': reason(item['languageReason'])}
    else:
        require('languageReason' not in item, 'no language supplement applies')
    validate(new)
    if prior:
        # Each stored factor is relative to the original assessment, not cumulative.
        def factors(receipt):
            return {(r['facet'], r['id'], r.get('role')): r['factor'] for r in receipt['featureDispositions']}
        allowed = factors(prior)
        require(all(value <= allowed[key] for key, value in factors(ev).items()),
                'an amendment cannot increase a previously reduced feature')
    return {'reviewed': list(diff), 'subjects': list(candidates), 'languageReview': target is not None}


def install(root, inputs, outputs):
    root = root.resolve()
    require(set(outputs) <= set(WRITABLE), 'output outside registries')
    done = []
    try:
        for name, text in outputs.items():
            require((root / name).resolve() == root / name and (root / name).read_bytes() == inputs[name],
                    f'{name} changed during install')
            done.append(name)  # a failure may arrive just after the rename
            p.atomic_text(root / name, text)
        # An editor outside the lock may have changed an earlier output or reader.
        for name, before in inputs.items():
            expected = outputs[name].encode() if name in outputs else before
            require((root / name).resolve() == root / name and (root / name).read_bytes() == expected,
                    f'{name} changed during install')
    except BaseException as exc:
        conflicts = []
        for name in reversed(done):
            try:
                if (root / name).resolve() != root / name:
                    conflicts.append(name)
                    continue
                current = (root / name).read_bytes()
                if current == outputs[name].encode():
                    p.atomic_text(root / name, inputs[name].decode())
                elif current != inputs[name]:
                    conflicts.append(name)
            except OSError:
                conflicts.append(name)
        if conflicts:
            raise RuntimeError(f'{exc}. Check files that could not be restored: {conflicts}') from exc
        raise


def run(slugs, evidence=None, apply=False, *, spoken_review=False):
    require(slugs and len(set(slugs)) == len(slugs) and
            all(re.fullmatch(r'[a-z0-9][a-z0-9-]*', x) for x in slugs), 'invalid or duplicate slugs')
    require(not apply or evidence is not None, 'apply requires review files')
    require(evidence is None or set(slugs) == set(evidence), 'review scope differs from request')
    require(Path(git('rev-parse', '--show-toplevel').strip()).resolve() == ROOT,
            'run the copy of song.py in the target checkout')
    paths = {slug: f'songs/{slug}/data.js' for slug in slugs}
    head = git('rev-parse', 'HEAD').strip()
    names = (*INPUTS, 'data/song_moves.json', 'data/preserved_terms.json', *paths.values())
    if spoken_review:
        names += (SPOKEN,)
    require(all((ROOT / name).resolve() == ROOT / name for name in names), 'symlink in amendment inputs')
    raw = {name: (ROOT / name).read_bytes() for name in names}
    index = p.read_json(ROOT / p.TEXT_REPAIRS)
    tables = sorted({p.repair_path(index, slug) for slug in slugs})
    for name in tables:
        if name not in raw:
            require((ROOT / name).resolve() == ROOT / name, 'symlink in amendment inputs')
            raw[name] = (ROOT / name).read_bytes()
    require(raw[BASELINES] == git('show', f'{head}:{BASELINES}').encode(),
            'editorial baseline registry changed since HEAD')
    editorial_baselines.load_baselines(ROOT)
    # Check only the requested readers. The release audit also compares the rebuilt catalogue.
    from audit_bhakti_contract import audit_song
    for slug in slugs:
        report = audit_song(ROOT / 'songs' / slug)
        require(report['status'] == 'ready', f"{slug}: " + '\n'.join(report['problems']))
    policy, records, taxonomy = p._configuration(ROOT)
    db = {p.POLICY: policy, p.REVIEWS: records, p.TAXONOMY: taxonomy, p.TEXT_REPAIRS: index}
    db.update({name: p.read_json(ROOT / name) for name in (*INPUTS, *tables) if name not in db})
    if spoken_review:
        db[SPOKEN] = json.loads(raw[SPOKEN])
    before = p.parse_javascript_sources({s: git('show', f'{head}:{path}') for s, path in paths.items()})
    after = p.parse_javascript_sources({s: raw[path].decode() for s, path in paths.items()})
    summary = {}
    for slug in slugs:
        try:
            item = evidence[slug] if evidence is not None else None
            require(evidence is None or isinstance(item, dict), 'expected review object')
            summary[slug] = review(slug, before[slug], after[slug], db, item)
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(f'{slug}: {exc}') from exc
    if evidence is None:
        return summary
    changed = {*tables, p.REVIEWS}
    if any(row['subjects'] for row in summary.values()):
        changed.add(SUBJECTS)
    if any(row['languageReview'] for row in summary.values()):
        changed.add(p.POLICY)
    outputs = {k: encode(db[k]) for k in WRITABLE if k in changed}
    if apply:
        with boundary_transaction(ROOT / 'data'):
            require(head == git('rev-parse', 'HEAD').strip(), 'HEAD changed')
            for name, expected in raw.items():
                require((ROOT / name).resolve() == ROOT / name and (ROOT / name).read_bytes() == expected,
                        f'{name} changed during review')
            install(ROOT, raw, outputs)
    return {'applied' if apply else 'wouldWrite': list(outputs), 'results': summary}


def main(arguments):
    parser = argparse.ArgumentParser(prog='song.py amend', description=__doc__, allow_abbrev=False,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--spoken-review', action='store_true',
                        help='require a separate current spoken decision for each selected reader')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--inspect', action='store_true', help='list changes and needed decisions for SLUG ...')
    mode.add_argument('--apply', action='store_true', help='install the reviewed batch (default is dry run)')
    parser.add_argument('inputs', nargs='+', metavar='SLUG|REVIEW.json')
    options = parser.parse_args(arguments)
    try:
        if options.inspect:
            print(encode(run(options.inputs, spoken_review=options.spoken_review)), end='')
            return
        reviews = {}
        for path in options.inputs:
            entries = p.read_json(Path(path))
            require(isinstance(entries, dict) and entries and not reviews.keys() & entries.keys(),
                    f'empty or duplicate song reviews in {path}')
            reviews.update(entries)
        print(encode(run(list(reviews), reviews, options.apply, spoken_review=options.spoken_review)), end='')
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, AttributeError,
            subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
