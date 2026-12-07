"""Bounded, private translation repair of an existing reader.

prepare -> run -> export_candidate never changes a published reader. JSON
artifacts bind the original reader, owner baseline, rules, selected catalog and
engine. A completed review is a model judgment, not source proof or publication.
The caller owns shared experiment/provider budgets across independent song runs.
"""
from __future__ import annotations

import copy
import fcntl
import hashlib
import json
import math
import os
import re
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import bhakti_codex
import bhakti_translation_catalog as translation_catalog
import bhakti_translation_policy as translation_policy
import editorial_baselines
import prepare_library_review
from prepare_library_review import load_javascript

ENGINE_FILES = (Path(__file__), Path(translation_catalog.__file__), Path(translation_policy.__file__), Path(bhakti_codex.__file__), Path(editorial_baselines.__file__),
                Path(prepare_library_review.__file__), Path(__file__).with_name("song.py"))
STATUSES = frozenset(("prepared", "running", "candidate", "needs-evidence", "needs-revision",
                      "reviewed-candidate", "failed", "unknown-outcome"))
DEFAULT_MODEL = "gpt-6-astra"
MAX_ARTIFACT_BYTES = 8_000_000


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _hash(value):
    return hashlib.sha256(value if isinstance(value, bytes) else _json(value).encode()).hexdigest()


def _read(path):
    if path.stat().st_size > MAX_ARTIFACT_BYTES:
        raise ValueError("Repair artifact exceeds size limit")
    return json.loads(path.read_text())


def _write(path, value):
    content = _json(value).encode()
    if len(content) > MAX_ARTIFACT_BYTES:
        raise ValueError("Repair artifact exceeds size limit")
    fd, temporary = tempfile.mkstemp(prefix=".repair-", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


@contextmanager
def _lock(directory):
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    with (directory / ".lock").open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("Another writer owns this repair run") from exc
        try:
            yield
        finally:
            fcntl.flock(stream, fcntl.LOCK_UN)


def _private_directory(root, directory):
    root, directory = Path(root).resolve(), Path(directory).resolve()
    if not directory.is_relative_to(root / ".transcription"):
        raise ValueError("Repair runs must be private directories under .transcription")
    return root, directory


def _engine_identity():
    return {str(path.resolve()): _hash(path.read_bytes()) for path in ENGINE_FILES}


def prepare(root: Path, slug: str, run_dir: Path, *, contract: str, catalog: dict,
            model: str = DEFAULT_MODEL, reviewed_findings: dict | None = None) -> dict:
    """Freeze one existing reader. Existing identical preparation is reusable."""
    root, run_dir = _private_directory(root, run_dir)
    if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug):
        raise ValueError("Invalid song slug")
    if not isinstance(contract, str) or not contract.strip() or not isinstance(catalog, dict):
        raise ValueError("Supply the operative editorial contract and selected catalog")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("An exact model is required")
    path = root / "songs" / slug / "data.js"
    source = path.read_bytes()
    reader = load_javascript(source)
    if any(key not in reader for key in ("SONG_META", "SONG_LINES", "SONG_SEQUENCE", "SONG_TIMINGS")):
        raise ValueError("Reader lacks required song objects")
    if not isinstance(reader["SONG_LINES"], dict) or not reader["SONG_LINES"]:
        raise ValueError("Reader has no line definitions")
    editorial_baselines.assert_english_preserved(slug, reader["SONG_LINES"], root=root)
    snapshot = {"version": 1, "root": str(root), "slug": slug, "reader": reader,
                "source_sha256": _hash(source),
                "baseline_sha256": _hash((root / "data/editorial_baselines.json").read_bytes()),
                "contract": contract, "catalog": copy.deepcopy(catalog), "model": model,
                "engine": _engine_identity()}
    stage, status, findings = "discovery", "prepared", []
    if reviewed_findings is not None:
        fields = ('source_sha256', 'reviewer', 'reason', 'coverage', 'findings')
        _keys(reviewed_findings, fields, fields)
        _text(reviewed_findings['reviewer'])
        _text(reviewed_findings['reason'])
        if reviewed_findings['source_sha256'] != snapshot['source_sha256']:
            raise ValueError('Reviewed findings belong to a different reader')
        validate_response(snapshot, 'discovery', {key: reviewed_findings[key] for key in ('coverage', 'findings')})
        snapshot['reviewed_findings'] = copy.deepcopy(reviewed_findings)
        findings = reviewed_findings['findings']
        stage = 'repair' if findings else 'review'
        if any(finding['needs_evidence'] for finding in findings):
            status = 'needs-evidence'
    snapshot["identity"] = _hash(snapshot)
    with _lock(run_dir):
        if (run_dir / "input.json").exists():
            if _read(run_dir / "input.json") != snapshot:
                raise ValueError("Run already belongs to different frozen inputs")
        else:
            _write(run_dir / "input.json", snapshot)
            _write(run_dir / "state.json", {"status": status, "stage": stage,
                "input_identity": snapshot["identity"], "calls": 0, "rounds": 0,
                "findings": copy.deepcopy(findings), "metrics": []})
    return snapshot


def _verified_snapshot(root, run_dir, contract, catalog, model=None):
    snapshot = _read(run_dir / "input.json")
    identity = snapshot.pop("identity")
    if _hash(snapshot) != identity:
        raise ValueError("Frozen input was modified")
    snapshot["identity"] = identity
    if (snapshot["root"] != str(root) or snapshot["contract"] != contract
            or snapshot["catalog"] != catalog or snapshot["engine"] != _engine_identity()
            or (model is not None and snapshot["model"] != model)):
        raise ValueError("Stale root, contract, catalog, engine or model")
    if _hash((root / "songs" / snapshot["slug"] / "data.js").read_bytes()) != snapshot["source_sha256"]:
        raise ValueError("Current reader differs from frozen original")
    if _hash((root / "data/editorial_baselines.json").read_bytes()) != snapshot["baseline_sha256"]:
        raise ValueError("Owner baseline changed since preparation")
    return snapshot


def stage_prompt(snapshot: dict, stage: str, *, candidate: dict | None = None,
                 findings=(), evidence=()) -> str:
    """Shared fixture/live prompt. Each unique line and performed order appear once."""
    if stage not in ("discovery", "repair", "review"):
        raise ValueError("Unknown repair stage")
    reader = candidate if candidate is not None else snapshot["reader"]
    rows = []
    for line_id, line in reader["SONG_LINES"].items():
        row = {key: line[key] for key in ("source", "sourceLanguage", "roman", "english", "grammarNote")
               if key in line}
        row.update(id=line_id, words=[dict(index=index, roman=word.get("roman", ""),
                        gloss=word.get("gloss", "")) for index, word in enumerate(line.get("words", []))])
        rows.append(row)
    instructions = {
        "discovery": "Read every unique line, popup and note in the complete performed context. Report concrete "
            "semantic, cultural/connotative, image, word-accounting, linkage and English-craft defects. "
            "Preserve good passages. Cover every line ID including instrumental definitions. "
            "Flag needs_evidence only for consequential uncertainty that prevents a responsible judgment; "
            "absence of an old dictionary is not itself a hold. Do not write replacement lyrics yet.",
        "repair": "Settle the affected contextual word senses before writing English. Return sense_decisions "
            "with chosen_meaning, grammatical_role, contextual_reason, evidence_kind and evidence_ids. "
            "Use contextual-inference honestly when evidence is not needed or unavailable. Then return "
            "minimal English/gloss/grammarNote patches. Link syntax is {0,1:English phrase}; repeated indices "
            "can be legitimate. Do not change source, roman, word identities, order, metadata or timings. "
            "Give each prior finding a source-bound disposition: resolved, retained or rejected. Rejection "
            "requires substantive contextual reasoning, not a cleaner verdict. A popup-only defect need not "
            "rewrite sound English. Never change owner-protected visible English.",
        "review": "Independently review the complete candidate against source, word meanings and the contract. "
            "Cover every line ID. Judge fidelity and English craft separately in concrete findings. Verify "
            "all retained prior findings with a substantive resolved/retained/rejected disposition. 'ready' "
            "requires no new or retained unresolved findings; otherwise use needs-revision or needs-evidence. "
            "Do not treat earlier model confidence, dictionary glosses or schema validity as semantic proof.",
    }
    baseline = editorial_baselines.load_baselines(Path(snapshot["root"])).get(snapshot["slug"])
    shared_details, compact_findings = {}, []
    details = [finding['detail'] for finding in findings]
    for finding in findings:
        detail = finding['detail']
        if details.count(detail) > 1:
            shared_details.setdefault(detail, 'detail-' + str(len(shared_details) + 1))
            compact_findings.append({**finding, 'detail': {'ref': shared_details[detail]}})
        else:
            compact_findings.append(finding)
    context = {"lines": rows, "order": reader["SONG_SEQUENCE"],
               "languages": reader["SONG_META"].get("languages", []),
               "context": {key: reader["SONG_META"][key] for key in ("title", "subtitle", "writer")
                           if key in reader["SONG_META"]},
               "owner_protected_english": bool(baseline), "catalog": snapshot["catalog"],
               "prior_findings": compact_findings,
               "finding_details": {identity: detail for detail, identity in shared_details.items()},
               "evidence": list(evidence),
               "prior_review_provenance": {key: snapshot.get('reviewed_findings', {}).get(key)
                   for key in ('source_sha256', 'reviewer', 'reason')}}
    popup_fields = (
        "Put reader meanings in patches[].words[].gloss; put grammatical analysis and supporting rationale in "
        "sense_decisions[].grammatical_role, sense_decisions[].contextual_reason and dispositions[].reason."
        if stage == "repair" else
        "The supplied words[].gloss values are reader popups; findings[].detail holds private review rationale."
    )
    return (snapshot["contract"] + "\n\n" + instructions[stage] + "\n\n"
            + translation_policy.popup_output_guidance() + "\n" + popup_fields + "\n\n" + _json(context))


def _object(properties, required=None):
    return {"type": "object", "properties": properties, "required": list(properties) if required is None else required,
            "additionalProperties": False}


def output_schema(stage: str) -> dict:
    """Strict structured output schema shared by subscription and benchmark adapters."""
    string = {"type": "string"}
    indices = {"type": "array", "items": {"type": "integer", "minimum": 0}}
    array = lambda item: {"type": "array", "items": item}
    finding = _object({"id": string, "line_id": string, "word_indices": indices,
                       "kind": string, "detail": string, "needs_evidence": {"type": "boolean"}})
    disposition = _object({"finding_id": string, "line_id": string,
        "status": {"type": "string", "enum": ["resolved", "retained", "rejected"]}, "reason": string})
    if stage == "discovery":
        return _object({"coverage": array(string), "findings": array(finding)})
    if stage == "repair":
        # Optional patch fields have nullable schema slots for strict-model output;
        # omitted slots are also accepted by the boundary validator.
        nullable = {"type": ["string", "null"]}
        return _object({"patches": array(_object({"line_id": string, "english": nullable,
            "grammarNote": nullable, "words": array(_object({"index": {"type": "integer", "minimum": 0},
                                                               "gloss": string}))})),
            "sense_decisions": array(_object({"line_id": string, "word_indices": indices,
                "chosen_meaning": string, "grammatical_role": string, "contextual_reason": string,
                "evidence_kind": string, "evidence_ids": array(string),
                "rendering": {"anyOf": [translation_catalog.rendering_schema(), {"type": "null"}]}})),
            "dispositions": array(disposition)})
    if stage == "review":
        return _object({"coverage": array(string), "findings": array(finding),
            "dispositions": array(disposition),
            "verdict": {"type": "string", "enum": ["ready", "needs-revision", "needs-evidence"]}})
    raise ValueError("Unknown repair stage")


def _keys(value, allowed, required=()):
    if not isinstance(value, dict) or set(value) - set(allowed) or set(required) - set(value):
        raise ValueError("Malformed response fields")


def _text(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Expected substantive text")


def _word_indices(lines, line_id, indices):
    if line_id not in lines or not isinstance(indices, list) or any(
            type(index) is not int or not 0 <= index < len(lines[line_id].get("words", [])) for index in indices):
        raise ValueError("Unknown line or source-word index")


def apply_patches(snapshot: dict, patches: list) -> dict:
    """Apply only English/linkage, popup gloss and grammar-note edits to a copy."""
    if not isinstance(patches, list):
        raise ValueError("Patches must be a list")
    candidate = copy.deepcopy(snapshot["reader"])
    lines = candidate["SONG_LINES"]
    seen = set()
    for patch in patches:
        _keys(patch, ("line_id", "english", "grammarNote", "words"), ("line_id",))
        line_id = patch["line_id"]
        if line_id not in lines or line_id in seen:
            raise ValueError("Unknown or duplicate patched line")
        seen.add(line_id)
        for field in ("english", "grammarNote"):
            if patch.get(field) is not None:
                if not isinstance(patch[field], str):
                    raise ValueError("Patched text must be a string")
                lines[line_id][field] = patch[field]
        words = patch.get("words", [])
        if not isinstance(words, list):
            raise ValueError("Word patches must be a list")
        seen_words = set()
        for word in words:
            _keys(word, ("index", "gloss"), ("index", "gloss"))
            index = word["index"]
            _word_indices(lines, line_id, [index])
            if index in seen_words:
                raise ValueError("Duplicate word patch")
            seen_words.add(index)
            _text(word["gloss"])
            lines[line_id]["words"][index]["gloss"] = word["gloss"]
        if patch.get("english") is not None:
            english = patch["english"]
            links = list(re.finditer(r"\{(\d+(?:,\d+)*):([^{}]*)\}", english))
            residue = re.sub(r"\{(\d+(?:,\d+)*):([^{}]*)\}", "", english)
            if residue.strip():
                raise ValueError("English has text outside source-word links")
            if any(len(set(link.group(1).split(","))) > 3 for link in links):
                raise ValueError("One English link covers more than three source words")
            indices = [int(value) for link in links for value in link.group(1).split(",")]
            _word_indices(lines, line_id, indices)
            if set(indices) != set(range(len(lines[line_id].get("words", [])))):
                raise ValueError("English links omit source words")
    try:
        editorial_baselines.assert_english_preserved(snapshot["slug"], lines, root=Path(snapshot["root"]))
    except RuntimeError as exc:
        raise ValueError(str(exc)) from exc
    return candidate


def _linked_senses(english: str) -> dict:
    """Per-token realization, retaining phrase membership and repeated occurrences."""
    result = {}
    for position, link in enumerate(re.finditer(r"\{(\d+(?:,\d+)*):([^{}]*)\}", english)):
        indices = tuple(int(value) for value in link.group(1).split(','))
        for index in indices:
            result.setdefault(index, []).append((position, indices, link.group(2)))
    return result


def validate_response(snapshot: dict, stage: str, response: dict, *, findings=()) -> None:
    """Validate protocol accountability, not the truth of a linguistic judgment."""
    schema = output_schema(stage)
    _keys(response, schema["properties"], schema["required"])
    lines = snapshot["reader"]["SONG_LINES"]
    if stage in ("discovery", "review"):
        coverage = response["coverage"]
        if not isinstance(coverage, list) or sorted(coverage) != sorted(lines):
            raise ValueError("Review must cover every unique line exactly once")
        if not isinstance(response["findings"], list):
            raise ValueError("Findings must be a list")
        seen = set()
        for finding in response["findings"]:
            keys = ("id", "line_id", "word_indices", "kind", "detail", "needs_evidence")
            _keys(finding, keys, keys)
            for key in ("id", "kind", "detail"):
                _text(finding[key])
            _word_indices(lines, finding["line_id"], finding["word_indices"])
            if finding["id"] in seen or type(finding["needs_evidence"]) is not bool:
                raise ValueError("Duplicate finding ID or malformed evidence flag")
            seen.add(finding["id"])
    if stage in ("repair", "review"):
        prior = {finding["id"]: finding for finding in findings}
        dispositions = response["dispositions"]
        if not isinstance(dispositions, list) or len(dispositions) != len(prior):
            raise ValueError("Every prior finding needs one disposition")
        seen = set()
        for disposition in dispositions:
            keys = ("finding_id", "line_id", "status", "reason")
            _keys(disposition, keys, keys)
            finding_id = disposition["finding_id"]
            if (finding_id not in prior or finding_id in seen
                    or disposition["line_id"] != prior[finding_id]["line_id"]
                    or disposition["status"] not in ("resolved", "retained", "rejected")):
                raise ValueError("Invalid prior-finding disposition")
            _text(disposition["reason"])
            seen.add(finding_id)
    if stage == "repair":
        apply_patches(snapshot, response["patches"])
        decisions = response["sense_decisions"]
        if not isinstance(decisions, list):
            raise ValueError("Sense decisions must be a list")
        covered = set()
        for decision in decisions:
            keys = ("line_id", "word_indices", "chosen_meaning", "grammatical_role", "contextual_reason",
                    "evidence_kind", "evidence_ids")
            _keys(decision, (*keys, "rendering"), keys)
            _word_indices(lines, decision["line_id"], decision["word_indices"])
            for key in ("chosen_meaning", "grammatical_role", "contextual_reason", "evidence_kind"):
                _text(decision[key])
            if not isinstance(decision["evidence_ids"], list) or any(not isinstance(x, str) for x in decision["evidence_ids"]):
                raise ValueError("Evidence identities must be strings")
            if decision.get("rendering") is not None:
                translation_catalog.validate_rendering(decision["rendering"], decision["evidence_ids"])
            covered.update((decision["line_id"], index) for index in decision["word_indices"])
        changed_words = {(patch["line_id"], word["index"]) for patch in response["patches"]
                         for word in patch.get("words", [])}
        for patch in response['patches']:
            if patch.get('english') is None:
                continue
            before = _linked_senses(lines[patch['line_id']].get('english', ''))
            after = _linked_senses(patch['english'])
            changed_words.update((patch['line_id'], index) for index in before.keys() | after.keys()
                                 if before.get(index) != after.get(index))
        affected = changed_words | {(finding["line_id"], index) for finding in findings
                                   for index in finding["word_indices"]}
        if not affected <= covered:
            raise ValueError("Affected word senses were not settled before English")
    if stage == "review":
        if response["verdict"] not in ("ready", "needs-revision", "needs-evidence"):
            raise ValueError("Unknown review verdict")
        if response["verdict"] == "ready" and (response["findings"] or
                any(item["status"] == "retained" for item in response["dispositions"])):
            raise ValueError("Ready review contains unresolved findings")


def _save_state(run_dir, state):
    if state["status"] not in STATUSES:
        raise ValueError("Invalid state")
    _write(run_dir / "state.json", state)
    return copy.deepcopy(state)


def _load_request(path):
    saved = _read(path)
    if _hash(saved.get("request")) != path.stem:
        raise ValueError("Stored request identity changed")
    if saved.get("status") == "completed" and (
            _hash(saved.get("result")) != saved.get("result_sha256")
            or _hash(saved.get("metric")) != saved.get("metric_sha256")):
        raise ValueError("Stored result or usage receipt changed")
    return saved


def run(root: Path, run_dir: Path, *, contract: str, catalog: dict,
        model: str | None = None, max_calls: int = 3, max_rounds: int = 1,
        timeout_seconds: float = 600, deadline: float | None = None, runner=None,
        evidence=()) -> dict:
    """Run/reuse a bounded subscription repair. Unknown effects never retry.

    First-dispatch limits persist; later arguments cannot enlarge them. The
    caller supplies inspected evidence to resume an explicit evidence hold.
    """
    root, run_dir = _private_directory(root, run_dir)
    if (type(max_calls) is not int or not 1 <= max_calls <= 12 or type(max_rounds) is not int
            or not 1 <= max_rounds <= 5 or not math.isfinite(timeout_seconds)
            or not 0 < timeout_seconds <= 600 or (deadline is not None and not math.isfinite(deadline))):
        raise ValueError("Invalid bounded execution limits")
    runner = runner or bhakti_codex.run_codex
    with _lock(run_dir):
        snapshot = _verified_snapshot(root, run_dir, contract, catalog, model)
        state = _read(run_dir / "state.json")
        if state["input_identity"] != snapshot["identity"]:
            raise ValueError("State belongs to another input")
        if state["status"] in ("reviewed-candidate", "failed", "unknown-outcome"):
            return state
        interrupted = None
        if state["status"] == "running":
            active_id = state.get("active_request", "")
            if not re.fullmatch(r"[0-9a-f]{64}", active_id):
                raise ValueError("Running state lacks a valid request identity")
            active_path = run_dir / "requests" / (active_id + ".json")
            interrupted = _load_request(active_path) if active_path.exists() else None
            if not interrupted or interrupted["status"] != "completed":
                state.update(status="unknown-outcome", reason="Interrupted request has no confirmed completion")
                return _save_state(run_dir, state)
        if "limits" not in state:
            state["limits"] = {"max_calls": max_calls, "max_rounds": max_rounds,
                               "timeout_seconds": timeout_seconds,
                               "deadline": deadline if deadline is not None else time.time() + max_calls * timeout_seconds}
        limits = state["limits"]
        if state["status"] == "needs-evidence" and not evidence:
            return state
        candidate = _read(run_dir / "candidate.json") if (run_dir / "candidate.json").exists() else snapshot["reader"]
        while True:
            stage = state["stage"]
            working = dict(snapshot, reader=candidate)
            prompt = stage_prompt(snapshot, stage, candidate=candidate,
                                  findings=state["findings"], evidence=evidence)
            schema = output_schema(stage)
            request = {"stage": stage, "prompt": prompt, "schema": schema, "model": snapshot["model"],
                       "candidate_sha256": _hash(candidate)}
            request_id = _hash(request)
            requests = run_dir / "requests"
            requests.mkdir(mode=0o700, exist_ok=True)
            path = requests / (request_id + ".json")
            saved = _load_request(path) if path.exists() else None
            if interrupted is not None:
                # Finish custody of the confirmed prior response even if supplied
                # research changed since the interruption. It is never reissued.
                saved = interrupted
                request = saved["request"]
                if request["stage"] != stage:
                    raise ValueError("Interrupted request stage differs from state")
                request_id = _hash(request)
                interrupted = None
            if saved and stage == "review" and request["candidate_sha256"] != _hash(candidate):
                raise ValueError("Stored review belongs to a different candidate")
            if saved and saved["status"] != "completed":
                state.update(status="unknown-outcome", reason="Earlier request has no confirmed completion")
                return _save_state(run_dir, state)
            if stage == "repair" and saved and state.get("last_repair_request") == request_id:
                state.update(status="needs-revision", reason="Repeated repair has no new inputs or evidence")
                return _save_state(run_dir, state)
            if saved:
                response = saved["result"]["packet"]
                if not any(item["request_id"] == request_id for item in state["metrics"]):
                    state["metrics"].append(saved["metric"])
            else:
                remaining = limits["deadline"] - time.time()
                if (state["calls"] >= limits["max_calls"] or remaining <= 0
                        or (stage == "repair" and state["rounds"] >= limits["max_rounds"])):
                    state.update(status="needs-revision", reason="Persisted call, round or time limit reached")
                    return _save_state(run_dir, state)
                state["calls"] += 1
                if stage == "repair":
                    state["rounds"] += 1
                state.update(status="running", active_request=request_id)
                _write(path, {"status": "running", "request": request})
                _save_state(run_dir, state)
                started = time.monotonic()
                try:
                    result = runner(run_dir, prompt, schema, model=snapshot["model"],
                                    source_research=False,
                                    timeout_seconds=min(limits["timeout_seconds"], remaining))
                except Exception as exc:
                    receipt = getattr(exc, "receipt", {})
                    state.update(status="unknown-outcome", reason=type(exc).__name__)
                    state["metrics"].append({"stage": stage, "request_id": request_id,
                        "elapsed_seconds": time.monotonic() - started, "prompt_bytes": len(prompt.encode()),
                        "receipt": receipt, "outcome": "unknown-outcome"})
                    _write(path, {"status": "unknown-outcome", "request": request, "receipt": receipt})
                    return _save_state(run_dir, state)
                metric = {"stage": stage, "request_id": request_id,
                    "elapsed_seconds": time.monotonic() - started, "prompt_bytes": len(prompt.encode()),
                    "output_bytes": len(_json(result.get("packet")).encode()),
                    "receipt": result.get("receipt", {}), "outcome": "completed"}
                _write(path, {"status": "completed", "request": request, "result": result,
                              "result_sha256": _hash(result), "metric": metric, "metric_sha256": _hash(metric)})
                state["metrics"].append(metric)
                response = result.get("packet")
            try:
                validate_response(working, stage, response, findings=state["findings"])
            except (ValueError, TypeError, KeyError) as exc:
                state.update(status="failed", reason="Malformed " + stage + " response: " + str(exc))
                return _save_state(run_dir, state)
            state.pop("active_request", None)
            if stage == "discovery":
                _write(run_dir / "discovery.json", response)
                state["findings"] = response["findings"]
                state["stage"] = "repair" if state["findings"] else "review"
                state["status"] = "prepared"
                if any(finding["needs_evidence"] for finding in state["findings"]) and not evidence:
                    state.update(status="needs-evidence", reason="Discovery identified consequential missing evidence")
                    return _save_state(run_dir, state)
            elif stage == "repair":
                candidate = apply_patches(working, response["patches"])
                _write(run_dir / "candidate.json", candidate)
                _write(run_dir / ("repair-" + str(state["rounds"]) + ".json"), response)
                state.update(status="candidate", stage="review", last_repair_request=request_id)
            else:
                _write(run_dir / "review.json", response)
                if response["verdict"] == "ready":
                    _write(run_dir / "candidate.json", candidate)
                    state.update(status="reviewed-candidate", candidate_sha256=_hash(candidate),
                                 review_sha256=_hash(response))
                    return _save_state(run_dir, state)
                previous = {finding["id"]: finding for finding in state["findings"]}
                for finding in response["findings"]:
                    if finding["id"] in previous and previous[finding["id"]] != finding:
                        state.update(status="failed", reason="Review reused a finding ID for different content")
                        return _save_state(run_dir, state)
                    previous[finding["id"]] = finding
                state["findings"] = list(previous.values())
                state["stage"] = "repair"
                state["status"] = response["verdict"]
                if response["verdict"] == "needs-evidence":
                    return _save_state(run_dir, state)
            _save_state(run_dir, state)


def _diff(original, candidate):
    patches = []
    for line_id, old in original["SONG_LINES"].items():
        new = candidate["SONG_LINES"][line_id]
        patch = {"line_id": line_id}
        for field in ("english", "grammarNote"):
            if old.get(field) != new.get(field):
                patch[field] = new.get(field)
        words = [{"index": index, "gloss": word["gloss"]}
                 for index, word in enumerate(new.get("words", []))
                 if word.get("gloss") != old["words"][index].get("gloss")]
        if words:
            patch["words"] = words
        if len(patch) > 1:
            patches.append(patch)
    return patches


def export_candidate(root: Path, run_dir: Path, *, contract: str, catalog: dict) -> dict:
    """Return a checked private diff; application/compiler/release are separate."""
    root, run_dir = _private_directory(root, run_dir)
    with _lock(run_dir):
        snapshot = _verified_snapshot(root, run_dir, contract, catalog)
        state = _read(run_dir / "state.json")
        if state["status"] != "reviewed-candidate":
            raise ValueError("Candidate has not passed fresh review")
        candidate, review = _read(run_dir / "candidate.json"), _read(run_dir / "review.json")
        if _hash(candidate) != state["candidate_sha256"] or _hash(review) != state["review_sha256"]:
            raise ValueError("Candidate or review changed after acceptance")
        validate_response(dict(snapshot, reader=candidate), "review", review, findings=state["findings"])
        patches = _diff(snapshot["reader"], candidate)
        if apply_patches(snapshot, patches) != candidate:
            raise ValueError("Candidate changed an immutable layer")
        result = {"slug": snapshot["slug"], "input_identity": snapshot["identity"],
                  "source_sha256": snapshot["source_sha256"], "candidate_sha256": state["candidate_sha256"],
                  "review_sha256": state["review_sha256"], "patches": patches,
                  "candidate": candidate, "review": review}
        _write(run_dir / "export.json", result)
        return result
