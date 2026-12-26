"""Measure sustained mains-frequency lines in local audio, separately from editing.

A stable line can be a musical drone. It is a listening lead, never authorization
to filter. Keep the detector independent of the caller's recording approval.
"""
from pathlib import Path
import subprocess

import numpy as np


_SECONDS = 8
_RATE = 12000
_SAMPLES = _SECONDS * _RATE
_TAPER = np.hanning(_SAMPLES + 1)[:-1]
_POWER_SCALE = 2 / (_SAMPLES * np.sum(_TAPER**2))
_CENTERS = np.multiply.outer([50, 60], range(1, 7)) * _SECONDS
_MAX_WINDOWS = 4096  # Over nine hours before deterministic reservoir sampling.


def _measure(x):
    """Reduce one complete window to stereo power and twelve narrow-line measures."""
    wide = np.mean(x*x, axis=0, dtype=float)
    # Sum powers after the transform so opposite channels cannot cancel.
    spectrum = np.fft.rfft(x * _TAPER[:, None], axis=0)
    power = np.mean(np.abs(spectrum)**2, axis=1) * _POWER_SCALE
    # Bins are 0.125 Hz wide. Compare ±0.25 Hz against the ±1 Hz
    # neighborhood and a robust floor 1–4 Hz away on either side.
    narrow = power[_CENTERS[..., None] + np.arange(-2, 3)]
    line = narrow.sum(axis=-1)
    nearby = power[_CENTERS[..., None] + np.arange(-8, 9)].sum(axis=-1)
    skirt = power[_CENTERS[..., None] + np.r_[-32:-7, 8:33]]
    contrast = 10 * np.log10((line + 1e-20) / (5 * np.median(skirt, axis=-1) + 1e-20))
    # Quadratic interpolation around the strongest bin, in log power.
    peak = _CENTERS + narrow.argmax(axis=-1) - 2
    left, mid, right = (np.log(power[peak + shift] + 1e-20) for shift in (-1, 0, 1))
    offset = .5 * (left - right) / np.minimum(left + right - 2*mid, -1e-12)
    hz = (peak + np.clip(offset, -.5, .5)) / _SECONDS
    return wide, np.stack((line, contrast, line / (nearby + 1e-20), hz))


def _decode(path):
    if not path.is_file():
        raise FileNotFoundError(path)
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-threads', '1',
           '-filter_threads', '1', '-protocol_whitelist', 'file', '-i', str(path.resolve()),
           '-map', '0:a:0', '-vn', '-ac', '2', '-ar', str(_RATE), '-f', 'f32le', '-']
    size = _SAMPLES * 2 * 4
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as job:
        try:
            while block := job.stdout.read(size):
                if len(block) == size:
                    x = np.frombuffer(block, '<f4').reshape(-1, 2)
                    if not np.isfinite(x).all():
                        raise ValueError('Nonfinite decoded PCM')
                    yield x
            if job.wait():
                raise subprocess.CalledProcessError(job.returncode, cmd)
        finally:
            if job.poll() is None:
                job.kill()


def _lines(stats, wide):
    line, contrast, concentration, hz = np.moveaxis(stats, 1, 0)
    level = 10 * np.log10(line / wide.mean() + 1e-20)
    hits = (contrast >= 14) & (concentration > .60) & (level >= -54)
    order = np.argsort(wide)
    k = max(2, len(order) // 5)
    for j, h in zip(*np.where(hits.mean(axis=0) >= .65)):
        selected = hits[:, j, h]
        levels = level[:, j, h]
        coverage = float(selected.mean())
        relative = float(np.median(levels[selected]))
        spread = float(np.ptp(np.percentile(levels[selected], [10, 90])))
        quiet_delta = float(np.median(levels[order[:k]]) - np.median(levels[order[-k:]]))
        center = float(np.median(hz[:, j, h]))
        iqr = float(np.ptp(np.percentile(hz[:, j, h], [25, 75])))
        target = int(_CENTERS[j, h] // _SECONDS)
        # Exclude dominant bass/drone notes and harmonic-only findings from
        # the stable class. Even a stable fundamental needs listening review.
        stable = (h == 0 and coverage >= .90 and -42 <= relative <= -12 and
                  spread <= 4 and abs(center-target) < .125 and iqr <= .15 and
                  abs(quiet_delta) <= 3)
        yield dict(grid=(50, 60)[j], harmonic=int(h + 1), hz=target,
                   coverage=coverage, relativeDb=relative, spreadDb=spread,
                   contrastDb=float(np.median(contrast[selected, j, h])),
                   estimatedHz=center, frequencyIqrHz=iqr, quietMinusLoudDb=quiet_delta,
                   stable=bool(stable))


def analyze_hum(path: Path) -> dict:
    """Read one local stream. Return JSON evidence for both 50 and 60 Hz grids.

    Five complete active 8 s windows are required. Report insufficient, none,
    review or stable. Only stable fundamentals qualify for the strongest flag.
    A harmonic alone, near-grid pitch or varying tone warrants review at most.
    frequency is the nominal grid in Hz, even for a harmonic-only review.
    relativeDb compares median line power to mean active 12 kHz signal power.
    Decode failures propagate. Never write or send audio.
    """
    # Decode the whole file, retaining only small window summaries. Selection
    # is uniform over time and repeatable even on very long recordings.
    rng = np.random.default_rng(0)
    kept = []
    count = 0
    for count, x in enumerate(_decode(path), start=1):
        if count <= _MAX_WINDOWS:
            kept.append(_measure(x))
        else:
            i = rng.integers(count)
            if i < _MAX_WINDOWS:
                kept[i] = _measure(x)
    result = dict(flag='insufficient', frequency=None, windows=count, sampled=len(kept),
                  active=0, coverage=0., relativeDb=None, lines=[])
    if not kept:
        return result
    wide, stats = (np.asarray(col) for col in zip(*kept))
    strength = wide.max(axis=1)
    active = strength > max(1e-10, strength.max()*1e-4)
    result['active'] = int(active.sum())
    if result['active'] < 5:
        return result
    lines = list(_lines(stats[active], wide[active].mean(axis=1)))
    if not lines:
        result['flag'] = 'none'
        return result
    primary = max(lines, key=lambda r: (r['stable'], r['harmonic'] == 1, r['relativeDb']))
    stable = primary['stable'] and sum(r['harmonic'] == 1 for r in lines) == 1
    result.update(flag='stable' if stable else 'review', frequency=primary['grid'],
                  coverage=primary['coverage'], relativeDb=primary['relativeDb'], lines=lines)
    return result


def reduce_hum(x: np.ndarray, rate: int, frequency: int) -> np.ndarray:
    """Subtract only the reviewed 50 or 60 Hz component in native stereo PCM.

    Return fresh Nx2 samples at unchanged dtype, length and rate. Estimate each
    channel independently with four-second Hann windows spaced one second apart.
    Taper the subtraction at the boundaries. Leave any incomplete tail alone.
    Reject invalid rates, frequencies, shapes or nonfinite input before editing.
    """
    if (not isinstance(rate, (int, np.integer)) or rate <= 120 or frequency not in (50, 60)
            or x.ndim != 2 or x.shape[1] != 2 or not np.issubdtype(x.dtype, np.floating)
            or not all(np.isfinite(x[i:i+65536]).all() for i in range(0, len(x), 65536))):
        raise ValueError('Expected finite stereo float PCM, a native sample rate and 50 or 60 Hz')
    n = 4 * int(rate)
    if len(x) < n:
        return x.copy()
    window = np.hanning(n + 1)[:-1]
    basis = window * np.exp(2j * np.pi * frequency * np.arange(n) / rate)
    analysis = basis.conj()
    total = window.sum()
    # Once a second has all its contributions, subtract in double precision
    # and emit it. Scratch storage is four seconds regardless of song length.
    out = x.copy()
    removed = np.zeros((n, 2), dtype=float)
    # The four overlapping periodic Hann windows sum to two in the interior.
    # At either boundary fewer windows contribute, fading the subtraction.
    for i in range(0, len(x) - n + 1, rate):
        sine = np.einsum("i,ij->j", analysis, x[i:i+n]) * 2 / total
        removed += (sine * basis[:, None]).real / 2
        out[i:i+rate] = x[i:i+rate] - removed[:rate]
        removed[:-rate] = removed[rate:]
        removed[-rate:] = 0
    out[i+rate:i+n] = x[i+rate:i+n] - removed[:-rate]
    return out
