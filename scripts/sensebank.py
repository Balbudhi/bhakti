"""Cited senses and optional private reading prompts. Never choose a translation."""
from __future__ import annotations

import hashlib
import os
import re
import unicodedata
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import reader_languages

CORE = Path(__file__).resolve().parents[1] / 'data/contextual_senses.tsv'
HEADER = 'id\tlanguage\tlemma\tforms\tmeaning\tcue\tsource'


class Sense(NamedTuple):
    id: str
    language: str
    lemma: str
    forms: str
    meaning: str
    cue: str
    source: str

    @property
    def lead(self):
        return self.id.startswith('lead.')


def tokens(text):
    normalized = unicodedata.normalize('NFC', text.casefold())
    return tuple(filter(None, (s.strip('.,;:!?।॥()[]{}"\'“”‘’') for s in normalized.split())))


def _sources():
    extra = os.environ.get('BHAKTI_SENSES')
    directory = Path(extra).expanduser() if extra else Path.home() / '.config/bhakti/senses'
    if (extra or directory.exists() or directory.is_symlink()) and not directory.is_dir():
        raise ValueError(f'no sense directory: {directory}')
    for path in [CORE, *sorted(directory.glob('*.tsv'))]:
        stat = path.stat()
        yield path, stat.st_ino, stat.st_ctime_ns, stat.st_size


@lru_cache(maxsize=2)
def _read(files):
    senses = {}
    index = defaultdict(list)
    for path, *_ in files:
        lines = path.read_text(encoding='utf-8').splitlines()
        if not lines or lines[0] != HEADER:
            raise ValueError(f'{path.name}: expected {HEADER}')
        for number, text in enumerate(lines[1:], 2):
            fields = text.split('\t')
            where = f'{path.name}:{number}'
            if len(fields) != 7 or any(not f.strip() or f.strip() != f for f in fields):
                raise ValueError(f'{where}: expected seven nonempty fields')
            row = Sense(*fields)
            if not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)+', row.id) or row.id in senses:
                raise ValueError(f'{where}: invalid or duplicate identifier {row.id}')
            if row.language not in reader_languages.LABELS:
                raise ValueError(f'{where}: unknown language {row.language}')
            if not row.lead and not row.id.startswith(row.language + '.'):
                raise ValueError(f'{where}: identifier must start with the language code')
            senses[row.id] = row
            for form in dict.fromkeys([row.lemma, *row.forms.split('|')]):
                phrase = tokens(form)
                if not phrase:
                    raise ValueError(f'{where}: empty form')
                index[row.language, phrase[0]].append((phrase, row))
    return senses, index


def records():
    return _read(tuple(_sources()))[0].copy()


def digest(sense_id: str) -> str:
    row = _read(tuple(_sources()))[0].get(sense_id)
    if not row or row.lead:
        raise ValueError(f'no citable sense {sense_id}')
    return hashlib.sha256('\t'.join(row).encode()).hexdigest()


def matches(language, forms, *, phrases_only=False):
    """Return candidates by specificity. Case is a retrieval aid only."""
    index = _read(tuple(_sources()))[1]
    words = tuple(token for form in forms for token in tokens(form))
    hits = {}
    for start, word in enumerate(words):
        for phrase, row in index.get((language, word), ()):
            size = len(phrase)
            if size == 1 and phrases_only:
                continue
            if words[start:start + size] == phrase:
                hits[row] = max(size, hits.get(row, 0))
    return sorted(hits, key=lambda row: (row.lead, -hits[row], row.id))


def lookup(language: str, forms: list[str], *, full=False, phrases_only=False) -> list[str]:
    hits = matches(language, forms, phrases_only=phrases_only)
    visible = hits if full else hits[:4]
    result = []
    for row in visible:
        kind = 'lead' if row.lead else 'sense'
        result.append(f'  {kind} {row.id} {row.lemma} — {row.meaning} · {row.cue} [{row.source}]')
    if len(hits) > len(visible):
        result.append(f'  {len(hits)-len(visible)} further senses or leads (--full)')
    return result
