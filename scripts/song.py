#!/usr/bin/env python3
"""Add or revise one song. The person or agent writes song.txt; this does the rest.

  todo                     local bhajans that are not on the site yet
  new SLUG AUDIO           bring in audio, print credit evidence, write song.txt
  draft SLUG [SLUG ...]    transcribe through OpenRouter, in parallel (about $0.01 a minute)
  meaning --lang CODE WORD ...   check senses and dictionaries, --compare for earlier usage
  meaning --song SLUG --line REF [--draft] [WORD ...]   read a word in its passage
  screen [SLUG ...]        lines that may have lost wordplay, an echo, an idiom or their tone (free)
  english [--full] WORD ...   what an English word or "phrase" suggests to a reader
  review SLUG [--draft] [--template | --record FILE]   check or record a private passage review
  amend --inspect SLUG ...       inspect existing reader translation changes against HEAD
  amend [--apply] REVIEW.json ...   check or install reviewed translation amendments
  align SLUG               line starts from the recording, with a score per line
  build SLUG               check song.txt and write songs/SLUG
  assess SLUG              shuffle assessment (about $0.03, capped at $0.50 and four calls per input)
  prepare-language SLUG    cache a new language case for private review (capped at $0.50 and four calls per input)
  credits                  refresh public titles and credits from existing readers
  retag SLUG [SLUG ...]     apply reviewed subject tags without paid assessment
  release SLUG [SLUG ...]  publish audio, rebuild catalogue, run all checks
  check                    the release checks alone

docs/ADD_A_SONG.md is the procedure and explains the song.txt format.
Working files live in .transcription/songs/SLUG, which is never published.
"""

from __future__ import annotations

from contextlib import contextmanager, nullcontext
import difflib
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import song_moves
from reader_languages import CODES, LABELS, line_language
from editorial_baselines import assert_english_preserved

MAIN = Path(subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True).stdout.strip() or ROOT / ".git").parent
WORK = MAIN / ".transcription" / "songs"
MUSIC = Path.home() / "Music" / "Music" / "Media.localized"
AUDIO = (".m4a", ".mp3", ".webm", ".opus", ".flac", ".wav", ".aac", ".ogg", ".aif", ".aiff")
FIELDS = ("title", "subtitle", "writer", "singer", "composer", "musicDirector", "ensemble", "languages",
          "subjects", "aliases", "searchTitle", "titleScript", "source", "sourceNote", "writerAttribution", "originalPoet", "singerGroup", "sectionNotices")
SECTIONS = {"invocation", "refrain", "verse", "bridge", "closing", "spoken", "instrumental"}
READER = ('process.stdout.write(JSON.stringify(process.argv.slice(1).map(path => {global.window={};'
          'eval(require("fs").readFileSync(path,"utf8"));return [window.SONG_META,window.SONG_TIMINGS]})))')


def fail(message):
    sys.exit("song.py: " + message)


def probe(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:format_tags", "-of", "json",
                          str(path)], capture_output=True, text=True).stdout
    form = json.loads(out or "{}").get("format", {})
    return float(form.get("duration") or 0), {k.lower(): v for k, v in form.get("tags", {}).items()}


def fold(text):
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    for a, b in (("ee", "i"), ("oo", "u"), ("aa", "a"), ("sh", "s"), ("w", "v"), ("chh", "ch")):
        text = text.replace(a, b)
    return re.sub(r"[^a-z]", "", text)


def library():
    """slug, names, known lengths for every published song."""
    paths = sorted((ROOT / "songs").glob("*/data.js"))
    readers = json.loads(subprocess.run(["node", "-e", READER, *map(str, paths)], capture_output=True,
                                        text=True, check=True).stdout)
    slugs = [path.parent.name for path in paths]
    audio = [p for slug in slugs for p in (MAIN / "songs" / slug).glob("audio.*")]
    lengths = {slug: {float(timings[-1]["end"])} if timings else set() for slug, (_, timings) in zip(slugs, readers)}
    with ThreadPoolExecutor(8) as pool:
        for path, (seconds, _) in zip(audio, pool.map(probe, audio)):
            lengths[path.parent.name].add(seconds)
    return [(slug, {fold(n) for n in [meta["title"], slug, *(meta.get("searchAliases") or [])]} - {""}, lengths[slug])
            for slug, (meta, _) in zip(slugs, readers)]


def closest(title, seconds, songs):
    """(slug, 'recording' | 'text' | None): same recording, or the same text in another recording."""
    key = fold(title)
    def alike(name):
        inside = min(len(key), len(name)) > 9 and (key in name or name in key)
        return 1.0 if inside else difflib.SequenceMatcher(None, key, name).ratio()
    score, slug = max(((max(map(alike, names)), s) for s, names, _ in songs), default=(0, ""))
    near = max(((max(map(alike, names)), s) for s, names, lengths in songs
                if min((abs(d - seconds) for d in lengths), default=99) < 5), default=(0, ""))
    if near[0] > 0.7:
        return near[1], "recording"
    return (slug, "text") if score > 0.86 else (slug, None)


def disc(tags):
    return next((v for k, v in tags.items() if "cddb_1" in k), None)


# -- todo ------------------------------------------------------------------------------------

def todo():
    songs = library()
    files = [p for p in MUSIC.rglob("*") if p.suffix.lower() in AUDIO]
    with ThreadPoolExecutor(12) as pool:
        rows = list(zip(files, pool.map(probe, files)))
    groups = {}
    for path, (seconds, tags) in rows:
        if (tags.get("genre") or "") not in ("Bhajan", "Chants") or seconds < 30 or "Orthodox" in str(path):
            continue
        title = tags.get("title") or path.stem
        slug, kind = closest(title, seconds, songs)
        if kind == "recording":
            continue
        note = f"  (text already on site: {slug}; this is another recording)" if kind == "text" else ""
        groups.setdefault(str(path.parent), []).append(f"{title.strip()} [{int(seconds) // 60}:{int(seconds) % 60:02d}]"
                                                       f" {path.name}{note}")
    for folder in sorted(groups):
        print(f"\n{folder}")
        print("\n".join("  " + line for line in sorted(groups[folder])))
    print(f"\n{sum(map(len, groups.values()))} recordings not on the site")


# -- new -------------------------------------------------------------------------------------

def fetch(url):
    try:
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        return json.load(urllib.request.urlopen(request, timeout=20))
    except Exception as error:  # evidence only; the song can continue without it
        print("  lookup failed:", str(error)[:80])
        return {}


def evidence(path, title):
    seconds, tags = probe(path)
    print(f"length {seconds:.1f}s")
    print("tags  ", {k: v for k, v in tags.items() if k in ("title", "artist", "album", "composer", "genre", "comment")})
    if disc(tags) and MUSIC.is_dir():
        print("same CD (gives the album):")
        for p in sorted(path.parent.glob("*")) if path.is_relative_to(MUSIC) else []:
            other = probe(p)[1] if p.suffix.lower() in AUDIO else {}
            if disc(other) == disc(tags):
                print("   ", other.get("title"), "|", other.get("artist") or "")
    print("official releases (same length is a lead; align the audio before trusting it):")
    quoted = urllib.parse.quote(title)
    for row in fetch(f"https://itunes.apple.com/search?entity=song&limit=40&country=in&term={quoted}").get("results", []):
        length = row.get("trackTimeMillis", 0) / 1000
        if abs(length - seconds) < 8:
            print(f"    Apple  {length:6.0f}s  {row['trackName']} | {row['artistName']} | {row['collectionName']}")
    saavn = ("https://www.jiosaavn.com/api.php?__call=search.getResults&_format=json&_marker=0&api_version=4"
             f"&ctx=web6dot0&n=30&p=1&q={quoted}")
    for row in fetch(saavn).get("results", []):
        info = row.get("more_info", {})
        length = float(info.get("duration") or 0)
        if abs(length - seconds) < 8:
            people = sorted({f"{a['name']} ({a['role']})" for a in info.get("artistMap", {}).get("artists", [])})
            print(f"    Saavn  {length:6.0f}s  {row['title']} | {', '.join(people)[:150]} | {info.get('album')} | {info.get('label')}")


def new(slug, source):
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
        fail("slug must be lowercase words joined by hyphens")
    if re.match(r"https?://", source):
        fail("give a local file. For a link: python3 scripts/resolve_youtube_music_audio.py URL, then download the "
             "audio-only stream with yt-dlp -f ba, and read its title and caption for the credits")
    path = Path(source).expanduser().resolve()
    if path.suffix.lower() not in AUDIO or not path.is_file():
        fail(f"not an audio file: {path}")
    here, there = WORK / slug, ROOT / "songs" / slug
    if (there / "data.js").exists():
        fail(f"{slug} already exists; edit {here / 'song.txt'} and run build")
    here.mkdir(parents=True, exist_ok=True)
    there.mkdir(parents=True, exist_ok=True)
    seconds, tags = probe(path)
    title = tags.get("title") or path.stem
    target = there / ("audio" + path.suffix.lower())
    shutil.copy2(path, target)
    if target.suffix not in (".m4a", ".mp3"):  # compatibility copy; the original stays first
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(target), "-vn", "-c:a", "aac", "-b:a", "192k",
                        str(there / "audio.m4a")], check=True)
    slug_near, kind = closest(title, seconds, library())
    if kind:
        print(f"!! {'SAME RECORDING' if kind == 'recording' else 'same text, another recording'}: {slug_near}. "
              + ("Stop unless it is wrong." if kind == "recording" else "Reuse its reviewed text and meanings."))
    evidence(path, title)
    text = here / "song.txt"
    if not text.exists():
        head = "\n".join(f"{f}: {title if f == 'title' else ''}" for f in FIELDS)
        text.write_text(head + "\n\n[v1-a verse]\nword | meaning | word in its own script\n"
                        "en: {0:The English, linked word by word.}\nnote: \n\norder: v1-a\n")
    print("write:", text)


# -- song.txt --------------------------------------------------------------------------------

def parse(slug):
    path = WORK / slug / "song.txt"
    if not path.is_file():
        fail(f"missing {path}; run: song.py new {slug} AUDIO")
    meta, lines, order, current, problems = {}, {}, [], None, []
    for number, raw in enumerate(path.read_text().splitlines(), 1):
        row = raw.strip()
        if not row or row.startswith("#"):
            continue
        head = re.fullmatch(r"\[([a-z0-9-]+)(?:\s+([a-z]+))?(?:\s+lang=([\w-]+))?\]", row)
        if head:
            current = head[1]
            if current in lines:
                problems.append(f"{number}: line id {current} used twice")
            lines[current] = {"section": head[2] or "verse", "lang": head[3], "tokens": [], "en": "", "note": "",
                              "src": "", "rom": "", "image": "", "row": number}
            if lines[current]["section"] not in SECTIONS:
                problems.append(f"{number}: section must be one of {', '.join(sorted(SECTIONS))}")
            continue
        field = re.match(r"(\w+):\s*(.*)$", row)
        if field and field[1] == "order":
            order += field[2].split()
        elif field and current is None and field[1] in FIELDS:
            meta[field[1]] = field[2].strip()
        elif field and current and field[1] in ("en", "note", "src", "rom", "image"):
            lines[current][field[1]] = field[2].strip() if field[1] != "en" else field[2]
        elif current and row.count("|") == 2:
            lines[current]["tokens"].append([part.strip() for part in row.split("|")])
        else:
            problems.append(f"{number}: not understood: {row[:60]}")
    if problems:
        fail("song.txt\n  " + "\n  ".join(problems))
    return meta, lines, order or list(lines)


def joined(tokens, column):
    """A leading + joins a piece to the one before: compounds and sandhi."""
    out = ""
    for token in tokens:
        piece, glue = token[column], token[0].startswith("+")
        piece = piece.lstrip("+") if column == 0 else piece
        out += piece if glue or not out else " " + piece
    return out


def compile_song(slug):
    import gloss_policy
    import normalize_embedded_repeats
    import source_word_map
    meta, lines, order = parse(slug)
    languages = [x.strip() for x in meta.get("languages", "").split(",") if x.strip()]
    problems, readers = [], {}
    for need in ("title", "languages", "subjects"):
        if not meta.get(need):
            problems.append(f"{need}: is empty")
    for key, line in lines.items():
        tokens = line["tokens"]
        bad = lambda text: problems.append(f"line {line['row']} [{key}] {text}")
        if len(line['image']) > 300:
            bad('image: keep the explanation within 300 characters')
        if line['section'] == 'instrumental':
            if line['image']:
                bad('image: a note needs a sung line')
            if tokens or any(line[field].strip() for field in ('src', 'rom', 'en')):
                bad('instrumental must have no words and empty source, roman and English')
            readers[key] = {'source': '', 'sourceLanguage': 'und', 'sourceWords': [], 'roman': '',
                            'english': '', 'words': [], 'nameTable': False, 'grammarNote': line['note']}
            continue
        if not tokens:
            bad("has no words")
            continue
        words = [{"roman": t[0].lstrip("+"), "gloss": t[1], "concept_key": "", "preserve_in_english": False} for t in tokens]
        source, roman = line["src"] or joined(tokens, 2), line["rom"] or joined(tokens, 0)
        mapped = [{"text": t[2], "wordIndices": [i]} for i, t in enumerate(tokens) if t[2]]
        bad_map = source_word_map.validate_source_words(source, words, mapped)
        for text in bad_map:
            bad(text)
        if re.sub(r"\s", "", roman) != "".join(w["roman"] for w in words):
            bad("rom: does not spell the same letters as the words")
        for i, t in enumerate(tokens):
            if not t[1]:
                bad(f"word {i} {t[0]} has no meaning")
            elif gloss_policy.is_self_referential(words[i]["roman"], t[1]):
                bad(f"word {i} {t[0]}: the popup only repeats the word; explain it")
        copies = normalize_embedded_repeats.repeat_factor(words)
        if copies > 1:
            bad(f"says one phrase {copies} times; write it once and list it as {key}*{copies} in order:")
        spans = re.findall(r"\{([\d,]+):([^{}]*)\}", line["en"])
        if re.sub(r"\{[\d,]+:[^{}]*\}", "", line["en"]).strip():
            bad("en: has text outside {n:...}")
        used = {int(i) for s, _ in spans for i in s.split(",") if i}
        if used - set(range(len(tokens))):
            bad(f"en: uses word numbers that do not exist: {sorted(used - set(range(len(tokens))))}")
        if set(range(len(tokens))) - used:
            bad("en: leaves out " + ", ".join(f"{i} {words[i]['roman']}" for i in sorted(set(range(len(tokens))) - used)))
        for s, text in spans:
            if len(set(s.split(","))) > 3:
                bad(f"en: one link covers {len(set(s.split(',')))} words ({text.strip()}); link word by word")
        code = line["lang"] or (CODES.get(languages[0]) if languages else None)
        if code not in LABELS:
            bad("unknown language; add lang=xx to the line head")
        readers[key] = {"source": source, "sourceLanguage": code, "sourceWords": mapped, "roman": roman,
                        "english": line["en"].rstrip(), "words": words, "nameTable": False, "grammarNote": line["note"]}
    sequence = []
    for item in order:
        key, _, times = item.partition("*")
        if key not in lines:
            problems.append(f"order: no line {key}")
            continue
        if sequence and sequence[-1]["ref"] == key:
            problems.append(f"order: write {key} {key} as one {key}*N")
        sequence.append({"ref": key, "section": lines[key]["section"], "repeats": int(times or 1)})
    unused = set(lines) - {r["ref"] for r in sequence}
    if unused:
        problems.append(f"order: never sung: {', '.join(sorted(unused))}")
    import lexicon
    problems += lexicon.problems(readers)
    if problems:
        fail("song.txt\n  " + "\n  ".join(problems))
    people = [meta.get(k, "") for k in ("writer", "singer", "composer", "musicDirector", "ensemble")]
    if any("traditional" in p.lower() for p in people):
        fail("never credit 'Traditional': name the poet the tradition names, or leave it blank")
    import tag_taxonomy
    selected = [x.strip() for x in meta["subjects"].split(",") if x.strip()]
    if meta["subjects"] == "[]":
        selected = []
    elif not selected or "[]" in selected:
        fail("subjects: supply tags or [] alone after reviewing the performance")
    subjects = tag_taxonomy.merge_subject_tags(selected, readers.values())
    plain = lambda t: unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    aliases = [x.strip() for x in meta.get("aliases", "").split(",") if x.strip()]
    for extra in [meta["title"], meta.get("writer", "")] + subjects:
        if extra and plain(extra) != extra and plain(extra) not in aliases:
            aliases.append(plain(extra))
    full = {"title": meta["title"], "subtitle": meta.get("subtitle", "") or (subjects[0] if subjects else ""),
            "credit": " · ".join(p for i, p in enumerate(people[:3])
                                  if p and not any(p in q for q in people[:i])),
            "pageCredit": meta.get("singer") or meta.get("writer", ""),
            "writer": meta.get("writer", ""), "singer": meta.get("singer", ""),
            "composer": meta.get("composer", ""),
            "languages": languages, "subjectTags": subjects, "searchAliases": aliases}
    images = {key: line["image"] for key, line in lines.items() if line["image"]}
    if images:
        full["imageNotes"] = images
    for key, name in (("musicDirector", "musicDirector"), ("ensemble", "ensemble"), ("source", "sourceUrl")):
        if meta.get(key):
            full[name] = meta[key]
    for key in ("sourceNote", "writerAttribution", "originalPoet"):
        if meta.get(key):
            full[key] = meta[key]
    if meta.get("searchTitle"):
        if not re.fullmatch(r"[A-Za-z0-9' ,-]+", meta["searchTitle"]):
            fail("searchTitle: write it the way people type it, in plain English letters")
        full["searchTitle"] = meta["searchTitle"]
    if meta.get("titleScript"):
        if re.search(r"[A-Za-z]", meta["titleScript"]) or not re.search(r"[^\W\d_]", meta["titleScript"]):
            fail("titleScript: write the title in the song's own script")
        full["titleScript"] = meta["titleScript"]
    if "singerGroup" in meta:
        if meta["singerGroup"] not in ("true", "false"):
            fail("singerGroup must be true or false")
        full["singerGroup"] = meta["singerGroup"] == "true"
    if "sectionNotices" in meta:
        from bhakti_pipeline import reviewed_composite_metadata
        try:
            notices, _ = reviewed_composite_metadata(
                {"sectionNotices": json.loads(meta["sectionNotices"])}, len(sequence))
        except (ValueError, RuntimeError) as exc:
            fail(f"sectionNotices: {exc}")
        full["sectionNotices"] = notices
    tag_taxonomy.apply_reviewed_subject_tags(full, slug, readers, sequence, root=ROOT)
    return full, readers, sequence


# -- draft and align ---------------------------------------------------------------------------

def listener(slug):
    import bhakti_pipeline as pipeline
    for folder in dict.fromkeys((ROOT / "songs" / slug, MAIN / "songs" / slug)):
        source = pipeline.read_packet(folder / ".transcription/source.json") or {}
        if "native_audio" in source or "supplied_audio" in source:
            return folder / pipeline.listener_audio_sources(folder)[0]["src"]
    found = [p for ext in (".webm", ".opus", ".ogg", ".flac", ".wav", ".mp3", ".m4a")
             for p in [ROOT / "songs" / slug / f"audio{ext}", MAIN / "songs" / slug / f"audio{ext}"] if p.is_file()]
    if found:
        return found[0]
    media = json.loads((ROOT / "data" / "media.json").read_text())["songs"].get(slug)
    if not media:
        fail(f"no audio for {slug}; run song.py new first")
    from bhakti_shuffle_profiles import file_hash, require_hash
    source = media[0]
    digest = source.get("sha256")
    require_hash(digest, "published listener")
    suffix = Path(urllib.parse.urlsplit(source["src"]).path).suffix
    legacy = WORK / slug / ("audio" + suffix)
    saved = WORK / slug / "media" / (digest + suffix)
    for path in (saved, legacy):
        if path.is_file() and file_hash(path) == digest:
            return path
    # A failed download must not become an input to alignment or transcription.
    saved.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=saved.parent) as temporary:
        candidate = Path(temporary) / saved.name
        urllib.request.urlretrieve(source["src"], candidate)
        if file_hash(candidate) != digest:
            fail(f"{slug}: downloaded listener digest differs from the media manifest")
        candidate.replace(saved)
    return saved


def wav(slug):
    path = WORK / slug / "audio.wav"
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(listener(slug)), "-ac", "1", "-ar", "16000", str(path)], check=True)
    return path


def isolated(packages, code, *arguments):
    """Run a heavy local model in its own environment; nothing is installed in the project."""
    script = WORK / "_run.py"
    script.write_text(code)
    command = ["uv", "run", "-q", "--no-project", "--python", "3.11"]
    for package in packages:
        command += ["--with", package]
    return subprocess.run(command + ["python", str(script), *map(str, arguments)], text=True, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, check=True).stdout


ALIGN = '''
import json, sys, wave, numpy as np, torch, torchaudio
b = torchaudio.pipelines.MMS_FA; M = b.get_model(with_star=True).eval(); D = b.get_dict(star="*")
w = wave.open(sys.argv[1]); x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
lines = json.load(open(sys.argv[2])); win, ov, hop, N, pos, chunks = 30*16000, 2*16000, 320, len(x), 0, []
while pos < N:
    s, e = max(0, pos-ov), min(N, pos+win+ov)
    with torch.inference_mode(): em, _ = M(torch.tensor(x[s:e].copy())[None])
    f0 = (pos-s)//hop; chunks.append(em[0][f0:f0+min(win, N-pos)//hop]); pos += win
em = torch.cat(chunks); toks, own = [D["*"]], [None]
for i, line in enumerate(lines):
    for c in line.replace(" ", ""): toks.append(D[c]); own.append(i)
    toks.append(D["*"]); own.append(None)
al, sc = torchaudio.functional.forced_align(em[None], torch.tensor([toks]), blank=0)
sp = torchaudio.functional.merge_tokens(al[0], sc[0].exp()); out = {}
for s, o in zip(sp, own):
    if o is not None: out.setdefault(o, []).append((s.start*.02, s.end*.02, float(s.score)))
print(json.dumps([[round(out[i][0][0], 2), round(out[i][-1][1], 2), round(float(np.mean([z[2] for z in out[i]])), 2)] for i in range(len(lines))]))
'''


def spoken(roman):
    text = unicodedata.normalize("NFC", roman.lower())
    for a, b in (("ṛ", "ri"), ("ṃ", "m"), ("ṁ", "m"), ("m̐", "n"), ("ṅ", "n"), ("ñ", "n"), ("ś", "sh"), ("ṣ", "sh"),
                 ("ḻ", "l"), ("ḥ", "h"), ("c", "ch")):
        text = text.replace(a, b)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z ]", "", text).replace("chh", "ch")


DRAFT_MODEL = "google/gemini-3.7-flash"


def read_passage(path, request):
    """Validate a completed receipt. Damaged evidence must not trigger a second charge."""
    try:
        answer = json.loads(path.read_text())
        events = answer["report"]["events"]
        if answer["request"] != request or not isinstance(events, list):
            raise ValueError
        for event in events:
            if not isinstance(event, dict) or not math.isfinite(float(event["vocal_start"])):
                raise ValueError
        return events
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        fail(f"review invalid draft receipt {path}: {type(exc).__name__}")


def draft(slugs):
    """Reuse only receipts for the same listener bytes, model, prompt and passage.

    Keep old receipts separately. A pending marker without a completed receipt
    means the provider may have charged us. Resolve that outcome before retry.
    """
    import bhakti_shuffle_profiles as profiles
    import transcribe_bhakti_openrouter as hearing
    from bhakti_model_routes import atomic_json

    slugs = list(dict.fromkeys(slugs))
    if any(not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug) for slug in slugs):
        fail("draft expects song slugs")

    def cut(slug, folder):
        audio = listener(slug)
        recording = profiles.file_hash(audio)
        length = probe(audio)[0]
        if not math.isfinite(length) or length <= 0:
            fail(f"{slug}: cannot determine recording length")
        passages, missing = [], []
        for index in range(max(1, -int(-(length - .01) // 42))):
            start, end = max(0.0, index * 42 - 2), min(length, index * 42 + 44)
            chunk = hearing.Chunk(index, start, end, folder / f"{slug}-{index}.m4a")
            prompt = hearing.prompt_for(chunk, {}, [])
            request = {"version": 1, "recording": recording, "model": DRAFT_MODEL,
                       "prompt": hashlib.sha256(prompt.encode()).hexdigest(),
                       "chunk": {"index": index, "start": start, "end": end}}
            path = WORK / slug / "heard" / profiles.digest(request) / f"{index:03d}.json"
            passages.append((path, request))
            if path.exists():
                read_passage(path, request)
            elif path.with_suffix(".pending").exists():
                fail(f"{slug} passage {index}: review pending dispatch {path.with_suffix('.pending')}")
            else:
                missing.append((chunk, prompt, path, request))
        if missing:
            whole = folder / f"{slug}.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-i", str(audio), "-ac", "1", "-ar", "24000", str(whole)], check=True)
            if profiles.file_hash(audio) != recording:
                fail(f"{slug}: recording changed while preparing passages")
            for chunk, *_ in missing:
                subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{chunk.start:.3f}",
                                "-t", f"{chunk.end - chunk.start:.3f}", "-i", str(whole),
                                "-c:a", "aac", "-b:a", "96k", str(chunk.path)], check=True)
            whole.unlink()
        return passages, missing

    def hear(slug, chunk, prompt, path, request):
        pending = path.with_suffix(".pending")
        path.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive creation also covers overlapping runs in different worktrees.
        try:
            with pending.open("x") as marker:
                json.dump(request, marker)
        except FileExistsError:
            return 0.0, f"{slug} passage {chunk.index}: review pending dispatch {pending}"
        if path.exists():  # another worker finished since cut()
            pending.unlink()
            return 0.0, None
        for attempt in range(12):
            try:
                answer = hearing.send_request(key, DRAFT_MODEL, chunk.path, prompt, 180)
                break
            except (RuntimeError, OSError, ValueError) as problem:
                status = re.match(r"OpenRouter returned HTTP (4\d\d):", str(problem))
                if not status:
                    return 0.0, f"{slug} passage {chunk.index}: review uncertain dispatch {pending}"
                if status[1] != "402" or "in-flight" not in str(problem) or attempt == 11:
                    pending.unlink()
                    return 0.0, f"{slug} passage {chunk.index}: HTTP {status[1]} rejected"
                time.sleep(4 + 2 * attempt)
        atomic_json(path, {**answer, "request": request, "chunk": request["chunk"]})
        pending.unlink()
        return float(answer["usage"].get("cost") or 0), None

    with tempfile.TemporaryDirectory(prefix="bhakti-draft-") as folder:
        with ThreadPoolExecutor(4) as pool:
            songs = dict(zip(slugs, pool.map(lambda slug: cut(slug, Path(folder)), slugs)))
        jobs = [(slug, *job) for slug in slugs for job in songs[slug][1]]
        key = hearing.read_api_key(None) if jobs else None
        with ThreadPoolExecutor(10) as pool:
            results = list(pool.map(lambda job: hear(*job), jobs))
    problems = [problem for _, problem in results if problem]
    for slug in slugs:
        saved = songs[slug][0]
        if not all(path.exists() for path, _ in saved):
            continue
        if profiles.file_hash(listener(slug)) != saved[0][1]["recording"]:
            fail(f"{slug}: recording changed before draft completion")
        rows = []
        for path, request in saved:
            chunk = request["chunk"]
            for event in read_passage(path, request):
                start = chunk["start"] + float(event["vocal_start"])
                text = str(event.get("heard_text") or "").replace("\n", " / ")
                rows.append(f"[{chunk['index']}] {start:.1f} {event.get('kind')}: {text}")
        profiles.atomic_text(WORK / slug / "draft.txt", "\n".join(rows) + "\n")
        print(f"{WORK / slug / 'draft.txt'}: {len(rows)} lines")
    print(f"cost from returned reports ${sum(cost for cost, _ in results):.3f}")
    if problems:
        fail("some passages failed. Review uncertain outcomes before retrying.\n  " + "\n  ".join(problems[:10]))


PRAKRIYA = Path.home() / ".config" / "bhakti" / "prakriya"


def meaning(words):
    import meaning_lookup
    try:
        meaning_lookup.run(words, ROOT, WORK, PRAKRIYA)
    except (ValueError, OSError) as error:
        fail(str(error))


def english(words):
    """What an English word suggests to a reader: song.py english [--full] "have a word" flies"""
    import english_choices
    try:
        english_choices.english([w for w in words if w != "--full"], PRAKRIYA, "--full" in words)
    except (ValueError, OSError) as error:
        fail(str(error))


def review(args):
    import passage_review
    try:
        passage_review.run(args, ROOT, WORK)
    except (ValueError, OSError) as error:
        fail(str(error))


def alignment_input(slug, lines, order):
    """Bind starts to the audio and spoken input while allowing English-only edits."""
    from bhakti_shuffle_profiles import file_hash, digest
    flat = [(row["ref"], spoken(lines[row["ref"]]["roman"])) for row in order
            if lines[row["ref"]].get("roman") for _ in range(row["repeats"])]
    # The aligner folds distinctions such as short and long vowels. Retain
    # the reviewed spelling as well, so correcting it calls for another listen.
    return flat, digest([file_hash(listener(slug)), flat, [lines[ref]["roman"] for ref, _ in flat]])


def align(slug):
    from bhakti_model_routes import atomic_json
    _, lines, order = compile_song(slug)
    rows = WORK / slug / "lines.json"
    flat, input_hash = alignment_input(slug, lines, order)
    atomic_json(rows, [text for _, text in flat])
    result = json.loads(isolated(["torch==2.5.1", "torchaudio==2.5.1", "numpy"], ALIGN, wav(slug), rows))
    if alignment_input(slug, lines, order)[1] != input_hash:
        fail("recording changed during alignment")
    starts, i = [], 0
    for row in order:
        if not lines[row["ref"]].get("roman"):  # an instrumental or untranscribed passage begins where the last sung line ends
            starts.append(result[i - 1][1] if i else 0.0)
            continue
        starts.append(result[i][0])
        i += row["repeats"]
    atomic_json(WORK / slug / "align.json", {
        "inputHash": input_hash, "order": [r["ref"] + f"*{r['repeats']}" for r in order], "starts": starts,
    })
    for (key, _), (start, end, score) in zip(flat, result):
        print(f"{start:8.2f} {end:8.2f} {score:.2f} {key}{'   << listen: wrong words, wrong order or a missing repeat?' if score < .25 or end - start < .6 else ''}")
    print("To fix a start by ear, edit align.json; keep the order unchanged.")


# -- build, assess, release ----------------------------------------------------------------------

def verify_owner_locks(base=None):
    """A working registry may add locks, never silently remove a tracked one."""
    from editorial_baselines import load_baselines
    current = load_baselines(ROOT)
    filename = 'data/editorial_baselines.json'
    if base is None:
        base = subprocess.run(['git', 'merge-base', 'HEAD', 'refs/remotes/origin/main'],
                              cwd=ROOT, text=True, capture_output=True).stdout.strip()
    for rev in dict.fromkeys(['HEAD', base]):
        if not rev:
            continue
        saved = subprocess.run(['git', 'show', f'{rev}:{filename}'], cwd=ROOT,
                               text=True, capture_output=True)
        if saved.returncode:
            continue  # New project or pre-registry revision.
        for name, entry in json.loads(saved.stdout)['songs'].items():
            if current.get(name, {}).get('plainEnglishByLine') != entry['plainEnglishByLine']:
                raise RuntimeError(f'{name}: owner-designated English registry differs from {rev}')


def reviewed_editions(slug, meta, lines):
    """Protect owner text in the base and every selectable reading."""
    from meaning_lookup import edition_lines
    assert_english_preserved(slug, lines, root=ROOT)
    readings = [lines]
    for key in meta.get("editionVariants", {}):
        merged, _ = edition_lines(meta, lines, key)
        assert_english_preserved(slug, merged, root=ROOT)
        readings.append(merged)
    return readings


def build(slug):
    import bhakti_pipeline as pipeline
    import bhakti_shuffle_profiles as profiles
    meta, lines, sequence = compile_song(slug)
    profiles.apply_reviewed_languages(ROOT, slug, meta, lines, sequence)
    try:
        verify_owner_locks()
        reviewed_editions(slug, meta, lines)
    except RuntimeError as error:
        fail(str(error))
    import passage_review
    reader = dict(SONG_META=meta, SONG_LINES=lines, SONG_SEQUENCE=sequence)
    issues = passage_review.check(slug, reader, WORK)
    if issues:
        fail("\n".join(issues))
    stored = WORK / slug / "align.json"
    if not stored.is_file():
        fail("run align first")
    timing = json.loads(stored.read_text())
    if timing["order"] != [r["ref"] + f"*{r['repeats']}" for r in sequence]:
        fail("the order changed since align; run align again")
    # Manually reviewed and legacy timing files predate input hashes.
    if "inputHash" in timing and timing["inputHash"] != alignment_input(slug, lines, sequence)[1]:
        fail("recording or sung words changed since align. Review the starts and run align again")
    if len(timing["starts"]) != len(sequence) or not all(math.isfinite(s) for s in timing["starts"]):
        fail("align.json needs one finite start per occurrence")
    starts = [max(0.0, round(s - 0.02, 2)) for s in timing["starts"]]
    if any(b <= a for a, b in zip(starts, starts[1:])):
        fail("starts are not increasing; fix align.json")
    end = round(probe(listener(slug))[0], 3)
    if not starts or not math.isfinite(end) or starts[-1] >= end:
        fail("the final start must precede the end of the recording. Check align.json")
    times = [{"start": a, "end": b} for a, b in zip(starts, starts[1:] + [end])]
    media = json.loads((ROOT / "data" / "media.json").read_text())["songs"].get(slug)
    meta["audioSources"] = ([{"src": m["src"], "type": m["type"]} for m in media] if media
                            else pipeline.listener_audio_sources(listener(slug).parent))
    meta.update({"timingStatus": "start-only-reviewed", "translationStatus": "gloss-derived literal", "sourceStatus": "reviewed"})
    folder = ROOT / "songs" / slug
    folder.mkdir(parents=True, exist_ok=True)
    show = lambda value: json.dumps(value, ensure_ascii=False, indent=2)
    (folder / "data.js").write_text(f"window.SONG_META = {show(meta)};\n\nwindow.SONG_LINES = {show(lines)};\n\n"
                                    f"window.SONG_SEQUENCE = {show(sequence)};\n\nwindow.SONG_TIMINGS = {show(times)};\n")
    (folder / "index.html").write_text(pipeline.page_html(pipeline.load_song_meta(folder), slug))
    print("\n".join(re.sub(r"\{[\d,]+:([^}]*)\}", r"\1", lines[r["ref"]]["english"]) for r in sequence))
    print("\nRead the English above aloud. Built", folder)
    head = subprocess.run(["node", str(Path(__file__).with_name("search_titles.js")), slug], cwd=ROOT, capture_output=True, text=True)
    if head.returncode not in (0, 3):
        fail(head.stderr)
    print("\nIn search results (if people spell it differently, set searchTitle: in song.txt):\n" + head.stdout)
    if head.returncode == 3:
        fail("the title is not sung word for word, so its original script is unknown. "
             "Add titleScript: to song.txt with the title in the song's own script, then build again")
    for need in unrecorded_reviews(slug):
        print("Before release, record:", need)


def unrecorded_reviews(slug):
    """Return the subject and spoken-passage decisions the release checks will ask for."""
    import search_song_subjects as subjects
    readers = subjects.load_readers(ROOT, slugs=[slug])
    decided = json.loads((ROOT / "data/subject-tag-review.json").read_text())
    needs = [f"why {row['candidateTag']} is not a subject, or add it to subjects: (data/subject-tag-review.json)"
             for row in subjects.check_candidates(readers, decided)["unresolved"]]
    reader = readers[slug]
    spoken = [[row["ref"], row.get("repeats") or 1, line["source"], line["english"]]
              for row in reader["SONG_SEQUENCE"] if row["section"] == "spoken"
              for line in [reader["SONG_LINES"][row["ref"]]]]
    if spoken:
        sha = hashlib.sha256(json.dumps(spoken, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()
        kept = json.loads((ROOT / "data/spoken-passages.json").read_text())["songs"].get(slug, {})
        if kept.get("sha256") != sha:
            needs.append(f"why the spoken passages belong (data/spoken-passages.json, sha256 {sha})")
    return needs


def assess(slug):
    _assess(slug, prepare=False)


def assess_ahead(slugs, workers=8):
    """Fill the private per-song caches in parallel. Only the later assess stores a result.

    Each song needs its own process: the spending limits are environment settings.
    A failure is left for assess, which repeats the step and reports it.
    """
    from concurrent.futures import ThreadPoolExecutor
    def run(slug):
        result = subprocess.run([sys.executable, __file__, "assess-ahead", slug], capture_output=True)
        print("prepared" if result.returncode == 0 else "preparation failed", slug, flush=True)
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(run, slugs))


def prepare_language(slug):
    _assess(slug, prepare=True)


@contextmanager
def assessment_budget(here: Path, input_hash: str):
    """Preparation, adoption and retries share the same per-input transport ledger.

    The transport locks and validates this file across processes. Each assessment
    runs alone in its own process or sequentially during release.
    """
    settings = {
        "BHAKTI_GEMINI_PROVIDER": "openrouter", "BHAKTI_API_MAX_CONCURRENCY": "1",
        "BHAKTI_API_RUN_LEDGER": str(here / f"assess-{input_hash}.json"),
        "BHAKTI_API_RUN_BUDGET_USD": "0.50", "BHAKTI_API_RUN_MAX_CALLS": "4",
    }
    previous = {k: os.environ.get(k) for k in settings}
    try:
        os.environ.update(settings)
        yield
    finally:
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _assess(slug, *, prepare, store=True):
    import bhakti_shuffle_audio as audio
    import bhakti_shuffle_profiles as profiles
    import bhakti_shuffle_semantics as semantics
    if not slug or Path(slug).name != slug or slug == "..":
        fail("expected a single song slug")
    policy, reviews, taxonomy = profiles._configuration(ROOT)
    reader = profiles.parse_javascript_sources({slug: (ROOT / "songs" / slug / "data.js").read_text()})[slug]
    digest = profiles.recording_sha256(ROOT, slug, reader)
    queue_id = song_moves.queue_id(slug)
    stored = reviews["profiles"].get(queue_id, {})
    semantic = stored.get("semantic", {})
    key = profiles.semantic_input_hash(reader, taxonomy)
    if (semantic.get("inputHash") == key or "subjectTagRevision" in semantic
            or "editorialTextRevision" in semantic or "repeatReview" in stored):
        if prepare:
            fail("existing assessment requires review before any new preparation")
        try:
            profiles.project_song_profile(queue_id, slug, reader, taxonomy, digest, stored,
                                          required=True, qualification=policy, root=ROOT)
        except ValueError as exc:
            fail(f"stored assessment needs review: {exc}")
        print("assessment is current:", slug)
        return
    ready = semantics.semantic_input_readiness(reader)
    if not ready["eligible"]:
        fail(f"not ready: {ready}")
    here = WORK / slug
    rule = policy["methods"]["semantic"]
    cases = rule.get("languageSupplements", {})
    if not isinstance(cases, dict) or not all(isinstance(case, dict) for case in cases.values()):
        fail("invalid language supplement registry")
    registered = key in cases or any(case.get("slug") == slug for case in cases.values())
    method = profiles.anticipated_semantic(policy, semantics.MODEL)
    try:
        if prepare:
            extra = set(reader["SONG_META"]["languages"]) - set(rule["languages"])
            if registered or not extra or not extra.issubset(CODES):
                fail("prepare-language requires an unregistered reader with a new recognized language")
            profiles._method_domain(method, "semantic", reader, policy)
            cached_only = False
        else:
            cached_only = profiles._qualified(method, "semantic", reader, policy, slug=slug,
                                               taxonomy=taxonomy, preflight=True)
            if registered and not cached_only:
                fail("registered language case changed, review before reassessment")
        here.mkdir(parents=True, exist_ok=True)
        audio_path = here / "audio.json"
        heard = stored.get("audio") if not (prepare or cached_only) else None
        if not heard or heard.get("mediaSha256") != digest:  # a replaced recording is measured again
            receipt = (profiles.read_json(audio_path) if cached_only else
                       audio.analyze_audio(listener(slug), expected_sha256=digest, cache_path=audio_path))
            heard = profiles.stamp_qualification(audio.audio_summary(receipt), "audio", policy)
        profiles._qualified(heard, "audio", reader, policy)
        profiles._audio(heard, digest)
        with nullcontext() if cached_only else assessment_budget(here, key):
            raw = semantics.assess_semantics(reader, taxonomy, options=semantics.SemanticOptions(
                allow_paid=not cached_only, deadline_at=time.time() + 900), cache_dir=here / "semantic")
        part = profiles.stamp_qualification(semantics.semantic_summary(reader, taxonomy, raw), "semantic", policy)
        if prepare:
            profiles._method_domain(part, "semantic", reader, policy)
            print("private language review pending:", slug, key)
            return
        profiles._qualified(part, "semantic", reader, policy, slug=slug, taxonomy=taxonomy)
    except (ValueError, RuntimeError, FileNotFoundError) as exc:
        fail(f"assessment needs review: {exc}")
    if not store:
        return
    profiles.store_reviewed_profile(ROOT, slug, reader, digest, {"slug": slug, "semantic": part, "audio": heard})
    print("assessed", slug)


def retag(slugs):
    """Apply source-reviewed public tags as one prepared batch, without intake."""
    import copy
    import bhakti_pipeline as pipeline
    import bhakti_shuffle_profiles as profiles
    import playback_levels
    from bhakti_boundary_timebase import boundary_transaction
    from tag_taxonomy import apply_reviewed_subject_tags

    slugs = list(dict.fromkeys(slugs))
    if not slugs or any(not slug or Path(slug).name != slug for slug in slugs):
        fail("retag needs existing song slugs")
    snapshots = {}

    def snapshot(path):
        if path in snapshots:
            return snapshots[path]
        value = path.read_bytes() if path.is_file() else None
        snapshots[path] = value
        return value

    for name in (profiles.POLICY, profiles.TAXONOMY, profiles.REVIEWS,
                 'data/song_tag_overrides.json', 'data/media.json', playback_levels.MANIFEST,
                 profiles.TEXT_REPAIRS, *profiles.REPAIR_TABLES, profiles.LANGUAGE_REVISIONS):
        snapshot(ROOT / name)
    policy, reviews, taxonomy = profiles._configuration(ROOT)
    updated_reviews = copy.deepcopy(reviews)
    prepared = {}
    for slug in slugs:
        folder = ROOT / 'songs' / slug
        source_path, page_path = folder / 'data.js', folder / 'index.html'
        source_bytes, page_bytes = snapshot(source_path), snapshot(page_path)
        if source_bytes is None or page_bytes is None:
            raise ValueError(f'{slug}: retag requires its existing reader and page')
        source, page = source_bytes.decode('utf-8'), page_bytes.decode('utf-8')
        reader = profiles.parse_javascript_sources({slug: source})[slug]
        prior_meta = copy.deepcopy(reader['SONG_META'])
        queue_id = song_moves.queue_id(slug)
        stored = reviews['profiles'].get(queue_id, {})
        record = copy.deepcopy(stored)
        semantic = record.get('semantic', {})
        prior_tags = semantic.get('subjectTagRevision', {}).get('priorTags', prior_meta.get('subjectTags', []))
        reviewed_meta = copy.deepcopy(prior_meta)
        # Reapply the complete current registry to the assessed tag order.
        # Starting with an earlier amendment would retain its derived umbrellas
        # before new additions or append a restored original tag in the wrong place.
        reviewed_meta['subjectTags'] = copy.deepcopy(prior_tags)
        apply_reviewed_subject_tags(reviewed_meta, slug, reader['SONG_LINES'], reader['SONG_SEQUENCE'], root=ROOT)
        # This operation changes public tags only, not a reviewed subtitle or text.
        reader['SONG_META']['subjectTags'] = reviewed_meta.get('subjectTags', [])
        if (prior_meta.get('subjectTags', []) != reader['SONG_META']['subjectTags']
                or 'subjectTagRevision' in semantic):
            record['semantic'] = profiles.reviewed_retag_semantic(
                ROOT, slug, reader, stored, prior_tags=prior_tags)
        media_hash = profiles.recording_sha256(ROOT, slug, reader)
        profiles.project_song_profile(queue_id, slug, reader, taxonomy, media_hash, record,
                                      required=True, qualification=policy, root=ROOT)
        updated_reviews['profiles'][queue_id] = record
        matches = list(re.finditer(r'window\.SONG_META\s*=\s*', source))
        if len(matches) != 1:
            raise ValueError(f'{slug}: retag requires one SONG_META assignment')
        start = matches[0].end()
        literal, end = json.JSONDecoder().raw_decode(source[start:])
        if literal != prior_meta:
            raise ValueError(f'{slug}: SONG_META literal differs from its executed reader')
        if reader['SONG_META'] != prior_meta:
            rendered = json.dumps(reader['SONG_META'], ensure_ascii=False, indent=2)
            prepared[source_path] = (source[:start] + rendered + source[start + end:]).encode('utf-8')
        pattern = r'^      <div class="song-meta">.*$'
        old = list(re.finditer(pattern, page, re.M))
        new = re.search(pattern, pipeline.page_html(reader['SONG_META'], slug), re.M)
        if len(old) != 1 or new is None:
            raise ValueError(f'{slug}: retag requires one existing song metadata line')
        changed_page = page[:old[0].start()] + new[0] + page[old[0].end():]
        if changed_page != page:
            prepared[page_path] = changed_page.encode('utf-8')
    if updated_reviews != reviews:
        prepared[ROOT / profiles.REVIEWS] = (json.dumps(updated_reviews, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    outputs = [ROOT / name for name in ('data/songs.js', profiles.PUBLIC, 'data/queue_numbers.json', 'sitemap.xml')]
    for path in outputs:
        snapshot(path)
    population = sorted((ROOT / 'songs').glob('*/data.js'))
    for path in population:
        snapshot(path)
    # Use the real complete-library publisher against a prepared snapshot. Its
    # failure must not leave amended readers paired with yesterday's catalogue.
    with tempfile.TemporaryDirectory(prefix='.retag-', dir=ROOT) as temporary:
        staged = Path(temporary)
        for path, value in snapshots.items():
            if value is None:
                continue
            target = staged / path.relative_to(ROOT)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(prepared.get(path, value))
        # Audio remains immutable input; avoid copying recordings into the
        # scratch publication while preserving the real media identity checks.
        for reader_path in population:
            for audio_path in reader_path.parent.glob('audio.*'):
                if audio_path.is_file():
                    (staged / audio_path.relative_to(ROOT)).symlink_to(audio_path.resolve())
        pipeline_root, queue_path = pipeline.ROOT, pipeline.QUEUE_NUMBERS_PATH
        try:
            pipeline.ROOT = staged
            pipeline.QUEUE_NUMBERS_PATH = staged / 'data/queue_numbers.json'
            pipeline.write_catalogue()
        finally:
            pipeline.ROOT, pipeline.QUEUE_NUMBERS_PATH = pipeline_root, queue_path
        for path in outputs:
            target = staged / path.relative_to(ROOT)
            value = target.read_bytes() if target.is_file() else None
            if value is not None and value != snapshots[path]:
                prepared[path] = value
    with boundary_transaction(ROOT / 'data'):
        if sorted((ROOT / 'songs').glob('*/data.js')) != population:
            raise ValueError('retag song population changed during preparation')
        for path, expected in snapshots.items():
            current = path.read_bytes() if path.is_file() else None
            if current != expected:
                raise ValueError(f'retag inputs changed during preparation: {path}')
        written = []
        try:
            for path, value in prepared.items():
                profiles.atomic_text(path, value.decode('utf-8'))
                written.append(path)
        except Exception:
            for path in reversed(written):
                # Never roll back over a concurrent external writer's bytes.
                if path.read_bytes() != prepared[path]:
                    raise RuntimeError(f'retag rollback blocked by concurrent edit: {path}')
                if snapshots[path] is None:
                    path.unlink()
                else:
                    profiles.atomic_text(path, snapshots[path].decode('utf-8'))
            raise
    if prepared:
        print('\n'.join(str(path.relative_to(ROOT)) for path in sorted(prepared)))
    else:
        print('reviewed tags and public pairing are current:', ', '.join(slugs))


def refresh_header(page, fresh_page):
    """Update generated credit and title fields without touching playback or body."""
    for pattern in (r'^      <div class="song-meta">.*$', r'^  <meta name="description".*$',
                    r'^  <meta property="og:description".*$', r'^  <meta property="og:title".*$',
                    r'^  <title>.*</title>$', r'^      <h1 class="song-title">.*</h1>$'):
        old, now = (re.search(pattern, text, re.M) for text in (page, fresh_page))
        if old and now:
            page = page[:old.start()] + now[0] + page[old.end():]
    return page


def credits():
    """Published readers only. Never rebuild from an unpublished song.txt draft."""
    import bhakti_pipeline as pipeline
    import bhakti_shuffle_profiles as profiles
    sources = {p.parent.name: p.read_text() for p in (ROOT / "songs").glob("*/data.js")}
    readers = profiles.parse_javascript_sources(sources)
    pages = {}
    for slug, reader in readers.items():
        path = ROOT / "songs" / slug / "index.html"
        page = path.read_text()
        fresh = pipeline.page_html(reader["SONG_META"], slug)
        updated = refresh_header(page, fresh)
        if updated != page:
            pages[path] = updated
    # The publisher validates all existing semantic and recording identities.
    pipeline.write_catalogue()
    for path, page in pages.items():
        profiles.atomic_text(path, page)
    print(f"Refreshed {len(pages)} headers across {len(readers)} songs")


def release_companions(root):
    """Flag manual editorial changes without staging unrelated work in a shared registry."""
    names = ["translation-repair-reviews.json", "translation-repair-reviews-*.json", "subject-tag-review.json",
             "shuffle-profile-policy.json", "song-language-revisions.json", "contextual_senses.tsv",
             "spoken-passages.json", "editorial_baselines.json", "song_tag_overrides.json",
             "song_language_overrides.json"]
    status = subprocess.check_output(
        ["git", "status", "--porcelain=v1", "-z", "--no-renames", "--",
         *("data/" + name for name in names)], cwd=root)
    return [os.fsdecode(row[3:]) for row in status.split(b"\0") if row]


def release_paths(root, slugs=None):
    """List changed release files. Only a clean hosted intake selects all readers."""
    from build_shuffle_editions import ARCHIVES, MANIFEST, REGISTRY
    shared = {"data/media.json", "data/playback-levels.json", "data/songs.js",
              "data/queue_numbers.json", "data/shuffle-profiles.js", "data/shuffle-profile-reviews.json",
              "sitemap.xml", MANIFEST, REGISTRY}
    status = subprocess.check_output(
        ["git", "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all",
         "--", *sorted(shared), ARCHIVES, "songs"], cwd=root)
    paths = []
    for row in status.split(b"\0"):
        if not row:
            continue
        path = os.fsdecode(row[3:])
        reader = re.fullmatch(r"songs/([a-z0-9][a-z0-9-]*)/(?:data\.js|index\.html)", path)
        if re.fullmatch(rf"{re.escape(ARCHIVES)}/[1-9][0-9]*\.js", path):
            if row[:2] not in (b"??", b"A "):
                raise ValueError(f"Cannot change a published shuffle archive: {path}")
        elif path not in shared and not (reader and (slugs is None or reader[1] in slugs)):
            continue
        if not (root / path).is_file() or (root / path).is_symlink():
            raise ValueError(f"Expected a regular release file: {path}")
        paths.append(path)
    return paths


def upload_listeners(fresh):
    if fresh:
        if not shutil.which("mp3rgain"):
            fail("release needs mp3rgain on PATH: cargo install mp3rgain --version 3.20.0 --locked")
        # Store only the listener bytes for each required format. Existing
        # readers keep their stable URLs, including legacy media releases.
        command = [sys.executable, "scripts/publish_media_release.py", "--tag", "media-v2"]
        subprocess.run(command + [x for s in fresh for x in ("--song", s)], cwd=ROOT, check=True)


def hosted_media():
    """After generation on a clean runner, publish only newly added recordings."""
    import rebuild_public_readers as readers

    paths = [path for path in release_paths(ROOT) if path.startswith("songs/")]
    if not paths:
        return
    tracked = subprocess.check_output(["git", "ls-files", "-z", "--", "songs"], cwd=ROOT)
    existing = {Path(os.fsdecode(name)).parts[1] for name in tracked.split(b"\0") if name}
    slugs = sorted({Path(path).parts[1] for path in paths})
    if existing.intersection(slugs) or any(f"songs/{slug}/data.js" not in paths for slug in slugs):
        fail("Hosted intake requires new readers and cannot replace an existing song")
    upload_listeners(slugs)
    for slug in slugs:
        readers.rebuild(ROOT / "songs" / slug)
    readers.pipeline.write_catalogue()


def unresolved_languages(slug, reader, editions):
    languages = reader["SONG_META"].get("languages", [])
    sections = {}
    for event in reader["SONG_SEQUENCE"]:
        sections.setdefault(event["ref"], set()).add(event.get("section"))
    for lines in editions:
        for ref, line in lines.items():
            # Some legacy instrumental rows display wordless vocalization.
            if sections.get(ref) == {"instrumental"} and not line.get("source") and not line.get("sourceWords"):
                continue
            if line.get("words") and not line_language(line, languages):
                yield f"{slug}/{ref}: confirm the line language before release"


def preflight_reviews(slugs):
    """Check the actual release inputs, including local commits, before sending audio."""
    import passage_review
    from bhakti_shuffle_profiles import parse_javascript_sources

    def git(*args):
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)

    base = git("merge-base", "HEAD", "refs/remotes/origin/main").stdout.strip()
    problems = []
    try:
        verify_owner_locks(base)
    except (RuntimeError, KeyError, ValueError, OSError) as error:
        fail(str(error))
    if base:
        # A push includes prior commits. Never substitute the working tree
        # for an omitted committed reader with an unreviewed translation.
        outgoing = git("diff", "--name-only", "--no-renames", "--diff-filter=AM", base, "HEAD",
                       "--", "songs/*/data.js")
        if outgoing.returncode:
            fail("cannot inspect committed song changes")
        for path in outgoing.stdout.splitlines():
            slug = Path(path).parent.name
            if slug in slugs:
                continue
            try:
                committed = git("show", f"HEAD:{path}")
                previous = git("show", f"{base}:{path}")
                reader = parse_javascript_sources({slug: committed.stdout})[slug]
                if previous.returncode == 0:
                    old = parse_javascript_sources({slug: previous.stdout})[slug]
                    if passage_review.reader_hash(reader) == passage_review.reader_hash(old):
                        continue
                editions = reviewed_editions(slug, reader["SONG_META"], reader["SONG_LINES"])
                problems.extend(unresolved_languages(slug, reader, editions))
                problems.extend(passage_review.check(slug, reader, WORK, required=True))
            except (ValueError, OSError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
                problems.append(f"{slug}: cannot check committed text: {error}")
    for slug in slugs:
        if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", slug):
            fail(f"invalid song slug: {slug}")
        path = f"songs/{slug}/data.js"
        published = git("cat-file", "-e", f"HEAD:{path}").returncode == 0
        draft = not published and (WORK / slug / "song.txt").is_file()
        try:
            if draft:
                meta, lines, _ = parse(slug)
                if "," in meta.get("languages", ""):
                    for ref, line in lines.items():
                        if line["tokens"] and not line["lang"]:
                            problems.append(f"{slug}/{ref}: specify lang= in a multilingual draft")
            reader = passage_review.load_reader(slug, ROOT, draft=draft)
            editions = reviewed_editions(slug, reader["SONG_META"], reader["SONG_LINES"])
            if draft and (ROOT / path).is_file():
                existing = passage_review.load_reader(slug, ROOT)
                if passage_review.reader_hash(existing) != passage_review.reader_hash(reader):
                    problems.append(f"{slug}: generated reader differs from draft. Reconcile edits and rebuild.")
            previous = git("show", f"{base}:{path}") if base else None
            changed = True
            if previous and previous.returncode == 0:
                old = parse_javascript_sources({slug: previous.stdout})[slug]
                changed = passage_review.reader_hash(reader) != passage_review.reader_hash(old)
            if changed and not draft:
                problems.extend(unresolved_languages(slug, reader, editions))
            problems.extend(passage_review.check(slug, reader, WORK, required=changed or draft))
        except (ValueError, OSError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
            problems.append(f"{slug}: cannot check text: {error}")
    if problems:
        fail("\n".join(problems) + "\nUse song.py review SLUG [--draft] --template to begin.")


def release(slugs):
    preflight_reviews(slugs)
    import bhakti_pipeline as pipeline
    known = json.loads((ROOT / "data" / "media.json").read_text())["songs"]
    fresh = [s for s in slugs if s not in known]
    upload_listeners(fresh)
    for slug in slugs:
        published = subprocess.run(["git", "cat-file", "-e", f"HEAD:songs/{slug}/data.js"],
                                   cwd=ROOT, capture_output=True).returncode == 0
        # A published reader may have been corrected since its song.txt was written.
        if not published and (WORK / slug / "song.txt").is_file():
            build(slug)
        else:  # published or edited by hand: refresh generated metadata and listener sources
            folder = ROOT / "songs" / slug
            page, fresh_page = (folder / "index.html").read_text(), pipeline.page_html(pipeline.load_song_meta(folder), slug)
            page = refresh_header(page, fresh_page)
            audio_pattern = r'<audio\b(?=[^>]*\bid=[\"\']songAudio[\"\'])[^>]*>(.*?)</audio\s*>'
            old, now = (re.search(audio_pattern, text, re.S | re.I) for text in (page, fresh_page))
            if old and now:
                source_pattern = r'<source\b[^>]*>'
                sources = ''.join(re.findall(source_pattern, now[1], re.I))
                children = old[1]
                previous = list(re.finditer(source_pattern, children, re.I))
                # Preserve audio attributes, fallback content and other children.
                # Only source elements follow the current generated URL/type order.
                for index, element in reversed(list(enumerate(previous))):
                    children = children[:element.start()] + (sources if index == 0 else '') + children[element.end():]
                if not previous:
                    children = sources + children
                page = page[:old.start(1)] + children + page[old.end(1):]
            (folder / "index.html").write_text(page)
    if len(slugs) > 1:
        assess_ahead(slugs)
    for slug in slugs:
        assess(slug)
    pipeline.write_catalogue()
    # Publication mechanics do not establish or renew a translation review.
    # Keep its reviewed hash intact so changed text remains visibly unreviewed.
    check()
    preflight_reviews(slugs)
    if (ROOT / ".git").exists():
        import shlex
        files = shlex.join(release_paths(ROOT, slugs))
        companions = release_companions(ROOT)
        if companions:
            print("Review editorial records and include only the changes for these readers:",
                  shlex.join(companions))
            print("Review release files:", files)
        elif files:
            print(f"\nReview before publishing:\n  git add -- {files}\n  git diff --cached"
                  f"\n  git commit -- {files} && git push origin HEAD:main")
        else:
            print("No release files changed.")


def check_commands():
    """The assembled tree is a prerequisite. Each subsequent argv runs without a shell."""
    import shlex
    scripts = sorted(str(path.relative_to(ROOT)) for path in (ROOT / "scripts").glob("*.py"))
    commands = [("python3", "scripts/assemble_public_site.py"),
                ("python3", "-m", "py_compile", *scripts)]
    for line in (ROOT / "scripts/release-checks.txt").read_text().splitlines():
        arguments = shlex.split(line, comments=True)
        if arguments:
            commands.append(tuple(arguments))
    return commands


def check():
    import shlex
    if not (ROOT / "node_modules").is_dir():
        subprocess.run(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], cwd=ROOT, check=True)
    commands = check_commands()
    def run(arguments):
        try:
            return subprocess.run(arguments, cwd=ROOT, capture_output=True, text=True,
                                  stdin=subprocess.DEVNULL, timeout=900)
        except (OSError, subprocess.TimeoutExpired) as error:
            return subprocess.CompletedProcess(arguments, 1, "", str(error))
    # The first command assembles the site that later ones read. Speed measurements need a quiet
    # machine, so they follow the rest one at a time. The others are independent.
    timed = [c for c in commands[1:] if re.search("performance|scaling", " ".join(c))]
    results = {commands[0]: run(commands[0])}
    if results[commands[0]].returncode:
        fail("assembly failed\n" + results[commands[0]].stdout + results[commands[0]].stderr)
    others = [c for c in commands[1:] if c not in timed]
    with ThreadPoolExecutor(4) as pool:
        results.update(zip(others, pool.map(run, others)))
    results.update((c, run(c)) for c in timed)
    failed = []
    for arguments in commands:
        if results[arguments].returncode:
            command = shlex.join(arguments)[:200]
            failed.append(command)
            output = results[arguments].stdout + results[arguments].stderr
            print("FAIL", command, "\n", output[:4000], output[4000:][-4000:])
    if failed:
        fail(f"{len(failed)} checks failed")
    print(f"{len(commands)} checks passed")


def main(arguments):
    one = {"align": align, "build": build, "assess": assess, "prepare-language": prepare_language}
    if arguments[:1] == ["todo"]:
        todo()
    elif arguments == ["hosted-media"]:
        hosted_media()
    elif arguments == ["credits"]:
        credits()
    elif arguments[:1] == ["check"]:
        check()
    elif arguments[:1] == ["new"] and len(arguments) == 3:
        new(*arguments[1:])
    elif arguments[:1] == ["draft"] and len(arguments) > 1:
        draft(arguments[1:])
    elif arguments[:1] == ["meaning"] and len(arguments) > 1:
        meaning(arguments[1:])
    elif arguments[:1] == ["screen"]:
        import translation_screen
        translation_screen.run(arguments[1:], ROOT)
    elif arguments[:1] == ["english"] and len(arguments) > 1:
        english(arguments[1:])
    elif arguments[:1] == ["amend"]:
        import translation_amendment
        translation_amendment.main(arguments[1:])
    elif arguments[:1] == ["review"]:
        review(arguments[1:])
    elif arguments[:1] == ["release"] and len(arguments) > 1:
        release(arguments[1:])
    elif arguments[:1] == ["retag"] and len(arguments) > 1:
        retag(arguments[1:])
    elif arguments[:1] == ["assess-ahead"] and len(arguments) == 2:  # release runs this itself
        _assess(arguments[1], prepare=False, store=False)
    elif len(arguments) == 2 and arguments[0] in one:
        one[arguments[0]](arguments[1])
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
