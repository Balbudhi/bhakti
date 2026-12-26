"""Screen active Bhakti audio locally. Print one JSON record per format, preserve originals.

Select all active readers or named songs. --paths maps SHA-256 to local files.
Accept the registered master or playback bytes. Hash before cache lookup. A missing,
changed, undecodable or unsupported input leaves a visible error and nonzero exit.
One native-rate pass computes whole-track balance, fold-down loss, persistent
one-sided/phase warnings and DC, retaining a sparse copy of the loudest sustained
minute for the peak screen. A second pass screens 50/60 Hz lines.
Optional --repair-dir writes private review copies only, never a publication.
"""
import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import bhakti_peak_screen
import bhakti_hum

ROOT = Path(__file__).resolve().parents[1]


def seconds(chunks, rate):
    pending = np.empty((0, 2), dtype='<f4')
    for block in chunks:
        if block.ndim != 2 or block.shape[1] != 2 or not np.isfinite(block).all():
            raise ValueError('Invalid stereo PCM')
        if len(pending):
            block = np.concatenate((pending, block))
        end = len(block) // rate * rate
        yield from block[:end].reshape(-1, rate, 2)
        pending = block[end:].copy()
    if len(pending):
        yield pending


def summarize(stats):
    # Each column holds one second's mean powers, cross product and sample count.
    left, right, cross, count = np.asarray(stats).T
    strength = np.maximum(left, right)
    active = strength > max(1e-8, strength.max() * 1e-4)
    if not active.any():
        return {'flags': ['silent']}
    left, right, cross, count = (x[active] for x in (left, right, cross, count))
    ratio = 10 * np.log10((left + 1e-20) / (right + 1e-20))
    rho = cross / np.sqrt(left * right + 1e-30)
    lo, mid, hi = np.percentile(ratio, [5, 50, 95])
    mean = float(10 * np.log10(((left * count).sum() + 1e-20) /
                                ((right * count).sum() + 1e-20)))
    folded = .5 + (cross * count).sum() / ((left + right) * count).sum()
    mono_db = 10 * math.log10(max(1e-12, folded))
    bad = abs(ratio) > 35
    inverse = rho < -.75
    flags = []
    if bad.mean() > .95:
        flags.append('one-sided')
    elif bad.sum() >= 3:
        flags.append('channel-loss')
    elif (len(count) >= 8 and abs(mid) >= 2 and hi - lo <= 1.5 and
          np.median(rho) > .97 and np.percentile(rho, 5) > .90):
        flags.append('steady-offset')
    elif abs(mean) >= 1.5 or abs(mid) >= 1.5:
        flags.append('balance')
    if mono_db < -8 or np.median(rho) < -.75 or inverse.sum() >= 3:
        flags.append('phase')
    first = np.flatnonzero(active)[bad | inverse]
    return dict(flags=flags, balanceDb=mean, medianDb=float(mid), spreadDb=float(hi-lo),
                medianCorrelation=float(np.median(rho)), monoChangeDb=mono_db,
                extremeSeconds=int(bad.sum()), negativeSeconds=int(inverse.sum()),
                firstExtreme=int(first[0]) if len(first) else None)


def analyze(chunks, rate):
    """Retain only summary scalars and two sparse minutes, even for long recordings."""
    rng = np.random.default_rng(0)
    stats, recent, best = [], deque(maxlen=60), ()
    total = np.zeros(2)
    loudest, start, frames = -1, 0, 0
    for i, x in enumerate(seconds(chunks, rate)):
        frames += len(x)
        total += x.sum(axis=0, dtype=float)
        l, r = x.T
        power = [(u * v).mean(dtype=float) for u, v in [(l, l), (r, r), (l, r)]]
        stats.append((*power, len(x)))
        if len(x) < rate and len(recent) == 60:
            continue
        # Vary the sampled phase so a periodic note cannot hide all its peaks.
        blocks = x[:len(x)//96*96].reshape(-1, 12, 8, 2)
        phase = rng.integers(12, size=len(blocks))
        sparse = blocks[np.arange(len(blocks)), phase].reshape(-1, 2)
        recent.append((math.sqrt(power[0] + power[1]), sparse))
        score = sum(p for p, _ in recent)
        if len(recent) < 60 or i == 59 or score > loudest:
            loudest, best, start = score, tuple(recent), i + 1 - len(recent)
    if frames < 96:
        raise ValueError('Too few decoded frames')
    result = summarize(stats)
    dc = total / frames
    if np.max(np.abs(dc)) > .005:
        result['flags'].append('dc')
    sample = np.concatenate([v for _, v in best])
    peaks = bhakti_peak_screen.inspect_window(sample)
    if peaks['flag'] in ('left', 'right', 'both') or peaks['joint_density']:
        result['flags'].append('peaks')
    result.update(seconds=frames / rate, dc=dc.tolist(), peakStart=start, peaks=peaks)
    return result


def playback(level, suffix):
    step = 1/256 if suffix == '.webm' else 5 * math.log10(2)
    return {k: round(level[k] + level['steps'] * step, 4) for k in ('lufs', 'peak')}


def decode(path):
    info = subprocess.check_output(
        ['ffprobe', '-v', 'error', '-select_streams', 'a:0', '-show_entries',
         'stream=channels,sample_rate', '-of', 'json', str(path)])
    stream, = json.loads(info)['streams']
    rate = int(stream['sample_rate'])
    if stream['channels'] not in (1, 2) or not 8000 <= rate <= 192000:
        raise ValueError('Unsupported audio layout or rate')
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-threads', '1',
           '-filter_threads', '1', '-i', str(path), '-map', '0:a:0', '-vn',
           '-ac', '2', '-f', 'f32le', '-']
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        chunks = (np.frombuffer(b, '<f4').reshape(-1, 2)
                  for b in iter(lambda: proc.stdout.read(rate * 8 * 5), b''))
        result = analyze(chunks, rate)
        if proc.wait():
            raise ValueError('Decode failed')
    result.update(sampleRate=rate, channels=stream['channels'])
    return result


def sha256(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def locate(default, index, master, listener):
    for digest in (master, listener):
        if digest in index:
            path = Path(index[digest]).expanduser()
            if path.is_file():
                return path, digest
    digest = sha256(default)
    if digest not in (master, listener):
        raise ValueError('No registered audio at the local song path')
    return default, digest


def measure(path, expected, cache):
    """Check the selected file even on a cache hit. Never reuse per-slug data."""
    path = path.resolve(strict=True)
    before = path.stat()
    if sha256(path) != expected:
        raise ValueError('Recording hash mismatch')
    name = cache / (expected + '.json')
    if name.is_file():
        try:
            data = json.loads(name.read_text())
            if data['sha256'] == expected and isinstance(data['result']['flags'], list):
                return data['result']
        except (KeyError, ValueError, TypeError):
            pass
    result = decode(path)
    result['hum'] = bhakti_hum.analyze_hum(path)
    after = path.stat()
    if (before.st_ino, before.st_mtime_ns, before.st_size) != (
            after.st_ino, after.st_mtime_ns, after.st_size):
        raise ValueError('Recording changed during analysis')
    payload = json.dumps(dict(sha256=expected, result=result), allow_nan=False)
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=cache, delete=False) as f:
        f.write(payload)
    os.replace(f.name, name)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--paths', type=Path, help='Private JSON object mapping SHA-256 to file path')
    parser.add_argument('--song', action='append', help='Select a slug, repeatable')
    parser.add_argument('--workers', type=int, choices=range(1, 9), default=3)
    parser.add_argument('--cache', type=Path, default=ROOT / '.transcription/listener-audio')
    parser.add_argument('--repair-dir', type=Path, help='Save private candidates outside the site')
    args = parser.parse_args()
    if args.repair_dir:
        from prepare_audio_repairs import prepare
        if args.repair_dir.resolve().is_relative_to(ROOT):
            parser.error('Choose a private directory outside the site')
    index = json.loads(args.paths.read_text()) if args.paths else {}
    if not isinstance(index, dict):
        parser.error('--paths requires a JSON object')
    media = json.loads((ROOT / 'data/media.json').read_text())['songs']
    levels = json.loads((ROOT / 'data/playback-levels.json').read_text())
    active = {p.parent.name for p in (ROOT / 'songs').glob('*/data.js')}
    selected = set(args.song or active)
    if not selected or selected - active or any(not media.get(s) for s in selected):
        parser.error('Expected current readers with registered media')
    version = hashlib.sha256()
    for module in (__file__, bhakti_peak_screen.__file__, bhakti_hum.__file__):
        version.update(Path(module).read_bytes())
    version.update(subprocess.check_output(['ffmpeg', '-version']))
    version.update(np.__version__.encode())
    cache = args.cache / version.hexdigest()

    def check(item):
        slug, row = item
        suffix = Path(row['src']).suffix
        master = row.get('masterSha256', row['sha256'])
        result = dict(slug=slug, format=suffix, master=master, source=row['sha256'])
        try:
            listener = levels[master].get('sha256', master)
            if row['sha256'] not in (master, listener):
                raise ValueError('Playback ledger and manifest disagree')
            default = ROOT / 'songs' / slug / ('audio' + suffix)
            path, digest = locate(default, index, master, listener)
            result['listener'] = listener
            result['measured'] = digest
            result['playback'] = playback(levels[master], suffix)
            result.update(measure(path, digest, cache))
            if args.repair_dir:
                result['candidate'] = prepare(path, result, args.repair_dir)
        except (ValueError, OSError, subprocess.SubprocessError, KeyError, TypeError) as error:
            result['error'] = str(error)
        return result

    tasks = [(slug, row) for slug in sorted(selected) for row in media[slug]]
    failed = False
    with ThreadPoolExecutor(args.workers) as pool:
        for row in pool.map(check, tasks):
            print(json.dumps(row, allow_nan=False), flush=True)
            failed |= 'error' in row
    return int(failed)


if __name__ == '__main__':
    raise SystemExit(main())
