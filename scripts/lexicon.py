#!/usr/bin/env python3
"""The project dictionary: who a name can be, what the published songs say, what the dictionaries say.

Three layers, never merged into one answer:
  names      data/names.json: identities, and look-alike names that are different people
  library    every meaning written for a word in the published songs, read live, so it is never stale
  reference  kosha.py for the sung languages; Prakriyā's lookup for Sanskrit
The passage chooses among the senses. `lexicon.py check` finds English names that contradict the sung
word: Vāsudeva (Kṛṣṇa) for sung vasudeva (his father), Ramā for Rāma, or a name without its marks.
"""
from __future__ import annotations

import collections
import json
import re
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINK = re.compile(r"\{([\d,]+):([^{}]*)\}")
WORD = re.compile(r"[^\W\d_][\w’'̃]*", re.UNICODE)


def bare(text: str) -> str:
    """Letters only, without marks: two names that look alike in ordinary spelling."""
    text = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in text if c.isalpha() and not unicodedata.combining(c))


def sung(text: str) -> str:
    """A sung form for comparison: vowel length kept; regional b, s, n and a dropped or added last vowel ignored."""
    text = unicodedata.normalize("NFC", text.casefold())
    text = re.sub(r"[^\w]", "", text.replace("ṁ", "ṃ").replace("ē", "e").replace("ō", "o"))
    for a, b in (("b", "v"), ("ś", "s"), ("ṣ", "s"), ("ṇ", "n"), ("ṃ", "n"), ("ṅ", "n"), ("ñ", "n")):
        text = text.replace(a, b)
    return re.sub(r"[aāuūiī]$", "", text)


@lru_cache(None)
def register() -> dict:
    return json.loads((ROOT / "data/names.json").read_text(encoding="utf-8"))


def reader(slug: str) -> dict:
    """SONG_LINES of one published reader; its generated files are JSON after each assignment."""
    text = (ROOT / "songs" / slug / "data.js").read_text(encoding="utf-8")
    start = re.search(r"SONG_LINES\s*=\s*", text).end()
    return json.JSONDecoder().raw_decode(text, start)[0]


def slugs() -> list[str]:
    return sorted(p.parent.name for p in (ROOT / "songs").glob("*/data.js"))


def identities(word: str) -> list[dict]:
    """Every registered name this spelling could be, exact vowel lengths first."""
    names = register()["names"]
    alike = [n for n in names if bare(n["name"]) in {bare(word), bare(word) + "a"} or sung(n["name"]) == sung(word)]
    return sorted(alike, key=lambda n: sung(n["name"]) != sung(word))


def homonyms(word: str, language: str | None) -> list[dict]:
    return [w for w in register()["words"] if bare(w["form"]) == bare(word) and language in {None, w["language"]}]


def describe(word: str, language: str | None = None) -> list[str]:
    out = []
    for n in identities(word):
        out.append(f"  name     {n['name']}: " + "; ".join(x for x in (n.get("meaning"), n["who"]) if x)
                   + (f"  [not {', '.join(n['notToConfuse'])}]" if n.get("notToConfuse") else ""))
    for w in homonyms(word, language):
        out += [f"  senses   {w['form']} ({w['language']}): {s}" for s in w["senses"]]
    return out


def problems(lines: dict) -> list[str]:
    """English names in one reader that contradict their linked sung words or lost their marks."""
    names = {n["name"]: n for n in register()["names"]}
    plain = collections.defaultdict(list)
    for name in names:
        if bare(name) != unicodedata.normalize("NFC", name.casefold()):
            plain[bare(name)].append(name)
    out = []
    for key, line in lines.items():
        for indices, english in LINK.findall(line.get("english") or ""):
            words = [line["words"][int(i)] for i in indices.split(",")]
            for token in WORD.findall(english):
                token = re.sub(r"[’']s?$", "", token)
                if not token[:1].isupper():
                    continue
                if token in names:
                    for other in names[token].get("notToConfuse", ()):
                        if sung(other) == sung(token) or names[token].get("popupDecides"):
                            continue  # the sung form alone cannot separate these two; the popup must
                        for word in words:
                            if sung(word["roman"]) == sung(other) and token not in word["gloss"]:
                                out.append(f"{key}: English says {token} ({names[token]['who']}), but the singer says "
                                           f"{word['roman']}, which is {other}")
                elif token.casefold() in plain and token.isascii():
                    out.append(f"{key}: write {' or '.join(plain[token.casefold()])}, not {token}")
    return out


def check(chosen: list[str] | None = None) -> int:
    count = 0
    for slug in chosen or slugs():
        for problem in problems(reader(slug)):
            print(f"{slug} {problem}")
            count += 1
    print(f"{count} name problem{'' if count == 1 else 's'} in {len(chosen or slugs())} songs")
    return count


if __name__ == "__main__":
    if sys.argv[1:2] == ["check"]:
        sys.exit(bool(check(sys.argv[2:])))
    if len(sys.argv) > 1:
        for argument in sys.argv[1:]:
            print(f"== {argument}")
            print("\n".join(describe(argument)) or "  no registered name")
    else:
        sys.exit("lexicon.py check [SLUG …] | lexicon.py NAME …")
