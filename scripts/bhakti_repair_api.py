"""Bounded text-only repair workers. No audio, provider fallback or publication.

Each song runs in its own process with fixed provider settings. The existing
provider ledger owns aggregate reservations; the supervisor owns concurrency.
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import bhakti_translation_repair as repair
import bhakti_translation_policy as policy
import bhakti_translation_catalog as catalog
from bhakti_translation_decisions import catalog_rules
import process_song_gemini as gemini

VERSION = 1
WORKFLOW = 'compact-propose-review'
DEFAULT_MODEL = 'anthropic/claude-opus-5.5'
MODELS = {DEFAULT_MODEL, 'google/gemini-4-carbon', 'google/gemini-4-argon'}


def prepare_batch(root, slugs, directory, *, model=DEFAULT_MODEL, budget_usd,
                  workers=4, max_tokens=4096, reasoning_effort='low',
                  timeout_seconds=180, deadline_seconds=1800, max_api_calls=None, review_packets=None):
    root, directory = repair._private_directory(root, directory)
    if (not isinstance(slugs, list) or not slugs or len(slugs) != len(set(slugs))
            or any(not isinstance(s, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', s) for s in slugs)
            or model not in MODELS or type(workers) is not int or not 1 <= workers <= 5
            or type(max_tokens) is not int or not 1 <= max_tokens <= 8192
            or reasoning_effort not in {'low', 'medium', 'high'}
            or any(type(n) not in (int,float) or not math.isfinite(n) or n <= 0
                   for n in (budget_usd, timeout_seconds, deadline_seconds))
            or timeout_seconds > 600 or deadline_seconds > 14400):
        raise ValueError('Invalid bounded API repair settings')
    calls = 2*len(slugs) if max_api_calls is None else max_api_calls
    if type(calls) is not int or calls < 1:
        raise ValueError('A positive aggregate request ceiling is required')
    settings = dict(version=VERSION, root=str(root), slugs=slugs, directory=str(directory),
        model=model, budget_usd=float(budget_usd), workers=workers, max_tokens=max_tokens,
        reasoning_effort=reasoning_effort, timeout_seconds=timeout_seconds,
        deadline_seconds=deadline_seconds, max_api_calls=calls,
        ledger_path=str(directory/'api-ledger.json'))
    if review_packets is not None:
        if (not isinstance(review_packets, dict) or not set(review_packets) <= set(slugs)
                or any(not isinstance(packet, dict)
                    or set(packet) != {'reviewed_findings', 'review_scope', 'evidence'}
                    or not isinstance(packet['reviewed_findings'], dict)
                    or not isinstance(packet['review_scope'], dict)
                    or not isinstance(packet['evidence'], list)
                    for packet in review_packets.values())):
            raise ValueError('Scoped review packets must name batch songs and include findings, scope and evidence')
        # Copy the supplied values, not paths that another process could rewrite.
        # Core preparation validates exact source and scope before any model call.
        settings['review_packets'] = json.loads(json.dumps(review_packets, allow_nan=False))
    with repair._lock(directory):
        path = directory/'batch.json'
        if path.exists():
            saved = repair._read(path)
            if {k:v for k,v in saved.items() if k != 'deadline_at'} != settings:
                raise ValueError('Batch inputs or limits changed; retain the original allowance')
            return saved
        settings['deadline_at'] = time.time()+deadline_seconds
        if Path(settings['ledger_path']).exists():
            raise ValueError('Unowned ledger already exists')
        repair._write(Path(settings['ledger_path']), dict(version=1, budget_usd=float(budget_usd),
            max_calls=calls, deadline_at=settings['deadline_at'], requests=[], blocked=False))
        repair._write(path, settings)
    return settings


def transport_config(batch):
    return dict(engine='openrouter', adapter_version=VERSION, model=batch['model'],
        reasoning_effort=batch['reasoning_effort'], max_completion_tokens=batch['max_tokens'],
        ledger_path=batch['ledger_path'], budget_usd=batch['budget_usd'],
        max_calls=batch['max_api_calls'], deadline_at=batch['deadline_at'])


def api_environment(config):
    return {'BHAKTI_GEMINI_PROVIDER':'openrouter', 'BHAKTI_API_RUN_LEDGER':config['ledger_path'],
        'BHAKTI_API_RUN_BUDGET_USD':str(config['budget_usd']),
        'BHAKTI_API_RUN_MAX_CALLS':str(config['max_calls']), 'BHAKTI_API_MAX_CONCURRENCY':'1'}


def _secret():
    path = Path(os.environ.get('OPENROUTER_API_KEY_FILE', '')).expanduser()
    try:
        st = path.stat()
        if not path.is_file() or st.st_mode & 0o077 or st.st_uid != os.getuid():
            raise ValueError('Owner-only OPENROUTER_API_KEY_FILE required')
        value = path.read_text().strip()
    except (OSError, UnicodeError):
        raise ValueError('Readable owner-only OPENROUTER_API_KEY_FILE required') from None
    if not value: raise ValueError('Empty credential file')
    return value


def api_runner(config):
    def invoke(workspace, prompt, schema, *, model, source_research, timeout_seconds):
        if model != config['model'] or source_research or time.time() >= config['deadline_at']:
            raise ValueError('Changed model, tools or expired API deadline')
        if any(os.environ.get(k) != v for k,v in api_environment(config).items()):
            raise ValueError('API worker environment differs from frozen transport')
        result = gemini.call(model, _secret(), prompt, audio=None,
            timeout=min(timeout_seconds, config['deadline_at']-time.time()),
            response_schema=schema, reasoning_effort=config['reasoning_effort'],
            max_completion_tokens=config['max_completion_tokens'], max_attempts=1,
            deadline_at=config['deadline_at'])
        if result.get('resolved_model') != model:
            raise ValueError('Response model differs from frozen transport')
        usage = result.get('usage') or {}
        receipt = {'status':'completed', 'completed':True, 'provider':result.get('provider'),
            'requested_model':model, 'observed_model':result.get('resolved_model'),
            'paid_cost_usd':usage.get('cost'), 'ledger_path':config['ledger_path'],
            'token_usage':{'input_tokens':usage.get('prompt_tokens'),
                'output_tokens':usage.get('completion_tokens'), 'total_tokens':usage.get('total_tokens'),
                'reasoning_tokens':(usage.get('completion_tokens_details') or {}).get('reasoning_tokens'),
                'cached_tokens':(usage.get('prompt_tokens_details') or {}).get('cached_tokens')},
            'usage':usage}
        return {'packet':result['packet'], 'receipt':receipt}
    return invoke


def repair_context(root, slug):
    root = Path(root)
    reader = repair.load_javascript((root/'songs'/slug/'data.js').read_bytes())
    # Retrieval uses the same editorial rule identity as other callers. The
    # compact transport contract does not pretend prior decisions were re-reviewed.
    rules = catalog_rules()
    optional = lambda name: json.loads((root/'data'/name).read_text()) if (root/'data'/name).exists() else None
    selected = catalog.reader_context(catalog.catalog_root(root), slug, reader, rules=rules,
        lexicon=optional('bhakti_lexicon.json'), conventions=optional('translation_conventions.json'))
    return policy.compact_contract(), selected


def worker_command(batch, slug):
    if slug not in batch['slugs']: raise ValueError('Song is outside frozen batch')
    env = dict(os.environ, **api_environment(transport_config(batch)))
    return [sys.executable, str(Path(__file__).resolve()), '--worker',
            str(Path(batch['directory'])/'batch.json'), slug], env


def run_worker(batch, slug):
    _secret()  # Fail before recording an attempted repair or reserving quota.
    config = transport_config(batch)
    root = Path(batch['root']); run_dir = Path(batch['directory'])/slug
    contract, selected = repair_context(root, slug)
    packet = batch.get('review_packets', {}).get(slug)
    scoped = ({'reviewed_findings': packet['reviewed_findings'],
               'review_scope': packet['review_scope']} if packet is not None else {})
    repair.prepare(root, slug, run_dir, contract=contract, catalog=selected,
        model=batch['model'], workflow=WORKFLOW, transport=config, **scoped)
    result = repair.run(root, run_dir, contract=contract, catalog=selected,
        model=batch['model'], transport=config, max_calls=2, max_rounds=1,
        timeout_seconds=batch['timeout_seconds'], deadline=batch['deadline_at'], runner=api_runner(config),
        **({'evidence': packet['evidence']} if packet is not None else {}))
    if result['status']=='reviewed-candidate':
        repair.export_candidate(root, run_dir, contract=contract, catalog=selected)
    return result


def run_batch(batch):
    directory = Path(batch['directory'])
    def execute(slug):
        if time.time() >= batch['deadline_at']:
            return {'slug':slug, 'status':'deadline'}
        command, env = worker_command(batch, slug)
        with (directory/(slug+'.log')).open('a') as log:
            completed = subprocess.run(command, env=env, stdout=log, stderr=log, check=False)
        path = directory/slug/'state.json'
        state = repair._read(path) if path.exists() else {}
        return {'slug':slug, 'status':state.get('status','worker-failed') if completed.returncode == 0 else 'worker-failed',
                'saved_status':state.get('status'),
                'exit_code':completed.returncode, 'run':str(directory/slug),
                'reason':state.get('reason'), 'metrics':state.get('metrics',[])}
    with ThreadPoolExecutor(max_workers=batch['workers']) as executor:
        songs = list(executor.map(execute, batch['slugs']))
    ledger = repair._read(Path(batch['ledger_path']))
    requests = ledger['requests']
    costs = [r.get('reported_cost_usd') for r in requests]
    result = {'songs':songs,'paid_requests':len(requests),
        'known_cost_usd':sum(c for c in costs if isinstance(c,(int,float))),
        'unknown_cost_requests':sum(c is None for c in costs),
        'budget_usd':batch['budget_usd'],'deadline_at':batch['deadline_at']}
    repair._write(directory/'result.json', result)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', type=Path, required=True)
    parser.add_argument('slug')
    args=parser.parse_args()
    batch=repair._read(args.worker)
    if args.slug not in batch['slugs']: raise ValueError('Song outside frozen batch')
    result=run_worker(batch,args.slug)
    print(json.dumps({'status':result['status'],'slug':args.slug}))
    return int(result['status']!='reviewed-candidate')


if __name__=='__main__':
    raise SystemExit(main())
