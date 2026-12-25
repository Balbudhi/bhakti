#!/usr/bin/env python3
"""Offline dictionaries for the sung languages other than Sanskrit.

The files live in the shared library (`granthalaya/collections/kosha`, see its README).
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

HOME = Path.home() / "Dev/vidya/granthalaya/collections/kosha"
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
NAMES = {"hindi": "hi", "awadhi": "awa", "avadhi": "awa", "braj": "bra", "bhojpuri": "bho", "rajasthani": "raj", "marwari": "mwr",
         "urdu": "ur", "marathi": "mr", "bengali": "bn", "bangla": "bn", "punjabi": "pa", "panjabi": "pa", "odia": "or", "oriya": "or",
         "gujarati": "gu", "kannada": "kn", "telugu": "te", "tamil": "ta", "sanskrit": "sa"}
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
    out, inherent = [], False
    for c in devanagari(text):
        if c in CONSONANTS:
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
    text = roman(text) if re.search(r"[ऀ-ൿ]", text) else text
    text = unicodedata.normalize("NFD", text.casefold())
    for a, b in (("ā", "A"), ("ī", "I"), ("ū", "U"), ("m̐", "n"), ("ṃ", "n"), ("ṁ", "n"), ("̃", "n")):
        text = text.replace(a, b)
    text = "".join(c for c in text if c.isalpha() and not unicodedata.combining(c))
    text = text.replace("ai", "E").replace("au", "O")
    return re.sub(r"[nm](?=[bcdfghjklpqrstvwxyz])", "n", text[:1] + text[1:].replace("a", ""))


def clean(text: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def language(value: str) -> str | None:
    """The code for a language name or code, or None when the value is an ordinary word."""
    value = value.casefold()
    return NAMES.get(value) or (value if value in {"hi", "awa", "bra", "bho", "raj", "mwr", "ur", "mr", "bn", "pa", "or", "gu", "kn", "te", "ta", "sa"} else None)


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


def entries(word: str, language: str, limit: int = 2) -> list[tuple[str, str, str, bool]]:
    """(dictionary, headword, entry, exact) for a sung word; exact is False when an ending was removed."""
    db = _db()
    if not db:
        return []
    names = LANGUAGES.get(language, ())
    wanted = key(word); family = language if language in ENDINGS else "hi"
    endings, citations = ENDINGS[family]
    exact_form = unicodedata.normalize("NFC", roman(word) if re.search(r"[\u0900-\u0d7f]", word) else word).casefold()
    def rows(form, name):
        found = db.execute("SELECT head, body FROM entry WHERE key=? AND dict=? LIMIT 200", (form, name)).fetchall()
        # The nearest spelling first, one row per entry, whole words before phrases.
        near = lambda head: SequenceMatcher(None, roman(head).casefold(), exact_form).ratio()
        ranked = sorted(found, key=lambda r: (" " in r[0], -near(r[0])))
        return list({body: (head, body) for head, body in reversed(ranked)}.values())[::-1]
    out = []
    for name in names:
        found = [(name, h, b, True) for h, b in rows(wanted, name)]
        if not found and len(wanted) > 1:
            for ending in sorted(endings, key=len, reverse=True):
                ending = ending.replace("N", "n")
                stem = wanted[:-len(ending)]
                if wanted.endswith(ending) and len(stem) > 1:
                    found = [(name, h, b, False) for c in citations for h, b in rows(stem + c, name)]
                    if found:
                        break
        out += found[:limit]
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        build()
    elif len(sys.argv) > 2 and language(sys.argv[1]):
        for w in sys.argv[2:]:
            print(f"== {w}")
            for name, head, body, exact in entries(w, language(sys.argv[1]), 3):
                print(f"  {name:11} {head}{'' if exact else ' (stem)'}: {body[:420]}")
    else:
        sys.exit("kosha.py build | kosha.py LANGUAGE WORD …")
