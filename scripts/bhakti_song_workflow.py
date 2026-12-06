"""Compose bounded audio intake with subscription-backed editorial work.

One supported run owns immutable settings. The intake coordinator owns audio
state and paid requests; the editor owns per-song attempts and drafts. This
module only sequences their public operations and holds the shared run lock
while editors read accepted evidence. Model workers never publish files.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import fcntl
import math
from pathlib import Path

import bhakti_intake as intake


def editor_settings(*, model='gpt-6-astra', workers=4, timeout_seconds=1800, max_rounds=3):
    if not isinstance(model, str) or not model.strip():
        raise ValueError('Codex model must be explicit')
    if type(workers) is not int or not 1 <= workers <= 5:
        raise ValueError('Codex workers must be between 1 and 5')
    if type(max_rounds) is not int or not 1 <= max_rounds <= 5:
        raise ValueError('revision rounds must be between 1 and 5')
    if type(timeout_seconds) not in (int, float) or not math.isfinite(timeout_seconds) or timeout_seconds <= 0:
        raise ValueError('Codex timeout must be finite and positive')
    return dict(model=model, workers=workers, timeout_seconds=timeout_seconds, max_rounds=max_rounds)


@contextmanager
def _lock(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('another operation owns this run; use status') from exc
        yield


def _configure(run_dir, settings):
    target = run_dir/'workflow.json'
    record = {'version':1, 'editor':editor_settings(**settings)}
    prior = intake.read(target)
    if prior and prior != record:
        raise ValueError('autonomous run settings are frozen; resume does not reset allowances')
    if not prior:
        intake.write(target, record)
    return record['editor']


def _edit(song_dir, author_dir, settings):
    from bhakti_song_editor import edit_song
    return edit_song(song_dir, author_dir, **{k:v for k,v in settings.items() if k != 'workers'})


def _finish(root, run_dir, settings):
    _, jobs, _ = intake._load(root, run_dir)

    def one(job):
        slug = job['slug']
        try:
            if (run_dir/'staging'/slug/'state.json').is_file():
                from bhakti_intake_candidate import staging_status
                staged = staging_status(root, run_dir, slug)
                if staged.get('current') and staged.get('status') == 'staged':
                    return staged
                return {**staged, 'status':'held', 'issues':staged.get('issues') or
                        ['Staging is incomplete; resume stage before continuing editorial work.']}
            song_dir = intake._require_prepared(run_dir, slug)
            result = _edit(song_dir, run_dir/'editorial'/slug, settings)
            return {'slug':slug, **result}
        except (ValueError, OSError, RuntimeError) as exc:
            return {'slug':slug, 'status':'held', 'issues':[str(exc)]}

    # Excludes source/timing refresh while workers consume those artifacts.
    with _lock(run_dir/'.execution.lock'):
        with ThreadPoolExecutor(max_workers=settings['workers']) as pool:
            results = list(pool.map(one, jobs))

    # A fresh listen is a specific correction, not a blind retry. The existing
    # audio ledger and editor allowance remain authoritative across this step.
    requests_path = run_dir/'editorial-refresh.json'
    requested = intake.read(requests_path)
    for i, result in enumerate(results):
        request = result.get('needs_refresh')
        if not request or result['slug'] in requested:
            continue
        stage = request.get('stage')
        if stage not in {'source','timing','gloss'} or not request.get('reason'):
            continue
        slug = result['slug']
        requested[slug] = {'stage':stage, 'reason':request['reason'], 'status':'requested'}
        intake.write(requests_path, requested)  # Persist before any dispatch.
        try:
            intake.refresh(root, run_dir, slug, stage, focus=request['reason'])
            requested[slug]['status'] = 'attempted'
            intake.write(requests_path, requested)
            with _lock(run_dir/'.execution.lock'):
                results[i] = one(next(job for job in jobs if job['slug'] == slug))
        except (ValueError, OSError, RuntimeError) as exc:
            result.setdefault('issues', []).append('Requested refresh held: ' + str(exc))
    result = {'run':str(run_dir), 'status':'ready-for-release' if all(
        row.get('status') in {'ready-for-release', 'staged'} for row in results) else 'held',
        'songs':results, 'audio':intake.status(run_dir), 'codex':settings}
    intake.write(run_dir/'workflow-result.json', result)
    return result


def run(root, jobs, options, settings):
    root, run_dir = Path(root).resolve(), options.run_dir
    intake._jobs(root, jobs)  # Complete identity preflight before creating state.
    with _lock(run_dir/'.workflow.lock'):
        settings = _configure(run_dir, settings)
        intake.prepare(root, jobs, options)
        return _finish(root, run_dir, settings)


def finish(root, run_dir):
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    intake._load(root, run_dir)
    with _lock(run_dir/'.workflow.lock'):
        settings = _configure(run_dir, intake.read(run_dir/'workflow.json').get('editor', editor_settings()))
        return _finish(root, run_dir, settings)


def review_candidate(root, run_dir, slug, candidate_path, *, reason, timeout_seconds=600,
                     max_revision_rounds=0):
    """Explicit bounded review of a saved author proposal; never restarts audio.

    The editor owns the separate allowance and retains the original author state.
    Both coordinator locks exclude refresh/staging while current evidence is read.
    """
    from bhakti_song_editor import review_candidate as review
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    with _lock(run_dir / '.workflow.lock'), _lock(run_dir / '.execution.lock'):
        _, jobs, _ = intake._load(root, run_dir)
        if slug not in {job['slug'] for job in jobs}:
            raise ValueError('song is not in this run')
        if (run_dir / 'staging' / slug / 'state.json').exists():
            raise ValueError('song has a staging transaction; resume stage or inspect its status')
        settings = intake.read(run_dir / 'workflow.json').get('editor')
        if not settings:
            raise ValueError('candidate review requires an existing autonomous workflow')
        result = review(intake._require_prepared(run_dir, slug), run_dir / 'editorial' / slug,
                        Path(candidate_path).resolve(), reason=reason, model=settings['model'],
                        timeout_seconds=timeout_seconds, max_revision_rounds=max_revision_rounds)
        return {'run': str(run_dir), 'status': result['status'], 'songs': [result]}


def resume(root, run_dir):
    root, run_dir = Path(root).resolve(), Path(run_dir).resolve()
    intake._load(root, run_dir)
    with _lock(run_dir/'.workflow.lock'):
        settings = _configure(run_dir, intake.read(run_dir/'workflow.json').get('editor', editor_settings()))
        _, jobs, _ = intake._load(root, run_dir)
        if jobs and all((run_dir / 'staging' / job['slug'] / 'state.json').is_file() for job in jobs):
            # _finish verifies each staging transaction under the execution lock.
            # Consumed work needs no live audio allowance, even after its deadline.
            return _finish(root, run_dir, settings)
        intake.resume(root, run_dir)
        return _finish(root, run_dir, settings)
