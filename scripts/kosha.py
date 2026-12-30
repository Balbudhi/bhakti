#!/usr/bin/env python3
"""Offline dictionaries for the sung languages other than Sanskrit.

Link the local collection at `~/.config/bhakti/kosha` (see docs/ADD_A_SONG.md).
`kosha.py build` indexes them once; `song.py meaning` and the review packets read the index.
An entry is evidence about a word. The passage still chooses the sense.
"""
from __future__ import annotations

import html
import re
import sqlite3
import sys
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from reader_languages import ALIASES as NAMES, language

HOME = Path.home() / ".config" / "bhakti" / "kosha"
INDEX = HOME / "index.sqlite"
# Which dictionaries answer for a sung language, nearest first.
LANGUAGES = {
    "hi": ("sabdasagara", "platts", "bahri", "caturvedi"), "awa": ("tulasi", "avadhi", "sabdasagara", "platts"),
    "bra": ("tulasi", "sabdasagara", "platts"), "bho": ("sabdasagara", "avadhi", "platts"),
    "raj": ("lalas", "sabdasagara", "platts"), "mwr": ("lalas", "sabdasagara", "platts"), "ur": ("platts", "sabdasagara"),
    "mr": ("molesworth", "tulpule", "date"), "bn": ("biswas", "dasa", "samsad"), "pa": ("singh", "sabdasagara", "platts"),
    "or": ("praharaj",), "gu": ("bgm1", "bgm2"), "kn": ("kittel", "alar"), "te": ("brown", "janapada"),
    "ta": ("madras", "fabricius"),
}
ENGLISH = {"platts", "bahri", "caturvedi", "molesworth", "biswas", "singh", "praharaj", "kittel", "alar", "brown", "madras", "fabricius", "janapada"}
CONSONANTS = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळऱऴऩ",
    "k kh g gh ṅ c ch j jh ñ ṭ ṭh ḍ ḍh ṇ t th d dh n p ph b bh m y r l v ś ṣ s h ḷ ṟ ḻ ṉ".split()))
VOWELS = dict(zip("अआइईउऊऋॠऌएऐओऔऎऒॲऑ", "a ā i ī u ū ṛ ṝ ḷ e ai o au e o e o".split()))
SIGNS = dict(zip("ािीुूृॄेैोौॆॊॅॉ", "ā i ī u ū ṛ ṝ e ai o au e o e o".split()))
BLOCKS = ((0x980, 0xA00), (0xA00, 0xA80), (0xA80, 0xB00), (0xB00, 0xB80), (0xB80, 0xC00), (0xC00, 0xC80), (0xC80, 0xD00), (0xD00, 0xD80))


def devanagari(text: str) -> str:
    """Shift any Indic script onto the parallel Devanāgarī code points."""
    text = unicodedata.normalize("NFC", text).replace("ৰ", "র").replace("ੱ", "").replace("ੰ", "ं").replace("ৎ", "ত্").replace("ୟ", "ଯ").replace("ୱ", "ଵ")
    return "".join(chr(0x900 + (ord(c) - low)) if (low := next((a for a, b in BLOCKS if a <= ord(c) < b), None)) else c
                   for c in text)


def roman(text: str) -> str:
    # Southern scripts distinguish short and long e/o. Preserve these in the
    # comparison form even though key() strips their macrons for index lookup.
    southern = re.search(r"[\u0b80-\u0d7f]", text)
    out, inherent = [], False
    for c in devanagari(text):
        if southern and c in "ेो":
            out.append("ē" if c == "े" else "ō"); inherent = False
        elif southern and c in "एओ":
            out.append(("a" if inherent else "") + ("ē" if c == "ए" else "ō")); inherent = False
        elif c in CONSONANTS:
            out.append(("a" if inherent else "") + CONSONANTS[c]); inherent = True
        elif c in SIGNS:
            out.append(SIGNS[c]); inherent = False
        elif c == "्":
            inherent = False
        elif c == "़":
            continue
        else:
            if inherent:
                out.append("a"); inherent = False
            out.append(VOWELS.get(c, {"ं": "ṃ", "ँ": "ṃ", "ः": "ḥ"}.get(c, c)))
    return "".join(out) + ("a" if inherent else "")


def key(text: str) -> str:
    """One spelling for a word in any script: short a only where it begins the word, and no
    distinction between nasals before a consonant or between long and short e and o."""
    text = roman(text) if re.search(r"[\u0900-\u0d7f]", text) else text
    text = unicodedata.normalize("NFD", text.casefold())
    for a, b in (("ā", "A"), ("ī", "I"), ("ū", "U"), ("m̐", "n"), ("ṃ", "n"), ("ṁ", "n"), ("̃", "n")):
        text = text.replace(a, b)
    text = "".join(c for c in text if c.isalpha() and not unicodedata.combining(c))
    text = text.replace("ai", "E").replace("au", "O")
    return re.sub(r"[nm](?=[bcdfghjklpqrstvwxyz])", "n", text[:1] + text[1:].replace("a", ""))


def clean(text: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def build() -> None:
    import csv
    temporary = INDEX.with_suffix(".building"); temporary.unlink(missing_ok=True)
    db = sqlite3.connect(temporary)
    db.execute("CREATE TABLE entry(dict TEXT, head TEXT, key TEXT, body TEXT)")
    for _, name, _, _ in csv.reader(open(HOME / "sources.tsv", encoding="utf-8"), delimiter="\t"):
        text = (HOME / "babylon" / f"{name}.babylon").read_text(encoding="utf-8", errors="replace")
        rows = []
        for block in re.split(r"\n\s*\n", text):
            head, _, body = block.strip().partition("\n")
            if not body or head.startswith("#"):
                continue
            body = clean(body)
            for form in dict.fromkeys(re.sub(r"[_\d]+$", "", h.strip()) for h in head.split("|")):
                if form:
                    rows.append((name, unicodedata.normalize("NFC", form), key(form), body))
        db.executemany("INSERT INTO entry VALUES(?,?,?,?)", rows)
        print(f"{name}: {len(rows)}")
    db.execute("CREATE INDEX by_key ON entry(key, dict)")
    db.commit(); db.close(); temporary.replace(INDEX)


@lru_cache(None)
def _db():
    return sqlite3.connect(f"file:{INDEX}?mode=ro", uri=True) if INDEX.exists() else None


# Endings removed, and the citation ending tried in their place, when the sung form itself has no entry.
ENDINGS = {
    "hi": (["vte", "ven", "ve", "vn", "vo", "vA", "ungA", "un", "iyoN", "oN", "eN", "iyAn", "ie", "io", "tA", "tI", "te", "ti", "t", "nA", "ne", "nI", "gA", "ge", "gI", "Ae", "AyA", "Ao", "kr", "ke", "yA", "ye", "yI", "hin", "hu", "hi", "A", "I", "e", "o", "u", "i", "U", "n"], ["", "nA", "A", "AnA", "nnA"]),
    "mr": (["ncyA", "cyA", "cA", "cI", "ce", "lA", "ne", "ntIl", "t", "nt", "Un", "UnI", "UniyA", "te", "to", "tI", "le", "lI", "lyA", "In", "I", "A", "e", "o", "U", "ne", "s", "n"], ["", "nen", "ne", "A"]),
    "bn": (["er", "ete", "te", "ke", "re", "gulo", "iyA", "iye", "ite", "iben", "be", "bo", "b", "li", "le", "lAm", "chi", "che", "cho", "i", "e", "o", "y", "r"], ["", "A", "oyA", "no"]),
    "pa": (["iAn", "An", "Ae", "dA", "dI", "de", "dIAn", "nA", "ne", "iA", "ie", "Ian", "u", "i", "e", "o", "I", "A", "n"], ["", "nA", "A", "n"]),
    "or": (["r", "re", "ku", "mAne", "ili", "ilu", "ilA", "ibi", "ibA", "ib", "i", "e", "u", "A"], ["", "ibA", "A"]),
    "gu": (["nA", "nI", "nun", "ne", "mAn", "o", "e", "I", "A", "un"], ["", "vun", "un"]),
    "kn": (["isendu", "isi", "isu", "uttA", "utte", "endu", "yA", "nnu", "vnnu", "llli", "lli", "ge", "gLu", "gLnnu", "inde", "ind", "n", "nu", "u", "e", "i", "A"], ["", "u", "isu"]),
    "te": (["inA", "ite", "stE", "cEnu", "nu", "ni", "ku", "ki", "lu", "lnu", "lo", "du", "vu", "i", "e", "A", "u"], ["", "u", "mu", "du"]),
    "ta": (["kinrAy", "kinr", "tthu", "il", "ai", "ku", "kk", "um", "n", "l", "u", "e", "A", "in"], ["", "u", "m", "kku"]),
}


class Hit(NamedTuple):
    dictionary: str
    head: str
    body: str
    match: str


_MATCH_ORDER = {"exact": 0, "transliterated": 1, "folded": 2, "stem": 3}


def _spelling(surface: str) -> str:
    return unicodedata.normalize("NFC", surface).casefold()


def _clear_script_pair(one: str, other: str) -> bool:
    """Check that just one side was converted and no distinctive marks were dropped."""
    native = [value for value in (one, other) if re.search(r"[\u0900-\u0d7f]", value)]
    if len(native) != 1:
        return False
    # The loose key converter ignores nukta, addak and some nasal distinctions.
    return not re.search(r"[ৰੱੰୟୱ]", native[0]) and not re.search(r"[़ँॲऑॅॉ]", devanagari(native[0]))


def lookup(word: str, language: str, limit: int | None = 2) -> tuple[list[Hit], int]:
    """Return ranked evidence and omitted count. Limit is per source, None expands all.

    The loose SQLite key retrieves candidates. Only actual headwords decide
    literal matches. Alternate forms of one entry share its dictionary body.
    """
    if limit is not None and limit < 0:
        raise ValueError("limit must be nonnegative")
    sources = LANGUAGES.get(language, ())
    wanted = key(word)
    if not wanted or not sources or (db := _db()) is None:
        return [], 0
    surface = _spelling(word)
    marked = roman(surface)
    endings, citations = ENDINGS.get(language, ((), ()))
    out = []
    omitted = 0
    for source in sources:
        def rows(form):
            return db.execute("SELECT head, body FROM entry WHERE key=? AND dict=? ORDER BY rowid",
                              (form, source)).fetchall()

        matches = rows(wanted)
        stemmed = False
        if not matches:
            for ending in sorted(endings, key=len, reverse=True):
                if not wanted.endswith(ending.replace("N", "n")) or len(wanted) - len(ending) < 2:
                    continue
                stem = wanted[:-len(ending)]
                matches = [row for citation in citations for row in rows(stem + citation)]
                if matches:
                    stemmed = True
                    break

        ranked = []
        for head, body in matches:
            spelling = _spelling(head)
            normalized = roman(spelling)
            if stemmed:
                match = "stem"
            elif spelling == surface:
                match = "exact"
            elif normalized == marked and _clear_script_pair(surface, spelling):
                match = "transliterated"
            else:
                match = "folded"
            similarity = 1.0 if normalized == marked else SequenceMatcher(None, normalized, marked).ratio()
            rank = (_MATCH_ORDER[match], " " in head, -similarity)
            ranked.append((rank, Hit(source, head, body, match)))

        unique = {}
        for _, hit in sorted(ranked, key=lambda pair: pair[0]):
            unique.setdefault(hit.body, hit)
        selected = list(unique.values())[:limit]
        out.extend(selected)
        omitted += len(unique) - len(selected)
    # Each source keeps its quota. Stronger matches lead even from later sources.
    out.sort(key=lambda hit: _MATCH_ORDER[hit.match])
    return out, omitted


# These join almost any noun, so meeting one in a stanza says nothing.
COMMON_VERBS = {"होना", "करना", "रहना", "जाना", "लेना", "आना"}


def _sung_verb(verb: str, sung: str) -> bool:
    """Is this sung form (key) the cited infinitive's stem, or that stem with a short ending?"""
    root = verb[:-2]
    return sung in (verb, root) or (len(root) > 1 and sung.startswith(root) and len(sung) - len(root) <= 2)


def idioms(line: list[str], stanza: list[str], language: str) -> list[tuple[str, str, str]]:
    """Defined phrases of a noun and a verb that this stanza uses together.

    A word-by-word lookup never shows that color 'flies' when it fades if the song puts color
    in one line and flies in the next. Hindi entries cite such phrases as 'रंग उड़ना = …'.
    """
    here = {key(w) for w in line}
    around = {key(w) for w in stanza}
    found = {}
    for word in dict.fromkeys(stanza):
        noun = key(word)
        if len(noun) < 2:
            continue
        for hit in lookup(word, language, None)[0]:
            if hit.match != "exact":
                continue
            cited = rf"(?<!\w){re.escape(hit.head)} (\S+ना)(?: या \S+ना)? ?= ?"
            for m in re.finditer(cited, hit.body):
                verb = key(m[1])
                if m[1] in COMMON_VERBS:
                    continue
                sung = {w for w in around if w != noun and _sung_verb(verb, w)}
                if sung and (noun in here or sung & here):
                    found.setdefault((noun, verb), (hit.dictionary, f"{hit.head} {m[1]}",
                                                    hit.body[m.end():m.end() + 90].split("।")[0].strip()))
    return list(found.values())


def entries(word: str, language: str, limit: int = 2) -> list[tuple[str, str, str, bool]]:
    """Legacy projection. Folded and stem guesses never count as spelling matches."""
    hits, _ = lookup(word, language, limit)
    return [(hit.dictionary, hit.head, hit.body, hit.match in {"exact", "transliterated"})
            for hit in hits]


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
    elif len(sys.argv) > 2 and (code := language(sys.argv[1])):
        if code not in LANGUAGES:
            sys.exit(f"No local kosha route for {code}.")
        if _db() is None:
            sys.exit("Local dictionary index missing.")
        for w in sys.argv[2:]:
            print(f"== {w}")
            hits, omitted = lookup(w, code, 3)
            for hit in hits:
                print(f"  {hit.dictionary:11} {hit.head} ({hit.match}): {hit.body[:420]}")
            if omitted:
                print(f"  {omitted} additional entries omitted")
    else:
        sys.exit("kosha.py build | kosha.py LANGUAGE WORD …")
