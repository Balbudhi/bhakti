"""Read-only stereo peak screening for a single retained native-rate window.

The caller selects a loud minute and retains eight stereo frames per 96.
Each row is a simultaneous pair. No measurement assumes that rows are adjacent.
The test compares each channel with the other at ordinary and extreme levels.
The consuming report treats every result as evidence for review. Even a strong
asymmetry can reflect intentional limiting, and both channels may be damaged.
An unflagged minute cannot clear the rest of the recording.
"""

import numpy as np


def inspect_window(samples: np.ndarray) -> dict:
    """Measure finite, floating-point stereo PCM of shape (N, 2) without mutation.

    Raise ValueError for malformed PCM. Return a finite JSON-compatible report
    with flag left, right, both, none or insufficient. A side names the channel
    whose transfer curve flattens at both polarities. Too little bipolar signal
    gives insufficient. Independent or identical channels give no directional
    evidence. joint_density marks dense peaks of both polarities in both
    channels independently of the transfer flag. Pure tones can also trigger it.
    """
    x = np.asarray(samples)
    if x.ndim != 2 or x.shape[1] != 2 or x.dtype.kind != 'f' or not np.isfinite(x).all():
        raise ValueError('Expected finite floating-point stereo PCM, shape (N, 2)')
    left, right = x.astype(np.float64, copy=False).T
    result = dict(flag='insufficient', joint_density=False, rho=0.0,
                  left_density=0.0, right_density=0.0, curves={})
    if len(x) < 2 * _MIN_PER_SIGN:
        return result
    if any(np.count_nonzero(channel * sign > 0) < _MIN_PER_SIGN
           for channel in (left, right) for sign in (1, -1)):
        return result

    # Use a common scale for safe products even on very hot float decodes.
    peak = float(np.max(np.abs(x)))
    if peak < 1e-6:
        return result
    left, right = left / peak, right / peak
    left_power = np.mean(left * left)
    right_power = np.mean(right * right)
    if min(left_power, right_power) < 1e-20:
        return result
    rho = np.mean(left * right) / np.sqrt(left_power * right_power)
    ld, rd = _peak_density(left), _peak_density(right)
    result.update(flag='none', rho=round(float(rho), 5), left_density=ld,
                  right_density=rd, joint_density=min(ld, rd) > 1.7)

    # Weakly related channels cannot predict each other. Identical channels
    # cannot reveal a lost peak by comparison, even if both are clipped.
    if .925 < rho < .999999:
        hits = []
        for side, target, donor in (('left', left, right), ('right', right, left)):
            curve = _curve(target, donor)
            if curve:
                result['curves'][side] = curve
                if _flattens(curve):
                    hits.append(side)
        if hits:
            result['flag'] = 'both' if len(hits) == 2 else hits[0]
    return result


_MIN_PER_SIGN = 15_000
_QUANTILES = (.48, .64, .80, .90, .95, .98, .99, .995, .998, .9995)


def _peak_density(channel):
    """Strongest peak cluster supported on both signs, relative to lower bins."""
    absolute = np.abs(channel)
    index = int(len(channel) * .9995)
    limit = np.partition(absolute, index)[index]
    if limit < 1e-6:
        return 0.0
    # Bins of one percent of this channel's high percentile, zero excluded.
    bins = np.clip(channel * (100 / limit), -109, 109).astype(int)
    counts = np.bincount(bins + 110, minlength=220)
    signs = np.stack((counts[111:219], counts[109:1:-1]))
    best = 0.0
    for center in range(70, 102):
        cluster = signs[:, center - 2:center + 3].sum(axis=1)
        if min(cluster) > len(channel) * .001:
            lower = signs[:, center - 9:center - 4].sum(axis=1)
            best = max(best, float(min((cluster + 1) / (lower + 1))))
    return round(best, 3)


def _curve(target, donor):
    """Estimate target amplitude as the donor rises, separately for each sign."""
    fit = {}
    for name, sign in (('positive', 1), ('negative', -1)):
        mask = donor * sign > 0
        d, t = donor[mask] * sign, target[mask] * sign
        # Discard both tails. Tied quantiles can leave too few observations.
        groups = np.searchsorted(np.quantile(d, _QUANTILES), d)
        counts = np.bincount(groups, minlength=len(_QUANTILES) + 1)[1:-1]
        if min(counts) < 15:
            return None

        def means(values):
            return np.bincount(groups, weights=values, minlength=len(counts) + 2)[1:-1] / counts

        u, v = means(d), means(t)
        if min(v) <= 0 or u[-1] - u[5] < .05 * u[5]:
            return None
        ordinary_gain = v[:3] / u[:3]
        gain = np.median(ordinary_gain)
        metrics = dict(gain=gain, slope=(v[-1] - v[5]) / (u[-1] - u[5]) / gain,
                       relative_gain=v[-1] / u[-1] / gain,
                       nonlinearity=max(abs(ordinary_gain / gain - 1)),
                       spread=np.std(t[groups >= 7]) / v[-1], relative_peak=v[-1])
        fit[name] = {key: round(float(value), 4) for key, value in metrics.items()}
    return fit


def _flattens(curve):
    # Empirical review thresholds. Reject a reversal, divergent shoulders or
    # large dispersion even when the average peak response looks compressed.
    for m in curve.values():
        if not (-.32 < m['slope'] < .45 and m['relative_gain'] < .92
                and m['nonlinearity'] < .15 and m['spread'] < .16):
            return False
    a, b = (curve[sign]['relative_peak'] for sign in ('positive', 'negative'))
    return .8 * b < a < 1.25 * b
