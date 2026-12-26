"""Create private listening copies from hash-verified audit_listener_audio results.

The three specific transforms are suggestions for review. Keep the original,
the registered media and the public player untouched. Never infer a general
clipping repair from density, invent a missing channel or fold down to mono.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave

import numpy as np

from bhakti_hum import reduce_hum


def choose(row):
    """Select one isolated fault, subject to further bass verification."""
    if (row['channels'] != 2 or row['seconds'] < 40 or 'silent' in row['flags']
            or row['negativeSeconds']
            or row['hum']['flag'] in ('review', 'insufficient')):
        return None
    if row['hum']['flag'] == 'stable':
        return 'hum' if not row['flags'] and row['hum']['frequency'] in (50, 60) else None
    if row['hum']['flag'] != 'none' or not row['flags']:
        return None
    mid, mean = row['medianDb'], row['balanceDb']
    if (row['flags'] == ['steady-offset'] and not row['extremeSeconds']
            and abs(mid - mean) <= .5 and 2 <= abs(mid) <= 8):
        return 'gain'
    if (row['flags'] == ['channel-loss'] and 15 <= abs(mean) <= 30
            and abs(mid - mean) <= 3 and row['extremeSeconds'] <= row['seconds'] * .1):
        return 'center'
    return None


def separate_bass(x, rate, quiet):
    """Require sustained separate bass and a consistently one-sided upper band."""
    total = np.zeros(2)
    low = np.zeros(2)
    ratios = []
    shared = 0.
    taper = np.hanning(rate)[:, None]
    for i in range(0, len(x) - rate + 1, rate):
        spectrum = np.fft.rfft(x[i:i+rate]*taper, axis=0)
        power = np.abs(spectrum)**2
        total += power.sum(axis=0)
        bass = power[:300].sum(axis=0)
        low += bass
        cross = (spectrum[:300, 0]*spectrum[:300, 1].conj()).sum()
        shared += abs(cross)
        # Mixing half the louder channel adds this cross term to bass power.
        # Reject even a brief loss greater than 3 dB in an active second.
        reference = bass[quiet] + .25*bass[1-quiet]
        if reference > 1e-9 * rate**2 and cross.real < -.498 * reference:
            return False
        upper = power[300:].sum(axis=0)
        if upper[1-quiet] > 1e-8 * rate**2:
            ratios.append(upper[quiet] / upper[1-quiet])
    return bool(len(ratios) >= 30 and shared <= .70*np.sqrt(low[0]*low[1])
                and low[quiet] > .95 * total[quiet]
                and low[1-quiet] < .25 * total[1-quiet] and np.percentile(ratios, 95) < .01)


def transform(x, rate, action, row):
    if action == 'hum':
        return reduce_hum(x, rate, row['hum']['frequency'])
    loud = int(row['balanceDb'] < 0)
    y = x.copy()
    if action == 'gain':
        y[:, loud] *= 10**(-abs(row['medianDb']) / 20)
    elif action == 'center':
        y[:, loud] *= .5
        y[:, 1-loud] += y[:, loud]
    else:
        raise ValueError('Unknown correction')
    return y


def apply_blocks(x, out, rate, action, row):
    """Overlap by one full analysis window so estimates continue across blocks."""
    step = 16 * rate
    for start in range(0, len(x), step):
        stop = min(start + step, len(x))
        a = max(start - 4*rate, 0)
        y = transform(x[a:stop + 4*rate], rate, action, row)
        out[start:stop] = y[start-a:stop-a]


def matched_pair(x, y, rate, folder):
    # Compare the loudest actual intervention, including after a clean intro.
    width = 12 * rate
    def score(i):
        diff = x[i:i+width] - y[i:i+width]
        return float(np.mean(diff*diff, dtype=float))
    starts = range(0, len(x)-width+1, width//2)
    start = max((*starts, len(x)-width), key=score)
    pair = [a[start:start+width].astype(float) for a in (x, y)]
    for clip in pair:
        rms = np.sqrt(np.mean(clip**2))
        if not rms > 1e-7:
            raise ValueError('No usable comparison passage')
        clip /= rms
    gain = min(.1, .85/max(np.abs(c).max() for c in pair))
    for name, clip in zip(('before', 'after'), pair):
        with wave.open(str(folder/(name + '.wav')), 'wb') as f:
            f.setparams((2, 2, rate, 0, 'NONE', ''))
            f.writeframes(np.rint(clip*gain*32768).astype('<i2').tobytes())
    return start/rate


def prepare(path: Path, row: dict, root: Path) -> str | None:
    """Write one complete private directory or nothing. Source is a local file."""
    action = choose(row)
    if not action:
        return None
    rate, digest = row['sampleRate'], row['measured']
    if not 8000 <= rate <= 192000:
        raise ValueError('Unexpected sample rate')
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as temp:
        scratch = Path(temp)
        source = scratch/'source'
        shutil.copyfile(path, source)
        with source.open('rb') as f:
            if hashlib.file_digest(f, 'sha256').hexdigest() != digest:
                raise ValueError('Candidate source hash mismatch')
        dest = root/digest
        if os.path.lexists(dest):
            raise FileExistsError(dest)
        cmd = ['ffmpeg', '-v', 'error', '-nostdin', '-n', '-xerror', '-threads', '1',
               '-filter_threads', '1', '-protocol_whitelist', 'file']
        raw = scratch/'in.f32'
        subprocess.run(cmd + ['-i', source, '-map', '0:a:0', '-vn', '-ac', '2',
                              '-f', 'f32le', raw], check=True)
        x = np.memmap(raw, mode='r', dtype='<f4').reshape(-1, 2)
        if len(x) != round(rate*row['seconds']):
            raise ValueError('Decoded duration changed')
        if action == 'center' and not separate_bass(x, rate, int(row['balanceDb'] > 0)):
            return None
        y = np.memmap(scratch/'out.f32', mode='w+', dtype='<f4', shape=x.shape)
        apply_blocks(x, y, rate, action, row)
        peak = max(float(np.max(y)), -float(np.min(y)))
        if not np.isfinite(peak) or peak <= 0:
            raise ValueError('Invalid candidate signal')
        gain = min(1., .85/peak)
        folder = scratch/'review'
        folder.mkdir(mode=0o700)
        start = matched_pair(x, y, rate, folder)
        y.flush()
        subprocess.run(cmd + ['-f', 'f32le', '-ar', str(rate), '-ac', '2', '-i',
                              scratch/'out.f32', '-af', f'volume={gain}:precision=double',
                              '-c:a', 'flac', '-sample_fmt', 's32', '-bits_per_raw_sample', '24',
                              folder/'candidate.flac'], check=True)
        receipt = dict(row, action=action, linearGain=gain, clipStart=start)
        (folder/'review.json').write_text(json.dumps(receipt, allow_nan=False, indent=2)+'\n')
        folder.rename(dest)
    return action
