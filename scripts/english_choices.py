"""How a sung expression lands on a listener, and which English carries or spoils it.

contextual_senses.tsv says what a word means. A row here says what it does: closeness, teasing,
insistence, an echo. Rows advise. They never choose a rendering, and review does not bind to them.
A form may name parts that fall apart in the song: 'raṅg … uṛ' matches across neighboring lines.
"""
from __future__ import annotations

import json
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import reader_languages
from sensebank import tokens

CHOICES = Path(__file__).resolve().parents[1] / "data/english_choices.tsv"
CURRENT = ("wiktionary", "oewn2025")  # what a word suggests today
OLDER = ("webster1913",)


class Choice(NamedTuple):
    id: str
    language: str
    forms: str
    force: str
    english: str
    avoid: str
    source: str


@lru_cache(None)
def records(path: Path = CHOICES) -> tuple[Choice, ...]:
    head, *lines = path.read_text(encoding="utf-8").splitlines()
    if head.split("\t") != list(Choice._fields):
        raise ValueError(f"{path.name}: expected columns {', '.join(Choice._fields)}")
    rows, seen = [], set()
    for number, text in enumerate(lines, 2):
        fields = text.split("\t")
        if len(fields) != len(Choice._fields) or any(not f.strip() or f != f.strip() for f in fields):
            raise ValueError(f"{path.name}:{number}: expected {len(Choice._fields)} nonempty fields")
        row = Choice(*fields)
        if row.id in seen or not row.id.startswith(row.language + "."):
            raise ValueError(f"{path.name}:{number}: duplicate identifier or wrong language prefix {row.id}")
        if row.language not in reader_languages.LABELS:
            raise ValueError(f"{path.name}:{number}: unknown language {row.language}")
        seen.add(row.id)
        rows.append(row)
    return tuple(rows)


@lru_cache(None)
def _forms(language: str) -> tuple:
    """Each row of a language with its forms already split, so that a library screen stays quick."""
    return tuple((row, tuple(tuple(tokens(part) for part in form.split("…")) for form in row.forms.split("|")))
                 for row in records() if row.language == language)


def _has(words: tuple, phrase: tuple) -> bool:
    return any(words[i:i + len(phrase)] == phrase for i in range(len(words) - len(phrase) + 1))


def matches(language: str, line: str, stanza: str = "") -> list[Choice]:
    """Rows for this line. One part of a separated form must be here, the rest may be in the stanza."""
    rows = _forms(language)
    if not rows:
        return []
    here, around = tokens(line), tokens(stanza or line)
    found = []
    for row, forms in rows:
        if any(any(_has(here, p) for p in parts) and all(_has(here, p) or _has(around, p) for p in parts) for parts in forms):
            found.append(row)
    return found


def view(row: Choice, full: bool = False) -> list[str]:
    out = [f"  english {row.id} — {row.force}", f"    try: {row.english}", f"    avoid: {row.avoid}"]
    return out + [f"    [{row.source}]"] if full else out


def _spread(rows: list[dict], limit: int) -> list[dict]:
    """The leading senses of each word and part of speech, so a noun does not crowd out the verb."""
    groups: dict = {}
    for r in rows:
        groups.setdefault((r.get("headword") or r.get("phrase"), r["pos"]), []).append(r)
    chosen = [r for depth in range(limit) for g in groups.values() for r in g[depth:depth + 1]][:limit]
    return [r for r in rows if r in chosen]


def english(words: list[str], prakriya: Path, full: bool = False) -> None:
    """Print what an English word or phrase suggests: today's senses first, then the older ones."""
    tool = prakriya / "scripts/lookup/lookup.py"
    if not tool.exists():
        raise ValueError(f"no English dictionaries: link {prakriya}")
    for word in words:
        done = subprocess.run(["python3", str(tool), "define", word, "--json"], text=True, capture_output=True)
        if done.returncode:
            raise ValueError(done.stderr.strip()[-300:] or f"lookup failed for {word}")
        report = json.loads(done.stdout)
        print(f"== {word}")
        if not report["attested"]:
            print("  Not in the local English dictionaries. That does not show it is wrong.")
            continue
        # The word itself, then the word it is a form of: 'flies' the noun, then fly.
        groups = [g for g in report["groups"] if g["via"] == "exact" or "recorded by the source" in g["via"]]
        rows = [r for g in (report["groups"] if full else groups[:2] or report["groups"][:1])
                for r in g["entries"] + g["phrase_entries"]]
        for label, sources in (("now", CURRENT), ("1913", OLDER)):
            senses = [r for r in rows if r["source"] in sources and r.get("kind") != "thesaurus"]
            for r in senses if full else _spread(senses, 7):
                tags = f" [{r['tags']}]" if r["tags"] else ""
                text = re.sub(r"\s+", " ", r["definition"])
                print(f"  {label} {r['headword'] if 'headword' in r else r['phrase']} {r['pos']}{tags} {text if full else text[:170]}")
            if not full and len(senses) > 7:
                print(f"  {len(senses) - 7} more {label} (--full)")
        # Roget's headings show the ideas a word keeps company with: fly is listed under loss of color.
        ideas = [m[1] for r in rows if r["source"] == "roget1911"
                 and (m := re.match(r"\[Roget #\w+ (?:\[(?:[^\]]*)\] )?([^\],]+)", r["definition"]))]
        if ideas:
            print("  ideas " + ", ".join(dict.fromkeys(ideas)))
