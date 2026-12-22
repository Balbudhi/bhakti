#!/usr/bin/env python3
"""Find implausibly brief lyric cues for review, without changing any reader.

Estimate vowel nuclei in the performed Roman text, including immediate repeats.
Compare with the reader's own pace and with other performances of the same line.
A flag is a listening or alignment lead. Duets, pickups, improvised syllables and
overlapping responses can legitimately put two onsets very close together.
"""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path
import re
from statistics import median
import unicodedata

from bhakti_shuffle_profiles import load_catalogue, parse_javascript_sources


ROOT = Path(__file__).resolve().parents[1]


def syllables(roman):
    text = unicodedata.normalize("NFC", roman.casefold())
    return len(re.findall(r"ai|au|[aāăãeēĕẽiīĩoōŏõuūũṛṝḷḹ]", text))


def screen(reader):
    """Return zero-based review candidates in order. All interval values are seconds."""
    seq = reader["SONG_SEQUENCE"]
    times = reader["SONG_TIMINGS"]
    if len(seq) != len(times):
        raise ValueError("sequence and timing lengths differ")
    by_ref = defaultdict(list)
    rows = []
    for index, (entry, cue) in enumerate(zip(seq, times)):
        start, end = cue["start"], cue["end"]
        duration = end - start
        if not math.isfinite(duration) or start < 0 or duration <= 0:
            raise ValueError(f"invalid cue {index}")
        if entry["section"] == "instrumental":
            continue
        ref, repeats = entry["ref"], entry["repeats"]
        text = reader["SONG_LINES"][ref]["roman"]
        units = syllables(text) * repeats
        if not units:
            continue
        by_ref[ref].append(duration / repeats)
        rows.append((index, ref, repeats, text, duration, units, units / duration))

    if not rows:
        return []
    typical = max(1, median(row[-1] for row in rows))
    flags = []
    for index, ref, repeats, text, duration, units, speed in rows:
        reasons = []
        # Screen unusually short intervals even in uniformly fast recitations.
        if duration < .25 or speed >= 10:
            reasons.append("very short interval")
        if speed >= 5 and speed >= 2.5 * typical:
            reasons.append("faster than local pace")
        returns = by_ref[ref]
        if len(returns) >= 3 and speed >= 4 and duration / repeats < median(returns) / 3:
            reasons.append("shorter than other returns")
        # A displaced boundary can give the following line all the missing time.
        if index + 1 < len(seq) and seq[index + 1]["section"] != "instrumental":
            following = times[index + 1]
            next_seconds = (following["end"] - following["start"]) / seq[index + 1]["repeats"]
            if units >= 4 and duration <= 1.5 and speed >= 4 and next_seconds >= 6 * duration:
                reasons.append("short line before long line")
        if reasons:
            flags.append(dict(index=index, ref=ref, start=times[index]["start"],
                              seconds=round(duration, 3), repeats=repeats, roman=text,
                              estimated_syllables=units, rate=round(speed, 2), reasons=reasons))
    return flags


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slugs", nargs="*", help="published readers, defaults to the full catalogue")
    args = parser.parse_args()
    published = [row["slug"] for row in load_catalogue(ROOT)["BHAKTI_SONGS"]]
    names = list(dict.fromkeys(args.slugs or published))
    unknown = set(names) - set(published)
    if unknown:
        parser.error("Unknown song: " + ", ".join(sorted(unknown)))
    findings = {}
    entries = 0
    for offset in range(0, len(names), 50):
        sources = {s: (ROOT / "songs" / s / "data.js").read_text(encoding="utf-8")
                   for s in names[offset:offset+50]}
        for slug, reader in parse_javascript_sources(sources).items():
            entries += len(reader["SONG_SEQUENCE"])
            flags = screen(reader)
            if flags:
                findings[slug] = flags
    print(json.dumps(dict(songs=len(names), entries=entries, flagged_songs=len(findings),
                          flagged_cues=sum(map(len, findings.values())), review=findings),
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
