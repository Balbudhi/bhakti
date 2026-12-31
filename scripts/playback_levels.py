"""Constant, peak-bounded playback gain. Work only on isolated copies."""
from __future__ import annotations

import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
from concurrent.futures import ThreadPoolExecutor


def quantum(ext: str) -> float:
    if ext == '.webm':
        return 1 / 256
    if ext in ('.m4a', '.mp3'):
        return 5 * math.log10(2)
    raise ValueError(f'Unsupported gain format: {ext}')


def steps(ext: str, lufs: float, peak: float) -> int:
    """Nearest representable gain, biased down only to protect true peaks."""
    if not (math.isfinite(lufs) and math.isfinite(peak) and lufs > -70):
        raise ValueError('Missing or gated-out programme')
    unit = quantum(ext)
    return min(round((-19 - lufs) / unit), math.floor((-1.1 - peak) / unit))


def measure(path: Path) -> tuple[float, float]:
    """Integrated LUFS and dBTP, measured over the entire listener stream."""
    result = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-nostats', '-xerror',
        '-i', path, '-map', '0:a:0', '-af', 'ebur128=peak=true:framelog=verbose:dualmono=true',
        '-f', 'null', '-'], check=True, text=True, stderr=subprocess.PIPE)
    summary = result.stderr.rsplit('Summary:', 1)[-1]
    return (float(re.search(r'I:\s+([-\d.]+) LUFS', summary)[1]),
            float(re.search(r'Peak:\s+([-\d.]+) dBFS', summary)[1]))


def adjust(src: Path, dest: Path, units: int) -> None:
    """Preserve packets and container timing. Only change coded gain fields."""
    if src.suffix != dest.suffix or dest.exists():
        raise ValueError('Need a new file of the same format')
    quantum(src.suffix)
    shutil.copyfile(src, dest)
    if src.suffix == '.webm':
        # Stereo Opus CodecPrivate (63 A2, length 19). Avoid remuxing, which
        # can change pre-skip, end padding, timestamps and seek indexes.
        with dest.open('r+b') as stream:
            header = stream.read(65536)
            marker = b'\x63\xa2\x93OpusHead\x01\x02'
            if header.count(marker) != 1 or header.count(b'OpusHead') != 1:
                raise ValueError('Expected one stereo Opus header')
            offset = header.index(marker) + 3 + 16
            gain = struct.unpack_from('<h', header, offset)[0]
            stream.seek(offset)
            stream.write(struct.pack('<h', gain + units))
    else:
        subprocess.run(['mp3rgain', '-q', '-s', 's', '-g', str(units), dest],
                       check=True, stdout=subprocess.DEVNULL)


def verify_gain(src: Path, dest: Path, db: float) -> None:
    """Null-test every decoded sample against a scaled original, including tails."""
    import numpy as np

    def decode(path):
        return subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'fatal', '-xerror', '-i', path,
            '-map', '0:a:0', '-f', 'f32le', '-'], stdout=subprocess.PIPE)

    scale = 10 ** (db / 20)
    count = 0
    with decode(src) as original, decode(dest) as result:
        while True:
            left = original.stdout.read(1024 * 1024)
            right = result.stdout.read(1024 * 1024)
            if len(left) != len(right):
                raise ValueError('Decoded length changed')
            if not left:
                break
            count += len(left)
            error = np.frombuffer(left, '<f4') * scale - np.frombuffer(right, '<f4')
            peak = np.max(np.abs(error))
            if not peak < 0.00001:
                raise ValueError(f'Unexpected decoded gain or timing: residual {peak}')
        if not count or original.wait() or result.wait():
            raise ValueError('Incomplete decode')


MANIFEST = 'data/playback-levels.json'
TAG = 'playback-v1'


def pending_uploads(files: list[Path], assets: dict[str, str]) -> list[Path]:
    """A same-name asset is reusable only when GitHub confirms its digest."""
    pending = []
    for path in files:
        if path.name not in assets:
            pending.append(path)
        elif assets[path.name] != 'sha256:' + path.stem:
            raise ValueError(f'Playback asset conflict: {path.name}')
    return pending


def prepare_copies(originals: dict[str, Path], previous: dict, staging: Path) -> tuple[dict, list[Path]]:
    """Prepare and verify gain changes without publishing any audio."""
    def prepare(item):
        digest, src = item
        loudness, peak = measure(src)
        units = steps(src.suffix, loudness, peak)
        row = {'lufs': loudness, 'peak': peak, 'steps': units}
        if not units:
            return digest, row, None
        dest = staging / (f'matched-{digest}' + src.suffix)
        adjust(src, dest, units)
        verify_gain(src, dest, units * quantum(src.suffix))
        with dest.open('rb') as stream:
            row['sha256'] = hashlib.file_digest(stream, 'sha256').hexdigest()
        return digest, row, dest.rename(staging / (row['sha256'] + src.suffix))

    records = previous.copy()
    # ffmpeg does the work, so threads are enough. Results keep the input order.
    with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        done = list(pool.map(prepare, [item for item in originals.items() if item[0] not in previous]))
    records.update((digest, row) for digest, row, _ in done)
    return records, [path for _, _, path in done if path]


def publish_copies(repository: str, originals: dict[str, Path], previous: dict,
                   staging: Path) -> dict:
    """Extend the hash-indexed ledger under the publisher's media lock."""
    records, copies = prepare_copies(originals, previous, staging)

    def missing():
        response = subprocess.check_output(['gh', 'release', 'view', TAG, '--repo', repository,
                                            '--json', 'assets'])
        return pending_uploads(copies, {a['name']: a['digest'] for a in json.loads(response)['assets']})

    pending = missing() if copies else []
    if pending:
        subprocess.run(['gh', 'release', 'upload', TAG, '--repo', repository, *pending], check=True)
        if missing():
            raise RuntimeError('Incomplete playback upload')
    return records


def listener_sources(sources: list[dict]) -> list[dict]:
    """Old local MP3 imports also carried a derivative AAC. Opus retains native AAC."""
    if [(s['type'], Path(s['src']).suffix) for s in sources] == [
            ('audio/mpeg', '.mp3'), ('audio/mp4', '.m4a')]:
        return sources[:1]
    return sources


def master_digest(entry: dict, records: dict) -> str:
    """Link a directly hosted gain-adjusted file to its verified original recording."""
    digest = entry['sha256']
    if 'masterSha256' not in entry:
        return digest
    master = entry['masterSha256']
    row = records.get(master, {})
    if (not re.fullmatch('[a-f0-9]{64}', master) or not re.fullmatch('[a-f0-9]{64}', digest)
            or master == digest or not row.get('steps') or row.get('sha256') != digest
            or Path(entry['src']).stem != digest or '/releases/download/media-v2/' not in entry['src']):
        raise ValueError('Unverified listener master')
    return master


def apply_to_site(site: Path, media: dict, records: dict) -> None:
    """Resolve both native player paths in the validated copy before SRI hashing."""
    base = f"https://github.com/{media['repository']}/releases/download/{TAG}/"
    catalogue = site / 'data/songs.js'
    text = catalogue.read_text()
    start = text.index('[')
    songs, end = json.JSONDecoder().raw_decode(text, start)
    for song in songs:
        slug = song['slug']
        page = site / 'songs' / slug / 'index.html'
        html = page.read_text()
        active = listener_sources(song['audioSources'])
        for source, original in zip(song['audioSources'], media['songs'][slug], strict=True):
            digest = original['sha256']
            if (source['src'] != original['src'] or source['type'] != original['type']
                    or source.get('sha256', digest) != digest):
                raise ValueError(f'{slug}: stale audio source')
            ext = Path(original['src']).suffix
            master = master_digest(original, records)
            row = records.get(master)
            if not row or row['steps'] != steps(ext, row['lufs'], row['peak']):
                raise ValueError(f'{slug}: missing or stale playback gain for {digest}')
            if source not in active:
                fallback = f'<source src="{source["src"]}" type="{source["type"]}">'
                if html.count(fallback) != 1:
                    raise ValueError(f'{slug}: ambiguous compatibility source')
                html = html.replace(fallback, '')
                continue
            if not row['steps'] or master != digest:
                continue
            matched = row.get('sha256', '')
            if not re.fullmatch('[a-f0-9]{64}', matched) or matched == digest:
                raise ValueError(f'{slug}: invalid playback digest')
            url = base + matched + ext
            old = f'<source src="{source["src"]}"'
            if html.count(old) != 1:
                raise ValueError(f'{slug}: expected one matching source in reader')
            html = html.replace(old, f'<source src="{url}"')
            source['src'] = url
            if 'sha256' in source:
                source['sha256'] = matched
        if len(active) != len(song['audioSources']):
            song['audioSources'] = active
            reader = page.with_name('data.js')
            payload = reader.read_text()
            offset = payload.index('[', payload.index('"audioSources"'))
            local, stop = json.JSONDecoder().raw_decode(payload, offset)
            if [s['src'] for s in local] != [s['src'] for s in media['songs'][slug]]:
                raise ValueError(f'{slug}: mismatched reader sources')
            reader.write_text(payload[:offset] + json.dumps(active, indent=2) + payload[stop:])
        page.write_text(html)
    compact = json.dumps(songs, separators=(',', ':'), ensure_ascii=False, allow_nan=False)
    catalogue.write_text(text[:start] + compact + text[end:])
