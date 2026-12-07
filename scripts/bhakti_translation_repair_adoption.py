"""Compile and adopt an adjudicated private repair; never publish or release.

Application journals retain both originals and proposals. Two filesystem files
cannot be replaced atomically together: an interrupted application is explicitly
recoverable, and rollback only touches bytes still owned by this transaction.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import bhakti_translation_repair as repair


def _replace(path: Path, content: bytes):
    """Atomic single-file replacement, preserving an existing target's mode."""
    fd, temporary = tempfile.mkstemp(prefix=".adopt-", dir=path.parent)
    try:
        if path.exists():
            os.fchmod(fd, path.stat().st_mode & 0o777)
        with os.fdopen(fd, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _adjudication(run_dir, exported):
    path = run_dir / "adjudication.json"
    try:
        record = repair._read(path)
    except (OSError, ValueError) as exc:
        raise ValueError("A source/craft adjudication of this candidate is required") from exc
    if (record.get("status") != "accepted"
            or record.get("candidate_sha256") != exported["candidate_sha256"]
            or record.get("review_sha256") != exported["review_sha256"]
            or any(not isinstance(record.get(key), str) or not record[key].strip()
                   for key in ("reviewer", "reason"))):
        raise ValueError("Adjudication does not accept this exact candidate and review")
    return repair._hash(path.read_bytes())


def _patch_authoring(content, patches):
    rows = content.decode().splitlines(keepends=True)
    by_id = {item["line_id"]: item for item in patches}
    starts = []
    for index, row in enumerate(rows):
        head = re.fullmatch(r"\[([a-z0-9-]+)(?:\s+[a-z]+)?(?:\s+lang=\w+)?\]", row.strip())
        if head:
            starts.append((index, head[1]))
    for offset in range(len(starts) - 1, -1, -1):
        start, line_id = starts[offset]
        if line_id not in by_id:
            continue
        end = starts[offset + 1][0] if offset + 1 < len(starts) else len(rows)
        item, token_rows, fields = by_id.pop(line_id), [], {}
        for index in range(start + 1, end):
            text = rows[index].strip()
            if not text or text.startswith("#"):
                continue
            field = re.match(r"(\w+):", text)
            if field:
                fields[field[1]] = index
            elif text.count("|") == 2:
                token_rows.append(index)
        for word in item.get("words", []):
            value = word["gloss"]
            if any(character in value for character in "|\r\n"):
                raise ValueError("Popup cannot be represented in song.txt token syntax")
            index = token_rows[word["index"]]
            parts = rows[index].split("|")
            leading = re.match(r"\s*", parts[1]).group()
            trailing = re.search(r"\s*$", parts[1]).group()
            rows[index] = parts[0] + "|" + leading + value + trailing + "|" + parts[2]
        for key, field in (("english", "en"), ("grammarNote", "note")):
            value = item.get(key)
            if value is None:
                continue
            if "\n" in value or "\r" in value:
                raise ValueError("Authoring fields must fit one line")
            if field in fields:
                index = fields[field]
                prefix = re.match(r"\s*\w+:\s*", rows[index].rstrip("\r\n")).group()
                ending = "\r\n" if rows[index].endswith("\r\n") else "\n"
                rows[index] = prefix + value + ending
            else:
                index = fields.get("order", end)
                rows.insert(index, field + ": " + value + "\n")
    if by_id:
        raise ValueError("Patched line missing from canonical authoring")
    return "".join(rows).encode()


def _compile(root, app_dir, slug, content):
    """Use the real compiler in a child with isolated mutable module globals."""
    with tempfile.TemporaryDirectory(prefix="compile-", dir=app_dir) as temporary:
        stage = Path(temporary)
        work = stage / ".transcription/songs"
        (work / slug).mkdir(parents=True)
        (work / slug / "song.txt").write_bytes(content)
        (stage / "data").mkdir()
        shutil.copyfile(root / "data/song_tag_overrides.json", stage / "data/song_tag_overrides.json")
        code = (
            "import sys,json;from pathlib import Path;sys.path.insert(0,sys.argv[1]);import song;"
            "song.ROOT=Path(sys.argv[2]);song.WORK=song.ROOT/'.transcription/songs';"
            "print(json.dumps(song.compile_song(sys.argv[3]),ensure_ascii=False))"
        )
        result = subprocess.run([sys.executable, "-c", code, str(Path(__file__).parent), str(stage), slug],
                                capture_output=True, text=True, timeout=60)
        if result.returncode:
            raise ValueError("Private song compiler rejected authoring: " + result.stderr[-4000:])
        return json.loads(result.stdout)


def _line_view(lines):
    return {line_id: {**{field: line.get(field, "") for field in
                        ("source", "sourceLanguage", "roman", "english", "grammarNote")},
                      "sourceWords": line.get("sourceWords", []),
                      "words": [{"roman": word["roman"], "gloss": word["gloss"]}
                                for word in line.get("words", [])]}
            for line_id, line in lines.items()}


def _order_view(sequence):
    return [{"ref": item["ref"], "section": item["section"], "repeats": item.get("repeats", 1)}
            for item in sequence]


def _serialize(reader):
    if any(not re.fullmatch(r"[A-Za-z_$][A-Za-z0-9_$]*", key) for key in reader):
        raise ValueError("Unsupported reader property name")
    data = "\n\n".join("window." + key + " = " + json.dumps(value, ensure_ascii=False, indent=2) + ";"
                         for key, value in reader.items()) + "\n"
    content = data.encode()
    if repair.load_javascript(content) != reader:
        raise ValueError("Reader serialization changed parsed values")
    return content


def prepare_application(root: Path, run_dir: Path, *, contract: str, catalog: dict):
    """Create checked proposed files and hash preconditions, without adoption."""
    root, run_dir = repair._private_directory(root, run_dir)
    exported = repair.export_candidate(root, run_dir, contract=contract, catalog=catalog)
    adjudication_sha = _adjudication(run_dir, exported)
    slug = exported["slug"]
    app_dir = run_dir / "application"
    with repair._lock(app_dir):
        if (app_dir / "manifest.json").exists():
            manifest = _manifest(root, run_dir)
            if (manifest["candidate_sha256"] != exported["candidate_sha256"]
                    or manifest["adjudication_sha256"] != adjudication_sha):
                raise ValueError("Existing application belongs to a different adjudication")
            _check_targets(root, app_dir, manifest, allowed="original")
            return repair._read(app_dir / "state.json")
        reader_path = root / "songs" / slug / "data.js"
        original_reader = reader_path.read_bytes()
        if repair._hash(original_reader) != exported["source_sha256"]:
            raise ValueError("Reader changed during application preparation")
        original = repair.load_javascript(original_reader)
        reader_bytes = _serialize(exported["candidate"])
        targets = []
        authoring = root / ".transcription/songs" / slug / "song.txt"
        authoring_sha = None
        if authoring.exists():
            original_text = authoring.read_bytes()
            authoring_sha = repair._hash(original_text)
            proposed_text = _patch_authoring(original_text, exported["patches"])
            old_meta, old_lines, old_order = _compile(root, app_dir, slug, original_text)
            new_meta, new_lines, new_order = _compile(root, app_dir, slug, proposed_text)
            if (_line_view(old_lines) != _line_view(original["SONG_LINES"])
                    or _order_view(old_order) != _order_view(original["SONG_SEQUENCE"])):
                raise ValueError("Canonical authoring differs from the frozen current reader")
            if (_line_view(new_lines) != _line_view(exported["candidate"]["SONG_LINES"])
                    or new_order != old_order or new_meta != old_meta):
                raise ValueError("Compiled authoring differs from the scoped candidate")
            if proposed_text != original_text:
                targets.append(_save_target(root, app_dir, "authoring", authoring, original_text,
                                            proposed_text, "song.txt"))
        if exported["patches"]:
            targets.append(_save_target(root, app_dir, "reader", reader_path, original_reader,
                                        reader_bytes, "reader.js"))
        else:
            # A retained good reader does not need incidental JSON reformatting.
            (app_dir / "reader.js").write_bytes(original_reader)
        manifest = {"version": 1, "root": str(root), "slug": slug,
                    "candidate_sha256": exported["candidate_sha256"],
                    "review_sha256": exported["review_sha256"],
                    "adjudication_sha256": adjudication_sha,
                    "source_sha256": exported["source_sha256"],
                    "authoring_sha256": authoring_sha, "targets": targets}
        repair._write(app_dir / "manifest.json", manifest)
        state = {"status": "prepared", "manifest_sha256": repair._hash(manifest)}
        repair._write(app_dir / "state.json", state)
        return state


def _save_target(root, app_dir, role, path, original, proposed, filename):
    (app_dir / filename).write_bytes(proposed)
    (app_dir / (filename + ".before")).write_bytes(original)
    return {"role": role, "path": path.relative_to(root).as_posix(), "file": filename,
            "original_sha256": repair._hash(original), "proposed_sha256": repair._hash(proposed)}


def _manifest(root, run_dir):
    app_dir = run_dir / "application"
    manifest, state = repair._read(app_dir / "manifest.json"), repair._read(app_dir / "state.json")
    slug = manifest.get("slug", "")
    if (manifest.get("root") != str(root) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", slug)
            or repair._hash(manifest) != state.get("manifest_sha256")):
        raise ValueError("Application manifest changed")
    expected = {"reader": (f"songs/{slug}/data.js", "reader.js"),
                "authoring": (f".transcription/songs/{slug}/song.txt", "song.txt")}
    seen = set()
    for target in manifest["targets"]:
        role = target.get("role")
        if (role not in expected or role in seen
                or (target.get("path"), target.get("file")) != expected[role]):
            raise ValueError("Invalid application target")
        seen.add(role)
        for suffix, key in (("", "proposed_sha256"), (".before", "original_sha256")):
            if repair._hash((app_dir / (target["file"] + suffix)).read_bytes()) != target[key]:
                raise ValueError("Prepared proposal or backup changed")
    return manifest


def _check_targets(root, app_dir, manifest, *, allowed):
    for target in manifest["targets"]:
        path = root / target["path"]
        if path.resolve() != path or not path.is_file():
            raise ValueError("Application target moved or vanished")
        permitted = {target["original_sha256"], target["proposed_sha256"]} if allowed == "owned" else {
            target[allowed + "_sha256"]}
        if repair._hash(path.read_bytes()) not in permitted:
            raise ValueError("Application target changed outside this transaction")


def _song_lock(root, slug):
    return repair._lock(root / ".transcription/translation-adoption-locks" / slug)


def _rollback(root, run_dir, manifest):
    app_dir = run_dir / "application"
    _check_targets(root, app_dir, manifest, allowed="owned")
    for target in reversed(manifest["targets"]):
        path = root / target["path"]
        if repair._hash(path.read_bytes()) == target["proposed_sha256"]:
            _replace(path, (app_dir / (target["file"] + ".before")).read_bytes())
    state = repair._read(app_dir / "state.json")
    state["status"] = "rolled-back"
    repair._write(app_dir / "state.json", state)
    return state


def recover_application(root: Path, run_dir: Path):
    """Restore only transaction-owned partial writes, preserving other edits."""
    root, run_dir = repair._private_directory(root, run_dir)
    manifest = _manifest(root, run_dir)
    with _song_lock(root, manifest["slug"]), repair._lock(run_dir / "application"):
        manifest = _manifest(root, run_dir)
        state = repair._read(run_dir / "application/state.json")
        if state["status"] not in ("applying", "recovery-needed"):
            return state
        return _rollback(root, run_dir, manifest)


def apply_application(root: Path, run_dir: Path, *, contract: str, catalog: dict):
    """Adopt checked files under one per-song lock; no commit, push or release."""
    root, run_dir = repair._private_directory(root, run_dir)
    manifest = _manifest(root, run_dir)
    app_dir = run_dir / "application"
    with _song_lock(root, manifest["slug"]), repair._lock(app_dir):
        manifest = _manifest(root, run_dir)
        state = repair._read(app_dir / "state.json")
        if state["status"] == "applied":
            _check_targets(root, app_dir, manifest, allowed="proposed")
            return state
        if state["status"] in ("applying", "recovery-needed"):
            state = _rollback(root, run_dir, manifest)
        exported = repair.export_candidate(root, run_dir, contract=contract, catalog=catalog)
        if (_adjudication(run_dir, exported) != manifest["adjudication_sha256"]
                or exported["candidate_sha256"] != manifest["candidate_sha256"]):
            raise ValueError("Adjudication changed after application preparation")
        if not any(target["role"] == "authoring" for target in manifest["targets"]):
            authoring = root / ".transcription/songs" / manifest["slug"] / "song.txt"
            current_sha = repair._hash(authoring.read_bytes()) if authoring.exists() else None
            if current_sha != manifest["authoring_sha256"]:
                raise ValueError("Canonical authoring appeared or changed after preparation")
        _check_targets(root, app_dir, manifest, allowed="original")
        state["status"] = "applying"
        repair._write(app_dir / "state.json", state)
        try:
            for target in manifest["targets"]:
                path = root / target["path"]
                if repair._hash(path.read_bytes()) != target["original_sha256"]:
                    raise ValueError("Target changed immediately before replacement")
                _replace(path, (app_dir / target["file"]).read_bytes())
            _check_targets(root, app_dir, manifest, allowed="proposed")
        except Exception:
            state["status"] = "recovery-needed"
            repair._write(app_dir / "state.json", state)
            _rollback(root, run_dir, manifest)
            raise
        state["status"] = "applied"
        repair._write(app_dir / "state.json", state)
        return state
