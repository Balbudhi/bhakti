#!/usr/bin/env python3
"""Provider client and legacy complete-song packet processing.

OpenRouter/Gemini is the default audio and text route. Together remains an
explicit text-only option; it has no qualified song-audio route. The historical filename remains for existing script imports.

The pipeline deliberately uses three different tasks, not duplicate generic
passes: full-song transcription, lyric-aware full-song alignment, then
translation/glossing. Nothing edits a public reader until the resulting packet
has passed review.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import fcntl
import hashlib
import json
import math
import os
import re
import stat
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any

import subprocess
import bhakti_model_routes as model_routes


TOGETHER_MODEL = "openai/gpt-oss-120b"
GEMINI_MODEL = "google/gemini-3.7-flash"
MODEL = os.environ.get("BHAKTI_MODEL") or (TOGETHER_MODEL if os.environ.get("BHAKTI_GEMINI_PROVIDER", "openrouter").strip().casefold() == "together" else GEMINI_MODEL)
API_URL = "https://openrouter.ai/api/v1/chat/completions"
GOOGLE_API_URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
TOGETHER_API_URL = "https://api.together.ai/v1/chat/completions"
BATCH_API_URL = "https://openrouter.ai/api/beta/batches"
AUTH_KEY_URL = "https://openrouter.ai/api/v1/auth/key"
CREDITS_URL = "https://openrouter.ai/api/v1/credits"
# Use only owner-readable files. The OpenRouter file must be selected explicitly.
KEY_DIR = Path(os.environ.get("BHAKTI_KEY_DIR") or (Path.home() / ".config" / "bhakti")).expanduser()
DEFAULT_KEY = KEY_DIR / "openrouter.key"
DEFAULT_GOOGLE_KEY = KEY_DIR / "gemini.key"
DEFAULT_TOGETHER_KEY = KEY_DIR / "together.key"
API_MAX_CONCURRENCY = max(1, int(os.environ.get("BHAKTI_API_MAX_CONCURRENCY", "3")))
BATCH_MAX_CONCURRENCY = max(1, int(os.environ.get("BHAKTI_BATCH_MAX_CONCURRENCY", "32")))
API_MIN_START_INTERVAL = max(0.0, float(os.environ.get("BHAKTI_API_MIN_START_INTERVAL", "0.35")))
_API_SLOTS = threading.BoundedSemaphore(API_MAX_CONCURRENCY)
_BATCH_SLOTS = threading.BoundedSemaphore(BATCH_MAX_CONCURRENCY)
_API_START_LOCK = threading.Lock()
_LAST_API_START = 0.0
_LEDGER_LOCK = threading.Lock()
_ABORTED_RUNS: set[str] = set()
_GOOGLE_AI_STUDIO_MAX_REQUEST_BYTES = 20_000_000

# The child receives headers through an anonymous pipe, never an argument,
# environment addition, cache file or log. Only provider response bytes persist.
_BOUNDED_HTTP_WORKER = r"""
import json, os, sys, urllib.request, urllib.error
from pathlib import Path
job = json.load(sys.stdin)
request = urllib.request.Request(job['url'], data=json.dumps(job['payload']).encode(),
                                 headers=job['headers'], method='POST')
try:
    response = urllib.request.urlopen(request, timeout=job['timeout'])
except urllib.error.HTTPError as error:
    response = error
with response:
    raw = response.read()
    path = Path(job['response_path'])
    with open(path, 'wb') as output:
        os.chmod(path, 0o600)
        output.write(raw)
    print(json.dumps({'http_status': response.code}))
"""


def _private_json(path: Path, value: Any) -> None:
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    with open(temporary, "w", encoding="utf-8") as output:
        os.chmod(temporary, 0o600)
        json.dump(value, output, ensure_ascii=False, indent=2)
        output.write("\n")
    temporary.replace(path)


def _worker_failure_diagnostics(returncode: int, stderr: bytes) -> dict[str, Any]:
    """Retain diagnostic categories, never arbitrary worker text or credentials."""
    tail = stderr[-8192:].decode('utf-8', errors='replace')
    classes = ('URLError', 'SSLError', 'SSLCertVerificationError', 'TimeoutError',
               'ConnectionResetError', 'ConnectionRefusedError', 'BrokenPipeError',
               'RemoteDisconnected', 'IncompleteRead', 'gaierror', 'OSError',
               'PermissionError', 'FileNotFoundError', 'JSONDecodeError',
               'MemoryError', 'RuntimeError', 'ValueError')
    details = [name for name in classes
               if re.search(r'(?:^|[.\n])' + name + r':', tail)]
    details += ['Errno ' + number for number in sorted(set(re.findall(r'\[Errno (-?\d{1,5})\]', tail)))]
    details += [reason for reason in ('CERTIFICATE_VERIFY_FAILED', 'WRONG_VERSION_NUMBER',
                                      'UNEXPECTED_EOF_WHILE_READING') if reason in tail]
    summary = '; '.join(details) or 'No recognized diagnostic category'
    return {'returncode': returncode, 'stderr_bytes': len(stderr), 'stderr_redacted': True,
            'stderr_summary': (summary + '; free-form messages redacted')[:512]}


@contextlib.contextmanager
def _locked_run_ledger(path: Path, budget: float):
    """Serialize reservations across song threads and cooperating processes."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LEDGER_LOCK, open(path.with_suffix(path.suffix + ".lock"), "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        ledger = (json.loads(path.read_text()) if path.exists() else
                  {"version": 1, "budget_usd": budget, "requests": [], "blocked": False})
        if ledger.get("version") != 1 or ledger.get("budget_usd") != budget:
            raise RuntimeError("bounded API ledger version/budget differs; review before resuming")
        requested = os.environ.get("BHAKTI_API_RUN_MAX_CALLS")
        if requested is not None:
            if not re.fullmatch(r"[1-9][0-9]*", requested):
                raise model_routes.RunFatal("BHAKTI_API_RUN_MAX_CALLS must be a positive integer")
            try:requested = int(requested)
            except ValueError as exc:
                raise model_routes.RunFatal("invalid BHAKTI_API_RUN_MAX_CALLS") from exc
        if "max_calls" not in ledger:
            if path.exists() and ledger.get("requests") and requested is not None:
                raise model_routes.RunFatal("cannot change an existing unlimited ledger call limit")
            ledger["max_calls"] = requested
        stored_limit = ledger["max_calls"]
        if stored_limit is not None and (type(stored_limit) is not int or stored_limit <= 0):
            raise model_routes.RunFatal("invalid persisted API call limit")
        if requested is not None and requested != stored_limit:
            raise model_routes.RunFatal("bounded API call limit differs; use the original run limit")
        yield ledger
        _private_json(path, ledger)


def _bounded_update(path: Path, budget: float, request_id: str, *, block: bool = False,
                    unit_context: dict[str, Any] | None = None, unit_block: str | None = None,
                    **fields: Any) -> None:
    if block:
        # Even an unwritable ledger must stop this process dispatching again.
        _ABORTED_RUNS.add(str(path))
    with _locked_run_ledger(path, budget) as ledger:
        row = next(item for item in ledger["requests"] if item["id"] == request_id)
        row.update(fields)
        if block:
            ledger["blocked"] = True
        if unit_block:
            if not unit_context:raise model_routes.RunFatal('scoped failure lacks unit context')
            ledger.setdefault('blocked_attempts',{})[unit_context['attempt_id']] = {
                'category':unit_block,'request_id':request_id,'worker_terminated':fields.get('worker_terminated',False)}



def _remaining_timeout(timeout: float, deadline_at: float | None) -> float:
    if deadline_at is None:
        return timeout
    if not math.isfinite(deadline_at):
        raise RuntimeError('invalid absolute API deadline')
    remaining = deadline_at - time.time()
    if remaining <= 0:
        raise RuntimeError('absolute API deadline exceeded before dispatch')
    return min(timeout, remaining)


class _InFlightBudgetDeferred(RuntimeError):
    def __init__(self, context, retry_after, deadline_at):
        self.context, self.retry_after, self.deadline_at = context, retry_after, deadline_at
        super().__init__('OpenRouter in-flight budget temporarily exhausted')


def _inflight_retry_after(status, result):
    """Only the provider's precise concurrency-credit rejection is deferrable."""
    if status != 402 or not isinstance(result, dict): return None
    error = result.get('error')
    if not isinstance(error, dict) or error.get('code') != 402: return None
    metadata = error.get('metadata')
    if (not isinstance(metadata, dict) or metadata.get('reason') != 'in_flight_budget_exhausted'
            or metadata.get('limit_source') != 'openrouter_in_flight_budget'): return None
    try:
        value = metadata['headers']['Retry-After']
        if isinstance(value, bool): return None
        seconds = float(value)
    except (KeyError, TypeError, ValueError): return None
    return seconds if math.isfinite(seconds) and seconds > 0 else None


def _wait_for_inflight_retry(failure, unit_context, deadline_at, retry_available):
    path, budget, request_id = failure.context
    with _locked_run_ledger(path, budget) as ledger:
        row = next(row for row in ledger['requests'] if row['id'] == request_id)
        not_before = row['retry_not_before']
        deadlines = [deadline_at] + [v for v in (failure.deadline_at, ledger.get('deadline_at')) if v is not None]
        cutoff = min(deadlines)
        can_retry = (retry_available and not ledger.get('blocked')
            and str(path) not in _ABORTED_RUNS and not_before < cutoff
            and (ledger.get('max_calls') is None or len(ledger['requests']) < ledger['max_calls'])
            and sum(item.get('reported_cost_usd', item['reservation_usd']) for item in ledger['requests'])
                + row['reservation_usd'] <= budget)
    if can_retry:
        # No API semaphore is held while existing provider requests settle.
        while time.time() < not_before:
            time.sleep(min(60., not_before - time.time()))
        can_retry = time.time() < cutoff
    if not can_retry:
        _bounded_update(path, budget, request_id, block=unit_context is None,
            unit_context=unit_context, unit_block='in-flight-budget-exhausted' if unit_context else None,
            worker_terminated=True, retry_disposition='held-with-original-reservation')
        if unit_context:
            raise model_routes.UnitTransportFailure('in-flight-budget-exhausted', request_id=request_id,
                worker_terminated=True, detail='bounded same-model deferral exhausted or cannot fit original limits')
        raise RuntimeError('bounded in-flight budget deferral held; original reservation retained')


def _bounded_call(payload: dict[str, Any], api_key: str, audio: Path | None,
                  timeout: float, deadline_at: float | None = None,
                  unit_context: dict[str, Any] | None = None) -> tuple[dict[str, Any], tuple[Path, float, str]]:
    """Prepaid Flash/Pro dispatch; optional durable unit failure isolation."""
    path = Path(os.environ['BHAKTI_API_RUN_LEDGER']).expanduser().resolve()
    if unit_context is not None:
        model_routes.validate_transport_context(unit_context, payload.get('model'))
        deadline_at = min(deadline_at, unit_context['deadline_at']) if deadline_at is not None else unit_context['deadline_at']
    if str(path) in _ABORTED_RUNS:
        if unit_context: raise model_routes.RunFatal('bounded API run is blocked')
        raise RuntimeError('bounded API run is blocked; review saved evidence before another dispatch')
    budget = float(os.environ.get('BHAKTI_API_RUN_BUDGET_USD', '0'))
    cap = payload.get('max_tokens')
    claude = payload.get('model') == 'anthropic/claude-opus-5.5'
    if claude and (audio is not None or any(
            part.get('type') != 'text' for message in payload.get('messages', [])
            for part in message.get('content', []) if isinstance(part, dict))):
        raise RuntimeError('Claude qualification route is text-only')
    if payload.get('model') == 'google/gemini-4-argon' and (audio is not None or any(
            part.get('type') == 'input_audio' for message in payload.get('messages', [])
            for part in message.get('content', []) if isinstance(part, dict))):
        raise RuntimeError('Argon qualification route is text-only')
    if (provider_name() != 'openrouter' or payload.get('model') not in {
            model_routes.FLASH_MODEL, model_routes.PRO_MODEL, 'google/gemini-3.8-flash',
            'google/gemini-4-hydrogen', 'google/gemini-4-neon', 'google/gemini-4-carbon',
            'google/gemini-4-argon', 'anthropic/claude-opus-5.5'}
            or not math.isfinite(budget) or budget <= 0 or type(cap) is not int or not 0 < cap <= 65536
            or not math.isfinite(timeout) or timeout <= 0):
        message='bounded API requires supported OpenRouter model, positive budget/deadline and explicit max_tokens <=65536'
        if unit_context: raise model_routes.RunFatal(message)
        raise RuntimeError(message)
    evidence = json.loads(json.dumps(payload))
    for message in evidence.get('messages', []):
        for part in message.get('content', []):
            if part.get('type') == 'input_audio':
                encoded = part['input_audio']['data']
                part['input_audio']['data'] = {'base64_sha256': hashlib.sha256(encoded.encode()).hexdigest(),
                                              'base64_bytes': len(encoded)}
    audio_tokens = math.ceil(duration_seconds(audio) * 32) if audio is not None else 0
    input_bound = len(json.dumps(evidence, ensure_ascii=False).encode()) + 1024 + audio_tokens
    pricing = model_routes.model_pricing(payload['model'], input_bound)
    reservation = math.ceil((input_bound * pricing['prompt'] + cap * pricing['completion']) / 1_000_000 * 1e8) / 1e8
    payload = {**payload, 'provider': {'only':['google-ai-studio'], 'order':['google-ai-studio'],
        'ignore':['google-ai-studio/flex','google-ai-studio/priority'], 'allow_fallbacks':False,
        'require_parameters':True, 'max_price':{key:pricing[key] for key in ('prompt','completion')}}}
    if claude:
        payload.pop('temperature', None)
        payload['provider'] = {'only': ['anthropic'], 'order': ['anthropic'], 'allow_fallbacks': False,
            'require_parameters': True, 'max_price': {key: pricing[key] for key in ('prompt', 'completion')}}
        evidence.pop('temperature', None)
    evidence['provider'] = payload['provider']
    # Match the child worker's exact default-ASCII JSON body, including routing
    # fields. A deterministic size failure must precede reservation or artifacts
    # and must not abort other songs sharing this run's allowance.
    request_bytes = len(json.dumps(payload).encode('utf-8'))
    if request_bytes > _GOOGLE_AI_STUDIO_MAX_REQUEST_BYTES:
        raise model_routes.UnitTransportFailure('request-too-large', worker_terminated=True,
            detail=f'Google AI Studio serialized payload is {request_bytes} bytes; '
                   f'limit {_GOOGLE_AI_STUDIO_MAX_REQUEST_BYTES} bytes; no request sent or charge reserved')
    request_id = uuid.uuid4().hex
    artifacts = path.parent / (path.stem + '-responses');artifacts.mkdir(mode=0o700,exist_ok=True)
    response_path = artifacts / (request_id + '.response.json')
    def checked_ledger(ledger):
        nonlocal deadline_at
        persisted_deadline = ledger.get('deadline_at')
        if persisted_deadline is not None:
            if type(persisted_deadline) not in (int, float) or not math.isfinite(persisted_deadline):
                raise model_routes.RunFatal('invalid persisted API deadline')
            deadline_at = min(deadline_at, persisted_deadline) if deadline_at is not None else persisted_deadline
        if ledger.get('blocked') or str(path) in _ABORTED_RUNS:
            if unit_context:raise model_routes.RunFatal('global ledger is blocked')
            raise RuntimeError('bounded API run is blocked; review saved evidence before another dispatch')
        if unit_context:
            model_routes.validate_transport_context(unit_context,payload['model'])
            if unit_context['attempt_id'] in ledger.get('blocked_attempts',{}):
                failure=ledger['blocked_attempts'][unit_context['attempt_id']]
                raise model_routes.UnitTransportFailure(failure['category'],request_id=failure.get('request_id'),
                    worker_terminated=failure.get('worker_terminated',False),detail='attempt already blocked')
    try:
        with _locked_run_ledger(path,budget) as ledger:
            checked_ledger(ledger);_remaining_timeout(timeout,deadline_at)
            # Every reservation consumes one slot, even if its response or final
            # outcome remains unknown. The same lock serializes all processes.
            if ledger.get('max_calls') is not None and len(ledger['requests']) >= ledger['max_calls']:
                raise model_routes.RunFatal('bounded API call limit exhausted; no request sent')
            costs=[row.get('reported_cost_usd',row['reservation_usd']) for row in ledger['requests']]
            if any(type(cost) not in (int,float) or not math.isfinite(cost) or cost<0 for cost in costs):
                raise model_routes.RunFatal('invalid ledger charge')
            if sum(costs)+reservation>budget:
                if unit_context:raise model_routes.RunFatal('bounded API budget exhausted; no request sent')
                raise RuntimeError('bounded API budget exhausted; no request sent')
            row={'id':request_id,'status':'reserved','started_at':time.time(),'model':payload['model'],
                 'reservation_usd':reservation,'input_token_upper_bound':input_bound,'max_tokens':cap,
                 'pricing_tier':pricing['tier'],'price_per_million':{key:pricing[key] for key in ('prompt','completion')},
                 'response_path':str(response_path)}
            if unit_context:row['unit_context']=unit_context
            ledger['requests'].append(row)
    except (model_routes.RunFatal,model_routes.UnitTransportFailure):raise
    except Exception as exc:
        if unit_context:
            if isinstance(exc,RuntimeError) and deadline_at is not None and time.time()>=deadline_at:
                raise model_routes.UnitTransportFailure('attempt-deadline',worker_terminated=True,detail='expired before reservation') from exc
            _ABORTED_RUNS.add(str(path));raise model_routes.RunFatal('ledger/reservation integrity failure') from exc
        raise
    started=time.monotonic();worker=None;failure_fields={}
    class AttemptDeadline(RuntimeError):pass
    class RecordedFailure(RuntimeError):pass
    def remaining():
        try:return _remaining_timeout(timeout,deadline_at)
        except RuntimeError as exc:raise AttemptDeadline(str(exc)) from exc
    job={'url':API_URL,'payload':payload,'headers':request_headers('openrouter',api_key),
         'response_path':str(response_path),'timeout':timeout}
    def stopped():
        if worker is not None and worker.poll() is None:
            worker.kill();worker.communicate()
        return worker is None or worker.poll() is not None
    def scoped_failure(category,status,detail):
        terminated=stopped()
        if unit_context:
            try:
                _bounded_update(path,budget,request_id,unit_context=unit_context,unit_block=category,
                    status=status,worker_terminated=terminated,error=detail,elapsed_seconds=round(time.monotonic()-started,3),**failure_fields)
            except Exception as storage_error:
                _ABORTED_RUNS.add(str(path))
                try:_bounded_update(path,budget,request_id,block=True,status='persistence-failed')
                except Exception:pass
                raise model_routes.RunFatal('could not persist unit failure') from storage_error
            raise model_routes.UnitTransportFailure(category,request_id=request_id,worker_terminated=terminated,detail=detail)
        _bounded_update(path,budget,request_id,block=True,status=status,error=detail,
                        worker_terminated=terminated,elapsed_seconds=round(time.monotonic()-started,3),**failure_fields)
        retained = 'reservation retained' if status=='unknown-outcome' else 'evidence retained'
        raise RecordedFailure(f'bounded API {detail}; {retained}, run blocked')
    try:
        _private_json(artifacts/(request_id+'.request.json'),evidence)
        with _locked_run_ledger(path,budget) as ledger:
            checked_ledger(ledger)
            job['timeout']=remaining()
            worker=subprocess.Popen([sys.executable,'-c',_BOUNDED_HTTP_WORKER],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            next(row for row in ledger['requests'] if row['id']==request_id).update(status='dispatched',worker_pid=worker.pid)
        stdout,stderr=worker.communicate(input=json.dumps(job).encode(),timeout=remaining())
        if worker.returncode:
            failure_fields['worker_failure'] = _worker_failure_diagnostics(worker.returncode, stderr)
            scoped_failure('unknown-outcome','unknown-outcome','HTTP worker exited without a confirmed response')
        status=json.loads(stdout)['http_status'];raw=response_path.read_bytes()
        _bounded_update(path,budget,request_id,status='response-received',http_status=status,elapsed_seconds=round(time.monotonic()-started,3))
        try:result=json.loads(raw)
        except (ValueError,UnicodeError):result=None
        fields={}
        if isinstance(result,dict):
            usage=result.get('usage') or {}
            if not isinstance(usage,dict):raise model_routes.RunFatal('invalid provider usage record')
            fields={'resolved_model':result.get('model'),'provider':result.get('provider'),'usage':usage}
            cost=usage.get('cost')
            if cost is not None:
                if type(cost) not in (int,float) or not math.isfinite(cost) or cost<0:raise model_routes.RunFatal('invalid provider charge')
                fields['reported_cost_usd']=cost
            _bounded_update(path,budget,request_id,**fields)
            if cost is not None and cost>reservation:raise model_routes.RunFatal('provider charge exceeds reserved upper bound')
        retry_after = _inflight_retry_after(status, result)
        if retry_after is not None and 'reported_cost_usd' not in fields:
            _bounded_update(path,budget,request_id,status='in-flight-budget-deferred',
                retry_after_seconds=retry_after,retry_not_before=time.time()+retry_after,worker_terminated=True)
            raise _InFlightBudgetDeferred((path,budget,request_id),retry_after,deadline_at)
        if status in {408,429,500,502,503,504}:scoped_failure('http-transient','http-failed',f'HTTP {status}')
        if status!=200:raise model_routes.RunFatal(f'HTTP {status} requires run-level resolution')
        if not isinstance(result,dict):scoped_failure('invalid-model-output','invalid-model-output','HTTP200 body is not a JSON object')
        if ((unit_context and result.get('model') and result['model'] != payload['model'])
                or (claude and result.get('model') != payload['model'])):
            raise model_routes.RunFatal('resolved model differs from routed model')
        return result,(path,budget,request_id)
    except (model_routes.UnitTransportFailure,RecordedFailure,_InFlightBudgetDeferred):raise
    except AttemptDeadline:
        if worker is None:
            scoped_failure('attempt-deadline','expired-before-dispatch','attempt deadline expired before launch')
        scoped_failure('unknown-outcome','unknown-outcome','attempt deadline expired after worker launch')
    except subprocess.TimeoutExpired:
        scoped_failure('unknown-outcome','unknown-outcome','hard wall deadline exceeded; upstream charge unknown')
    except Exception as exc:
        stopped()
        try:
            _bounded_update(path,budget,request_id,block=True,status='invalid-response',
                elapsed_seconds=round(time.monotonic()-started,3),error=type(exc).__name__)
        except Exception:
            _ABORTED_RUNS.add(str(path))
            if unit_context:raise model_routes.RunFatal('ledger/evidence persistence failed') from exc
            raise
        if unit_context:raise model_routes.RunFatal(str(exc)) from exc
        raise RuntimeError('bounded API response invalid; evidence retained and run blocked') from exc
    finally:stopped()


def _wait_for_api_start() -> None:
    global _LAST_API_START
    with _API_START_LOCK:
        delay = API_MIN_START_INTERVAL - (time.monotonic() - _LAST_API_START)
        if delay > 0:
            time.sleep(delay)
        _LAST_API_START = time.monotonic()


def args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("song_dir", type=Path, help="Contains audio.m4a")
    parser.add_argument("--audio", type=Path)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--provided-translation", type=Path, help="Optional user translation JSON/text for comparison")
    parser.add_argument("--timeout", type=float, default=300)
    return parser.parse_args()


def provider_name() -> str:
    value = os.environ.get("BHAKTI_GEMINI_PROVIDER", "openrouter").strip().casefold()
    if value not in {"together", "openrouter", "google"}:
        raise RuntimeError("BHAKTI_GEMINI_PROVIDER must be 'together', 'openrouter', or 'google'")
    return value


def default_model() -> str:
    return os.environ.get("BHAKTI_MODEL") or (TOGETHER_MODEL if provider_name() == "together" else GEMINI_MODEL)


def _secure_key(environment: str, file_environment: str, default_path: Path, label: str,
                *, key_file: Path | None = None) -> str:
    """Reject inherited raw credentials. Check the opened descriptor before reading."""
    if os.environ.get(environment, "").strip():
        raise RuntimeError(f"Unset {environment} and select an owner-only file with {file_environment}")
    configured = os.environ.get(file_environment, "").strip()
    if not key_file and not configured and file_environment == "OPENROUTER_API_KEY_FILE":
        raise RuntimeError(f"Set {file_environment} to an owner-only key file")
    path = Path(key_file or configured or default_path).expanduser()
    try:
        with open(path, encoding="utf-8", opener=lambda name, flags: os.open(name, flags | os.O_NONBLOCK)) as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise RuntimeError(f"refusing insecure key file for {label}")
            value = stream.read().strip()
    except (OSError, UnicodeError) as exc:
        raise RuntimeError(f"Cannot read {label} credential. Check {file_environment}") from exc
    if not value:
        raise RuntimeError(f"{label} key is empty")
    return value


def openrouter_key(key_file: Path | None = None) -> str:
    return _secure_key("OPENROUTER_API_KEY", "OPENROUTER_API_KEY_FILE", DEFAULT_KEY, "OpenRouter",
                       key_file=key_file)


def key() -> str:
    if provider_name() == "together":
        return _secure_key("TOGETHER_API_KEY", "TOGETHER_API_KEY_FILE", DEFAULT_TOGETHER_KEY, "Together")
    if provider_name() == "google":
        return _secure_key("GEMINI_API_KEY", "GEMINI_API_KEY_FILE", DEFAULT_GOOGLE_KEY, "Gemini")
    return openrouter_key()


def provider_model(model: str, provider: str) -> str:
    model = batch_base_model(model)
    if provider == "google":
        return model.removeprefix("google/")
    return model


def request_headers(provider: str, api_key: str) -> dict[str, str]:
    headers = {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json",
               "User-Agent": "Bhakti-song-processing/1.0"}
    if provider == "openrouter":
        headers.update({"HTTP-Referer": "https://bhakti.eeshan.xyz/", "X-Title": "Bhakti song processing"})
    return headers


def permanent_provider_error(provider: str, status: int, detail: str) -> bool:
    lowered = detail.casefold()
    return provider == "google" and status == 429 and "prepayment credits are depleted" in lowered


def parse_json_packet(content: object) -> dict[str, Any]:
    text = str(content or "").strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as original:
        if '\\"' not in text:
            raise original
        try:
            decoded = json.loads('"' + text.replace("\r", "\\r").replace("\n", "\\n") + '"')
            parsed = json.loads(decoded)
        except (TypeError, ValueError, json.JSONDecodeError):
            raise original
    if not isinstance(parsed, dict):
        raise RuntimeError("Gemini JSON packet must be an object")
    return parsed


def encoded_audio(audio: Path, provider: str) -> tuple[str, str]:
    """Return an OpenAI-compatible audio payload without changing song time.

    OpenRouter accepts the listener's native container. Google's compatibility
    documentation demonstrates WAV and its native API does not list WebM/Opus
    or M4A containers. For direct Google requests, use the original MP3 or make
    an in-memory mono MP3 at a rate well above Gemini's documented internal
    audio resolution. This avoids persistent duplicate files and stays under
    the 20 MB inline-request limit for the pipeline's <=15 minute core jobs.
    """
    if provider == "openrouter":
        encoded = base64.b64encode(audio.read_bytes()).decode("ascii")
        return encoded, audio.suffix.removeprefix(".")
    if audio.suffix.casefold() == ".mp3":
        raw = audio.read_bytes()
    else:
        result = subprocess.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(audio), "-vn",
             "-ac", "1", "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "112k", "-f", "mp3", "pipe:1"],
            check=True,
            capture_output=True,
        )
        raw = result.stdout
    encoded = base64.b64encode(raw).decode("ascii")
    if len(encoded) > 18_000_000:
        raise RuntimeError("direct Google inline audio exceeds the safe request budget; segment the audio first")
    return encoded, "mp3"


def _json_request(url: str, api_key: str, *, timeout: float) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError(f"OpenRouter endpoint returned a non-object payload: {url}")
    return payload


def openrouter_account_status(api_key: str, *, timeout: float = 20.0) -> dict[str, Any]:
    auth = _json_request(AUTH_KEY_URL, api_key, timeout=timeout).get("data", {})
    credits = _json_request(CREDITS_URL, api_key, timeout=timeout).get("data", {})
    limit_remaining = auth.get("limit_remaining")
    total_credits = credits.get("total_credits")
    total_usage = credits.get("total_usage")
    exhausted = (
        isinstance(total_credits, (int, float))
        and isinstance(total_usage, (int, float))
        and total_usage >= total_credits
    )
    return {
        "label": auth.get("label"),
        "limit_remaining": limit_remaining,
        "total_credits": total_credits,
        "total_usage": total_usage,
        "credits_exhausted": exhausted,
    }


def batch_base_model(model: str) -> str:
    return model.removesuffix(":batch")


def extract_batch_result(batch: dict[str, Any], custom_id: str) -> dict[str, Any]:
    for item in batch.get("results") or []:
        if item.get("custom_id") != custom_id:
            continue
        response = item.get("response") or {}
        if response.get("status_code") != 200:
            raise RuntimeError(f"OpenRouter batch request failed: {item.get('error') or response}")
        body = response.get("body")
        if not isinstance(body, dict):
            raise RuntimeError("OpenRouter batch result has no response body")
        usage = dict(body.get("usage") or {})
        usage.update(batch.get("usage") or {})
        body["usage"] = usage
        return body
    raise RuntimeError(f"OpenRouter batch result omitted {custom_id}")


def call_batch(payload: dict[str, Any], api_key: str, *, timeout: float) -> dict[str, Any]:
    custom_id = f"bhakti-{uuid.uuid4().hex}"
    base_model = batch_base_model(str(payload["model"]))
    body = {**payload, "model": base_model}
    request = urllib.request.Request(
        BATCH_API_URL,
        data=json.dumps({
            "endpoint": "/v1/chat/completions",
            "model": base_model,
            "requests": [{"custom_id": custom_id, "body": body}],
        }).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=min(timeout, 60.0)) as response:
        batch = json.loads(response.read().decode("utf-8"))
    batch_id = batch.get("id")
    if not batch_id:
        raise RuntimeError(f"OpenRouter did not create the batch: {batch}")

    deadline = time.monotonic() + max(timeout, float(os.environ.get("BHAKTI_BATCH_TIMEOUT", "86400")))
    while time.monotonic() < deadline:
        time.sleep(float(os.environ.get("BHAKTI_BATCH_POLL_INTERVAL", "5")))
        poll = urllib.request.Request(
            f"{BATCH_API_URL}/{batch_id}", headers={"Authorization": f"Bearer {api_key}"}, method="GET",
        )
        try:
            with urllib.request.urlopen(poll, timeout=min(timeout, 60.0)) as response:
                batch = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 404:  # brief propagation delay after creation
                continue
            raise
        status = batch.get("status")
        if status == "completed":
            return extract_batch_result(batch, custom_id)
        if status in {"failed", "cancelled", "expired"}:
            raise RuntimeError(f"OpenRouter batch ended as {status}: {batch.get('error')}")
    raise RuntimeError(f"OpenRouter batch {batch_id} exceeded its polling deadline")


def call(
    model: str,
    api_key: str,
    prompt: str,
    *,
    audio: Path | None,
    timeout: float,
    response_schema: dict[str, Any] | None = None,
    schema_name: str = "bhakti_response",
    reasoning_effort: str | None = None,
    max_completion_tokens: int | None = None,
    max_attempts: int = 6,
    deadline_at: float | None = None,
    unit_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if "BHAKTI_API_RUN_MAX_CALLS" in os.environ and not os.environ.get("BHAKTI_API_RUN_LEDGER"):
        raise model_routes.RunFatal("BHAKTI_API_RUN_MAX_CALLS requires a bounded run ledger")
    provider = provider_name()
    if model == 'anthropic/claude-opus-5.5' and (audio is not None or provider != 'openrouter'
            or not os.environ.get('BHAKTI_API_RUN_LEDGER')):
        raise RuntimeError('Claude qualification requires the bounded OpenRouter text-only route')
    if unit_context is not None:
        if provider != 'openrouter' or not os.environ.get('BHAKTI_API_RUN_LEDGER'):
            raise model_routes.RunFatal('unit model routing requires bounded OpenRouter ledger')
        model_routes.validate_transport_context(unit_context,model)
        deadline_at = min(deadline_at,unit_context['deadline_at']) if deadline_at is not None else unit_context['deadline_at']
        timeout = min(timeout,600.)
    if provider == "together" and audio is not None:
        raise RuntimeError("Together text chat cannot perform the required audio-aware audit or lyric-start verification. Use a separately validated Together speech-evidence workflow; audio is never replaced by text silently.")
    requested_batch = model.endswith(":batch")
    if provider == "together" and requested_batch:
        raise RuntimeError("Together Batch is not enabled in this client; omit --economy")
    # OpenRouter Batch rejects every multimodal content part. Economy mode is
    # therefore hybrid: audio-dependent stages use the synchronous base model,
    # while later text-only gloss/translation stages retain Batch pricing.
    effective_model = batch_base_model(model) if requested_batch and audio is not None else model
    if provider == "google" and effective_model.endswith(":batch"):
        raise RuntimeError("direct Google Batch is not enabled; use OpenRouter for --economy")
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    if audio:
        audio_data, audio_format = encoded_audio(audio, provider)
        content.append({
            "type": "input_audio",
            "input_audio": {"data": audio_data, "format": audio_format},
        })
    payload = {
        "model": provider_model(effective_model, provider),
        "temperature": 0,
        "messages": [{"role": "user", "content": content}],
        "response_format": ({"type": "json_schema", "json_schema": {"name": schema_name, "strict": True, "schema": response_schema}}
                            if response_schema else {"type": "json_object"}),
    }
    if provider == "openrouter":
        payload["provider"] = {
            "allow_fallbacks": True,
            "sort": os.environ.get("OPENROUTER_PROVIDER_SORT", "throughput"),
        }
        if response_schema:
            payload["provider"]["require_parameters"] = True
        if reasoning_effort:
            payload["reasoning"] = {"effort": reasoning_effort}
    elif provider == "together" and reasoning_effort:
        # Reasoning controls belong to the selected model, not the provider.
        if effective_model in {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}:
            payload["reasoning_effort"] = reasoning_effort
        elif effective_model in {"Qwen/Qwen3.6-Plus", "Qwen/Qwen3.5-9B"}:
            payload["reasoning"] = {"enabled": True}
    elif reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort
    if max_completion_tokens:
        payload["max_tokens"] = max_completion_tokens
    bounded_context = None
    if os.environ.get("BHAKTI_API_RUN_LEDGER"):
        retry_deadline = min(time.time()+timeout, deadline_at) if deadline_at is not None else time.time()+timeout
        deferred_failure = None
        for deferred_retry in range(2):
            try:
                with _API_SLOTS:
                    _wait_for_api_start()
                    try:effective_timeout = _remaining_timeout(timeout, deadline_at)
                    except RuntimeError as exc:
                        if deferred_failure is not None:
                            _wait_for_inflight_retry(deferred_failure, unit_context, retry_deadline, False)
                        if unit_context:raise model_routes.UnitTransportFailure('attempt-deadline',worker_terminated=True,detail='expired in scheduler') from exc
                        raise
                    if unit_context is not None:
                        result, bounded_context = _bounded_call(payload, api_key, audio, effective_timeout, deadline_at=deadline_at, unit_context=unit_context)
                    elif deadline_at is None:
                        result, bounded_context = _bounded_call(payload, api_key, audio, effective_timeout)
                    else:
                        result, bounded_context = _bounded_call(payload, api_key, audio, effective_timeout, deadline_at=deadline_at)
                break
            except _InFlightBudgetDeferred as failure:
                deferred_failure = failure
                _wait_for_inflight_retry(failure, unit_context, retry_deadline, deferred_retry == 0)
                deadline_at = retry_deadline if deadline_at is None else min(deadline_at, retry_deadline)
            except model_routes.UnitTransportFailure as exc:
                if deferred_failure is not None and exc.category == 'attempt-deadline':
                    _wait_for_inflight_retry(deferred_failure, unit_context, retry_deadline, False)
                raise
    elif provider == "openrouter" and effective_model.endswith(":batch"):
        if deadline_at is not None:
            raise RuntimeError('absolute API deadline requires synchronous transport, not batch polling')
        with _BATCH_SLOTS:
            _wait_for_api_start()
            result = call_batch(payload, api_key, timeout=timeout)
    else:
        result = None
    request = urllib.request.Request(
        {"google": GOOGLE_API_URL, "together": TOGETHER_API_URL, "openrouter": API_URL}[provider],
        data=json.dumps(payload).encode("utf-8"),
        headers=request_headers(provider, api_key),
        method="POST",
    )
    # Long source-controlled work is checkpointed by its caller.  Let those
    # callers fail one bounded request rather than silently holding a worker in
    # a multi-minute retry loop while no completed unit can be saved.
    attempts = max(1, int(max_attempts))
    for attempt in range(attempts) if result is None else []:
        try:
            with _API_SLOTS:
                _wait_for_api_start()
                with urllib.request.urlopen(request, timeout=_remaining_timeout(timeout, deadline_at)) as response:
                    result = json.loads(response.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:800]
            if permanent_provider_error(provider, exc.code, detail):
                raise RuntimeError(f"{provider} HTTP {exc.code}: {detail}") from exc
            if exc.code in {429, 502, 503, 504} and attempt < attempts - 1:
                retry_after = 0.0
                try:
                    retry_after = float(exc.headers.get("Retry-After", 0) or 0)
                except (TypeError, ValueError):
                    pass
                wait_seconds = max(retry_after, min(32, 2 ** (attempt + 1)))
                if deadline_at is not None and _remaining_timeout(wait_seconds, deadline_at) < wait_seconds:
                    raise RuntimeError('absolute API deadline would expire during retry wait') from exc
                time.sleep(wait_seconds)
                continue
            raise RuntimeError(f"{provider} HTTP {exc.code}: {detail}") from exc
    if result is None:
        raise RuntimeError(f"{provider} returned no response after retries")
    try:
        text = result["choices"][0]["message"]["content"]
        if isinstance(text, list):
            text = "".join(part.get("text", "") for part in text if isinstance(part, dict))
        parsed = parse_json_packet(text)
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError, RuntimeError) as exc:
        if bounded_context:
            if unit_context:
                try:
                    _bounded_update(*bounded_context, unit_context=unit_context, unit_block='invalid-model-output',
                        status='invalid-model-output',worker_terminated=True,error='model content was not the required JSON object')
                except Exception as storage_error:
                    _ABORTED_RUNS.add(str(bounded_context[0]))
                    raise model_routes.RunFatal('could not persist invalid model result') from storage_error
                raise model_routes.UnitTransportFailure('invalid-model-output',request_id=bounded_context[2],
                    worker_terminated=True,detail='model content was not the required JSON object') from exc
            _bounded_update(*bounded_context, block=True, status="invalid-response",
                            error="model content was not the required JSON object")
            raise RuntimeError("bounded API response invalid; raw response retained and run blocked") from exc
        if isinstance(exc, RuntimeError):
            raise  # Preserve the unbounded client's previous exception behavior.
        preview = str(locals().get("text", ""))[:800]
        raise RuntimeError(f"{provider} model did not return the required JSON packet; content preview: {preview!r}") from exc
    if bounded_context:
        try:
            _bounded_update(*bounded_context, status="parsed")
        except Exception as exc:
            # The response may be valid, but it cannot be treated as a safely
            # checkpointed success. Poison this run even if storage stays down.
            _ABORTED_RUNS.add(str(bounded_context[0]))
            try:
                _bounded_update(*bounded_context, block=True, status="invalid-response",
                                error="could not finalize successful response in run ledger")
            except Exception:
                pass
            if unit_context:raise model_routes.RunFatal('bounded API ledger finalization failed; run blocked') from exc
            raise RuntimeError("bounded API ledger finalization failed; run blocked") from exc
    return {"packet": parsed, "usage": result.get("usage", {}), "resolved_model": result.get("model", effective_model), "provider": provider}


def source_metadata(song_dir: Path) -> dict[str, Any]:
    source = song_dir / ".transcription" / "source.json"
    if not source.is_file():
        return {}
    data = json.loads(source.read_text(encoding="utf-8"))
    return {key: data.get(key) for key in ("source_url", "title", "uploader", "channel", "description", "duration_seconds")}


def duration_seconds(audio: Path) -> float:
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nokey=1:noprint_wrappers=1", str(audio)],
        check=True, capture_output=True, text=True,
    )
    return float(result.stdout.strip())


def validate_alignment(packet: dict[str, Any], duration: float) -> list[str]:
    errors: list[str] = []
    previous = -0.001
    for index, entry in enumerate(packet.get("sequence", [])):
        try:
            start, end = float(entry["start"]), float(entry["end"])
        except (KeyError, TypeError, ValueError):
            errors.append(f"sequence[{index}] has no numeric start/end")
            continue
        if not 0 <= start <= duration or not 0 <= end <= duration:
            errors.append(f"sequence[{index}] exceeds audio duration ({start}–{end} vs {duration})")
        if end < start:
            errors.append(f"sequence[{index}] ends before it starts")
        if start + 0.01 < previous:
            errors.append(f"sequence[{index}] is out of order")
        previous = max(previous, start)
    return errors


def main() -> int:
    options = args()
    song_dir = options.song_dir.resolve()
    audio = (options.audio or song_dir / "audio.m4a").resolve()
    if not audio.is_file():
        raise SystemExit("audio.m4a is required")
    out = song_dir / ".transcription" / "gemini-song-packet"
    out.mkdir(parents=True, exist_ok=True)
    source = source_metadata(song_dir)
    duration = duration_seconds(audio)
    api_key = key()

    transcription_prompt = f"""You are performing the primary transcription of one complete devotional song. Listen to the ENTIRE attached recording carefully. Do not omit a single sung, spoken, call-and-response, invocation, refrain, verse, tag, or returning line. Do not infer repeat counts. Do not translate yet.

Use the source metadata only as a lead; do not invent singers or credits from it:
{json.dumps(source, ensure_ascii=False)}

Return strict JSON: {{"metadata":{{"languages":[],"script":"","singer_candidates":[],"credit_evidence":[]}},"lines":[{{"id":"stable-kebab-id","source_text":"exact heard text in source script when known","roman":"careful transliteration","kind":"invocation|refrain|verse|bridge|closing|spoken|instrumental|uncertain","notes":""}}],"performance_order":[{{"line_id":"id","occurrence":1,"notes":""}}],"uncertainties":[]}}. The performance_order must include every return as a separate item."""
    print("Gemini stage 1/3: complete transcription…", file=sys.stderr)
    transcription = call(options.model, api_key, transcription_prompt, audio=audio, timeout=options.timeout)
    (out / "01-transcription.json").write_text(json.dumps(transcription, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    alignment_prompt = f"""You are verifying a complete lyric transcript against the ENTIRE attached recording. The recording duration is exactly {duration:.3f} seconds. The candidate transcript is below. Listen from start to finish and return the corrected canonical lyrics plus the actual performance order and first-syllable absolute source time for every displayed entry.

Critical rules: do not drop a line; do not replace a lead pickup with a later chorus; do not merge a returning line with an earlier occurrence; do not guess repeat counts. A timing starts at the first audible syllable of that exact displayed lyric. Repeats may only cover immediately contiguous identical performances. Include spoken invocations and genuine vocal tags; leave instrumental gaps unlabelled. Every start/end must be between 0 and {duration:.3f}; an output outside that range is invalid.

Candidate transcript:
{json.dumps(transcription['packet'], ensure_ascii=False)}

Return strict JSON: {{"verified_lines":[{{"id":"","source_text":"","roman":"","kind":"","translation_notes":""}}],"sequence":[{{"ref":"id","section":"invocation|refrain|verse|bridge|closing|spoken|instrumental","repeats":1,"start":0.0,"end":0.0,"evidence":""}}],"missing_or_changed":[],"trim":{{"recommended":false,"start":null,"end":null,"reason":""}}}}."""
    print("Gemini stage 2/3: lyric-aware timing and sequence…", file=sys.stderr)
    alignment = call(options.model, api_key, alignment_prompt, audio=audio, timeout=options.timeout)
    (out / "02-alignment.json").write_text(json.dumps(alignment, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    alignment_errors = validate_alignment(alignment["packet"], duration)
    if alignment_errors:
        packet = {"source": source, "model_requested": options.model, "duration_seconds": duration, "created_at": time.time(), "transcription": transcription, "alignment": alignment, "validation_errors": alignment_errors, "publication_status": "blocked"}
        (out / "song-packet.json").write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("Alignment is invalid; translation skipped and publication blocked.", file=sys.stderr)
        return 2

    provided = options.provided_translation.read_text(encoding="utf-8") if options.provided_translation else None
    translation_prompt = f"""Translate the verified devotional lyrics below in this mandatory order:
1. Segment every source line into its actual words or meaningful grammatical units and give a concise literal gloss for each unit.
2. State any idiom, ellipsis, agreement, or syntax needed to combine those glosses.
3. Write the literal English line ONLY from that word map and stated grammar. Do not replace a gloss with a looser synonym (for example, do not turn “causing longing to take hold” into “awakening” unless the word map itself supports that change).
4. Optionally give a poetic English rendering, clearly separate from the literal line.

Preserve poetic imagery and devotional register, but never omit a line or add doctrinal interpretation. Treat uncertainty honestly.

When a supplied translation exists, compare it as an independent witness: retain good wording, identify material differences, and explain each change. Do not treat it as automatically correct or automatically disposable.

Verified lyrics:
{json.dumps(alignment['packet'].get('verified_lines', []), ensure_ascii=False)}

Supplied translation (optional):
{provided or '(none)'}

Return strict JSON: {{"translations":[{{"id":"","word_glosses":[{{"roman":"","gloss":""}}],"grammar_note":"","literal_english":"","poetic_english":"","uncertainty":""}}],"comparison":[{{"id":"","supplied":"","chosen":"","reason":""}}]}}."""
    print("Gemini stage 3/3: translation and comparison…", file=sys.stderr)
    translation = call(options.model, api_key, translation_prompt, audio=None, timeout=options.timeout)
    (out / "03-translation.json").write_text(json.dumps(translation, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    packet = {"source": source, "model_requested": options.model, "duration_seconds": duration, "created_at": time.time(), "transcription": transcription, "alignment": alignment, "translation": translation, "publication_status": "review-required"}
    (out / "song-packet.json").write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote review packet: {out / 'song-packet.json'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(1)
