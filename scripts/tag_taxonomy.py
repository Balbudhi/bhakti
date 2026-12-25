#!/usr/bin/env python3
"""Reviewed subject tags and separate lexical candidates for contextual review."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

import naming

ROOT = Path(__file__).resolve().parents[1]


TAG_ALIASES: dict[str, tuple[str, ...]] = {
    "Rāma": ("ram", "rama", "ramachandra", "rajaram", "rajarama", "raghunath"),
    "Kṛṣṇa": (
        "krishna", "krshna", "krsna", "nandalala", "manmohan", "govinda", "govind",
        "gopal", "gopala", "damodara", "damodar", "madhav", "murari", "banvari", "banwari",
        "vasudeva", "keshava", "achyuta", "madhava", "gopikavallabha",
    ),
    "Viṣṇu": ("vishnu", "narayana", "narayan"),
    "Nirguṇa": ("nirgun", "nirguna"),
    "Śiva": (
        "shiva", "shiv", "shankara", "shankar", "maheshvara", "maheshwar",
        "umapati", "mallikarjuna", "chennamallikarjuna", "nilakantha",
    ),
    "Jagannātha": ("jagannatha", "jagannath"),
    "Hanumān": ("hanuman", "hanumant", "maruti", "anjaneya", "pavanputra", "pavanaputra", "bajrangbali"),
    "Gaṇeśa": ("ganesha", "ganesh", "ganapati", "ganapat", "gajanana", "gajavadan", "ekadanta", "vinayaka"),
    # Bare Śāradā/Śarada can name Sarasvatī, a textual epithet, or the
    # modern historical Śāradā Devī. Never infer the historical person from
    # that ambiguous surface form; retain her only as an explicit reviewed tag.
    "Sarasvatī": ("saraswati", "sarasvati"),
    # Historical people are editorial subjects, not automatic deity matches.
    # Add them only through an explicit reviewed subject tag.
    # Bare `kali` is excluded because devotional corpora frequently mean the
    # Kali age rather than the goddess; require an unambiguous named form.
    # Bare bhāvani is also a Punjabi verb form (“who please”), so it is not
    # a safe automatic match for Bhavānī. Explicit devotional constructions
    # are handled below.
    "Śakti": ("durga", "mahakali", "vaishno", "jhandewali", "ambika"),
    "Kālī": ("mahakali", "bhadrakali", "kalika", "bhavatarini"),
    "Vaiṣṇo Devī": ("vaishno",),
}

SUBJECT_TAG_ALIASES = {
    **dict.fromkeys(("Alekha Nirañjana", "Alakh Niranjan", "Alakh Niranjana",
                     "Alak Niranjan", "Alak Nirañjana", "Alak Niranjana",
                     "Alekha Niranjan", "Alekha Niranjana"), "Alakh Nirañjana"),
    "Śrī Rāmakṛṣṇa": "Rāmakṛṣṇa Paramahaṃsa",
    "Rāmakṛṣṇa": "Rāmakṛṣṇa Paramahaṃsa",
    "Śrī Śāradā Devī": "Śāradā Devī",
    "Vaishno Devi": "Vaiṣṇo Devī",
    "Devī": "Śakti",
    "Devi": "Śakti",
    "Shakti": "Śakti",
    "Sakti": "Śakti",
    **dict.fromkeys(("Shanti", "Santi", "Peace"), "Śānti"),
    "Gurū": "Guru",
    "Satguru": "Guru",
    "Sadguru": "Guru",
}

# These are declared relationships between reviewed identities, not keywords
# for finding a goddess or teacher in arbitrary lyric/author text. Śakti covers
# every reviewed goddess form. Guru instead means devotion to an abstract or
# unspecified guru; named teachers never acquire it through parent closure.
SUBJECT_TAG_PARENTS = {
    **dict.fromkeys((
        "Durgā", "Kālī", "Lakṣmī", "Sarasvatī", "Pārvatī", "Sītā",
        "Vaiṣṇo Devī", "Madhumatī Śyāmalā", "Śyāmalā", "Rādhā", "Śāradā Devī",
        "Aindrī", "Alakṣmī", "Annapūrṇā", "Bagalāmukhī", "Bhairavī", "Bhrāmarī",
        "Bhuvaneśvarī", "Bhīmā Devī", "Bhūdevī", "Brahmāṇī", "Bālā", "Chinnamastā",
        "Cāmuṇḍā", "Dhūmāvatī", "Gaṅgā", "Hiṅglāj", "Jhaṇḍevālī", "Jvālā",
        "Kaumārī", "Kuṣmāṇḍā", "Kālarātri", "Kāmadhenu", "Kāmeśvarī", "Kātyāyanī",
        "Lalitā", "Mumbā", "Māheśvarī", "Mātaṅgī", "Raktadantikā", "Rati", "Rukmiṇī",
        "Rāī", "Satyabhāmā", "Siddhi", "Subhadrā", "Tārā", "Vaiṣṇavī", "Vimalā",
        "Vindhyeśvarī", "Vārāhī", "Yamunā", "Śatākṣī", "Śivadūtī", "Śākambharī",
        "Śītalā", "Ṛddhi",
    ), ("Śakti",)),
}


def _canonical_subject_tag(value: object) -> str:
    label = str(value).strip()
    return SUBJECT_TAG_ALIASES.get(label, label)


def normalize_subject_tags(explicit: Iterable[object]) -> list[str]:
    """Canonical labels in input order, then missing declared umbrella tags.

    Specific identities remain distinct. This pure closure never reads lyrics,
    roles or author metadata; applying it twice has the same result as once.
    Explicit Guru tags survive here; contextual removals require reviewed evidence.
    """
    values: list[str] = []
    for value in explicit:
        label = _canonical_subject_tag(value)
        if label and label not in values:
            values.append(label)
    parents = [parent for tag in values for parent in SUBJECT_TAG_PARENTS.get(tag, ())]
    return list(dict.fromkeys([*values, *parents]))


SARASVATI_SHARADA_MARKERS = {
    "vidya", "vidyadani", "vani", "veena", "vina", "brahma", "brahmani", "hansa",
}

# A bare `kālī` can be the Kali age, an adjective meaning black, or a verb in
# several languages. These constructions name the goddess directly and are
# safe to classify without relying on a loose keyword match.
KALI_GODDESS_PATTERNS = (
    r"\b(?:jai|jaya)(?:\s+(?:jai|jaya))?\s+(?:maa\s+|ma\s+)?kali\b",
    r"\b(?:he|karali|kalatita)\s+kali\b",
    r"\bkali\s+(?:mata|maa|asura)\b",
)

SHAKTI_GODDESS_PATTERNS = (
    r"\b(?:maa|ma|mata)\s+bhavani\b",
    r"\bbhavani\s+(?:maa|ma|mata)\b",
    r"\bjai\s+(?:jai\s+)?bhavani\b",
)


def normalized_tokens(value: str) -> set[str]:
    common = naming.unaccented(naming.common_romanization(value)).casefold()
    return set(re.findall(r"[a-z]+", common))


def infer_named_subject_tags(lines: Iterable[dict[str, Any]]) -> list[str]:
    """Return lexical review leads, not identities authorized for assignment.

    Folding loses distinctions such as Rāma/Ramā; names may also identify poets
    or ordinary words. Keep this compatibility helper separate from tag writers.
    """
    tokens: set[str] = set()
    lyric_text: list[str] = []
    for line in lines:
        roman = str(line.get("roman") or "")
        tokens.update(normalized_tokens(roman))
        lyric_text.append(naming.unaccented(naming.common_romanization(roman)).casefold())
    inferred = [tag for tag, aliases in TAG_ALIASES.items() if tokens.intersection(aliases)]

    if any(re.search(pattern, text) for text in lyric_text for pattern in KALI_GODDESS_PATTERNS):
        inferred.append("Kālī")

    if any(re.search(pattern, text) for text in lyric_text for pattern in SHAKTI_GODDESS_PATTERNS):
        inferred.append("Śakti")

    # Śāradā is an ancient name of Sarasvatī as well as a modern historical
    # person's name.  Infer the goddess only when nearby theological markers
    # make that reading clear.  The historical Śāradā Devī is deliberately
    # never inferred from the bare word: it must be an explicit reviewed tag.
    if tokens.intersection({"sharada", "sarada"}) and tokens.intersection(SARASVATI_SHARADA_MARKERS):
        inferred.append("Sarasvatī")

    # `sāīṃ` alone is an old North-Indian word for lord/master and appears in
    # Kabir songs unrelated to Shirdi. Require an unambiguous Shirdi form.
    joined = " ".join(tokens)
    if tokens.intersection({"shirdi", "sainath"}) or {"sai", "baba"}.issubset(tokens):
        inferred.append("Śirḍī Sāī")
    return list(dict.fromkeys(inferred))


def merge_subject_tags(explicit: Iterable[object], lines: Iterable[dict[str, Any]]) -> list[str]:
    """Normalize reviewed input only; retain the legacy caller signature.

    Lyric candidates require a contextual disposition through the subject search
    gate. Source-bound registry decisions are applied separately by both writers.
    """
    return normalize_subject_tags(explicit)


def _unique_registry_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate reviewed-tag registry key {key!r}")
        result[key] = value
    return result


@lru_cache(maxsize=4)
def _reviewed_tag_registry(path: Path, *_stamp: int) -> dict[str, Any]:
    """Read and validate the whole registry once per version of the file. Callers never modify it."""
    try:
        registry = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_registry_object)
    except (OSError, ValueError) as exc:
        raise ValueError(f"invalid reviewed-tag registry {path}: {exc}") from exc
    if (not isinstance(registry, dict) or type(registry.get("version")) is not int
            or registry["version"] != 1 or not isinstance(registry.get("songs"), dict)):
        raise ValueError(f"invalid reviewed-tag registry structure: {path}")
    for song, record in registry["songs"].items():
        if not isinstance(song, str) or not song.strip() or not isinstance(record, dict):
            raise ValueError(f"invalid reviewed-tag record: {song!r}")
        additions, removals = record.get("addTags"), record.get("removeTags", [])
        evidence = record.get("evidence")
        if (not isinstance(additions, list) or not isinstance(removals, list)
                or not (additions or removals)
                or any(not isinstance(tag, str) or not tag.strip() for tag in [*additions, *removals])
                or len(set(additions)) != len(additions) or len(set(removals)) != len(removals)
                or set(additions).intersection(removals)
                or not isinstance(evidence, list) or not evidence):
            raise ValueError(f"{song}: invalid reviewed tags or evidence")
        canonical_additions = {_canonical_subject_tag(tag) for tag in additions}
        canonical_removals = {_canonical_subject_tag(tag) for tag in removals}
        if canonical_additions.intersection(canonical_removals):
            raise ValueError(f"{song}: canonical reviewed tag additions/removals conflict")
        actions = {("add", tag) for tag in additions} | {("remove", tag) for tag in removals}
        covered = set()
        for witness in evidence:
            if (not isinstance(witness, dict)
                    or any(not isinstance(witness.get(field), str) or not witness[field].strip()
                           for field in ("tag", "source", "reason"))
                    or not isinstance(witness.get("operation", "add"), str)
                    or (witness.get("operation", "add"), witness["tag"]) not in actions
                    or ("lineId" in witness and
                        (not isinstance(witness["lineId"], str) or not witness["lineId"].strip()))):
                raise ValueError(f"{song}: invalid reviewed-tag witness")
            covered.add((witness.get("operation", "add"), witness["tag"]))
        if covered != actions:
            raise ValueError(f"{song}: every reviewed tag action needs source evidence")
        if "performedSourcesSha256" in record and (
                not isinstance(record["performedSourcesSha256"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", record["performedSourcesSha256"])):
            raise ValueError(f"{song}: invalid performed source coverage digest")
        if "reviewedSubtitle" in record and not isinstance(record["reviewedSubtitle"], str):
            raise ValueError(f"{song}: invalid reviewed subtitle")
    return registry


def apply_reviewed_subject_tags(
    meta: dict[str, Any], slug: str, lines: Mapping[str, dict[str, Any]],
    sequence: list[dict[str, Any]], *, root: Path = ROOT,
) -> None:
    """Apply researched tag changes while their exact performed text remains.

    The registry owns contextual classification; this operation does not infer
    identities from author metadata or keywords. Evidence lineId is an optional
    locator, not identity: regeneration may renumber lines. Every evidence source
    must match a complete line referenced by sequence, without normalization.
    Validate all applicable evidence before changing meta. Removals require an
    explicit remove witness; surviving tags keep their order before additions.
    A stale witness requires fresh review, even when a removal is already applied.
    Whole-song exclusions may also pin all unique performed source strings;
    reordered/repeated occurrences do not change that lexical coverage.
    A reviewedSubtitle (including an intentional blank) supersedes album labels
    only after the same evidence has passed, including during page generation.
    """
    path = Path(root) / "data" / "song_tag_overrides.json"
    try:
        stamp = path.stat()
    except OSError as exc:
        raise ValueError(f"invalid reviewed-tag registry {path}: {exc}") from exc
    registry = _reviewed_tag_registry(path, stamp.st_mtime_ns, stamp.st_size, stamp.st_ino)
    record = registry["songs"].get(slug)
    if record is None:
        if "subjectTags" in meta:
            existing = meta["subjectTags"]
            if not isinstance(existing, list) or any(not isinstance(tag, str) for tag in existing):
                raise ValueError(f"{slug}: invalid existing subjectTags")
            meta["subjectTags"] = normalize_subject_tags(existing)
        return
    if not isinstance(lines, Mapping) or not isinstance(sequence, list):
        raise ValueError(f"{slug}: invalid lines or sequence for reviewed tags")
    performed_sources = set()
    for entry in sequence:
        ref = entry.get("ref") if isinstance(entry, dict) else None
        if not isinstance(ref, str) or ref not in lines or not isinstance(lines[ref], Mapping):
            raise ValueError(f"{slug}: invalid performed reference {ref!r}")
        if entry.get("section") == "instrumental":
            continue
        source = lines[ref].get("source")
        if not isinstance(source, str):
            raise ValueError(f"{slug}:{ref}: missing performed source")
        performed_sources.add(source)
    for witness in record["evidence"]:
        if witness["source"] not in performed_sources:
            raise ValueError(f"{slug}: {witness['tag']} evidence changed or is not performed; review its tag")
    if "performedSourcesSha256" in record:
        coverage = json.dumps(sorted(performed_sources), ensure_ascii=False, separators=(",", ":"))
        if hashlib.sha256(coverage.encode("utf-8")).hexdigest() != record["performedSourcesSha256"]:
            raise ValueError(f"{slug}: performed source coverage changed; review its whole-song tag decision")
    existing = meta.get("subjectTags", [])
    if not isinstance(existing, list) or any(not isinstance(tag, str) for tag in existing):
        raise ValueError(f"{slug}: invalid existing subjectTags")
    # Remove canonical aliases before parent closure. Never rerun lyric-name
    # inference here: it could undo a source-reviewed contextual removal.
    removed = {_canonical_subject_tag(tag) for tag in record.get("removeTags", [])}
    canonical_existing = [_canonical_subject_tag(tag) for tag in existing]
    updated = normalize_subject_tags([
        *(tag for tag in canonical_existing if tag not in removed), *record["addTags"],
    ])
    if removed.intersection(updated):
        raise ValueError(f"{slug}: retained identities require a reviewed removed umbrella tag")
    meta["subjectTags"] = updated
    if "reviewedSubtitle" in record:
        meta["subtitle"] = record["reviewedSubtitle"]
