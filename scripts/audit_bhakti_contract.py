#!/usr/bin/env python3
"""Report whether every published reader satisfies the canonical data contract.

This does not alter song data. It makes missing source script, meta, or timing
arrays visible before a migration or release rather than allowing a mixed
legacy/new format to look standardized by accident.
"""

from __future__ import annotations

import json
import re
import subprocess
import unicodedata
from pathlib import Path
from typing import Any

import tag_taxonomy
import gloss_policy
import source_word_map
import normalize_embedded_repeats


ROOT = Path(__file__).resolve().parents[1]
VALID_SECTIONS = {"invocation", "refrain", "verse", "bridge", "closing", "spoken", "instrumental"}
REQUIRED_META = {"title", "credit", "writer", "singer", "composer", "languages", "subjectTags",
                 "timingStatus", "translationStatus", "sourceStatus"}
ASSIGNMENT = re.compile(r"\s*;?\s*window\.(\w+)\s*=\s*")
PRESERVED_TERMS = json.loads((ROOT / "data" / "preserved_terms.json").read_text(encoding="utf-8")).get("terms", {})


def load_data(path: Path) -> dict[str, Any]:
    # Generated readers are plain JSON after each assignment. Anything else is evaluated as before.
    text = path.read_text(encoding="utf-8")
    result, position, decoder = {}, 0, json.JSONDecoder()
    while match := ASSIGNMENT.match(text, position):
        try:
            result[match[1]], position = decoder.raw_decode(text, match.end())
        except ValueError:
            break
    if result and position and text[position:].strip() in {"", ";"}:
        return result
    script = """const fs=require('fs'),vm=require('vm');const ctx={window:{}};
vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8'),ctx,{filename:process.argv[1]});
process.stdout.write(JSON.stringify(ctx.window));"""
    output = subprocess.run(["node", "-e", script, str(path)], check=True, text=True, capture_output=True).stdout
    return json.loads(output)


def non_latin_roman_characters(value: str) -> str:
    """Find script leakage while preserving IAST accents and transliteration signs."""
    return "".join(dict.fromkeys(
        character for character in value
        if unicodedata.category(character)[0] in {"L", "M"}
        and not unicodedata.name(character, "").startswith(
            ("LATIN ", "COMBINING ", "MODIFIER LETTER ")
        )
    ))


def uncovered_roman_spans(roman: str, words: list[dict[str, Any]]) -> list[str]:
    """Allow compound subdivisions, but require every lyric letter to be linked."""
    folded = roman.casefold()
    cursor = 0
    gaps = []
    for word in words:
        token = str(word.get("roman", "")).casefold() if isinstance(word, dict) else ""
        position = folded.find(token, cursor) if token else -1
        if position < 0:
            # The existing word-mapping check reports the malformed token.
            return []
        gaps.append(folded[cursor:position])
        cursor = position + len(token)
    gaps.append(folded[cursor:])
    return [gap for gap in gaps if any(character.isalpha() for character in gap)]


def audit_song(directory: Path, catalogue_entry: dict[str, Any] | None = None) -> dict[str, Any]:
    data_path = directory / "data.js"
    problems: list[str] = []
    if not data_path.is_file():
        return {"slug": directory.name, "status": "legacy", "problems": ["no song-local data.js"]}
    try:
        data = load_data(data_path)
    except subprocess.CalledProcessError as exc:
        return {"slug": directory.name, "status": "blocked", "problems": [f"data.js cannot execute: {exc.stderr.strip()}"]}
    required = ["SONG_META", "SONG_LINES", "SONG_SEQUENCE", "SONG_TIMINGS"]
    problems.extend(f"missing window.{key}" for key in required if key not in data)
    meta = data.get("SONG_META", {})
    if not isinstance(meta, dict):
        problems.append("SONG_META is not an object")
    else:
        problems.extend(f"SONG_META lacks {key}" for key in sorted(REQUIRED_META - set(meta)))
        if not isinstance(meta.get("languages"), list) or not meta.get("languages"):
            problems.append("SONG_META languages must be a non-empty list")
        if not isinstance(meta.get("subjectTags"), list):
            problems.append("SONG_META subjectTags must be a list")
        elif any(not isinstance(tag, str) for tag in meta["subjectTags"]):
            problems.append("SONG_META subjectTags must contain strings")
        elif meta["subjectTags"] != tag_taxonomy.normalize_subject_tags(meta["subjectTags"]):
            problems.append("SONG_META subjectTags must use canonical labels and umbrella tags")
        for role in ("writer", "singer", "composer"):
            if not isinstance(meta.get(role), str):
                problems.append(f"SONG_META {role} must be a string")
        if meta.get("timingStatus") != "start-only-reviewed":
            problems.append("SONG_META timingStatus is not start-only-reviewed")
    lines = data.get("SONG_LINES", {})
    if not isinstance(lines, dict):
        problems.append("SONG_LINES is not an object")
        lines = {}
    if isinstance(meta, dict):
        if type(meta.get("singerGroup", False)) is not bool:
            problems.append("SONG_META singerGroup must be boolean")
        for key in ("sourceNote", "originalPoet", "writerAttribution"):
            if not isinstance(meta.get(key, ""), str):
                problems.append(f"SONG_META {key} must be text")
        if meta.get("writer") and meta.get("writerAttribution") and not re.match(r"^Poet\b", str(meta["writerAttribution"])):
            problems.append("SONG_META writerAttribution must label the Poet and may qualify the scope")
        for role in ("writer", "originalPoet", "translator", "singer", "vocalist", "composer", "musicDirector", "credit", "pageCredit", "writerAttribution"):
            if re.search(r"\btraditional\b", str(meta.get(role) or ""), re.I):
                problems.append(f"SONG_META {role} uses a Traditional label; credit the tradition's poet or leave it empty")
    # Folded names are review leads, not proof of an identity. The separate
    # subject-search gate checks unresolved candidates; this audit enforces the
    # actual source-bound decisions, including removals, without editing tags.
    current_tags = meta.get("subjectTags", []) if isinstance(meta, dict) else []
    reviewed_tags = {"subjectTags": current_tags}
    try:
        tag_taxonomy.apply_reviewed_subject_tags(
            reviewed_tags, directory.name, lines, data.get("SONG_SEQUENCE", []), root=ROOT,
        )
        if reviewed_tags["subjectTags"] != current_tags:
            problems.append("SONG_META subjectTags differ from reviewed subject tags")
    except ValueError as exc:
        problems.append(f"reviewed subject tags: {exc}")
    if isinstance(meta, dict):
        if catalogue_entry is not None:
            for key in ("title", "writer", "singer", "composer", "originalPoet"):
                if meta.get(key, "") != catalogue_entry.get(key, ""):
                    problems.append(f"catalogue {key} differs from SONG_META")
            if meta.get("languages") != catalogue_entry.get("languageTags"):
                problems.append("catalogue languageTags differ from SONG_META languages")
            if meta.get("subjectTags") != catalogue_entry.get("subjectTags"):
                problems.append("catalogue subjectTags differ from SONG_META subjectTags")
    sequence, timing = data.get("SONG_SEQUENCE", []), data.get("SONG_TIMINGS", [])
    instrumental_refs = {entry.get("ref") for entry in sequence if isinstance(entry, dict) and entry.get("section") == "instrumental"}
    # A shared ref still needs the complete lyric contract whenever it is sung.
    instrumental_refs -= {
        entry.get("ref") for entry in sequence
        if isinstance(entry, dict) and entry.get("section") != "instrumental"
    }
    for line_id, line in lines.items():
        if not isinstance(line, dict):
            problems.append(f"{line_id} is not a line object")
            continue
        if line_id not in instrumental_refs and not str(line.get("source", "")).strip():
            problems.append(f"{line_id} lacks source script")
        if line_id in instrumental_refs:
            continue
        if not str(line.get("roman", "")).strip():
            problems.append(f"{line_id} lacks IAST")
        mixed_script = non_latin_roman_characters(str(line.get("roman", "")))
        if mixed_script:
            problems.append(f"{line_id} IAST contains non-Latin letters or marks: {mixed_script!r}")
        if not str(line.get("english", "")).strip():
            problems.append(f"{line_id} lacks literal English")
        fictional = gloss_policy.fictional_coinages(line.get("english", ""))
        if fictional:
            problems.append(f"{line_id} English uses fictional coinage {fictional}")
        if not isinstance(line.get("words"), list) or not line["words"]:
            problems.append(f"{line_id} lacks word glosses")
        else:
            repeated_phrase_count = normalize_embedded_repeats.repeat_factor(line["words"])
            if repeated_phrase_count > 1:
                problems.append(
                    f"{line_id} embeds an exact {repeated_phrase_count}× repeated phrase instead of using sequence repeats"
                )
            if line_id not in instrumental_refs:
                problems.extend(
                    f"{line_id} {problem}"
                    for problem in source_word_map.validate_source_words(
                        str(line.get("source") or ""), line["words"], line.get("sourceWords")
                    )
                )
            roman = str(line.get("roman", ""))
            uncovered = uncovered_roman_spans(roman, line["words"])
            if uncovered:
                problems.append(f"{line_id} IAST has letters without a word gloss: {uncovered!r}")
            cursor = 0
            for word_index, word in enumerate(line["words"]):
                token = str(word.get("roman", "")) if isinstance(word, dict) else ""
                gloss = str(word.get("gloss", "")) if isinstance(word, dict) else ""
                at = roman.casefold().find(token.casefold(), cursor) if token else -1
                if at < 0 or not gloss.strip():
                    problems.append(f"{line_id} word[{word_index}] cannot map to roman text or lacks a gloss")
                    break
                if gloss_policy.is_self_referential(token, gloss):
                    problems.append(f"{line_id} word[{word_index}] gloss repeats the visible term instead of explaining it")
                if gloss_policy.is_placeholder_gloss(gloss):
                    problems.append(f"{line_id} word[{word_index}] gloss is a placeholder rather than an explanation")
                fictional = gloss_policy.fictional_coinages(gloss)
                if fictional:
                    problems.append(f"{line_id} word[{word_index}] gloss uses fictional coinage {fictional}")
                cursor = at + len(token)
                concept_key = word.get("concept_key") if isinstance(word, dict) else None
                preserve = word.get("preserve_in_english") if isinstance(word, dict) else False
                if concept_key and concept_key not in PRESERVED_TERMS:
                    problems.append(f"{line_id} word[{word_index}] uses unknown preserved concept {concept_key!r}")
                if preserve:
                    canonical = str(PRESERVED_TERMS.get(concept_key, {}).get("iast", ""))
                    plain_english = re.sub(r"\{[^:{}]*:([^{}]*)\}", r"\1", str(line.get("english", "")))
                    if not canonical or canonical.casefold() not in plain_english.casefold():
                        problems.append(f"{line_id} word[{word_index}] does not preserve {canonical or concept_key} in English")
            linked_indices: set[int] = set()
            for marker in re.finditer(r"\{([^:}]+):([^}]*)\}", str(line.get("english", ""))):
                try:
                    indices = [int(value.strip()) for value in marker.group(1).split(",")]
                except ValueError:
                    problems.append(f"{line_id} has malformed English word linkage")
                    break
                if any(index < 0 or index >= len(line["words"]) for index in indices):
                    problems.append(f"{line_id} English linkage references an invalid word index")
                    break
                linked_indices.update(indices)
            missing_indices = sorted(set(range(len(line["words"]))) - linked_indices)
            if missing_indices:
                problems.append(f"{line_id} English linkage omits word indices {missing_indices}")
    if not isinstance(sequence, list) or not isinstance(timing, list) or len(sequence) != len(timing):
        problems.append("sequence/timing arrays are missing or differ in length")
    if isinstance(sequence, list):
        notices = meta.get("sectionNotices", []) if isinstance(meta, dict) else []
        if not isinstance(notices, list):
            problems.append("SONG_META sectionNotices must be a list when present")
        else:
            notice_indices = []
            for notice_index, notice in enumerate(notices):
                if (not isinstance(notice, dict) or type(notice.get("sequenceIndex")) is not int
                        or not 0 <= notice["sequenceIndex"] < len(sequence)
                        or not isinstance(notice.get("title"), str) or not notice["title"].strip()
                        or not isinstance(notice.get("poet", ""), str)
                        or not isinstance(notice.get("note", ""), str)):
                    problems.append(f"SONG_META sectionNotices[{notice_index}] is invalid")
                    continue
                if re.search(r"\btraditional\b", notice.get("poet", ""), re.I):
                    problems.append(f"SONG_META sectionNotices[{notice_index}] requires a named poet or no credit")
                notice_indices.append(notice["sequenceIndex"])
            if len(notice_indices) != len(set(notice_indices)):
                problems.append("SONG_META sectionNotices repeat a sequence index")
        adapted_indices = meta.get("adaptedSequenceIndices", []) if isinstance(meta, dict) else []
        if (not isinstance(adapted_indices, list)
                or any(type(index) is not int or not 0 <= index < len(sequence) for index in adapted_indices)):
            problems.append("SONG_META adaptedSequenceIndices contains an invalid sequence index")
        elif adapted_indices and isinstance(notices, list):
            # A local substitution qualifies a credited passage. An entire
            # adapted refrain or work is explained once beside its credit.
            poets = {n["sequenceIndex"]: n.get("poet") for n in notices
                     if isinstance(n, dict) and type(n.get("sequenceIndex")) is int}
            marked = set()
            for index in adapted_indices:
                start = max((i for i in poets if i <= index), default=-1)
                poet = poets.get(start, meta.get("writer") if start == -1 else None)
                if not str(poet or "").strip() or start in marked:
                    problems.append(f"sequence[{index}] needs a single adaptation notice at the work credit")
                marked.add(start)
        images = meta.get("imageNotes", {}) if isinstance(meta, dict) else {}
        if not isinstance(images, dict):
            problems.append("SONG_META imageNotes must map line references to explanations")
        else:
            sung = {e.get("ref") for e in sequence if isinstance(e, dict) and e.get("section") != "instrumental"}
            for key, note in images.items():
                if (not isinstance(note, str) or not note.strip() or len(note) > 300
                        or key not in sung or not isinstance(lines.get(key), dict) or lines[key].get("nameTable")):
                    problems.append(f"{key} needs a short image note on a sung lyric")
        previous_start = -0.001
        for index, entry in enumerate(sequence):
            if not isinstance(entry, dict) or entry.get("section") not in VALID_SECTIONS:
                problems.append(f"sequence[{index}] lacks a canonical section")
                continue
            if entry.get("ref") not in lines:
                problems.append(f"sequence[{index}] references unknown line {entry.get('ref')!r}")
            if "repeats" not in entry:
                problems.append(f"sequence[{index}] lacks repeats")
            try:
                repeats = int(entry.get("repeats", 1) or 1)
                if repeats < 1:
                    raise ValueError
            except (TypeError, ValueError):
                problems.append(f"sequence[{index}] has an invalid repeats value")
            if index and entry.get("ref") == sequence[index - 1].get("ref") and entry.get("section") == sequence[index - 1].get("section"):
                problems.append(f"sequence[{index - 1}] and sequence[{index}] should be one repeated block")
            if index < len(timing):
                point = timing[index]
                try:
                    start, end = float(point["start"]), float(point["end"])
                    if start < 0 or end < start or start + 0.01 < previous_start:
                        raise ValueError
                    previous_start = start
                except (KeyError, TypeError, ValueError):
                    problems.append(f"timing[{index}] is invalid or out of order")
    return {"slug": directory.name, "status": "ready" if not problems else "migration-needed", "problems": problems}


def main() -> int:
    catalogue = load_data(ROOT / "data" / "songs.js").get("BHAKTI_SONGS", [])
    by_slug = {entry.get("slug"): entry for entry in catalogue if isinstance(entry, dict)}
    reports = [audit_song(directory, by_slug.get(directory.name))
               for directory in sorted((ROOT / "songs").iterdir()) if directory.is_dir()]
    print(json.dumps(reports, ensure_ascii=False, indent=2))
    return 0 if all(report["status"] == "ready" for report in reports) else 2


if __name__ == "__main__":
    raise SystemExit(main())
