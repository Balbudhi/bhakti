"""Find lines whose English may have lost something, without spending a model call.

  wordplay   one sung word used in two senses close together, or one word heard inside another
  echo       a word the song repeats, rendered by unrelated English
  avoid      English that data/english_choices.tsv says spoils this expression
  idiom      a set phrase from the dictionaries that the stanza uses, possibly across two lines
  association  first impressions in English, word popups and notes across editions and returns
  awkward    English shapes that come from copying the source's word order

A hit asks for a reading. Most hits are fine as they are. Nothing here changes a song.
Once read, a hit is settled with --settle and stays silent until its words or its English change,
with association warnings also bound to each return, its neighbors and applicable advice.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

import editorial_baselines
import english_choices
import kosha
from meaning_lookup import edition_lines, marked, reader, readings
from reader_languages import line_language

SETTLED = Path(__file__).resolve().parents[1] / "data/screen_settled.txt"
KINDS = ("wordplay", "echo", "avoid", "idiom", "awkward", "association")
QUICK = ("wordplay", "echo", "avoid", "awkward", "association")  # idiom is slow and mostly finds phrases English already handled
SMALL = set("a an the of to in on at by for with from and or but is are was be been am i you he she it we they my your his her its our "
            "their me him us them this that these those who whom whose which what not no do does did have has had will would shall may "
            "o oh as so then there here one all every each very own if when where how also too even just only up out into upon".split())
AWKWARD = [  # only shapes that proved to be faults when the whole library was read
    (r"^of (that|this|the|his|her|your|my) \w+,? the \w+ \w+ed\b", "a fronted ‘of’ before its noun"),
    (r"\b[Aa]fter (\w+ing) and \1\b", "‘after’ with a doubled participle"),
    (r"\b(nowhere|of \w+) (is|does) (the|he|she|it)\b", "source order kept against English"),
]


def plain(english: str) -> str:
    return re.sub(r"\{[\d,]+:|\}", "", english or "")


def content(text: str) -> set[str]:
    """Rough English stems, enough to tell ‘mistake’ from ‘wrong’."""
    return {re.sub(r"(ing|ed|es|s|ly)$", "", w) for w in re.findall(r"[^\W\d_]+", (text or "").casefold())} - SMALL - {""}


def linked(line: dict) -> dict[int, str]:
    out: dict[int, str] = {}
    for ids, text in re.findall(r"\{([\d,]+):([^}]*)\}", line.get("english") or ""):
        for i in ids.split(","):
            out[int(i)] = text
    return out


def _words(line: dict) -> list[tuple[str, str, str]]:
    links = linked(line)
    return [(marked(w["roman"]), w.get("gloss") or "", links.get(i, "")) for i, w in enumerate(line.get("words") or [])]


def _is_name(gloss: str) -> bool:
    return ";" in gloss or gloss[:1].isupper()


def _helper(gloss: str) -> bool:
    """A gloss that describes grammar: ‘gave, completing the act’, ‘is, with flowing’."""
    return bool(re.search(r"\b(with|marking|marks|completing|completed|completes|in address|emphasis|used)\b|[,:] (?:locative|vocative|genitive)", gloss))


def wordplay(line, before):
    here = _words(line)
    near = [w for row in before for w in _words(row)] + here
    for n, (word, gloss, _) in enumerate(here):
        if n and here[n - 1][0] == word:  # bāre bāre, ghure ghure: said twice, not meant twice
            continue
        mine = content(gloss)
        if len(word) < 3 or not mine or _is_name(gloss) or _helper(gloss):
            continue
        for other, sense, _ in near[:len(near) - len(here) + n]:
            theirs = content(sense)
            if not theirs or mine & theirs or _is_name(sense) or _helper(sense):
                continue
            if other == word:
                yield f"{word}: “{sense}” and “{gloss}”"
        # raṅg in taraṅg, ālo in kālo: heard at the end of a word at most two letters longer
        for other, sense, _ in here:
            extra = len(other) - len(word)
            if 0 < extra <= 2 and other.endswith(word) and content(sense) and not mine & content(sense) and not _is_name(sense):
                yield f"{word} “{gloss}” is heard inside {other} “{sense}”"


def echo(line, before):
    here = _words(line)
    past = [w for row in before[-1:] for w in _words(row)]
    for word, gloss, english in here:
        if len(word) < 4 or not content(gloss) or _is_name(gloss):
            continue
        for other, sense, was in past:
            if other == word and content(sense) & content(gloss) and content(was) and content(english) and not content(was) & content(english):
                yield f"{word}: “{was.strip()}”, then “{english.strip()}”"


def avoid(line, stanza, code):
    text = lambda rows: " | ".join(form for row in rows for form in readings(row) if form)
    said = plain(line["english"]).casefold()
    for row in english_choices.matches(code, text([line]), text(stanza)):
        for bad in re.findall(r"‘([^’]+)’", row.avoid):
            if re.search(rf"(?<!\w){re.escape(bad.casefold())}(?!\w)", said):
                yield f"{row.id}: ‘{bad}’"


def idiom(line, stanza, code):
    native = [[marked(w) for row in rows for w in (row.get("source") or "").split()] for rows in ([line], stanza)]
    for _, phrase, sense in kosha.idioms(*native, code):
        yield f"{phrase} = {sense}"


def awkward(line):
    for pattern, why in AWKWARD:
        if re.search(pattern, plain(line["english"]), re.I if pattern.startswith("^") else 0):
            yield why


# Warnings, never substitutions. Read the original before deciding whether
# a second meaning belongs to the song. Keep the weather sense of hail.
HEARING = (
    (r"(?<!\blike )\bhail\b(?!\s+(?:fell|falls|falling|and snow)\b)", "a salute in a cry of praise"),
    (r"\b(?:cock|ass-demon)\b", "a distracting second sense for an animal"),
    (r"\b(?:give (?:your|their) attendance|without making delay|accept (?:the presence of you|your presence,? devotees))\b", "copied idiom"),
    (r"\bno\s*(?:…|\.{3}|—)\s*victory\b", "an answer may sound negated"),
    (r"\bbirth-giver\b", "check whether the singer calls someone Mother"),
)


def associations(line, note):
    for description, _, _ in _warnings(line, note):
        yield description


def _warnings(line, note):
    fields = [("English", plain(line["english"])), ("note", note), ("grammar", line.get("grammarNote"))]
    for number, word in enumerate(line.get("words", [])):
        fields.append((f"popup {number}", word.get("gloss", "")))
        for key in ("detail", "analysis"):
            if word.get(key):
                fields.append((f"{key} {number}", word[key]))
    for field, text in fields:
        for pattern, reason in HEARING:
            if isinstance(text, str) and (match := re.search(pattern, text, re.I)):
                yield f"{field} ‘{match[0]}’ — {reason}", pattern, reason


def hearing_hits(meta, base, sequence):
    """Bind each warning to the actual edition and all of its neighboring readings."""
    notes, labels = meta.get("imageNotes", {}), meta.get("languages", [])
    positions = {}
    for at, row in enumerate(sequence):
        positions.setdefault(row["ref"], []).append(at)
    for edition in meta.get("editionVariants") or [None]:
        lines, key = edition_lines(meta, base, edition)
        for ref, starts in positions.items():
            line = lines[ref]
            warnings = list(_warnings(line, notes.get(ref, "")))
            if not warnings:
                continue
            context, returns, advice = [], [], []
            code = line_language(line, labels)
            here = " | ".join(readings(line))
            for at in starts:
                window = sequence[max(0, at - 1):at + 2]
                context.append([(r, lines[r["ref"]], notes.get(r["ref"])) for r in window])
                if code:
                    around = " | ".join(form for r in window
                                        if line_language(lines[r["ref"]], labels) == code
                                        for form in readings(lines[r["ref"]]))
                    advice.extend(english_choices.matches(code, here, around))
                left = sequence[at - 1]["ref"] if at else "—"
                right = sequence[at + 1]["ref"] if at + 1 < len(sequence) else "—"
                returns.append(f"#{at+1}×{sequence[at].get('repeats', 1)} ({left} › {right})")
            payload = json.dumps([key, code, context, warnings, advice], ensure_ascii=False, sort_keys=True)
            stamp = hashlib.sha256(payload.encode()).hexdigest()[:16]
            what = " · ".join(w[0] for w in warnings)
            where = f"{key} " if key else ""
            view = f"\n   {line['roman']}\n   {plain(line['english'])}"
            yield ref, "association", f"{where}{what} · {', '.join(returns)} [{stamp}]{view}"


def screen(path: Path, kinds=KINDS):
    """Yield (ref, kind, reason) once for each distinct sung line, in performed order."""
    meta, lines, sequence = reader(path)
    if "association" in kinds:
        yield from hearing_hits(meta, lines, sequence)
        kinds = tuple(k for k in kinds if k != "association")
        if not kinds:
            return
    lines, _ = edition_lines(meta, lines, None)
    labels, noted = meta.get("languages", []), meta.get("imageNotes", {})
    refs, seen = [row["ref"] for row in sequence], set()
    for at, ref in enumerate(refs):
        line = lines[ref]
        if ref in seen or not line.get("words") or line.get("nameTable"):
            continue
        seen.add(ref)
        code = line_language(line, labels)
        around = [lines[r] for r in dict.fromkeys(refs[max(0, at - 1):at + 2]) if line_language(lines[r], labels) == code]
        before = [lines[r] for r in dict.fromkeys(refs[max(0, at - 2):at]) if r != ref and lines[r].get("words")]
        found = {"wordplay": () if ref in noted else wordplay(line, before), "echo": echo(line, before),
                 "avoid": avoid(line, around, code) if code else (),
                 "idiom": idiom(line, around, code) if code and ref not in noted else (), "awkward": awkward(line)}
        for kind in kinds:
            for reason in dict.fromkeys(found[kind]):
                yield ref, kind, reason


def mark(slug: str, ref: str, kind: str, reason: str, line: dict) -> str:
    """Identify what was read: a new wording or a new meaning asks for a new reading."""
    # Association already carries the selected edition. Do not bind it a second
    # time to the default edition, which may be unrelated.
    parts = (slug, ref, kind, reason)
    if kind != "association":
        parts += (line["roman"], plain(line["english"]))
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:12]


def run(arguments, root: Path) -> None:
    parser = argparse.ArgumentParser(prog="song.py screen", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("slugs", nargs="*", help="songs to screen (default: the whole library)")
    parser.add_argument("--kind", action="append", choices=KINDS)
    parser.add_argument("--count", action="store_true", help="totals only")
    parser.add_argument("--settle", action="store_true", help="record these hits as read, after reading them")
    parser.add_argument("--all", action="store_true", help="show settled hits too")
    options = parser.parse_args(arguments)
    settled = set(SETTLED.read_text().split()) if SETTLED.exists() else set()
    locked = set(editorial_baselines.load_baselines(root))
    slugs = options.slugs or sorted(p.parent.name for p in (root / "songs").glob("*/data.js"))
    totals = dict.fromkeys(options.kind or QUICK, 0)
    for slug in slugs:
        if slug in locked:
            continue
        path = root / "songs" / slug / "data.js"
        hits = list(screen(path, tuple(totals)))
        if not hits:
            continue
        meta, lines, _ = reader(path)
        lines, _ = edition_lines(meta, lines, None)
        shown = False
        for ref, kind, reason in hits:
            key = mark(slug, ref, kind, reason, lines[ref])
            if key in settled and not options.all:
                continue
            totals[kind] += 1
            if options.settle:
                settled.add(key)
            elif not options.count:
                if not shown:
                    print(f"== {slug}")
                    shown = True
                if kind == "association":
                    print(f"{ref} [{kind}] {reason}")
                    continue
                print(f"{ref} [{kind}] {reason}\n   {lines[ref]['roman']}\n   {plain(lines[ref]['english'])}")
    if options.settle:
        SETTLED.write_text("\n".join(sorted(settled)) + "\n")
    print(" · ".join(f"{kind} {number}" for kind, number in totals.items()))
