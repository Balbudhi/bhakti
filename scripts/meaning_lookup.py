"""Local, read-only evidence for 'song.py meaning'. The editor chooses the sense."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import unicodedata
from collections import defaultdict

import english_choices
import kosha
import lexicon
from reader_languages import language, line_language


class Arguments(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError(message)


def options(args):
    p = Arguments(prog="song.py meaning", allow_abbrev=False)
    p.add_argument("--lang", help="language code or label (free lookup defaults to Sanskrit)")
    p.add_argument("--song", metavar="SLUG")
    p.add_argument("--line", metavar="REF")
    p.add_argument("--edition", help="reader edition key")
    p.add_argument("--draft", action="store_true", help="read song.txt, even before translation")
    p.add_argument("--compare", action="store_true", help="reveal existing English and reader usage")
    p.add_argument("--loose", action="store_true", help="also discover near spellings in comparisons")
    p.add_argument("--full", action="store_true", help="expand clipped evidence and returns")
    p.add_argument("words", nargs="*")
    o = p.parse_intermixed_args(args)
    if o.lang is None and o.song is None:
        o.compare = True  # Legacy positional syntax includes usage.
    if o.loose and not o.compare:
        raise ValueError("--loose searches reader usage; add --compare")
    if o.song is not None:
        if not re.fullmatch("[a-z0-9][a-z0-9-]*", o.song) or not o.line:
            raise ValueError("give --song SLUG --line REF")
        if o.draft and o.edition is not None:
            raise ValueError("--edition requires a published reader")
    elif o.draft or o.line is not None or o.edition is not None:
        raise ValueError("give --song SLUG --line REF")
    elif o.lang is None and o.words:
        # Keep 'meaning hi WORD' and 'meaning WORD'. Never guess an unknown code.
        if language(o.words[0]):
            o.lang = o.words.pop(0)
        elif len(o.words) > 1 and re.fullmatch(r"[a-zA-Z]{2,3}(?:-[\w-]+)?", o.words[0]):
            raise ValueError(f"unknown language or ambiguous word {o.words[0]!r}; specify --lang (sa for Sanskrit)")
    if o.lang is not None and not language(o.lang):
        raise ValueError(f"unknown language {o.lang!r}")
    if (not o.song and not o.words) or any(not any(c.isalpha() for c in x) for x in o.words):
        raise ValueError("give a word in the sung script or Roman letters")
    return o


def reader(path):
    """Decode the three JSON assignments without evaluating JavaScript."""
    if not path.is_file():
        raise ValueError(f"no reader for {path.parent.name}")
    text = path.read_text(encoding="utf-8")
    # Consume the assignment stream, including optional timings. A later JS
    # assignment could invalidate the first set of words or their review.
    decoder = json.JSONDecoder()
    objects = []
    pos = 0
    for field in ("META", "LINES", "SEQUENCE", "TIMINGS"):
        match = re.compile(rf"\s*(?:window\.)?SONG_{field}\s*=\s*").match(text, pos)
        if not match:
            if field == "TIMINGS" and not text[pos:].strip():
                break
            raise ValueError(f"{path.parent.name}: unsupported reader at SONG_{field}")
        value, pos = decoder.raw_decode(text, match.end())
        pos = re.compile(r"\s*;?").match(text, pos).end()
        objects.append(value)
    if text[pos:].strip():
        raise ValueError(f"{path.parent.name}: unsupported reader after assignments")
    return objects[:3]


def edition_lines(meta, lines, key):
    # Mirror assets/song.js lineForEdition, including wordEdits.
    variants = meta.get("editionVariants", {})
    if key is None:
        key = meta.get("editionDefault") or next(iter(variants), None)
    if key is None:
        return lines, ""
    if key not in variants:
        raise ValueError(f"unknown edition {key!r}; choices: {', '.join(variants) or 'none'}")
    result = dict(lines)
    for ref, edit in variants[key].get("lines", {}).items():
        words = [{**w, **edit.get("wordEdits", {}).get(str(i), {})} for i, w in enumerate(lines[ref]["words"])]
        result[ref] = {**lines[ref], **edit, "words": words}
    return result, key


def draft(slug, compare):
    import song
    meta, raw, order = song.parse(slug)
    if compare:
        compiled, lines, seq = song.compile_song(slug)
        if len(compiled.get("languages", [])) > 1:
            for ref, row in lines.items():
                if row["words"] and not raw[ref]["lang"]:
                    row["sourceLanguage"] = None  # don't guess among several languages
        return compiled, lines, seq
    lines = {}
    for ref, row in raw.items():
        tokens = row["tokens"]
        lines[ref] = dict(sourceLanguage=row["lang"], source=row["src"] or song.joined(tokens, 2),
                          roman=row["rom"] or song.joined(tokens, 0),
                          words=[dict(roman=t[0].lstrip("+")) for t in tokens],
                          sourceWords=[dict(text=t[2], wordIndices=[i]) for i, t in enumerate(tokens) if t[2]])
    seq = []
    for item in order:
        ref, _, times = item.partition("*")
        if ref not in lines:
            raise ValueError(f"draft order: no line {ref}")
        seq.append(dict(ref=ref, repeats=int(times or 1)))
    return {"languages": [x.strip() for x in meta.get("languages", "").split(",")]}, lines, seq


def marked(text):
    return unicodedata.normalize("NFC", text.strip(" \t,;:.!?।॥|…").casefold())


def sa_roman(text):
    return kosha.roman(text).replace("ē", "e").replace("ō", "o").replace("ṁ", "ṃ")


def spellings(line, code, fragments=None):
    """Only a one-to-one native link can be evidence for a single token."""
    pieces = defaultdict(list)
    roman_words = {marked(piece) for piece in line["roman"].split()}
    source_words = {marked(piece) for piece in line.get("source", "").split()}
    for part in line.get("sourceWords", []):
        ids = part["wordIndices"]
        for i in ids:
            pieces[i].append(part["text"] if len(ids) == 1 else "")
    for i, word in enumerate(line.get("words", [])):
        native = pieces[i][0] if len(pieces[i]) == 1 else ""
        roman, native = marked(word["roman"]), marked(native)
        # A highlight boundary can cut through Sanskrit sandhi: augha / घ.
        # Keep the linked source on display but never look up the stray syllable.
        joined = roman not in roman_words or native not in source_words
        if native and joined and ((code == "sa" and sa_roman(native) != sa_roman(roman))
                                  or kosha.key(native) != kosha.key(roman)):
            if fragments is not None:
                fragments[i] = native
            native = ""
        yield tuple(dict.fromkeys(x for x in (roman, native) if x))


def readings(line):
    return (line["roman"], " ".join(w["roman"] for w in line["words"]), line.get("source", ""))


def limited(rows, full, n):
    for row in rows if full else rows[:n]:
        print(row)
    if not full and len(rows) > n:
        print(f"  {len(rows) - n} omitted (--full)")


def prior_readings(root, o, meta, lines, seq):
    """Earlier private choices are comparisons, never automatic approvals."""
    import bhakti_translation_catalog as catalog
    from bhakti_translation_decisions import catalog_rules

    if not (root / ".git").exists() and not (root / ".transcription").exists():
        return
    directory = catalog.catalog_root(root)
    if not (directory / "decisions.json").exists():
        return
    reader_data = dict(SONG_META=meta, SONG_LINES=lines, SONG_SEQUENCE=seq)
    context = catalog.reader_context(directory, o.song, reader_data, rules=catalog_rules())
    records = {row["id"]: row for row in context["decisions"]}
    hints = []
    for use in context["bindings"]:
        if use["line_id"] != o.line:
            continue
        for kind in ("exact", "analogies"):
            for key in use[kind]:
                decision = records[key]
                label = "same source context" if kind == "exact" else "analogy"
                detail = f" · {decision['reason']} [{key}]" if o.full else ""
                hints.append(f"  Prior {label} {use['word_indices']} {decision['meaning']}{detail}")
    limited(hints, o.full, 3)
    if context["stale"] or context["superseded"]:
        print(f"  Song catalogue excludes {len(context['stale'])} stale and "
              f"{len(context['superseded'])} superseded decisions.")


def expression(line, stanza, code, full):
    """What the wording does, which a list of word senses leaves out."""
    def text(rows):
        return " | ".join(form for row in rows for form in readings(row) if form)  # no phrase runs across the bar

    for row in english_choices.matches(code, text([line]), text(stanza)):
        print("\n".join(english_choices.view(row, full)))
    native = [[marked(w) for row in rows for w in (row.get("source") or "").split()] for rows in ([line], stanza)]
    for source, phrase, sense in kosha.idioms(*native, code):
        print(f"  phrase? {phrase} = {sense} [{source}; check that the song means this]")


def passage(o, root, work):
    import sensebank
    if o.draft:
        import song
        from bhakti_shuffle_profiles import apply_reviewed_languages
        if work != song.WORK:
            raise ValueError("draft lookup requires the active song.py workspace")
        meta, lines, seq = draft(o.song, o.compare)
        apply_reviewed_languages(root, o.song, meta, lines, seq)
    else:
        meta, lines, seq = reader(root / "songs" / o.song / "data.js")
    snapshot = dict(SONG_META=meta, SONG_LINES=lines, SONG_SEQUENCE=seq)
    lines, edition = edition_lines(meta, lines, o.edition)
    refs = [s["ref"] for s in seq]
    if o.line not in refs or not lines[o.line].get("words"):
        raise ValueError(f"{o.song}: no sung words at {o.line}")
    line = lines[o.line]
    labels = meta.get("languages", [])
    declared = line_language(line, labels)
    code = language(o.lang) or declared
    if not code:
        raise ValueError(f"unresolved language {line.get('sourceLanguage') or labels!r}; specify --lang")
    status = "override" if o.lang else "line" if line.get("sourceLanguage") else "inferred"
    print(f"{o.song}/{o.line} {edition or ('draft' if o.draft else 'reader')} · {code} ({status})"
          f" · {line.get('sourceLanguage') or '–'} / {', '.join(labels)}")
    print(f"  {line.get('source', '')} · {line['roman']}")
    fragments = {}
    targets = list(spellings(line, code, fragments))
    if not all(targets):
        raise ValueError(f"{o.song}/{o.line}: missing token spelling")
    print("  " + "  ".join(f"{i} {'/'.join(t)}" for i, t in enumerate(targets)))
    if fragments:
        print("  Display fragments only: " + "  ".join(f"{i} {v}" for i, v in fragments.items()))
        print("  Check sandhi before taking any surface match as a lemma.")
    returns, contexts = defaultdict(list), {}
    for i, ref in enumerate(refs):
        if ref != o.line:
            continue
        parts = []
        for j in (i - 1, i + 1):
            if not 0 <= j < len(refs):
                parts.append("—")
                continue
            adj = lines[refs[j]]
            lang = line_language(adj, labels)
            parts.append(f"{refs[j]}[{lang or '?'}] {adj['roman']}")
            if lang == code and declared == code and adj["roman"]:
                a, b = (adj, line) if j < i else (line, adj)
                for left, right, neighbor in zip(readings(a), readings(b), readings(adj)):
                    if left and right:
                        contexts[left + " " + right] = neighbor
        returns[tuple(parts)].append(f"#{i + 1}×{seq[i].get('repeats', 1)}")
    limited([f"  {', '.join(where)}  {prev}  ›  *  ›  {nxt}"
             for (prev, nxt), where in returns.items()], o.full, 3)
    if declared == code or not declared:
        def phrases(text):
            return sensebank.lookup(code, [text], full=True, phrases_only=True)

        # Ignore hits wholly inside a neighboring line.
        hints = dict.fromkeys(h for text in dict.fromkeys(readings(line)) if text for h in phrases(text))
        for span, neighbor in contexts.items():
            adjacent = set(phrases(neighbor))
            hints.update(dict.fromkeys(h for h in phrases(span) if h not in adjacent))
        limited(list(hints), o.full, 4)
        expression(line, [lines[refs[j]] for i, ref in enumerate(refs) if ref == o.line
                          for j in (i - 1, i, i + 1) if 0 <= j < len(refs)
                          and line_language(lines[refs[j]], labels) == code], code, o.full)
    if o.compare and declared == code:
        import passage_review
        limited(passage_review.comparisons(o.song, snapshot, work, edition, o.line, full=o.full),
                o.full, 3)
        if not edition or edition == meta.get("editionDefault"):
            prior_readings(root, o, meta, lines, seq)
    joined_targets = {targets[i] for i in fragments}
    if o.words:
        requested = []
        for q in o.words:
            word = marked(q)
            matching = [t for i, t in enumerate(targets) if word in t or fragments.get(i) == word]
            if not matching:
                print(f"  {q}: separate query (no exact token link)")
            requested.extend(matching or [(word,)])
        targets = requested
    return code, list(dict.fromkeys(targets)), line, joined_targets


def windows(lines, seq, labels, code, sizes):
    """Distinct ordered token windows. Stop at rests and language boundaries."""
    seen, history = set(), []
    longest = max(sizes)
    for step in seq:
        ref = step["ref"]
        line = lines[ref]
        if not line.get("words") or line_language(line, labels) != code:
            history.clear()
            continue
        tokens = list(spellings(line, code))
        for _ in range(min(longest, step.get("repeats", 1))):
            for i, forms in enumerate(tokens):
                history.append((ref, i, forms))
                history = history[-longest:]
                for n in sizes:
                    if len(history) < n:
                        continue
                    window = tuple(history[-n:])
                    if window in seen:
                        continue
                    seen.add(window)
                    # Zip omits native spellings if any alignment is ambiguous.
                    spell = forms if n == 1 else tuple(" ".join(col) for col in zip(*(w[2] for w in window)))
                    if spell:
                        yield spell, window


def usages(root, code, targets, loose):
    """Once per batch. Only performed definitions, no frequency-based choosing."""
    exact, near, result = defaultdict(set), defaultdict(set), defaultdict(dict)
    sizes = {len(t[0].split()) for t in targets}
    for t in targets:
        for form in t:
            exact[form].add(t)
            if loose and (folded := lexicon.bare(kosha.roman(form))) and folded.isascii():
                near[folded].add(t)
    for path in sorted((root / "songs").glob("*/data.js")):
        meta, lines, seq = reader(path)
        lines, edition = edition_lines(meta, lines, None)
        for forms, window in windows(lines, seq, meta.get("languages", []), code, sizes):
            matches = set().union(*(exact.get(f, ()) for f in forms))
            if loose:
                for spelling in forms:
                    matches.update(near.get(lexicon.bare(kosha.roman(spelling)), ()))
            for t in matches:
                strict = t == forms if len(t) > 1 else t[0] in forms
                if strict or loose:
                    where = " ".join(f"{r}[{i}]" for r, i, _ in window)
                    location = f"{path.parent.name}/{where}" + (f" {edition}" if edition else "")
                    gloss = " / ".join(lines[r]["words"][i]["gloss"] for r, i, _ in window)
                    context = " · ".join(lines[r]["roman"] for r in dict.fromkeys(w[0] for w in window))
                    shown = f"  {location} {'/'.join(forms)}: {gloss} · {context}"
                    result[t, strict].setdefault(gloss, []).append(shown)
    return result


def sanskrit(word, prakriya):
    script = prakriya / "scripts/lookup/lookup.py"
    if not script.is_file():
        raise ValueError("Prakriyā unavailable (local Sanskrit dictionary missing)")
    proc = subprocess.run([sys.executable, str(script), "kosha", word, "--dict", "skd,vcp,ap90", "--limit", "10000"],
                          cwd=prakriya, capture_output=True, text=True)
    if proc.returncode:
        raise ValueError(f"Prakriyā lookup failed for {word!r}")
    for row in json.loads(proc.stdout):
        forms = row["headword"], row["headword_iast"]
        match = "exact" if word in map(marked, forms) else "variant"
        yield kosha.Hit(row["dict"], "/".join(forms), row["text"], match)


def name_hints(form, code, full):
    candidates = []
    roman = kosha.roman(form)
    for item in lexicon.identities(roman):
        meaning = "; ".join(x for x in (item.get("meaning"), item["who"]) if x)
        if item.get("notToConfuse"):
            meaning += " [distinguish " + ", ".join(item["notToConfuse"]) + "]"
        candidates.append((item["name"], "name", meaning))
    for item in lexicon.homonyms(roman, code):
        candidates.append((item["form"], "senses", " / ".join(item["senses"])))
    hints = []
    for label, kind, hint in sorted(candidates, key=lambda x: marked(x[0]) != roman):
        match = "exact spelling" if marked(label) == form else "similar spelling"
        if marked(label) == roman and kosha._clear_script_pair(form, roman):
            match = "transliterated"
        hints.append(f"  {kind} {label} [{match}] {hint}")
    limited(hints, full, 4)


def evidence(code, target, prakriya, full, joined):
    import sensebank
    print(f"== {code} {' / '.join(target)}")
    for hint in sensebank.lookup(code, list(target), full=full):
        print(hint)
    dictionary(code, target, prakriya, full, joined)
    name_hints(target[0], code, full)


def dictionary(code, target, prakriya, full, joined):
    if joined and not full:
        print("  Joined form. Query the resolved lemma separately. Surface matches available with --full.")
        return
    if code == "sa":
        # Prakriyā accepts Devanāgarī and IAST. Prefer the reader's marked
        # Roman token for other scripts. Never relabel a conversion as exact.
        query = target[-1]
        if not re.search(r"[ऀ-ॿ]", query):
            query = sa_roman(target[0])
        entries, omitted = list(sanskrit(query, prakriya)), 0
        if query not in target:
            print(f"  Converted spelling for discovery: {query}")
            entries = [hit._replace(match="variant") for hit in entries]
    elif not kosha.LANGUAGES.get(code):
        print(f"  unsupported dictionary language {code}; check a direct witness")
        return
    elif not kosha.INDEX.exists():
        raise ValueError("missing local dictionary index; run scripts/kosha.py build")
    else:
        entries, omitted = kosha.lookup(target[-1], code, limit=None)
        if len(target) > 1 and not entries:
            print(f"  No native entry; trying aligned Roman form {target[0]}")
            entries, omitted = kosha.lookup(target[0], code, limit=None)
    if not entries:
        print("  No local entry")
    ranked = sorted(entries, key=lambda h: h.match not in ("exact", "transliterated"))
    # Without an exact match, expose distinct inferred stems before showing
    # several copies of the same guess. Keep all homonyms available in --full.
    if not full and ranked and ranked[0].match in ("stem", "folded") and any(h.match == "stem" for h in ranked):
        distinct = {}
        for hit in ranked:
            distinct.setdefault(hit.head, hit)
        ranked = sorted(distinct.values(), key=lambda h: h.match != "stem")
        ranked.extend(h for h in entries if h is not distinct[h.head])
    for hit in ranked if full else ranked[:3]:
        body = " ".join(hit.body.split())
        if not full and len(body) > 150:
            body = body[:150] + f"… (+{len(body) - 150} chars)"
        print(f"  {hit.dictionary} {hit.head} [{hit.match}] {body}")
    omitted += 0 if full else max(0, len(entries) - 3)
    if omitted:
        print(f"  {omitted} omitted (--full)")


def run(words, root, work, prakriya):
    o = options(words)
    joined = set()
    if o.song:
        code, targets, line, joined = passage(o, root, work)
    else:
        code = language(o.lang) or "sa"
        targets = list(dict.fromkeys((marked(q),) for q in o.words))
    for target in targets:
        evidence(code, target, prakriya, o.full, target in joined)
    if not o.compare:
        print("Check the construction before --compare. Expand with --full.")
        return
    if o.song:
        print(f"Current English  {line['english']}")
        print("  " + "  ".join(f"{i} {w['gloss']}" for i, w in enumerate(line["words"])))
    print("Reader examples (resolved languages, default editions; expand with --full)")
    examples = usages(root, code, targets, o.loose)
    for t in targets:
        print(f"  {'/'.join(t)} · exact")
        for strict in (True, False):
            groups = list(examples[t, strict].values())
            if not strict:
                if not groups:
                    continue
                print("  Loose discovery only")
            # Show distinct glosses before repeats, preserving source order.
            rows = [g[0] for g in groups] + [row for g in groups for row in g[1:]]
            limited(rows or ["  none"], o.full, 2)
