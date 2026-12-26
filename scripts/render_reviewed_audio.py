#!/usr/bin/env python3
"""Reproduce one reviewed local master with FFmpeg, ffprobe and NumPy.

    python3 scripts/render_reviewed_audio.py SOURCE DESTINATION

render(source: Path, destination: Path) -> str returns the new file's SHA-256.
The original file's whole SHA-256 selects a single recipe and codec. Both
paths must have the matching extension. Reject unknown inputs before decoding,
including already rendered copies. Work on a private snapshot. Leave the
source intact and create the destination only once encoding and stream
validation have succeeded. Never replace a file, including a competing write.
Rendering is local only and has no effect on the catalogue.

Pakaṛ Lo Bā̃h Ab Maiyā uses the original first 560.30 s. Restore short
overloaded left peaks using the right as a reference. Protect the first
700 ms and the entire right channel from restoration. Apply a fixed stereo
balance and the existing 90 ms ending fade. Tum Ā Jānā Bhagavān takes
constant independent channel gains only, at full length.

Uṭho Uṭho Nandalāl blends half the right channel into the left and retains
half in the right, with -1.7 dB overall gain. Aisā Kyā Kām Kiyā and
Mīnākṣī Pañcaratnam receive a narrow 50 Hz correction at their native rates.
Only Aisā receives an additional -4 dB. Keep the original AAC presentation
length of these three recordings, excluding decoder padding. Re-encoding and
WebM container identifiers can change file hashes across runs.
"""
import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

import numpy as np

from bhakti_hum import reduce_hum


# Identify the recording before decoding, apply the recording-specific
# transforms, then verify the encoded stream before linking it into place.
@dataclass(frozen=True)
class Recipe:
    extension: str
    rate: int
    recording: str

    @property
    def codec(self):
        return 'opus' if self.extension == '.webm' else 'aac'


RECIPES = {
    '070742810129b477c2a3d4e4031e5bab7f7c78647888697b3efd4ef5d32f14e6': Recipe('.webm', 48000, 'maiya'),
    '780b55b77351dd5b7c7a9ad941615dcbc4d2b96bddf14369c10ef66ea2c7d3c5': Recipe('.m4a', 44100, 'maiya'),
    '4cb9b0bc6b4c3dfdb6ce04c77682a7aef536ce0e9e951b29cf0af8085f1ca500': Recipe('.webm', 48000, 'tum'),
    '133f3df7b973c83f77dde55ce505debc93731bfe3229bf3a89c3505e48cc5bf3': Recipe('.m4a', 44100, 'tum'),
    '826d102a7229397c2ef7f44a6e3a3ac9aae75cf5125f89e62c9dac7d0b1a2ac2': Recipe('.m4a', 44100, 'utho'),
    '859799142aa0939e6e99bc3489884d5d6937f79c540683d54c33f7cbfe58667a': Recipe('.m4a', 44100, 'aisa'),
    '801f8d8ca8d5e061d790822d453c2a3a0e45c575aa0e6cf59ee95eae70f6407d': Recipe('.m4a', 48000, 'minakshi'),
    '0ff2040a0383f90793c99c5d2929c7a85216bf5edf21b8c26c064d2871e3c1cf': Recipe('.webm', 48000, 'minakshi'),
}


def _check_stream(path, recipe):
    data = subprocess.check_output([
        'ffprobe', '-v', 'error', '-show_entries',
        'stream=codec_name,sample_rate,channels,channel_layout,time_base,duration_ts', '-of', 'json', path,
    ])
    expected = dict(codec_name=recipe.codec, sample_rate=str(recipe.rate),
                    channels=2, channel_layout='stereo')
    streams = json.loads(data)['streams']
    if len(streams) != 1 or any(streams[0].get(k) != v for k, v in expected.items()):
        raise ValueError(f'Expected one {recipe.rate} Hz stereo {recipe.codec} stream')

    if recipe.codec == 'aac' and recipe.recording in ('utho', 'aisa', 'minakshi'):
        stream = streams[0]
        frames = stream.get('duration_ts')
        if stream.get('time_base') != f'1/{recipe.rate}' or not isinstance(frames, int) or frames <= 0:
            raise ValueError('Expected the AAC presentation duration in samples')
        return frames
    return None


def _fade(x):
    t = np.clip(x, 0, 1)
    return t * t * (3 - 2 * t)


def _average(x, radius):
    width = 2 * radius + 1
    sums = np.r_[0, np.cumsum(np.pad(x, (radius, radius)), dtype=float)]
    return (sums[width:] - sums[:-width]).astype('f') / width


def _restore_block(x, hz):
    """Repair only the left channel of this recording. x holds native stereo float32."""
    y = x.copy()
    left, right = x.T
    ratio = 1.69
    # Find same-polarity excursions with a usable sample on either side.
    hot = (left * right > 0) & (abs(left) > .76) & (abs(right) > .44)
    hot[0] = hot[-1] = False
    indices = np.flatnonzero(hot)
    if not len(indices):
        return y
    start, stop = np.flatnonzero(np.diff(np.r_[False, hot, False])).reshape(-1, 2).T
    length = stop - start
    event = np.repeat(np.arange(len(start)), length)
    before, after = start[event] - 1, stop[event]
    fraction = (indices - before) / (after - before)
    # Preserve the measured channel difference across each short peak.
    residual = left - ratio * right
    offset = residual[before] * (1 - fraction) + residual[after] * fraction
    estimate = right[indices] * ratio + np.clip(offset, -.12, .12)

    def peak(values):
        return np.maximum.reduceat(abs(values), np.cumsum(length) - length)

    l, r = left[indices], right[indices]
    confidence = (_fade((peak(estimate) - 1.01) / (1.12 - 1.01))
                  * _fade((peak(l) - .92) / .06) * (peak(r) < .97)
                  * (length < hz * .002) * (length >= 3))
    strength = (_fade((abs(l) - .76) / .17) * _fade((abs(r) - .44) / .125)
                * _fade((abs(estimate) - .84) / .18))
    strength *= confidence[event]
    y[indices, 0] += .9 * strength * (estimate - l)
    change = y[:, 0] - left
    if not change.any():
        return y

    # Below 5650 Hz apply the estimated peak correction. Above it, blend
    # toward the reference only around corrections with excess left energy.
    taps = np.arange(-28, 29)
    kernel = np.sinc(taps * 2 * 5650 / hz) * np.kaiser(len(taps), 7)
    kernel = (kernel / kernel.sum()).astype('f')

    def low(signal):
        return np.convolve(signal, kernel, 'same')

    high_left = left - low(left)
    high_right = (right - low(right)) * ratio
    p = _average(high_left * high_left, hz // 200)
    q = _average(high_right * high_right, hz // 200)
    trust = _fade((p / (q + 1e-10) - 3) / 12)
    mask = _fade(_average((abs(change) > .006).astype('f'), hz // 800) * 60)
    blend = _average(mask * trust, hz // 2400)
    y[:, 0] = left + low(change) + blend * (high_right - high_left)
    return y


def _restore(x, hz):
    # The overlap protects filter and peak boundaries while bounding temporary arrays.
    y = x.copy()
    for i in range(0, len(x), hz * 25):
        j = min(len(x), i + hz * 25)
        a, b = max(0, i - hz // 4), min(len(x), j + hz // 4)
        y[i:j] = _restore_block(x[a:b], hz)[i-a:j-a]
    start, end = int(.7 * hz), int(.85 * hz)
    y[:start] = x[:start]
    weight = np.sin(np.linspace(0, np.pi / 2, end - start))**2
    y[start:end, 0] = x[start:end, 0] + weight * (y[start:end, 0] - x[start:end, 0])
    return y


def _maiya(source, hz):
    raw = subprocess.check_output([
        'ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', source,
        '-t', '560.3', '-vn', '-f', 'f32le', '-',
    ])
    x = np.frombuffer(raw, '<f4').reshape(-1, 2)
    if len(x) != round(560.30 * hz):
        raise ValueError('Unexpected performance length')
    y = _restore(x, hz)
    if (not np.array_equal(y[:, 1], x[:, 1])
            or not np.array_equal(y[:int(.7 * hz)], x[:int(.7 * hz)])
            or not np.max(abs(y)) < 2):
        raise ValueError('Peak repair failed its channel or amplitude checks')
    energy = np.sum(y[:, 1]**2, dtype=float) / np.sum(y[:, 0]**2, dtype=float)
    y *= np.array([.298538262 * np.sqrt(energy), .298538262])
    n = round(hz * .09)
    y[-n:] *= (.5 + .5 * np.cos(np.arange(n) * np.pi / n))[:, None]
    return y.astype('<f4', copy=False).tobytes()


def _hum_pcm(source, recipe, frames):
    raw = subprocess.check_output([
        'ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', source, '-vn', '-f', 'f32le', '-',
    ])
    x = np.frombuffer(raw, '<f4').reshape(-1, 2)
    if frames is not None:
        # AAC decoders can return a partial final frame padded to 1024 samples.
        if not 0 <= len(x) - frames < 1024:
            raise ValueError('Unexpected number of decoded AAC samples')
        x = x[:frames]
    # The Aisa reference applies its final gain before rounding the corrected
    # float32 source samples back to float32. Preserve that one rounding step.
    if recipe.recording == 'aisa':
        x = x.astype(float)
    y = reduce_hum(x, recipe.rate, 50)
    if y.shape != x.shape or not np.isfinite(y).all():
        raise ValueError('Unexpected hum correction output')
    if recipe.recording == 'aisa':
        y *= 10**(-4 / 20)
    return y.astype('<f4', copy=False).tobytes()


def _encode(source, destination, recipe, frames):
    command = ['ffmpeg', '-v', 'error', '-nostdin', '-xerror', '-n']
    pcm = None
    if recipe.recording in ('maiya', 'aisa', 'minakshi'):
        pcm = (_maiya(source, recipe.rate) if recipe.recording == 'maiya'
               else _hum_pcm(source, recipe, frames))
        command += ['-f', 'f32le', '-ar', str(recipe.rate), '-ac', '2', '-i', '-']
    elif recipe.recording == 'tum':
        imbalance = 4.31 if recipe.extension == '.webm' else 4.43
        left = 10 ** (-(imbalance + 1.8) / 20)
        right = 10 ** (-1.8 / 20)
        command += ['-i', source, '-vn', '-af', f'pan=stereo|c0={left:.10f}*c0|c1={right:.10f}*c1',
                    '-map_metadata', '-1']
    elif recipe.recording == 'utho':
        filters = f'atrim=end_sample={frames},pan=stereo|c0=c0+0.5*c1|c1=0.5*c1,volume=-1.7dB'
        command += ['-i', source, '-vn', '-af', filters, '-map_metadata', '-1']
    else:
        raise ValueError('Missing recording recipe')
    if frames is not None:
        # Preserve the standard MP4 timescale where it round-trips exactly.
        milliseconds = round(frames * 1000 / recipe.rate)
        if round(milliseconds * recipe.rate / 1000) != frames:
            command += ['-movie_timescale', str(recipe.rate)]
    encoder = 'libopus' if recipe.codec == 'opus' else 'aac'
    subprocess.run(command + ['-c:a', encoder, '-b:a', '256k', destination],
                   input=pcm, check=True)


def render(source: Path, destination: Path) -> str:
    if os.path.lexists(destination):
        raise FileExistsError(destination)
    if not source.is_file():
        raise ValueError('Expected a local file')
    # The largest of the approved originals is under 20 MB.
    with source.open('rb') as f:
        original = f.read(20_000_001)
    if len(original) > 20_000_000:
        raise ValueError('File exceeds the size of all reviewed originals')
    recipe = RECIPES.get(hashlib.sha256(original).hexdigest())
    if recipe is None:
        raise ValueError('Unrecognized original SHA-256')
    if source.suffix != recipe.extension or destination.suffix != recipe.extension:
        raise ValueError(f'Source and destination must both use {recipe.extension}')
    with tempfile.TemporaryDirectory(dir=destination.parent.resolve()) as folder:
        snapshot = Path(folder) / ('original' + recipe.extension)
        snapshot.write_bytes(original)
        frames = _check_stream(snapshot, recipe)
        result = Path(folder) / ('render' + recipe.extension)
        _encode(snapshot, result, recipe, frames)
        if _check_stream(result, recipe) != frames:
            raise ValueError('AAC presentation length changed')
        with result.open('rb') as f:
            digest = hashlib.file_digest(f, 'sha256').hexdigest()
        os.link(result, destination)
        return digest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', type=Path)
    args = parser.parse_args()
    try:
        print(render(args.source, args.destination))
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
