"""Signal controls and a real local decoder. No music files or network required."""
import json
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest
import wave

import numpy as np

from bhakti_hum import analyze_hum, reduce_hum


class HumDetection(unittest.TestCase):
    rate = 8000

    def setUp(self):
        self.t = np.arange(80 * self.rate) / self.rate
        self.music = .14 * self.tone(131) + .05 * self.tone(262)

    def tone(self, hz):
        return np.sin(2 * np.pi * hz * self.t)

    def analyze(self, left, right=None):
        data = np.column_stack((left, left if right is None else right))
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp, 'music.wav')
            with wave.open(str(source), 'wb') as f:
                f.setparams((2, 2, self.rate, 0, 'NONE', ''))
                f.writeframes(np.rint(data * 32767).astype('<i2').tobytes())
            result = analyze_hum(source)
            json.dumps(result, allow_nan=False)
            return result

    def test_both_grids_and_opposed_channels(self):
        for hz in (50, 60):
            hum = .01 * self.tone(hz) + .004 * self.tone(2 * hz)
            r = self.analyze(self.music + hum, self.music - hum)
            self.assertEqual((r['flag'], r['frequency']), ('stable', hz))
            self.assertEqual(r['coverage'], 1)
            self.assertAlmostEqual(r['relativeDb'], -23.5, delta=.2)
            self.assertTrue(any(h['hz'] == 2 * hz and h['coverage'] == 1
                                for h in r['lines']))

    def test_musical_controls(self):
        for pitch in (49, 49.5, 50.5, 51, 59, 61, 98, 131):
            r = self.analyze(self.music + .03 * self.tone(pitch))
            self.assertEqual((r['flag'], r['frequency']), ('none', None))
        for tone in (.01 * self.tone(50.2), .02 * self.tone(120),
                     .03 * self.tone(50) * np.where(self.t < 40, .1, 1),
                     .02 * self.tone(60) * (self.t < 64), .2 * self.tone(50)):
            self.assertEqual(self.analyze(self.music + tone)['flag'], 'review')

    def test_grid_ambiguity_and_long_input_sampling(self):
        x = self.music + .01 * (self.tone(50) + self.tone(60))
        result = self.analyze(x)
        self.assertEqual(result['flag'], 'review')
        self.assertEqual({r['grid'] for r in result['lines']}, {50, 60})
        with patch('bhakti_hum._MAX_WINDOWS', 6):
            y = self.music + .01 * self.tone(60)
            first = self.analyze(y)
            self.assertEqual(first, self.analyze(y))
            self.assertEqual((first['sampled'], first['windows'], first['flag']),
                             (6, 10, 'stable'))

    def test_silence_short_and_bad_stream(self):
        for wave_ in (self.music * 0, self.tone(50)[:39 * self.rate]):
            r = self.analyze(wave_)
            self.assertEqual((r['flag'], r['frequency']), ('insufficient', None))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                analyze_hum(Path(tmp, 'absent.wav'))


class HumRepair(unittest.TestCase):
    def test_independent_channels_preserve_dc_neighbors_and_harmonics(self):
        for rate, hz in ((44100, 50), (48000, 60)):
            t = np.arange(12 * rate + 111) / rate
            clean = np.column_stack((.02 + .1 * np.sin(2*np.pi*(hz-1)*t),
                                     -.03 + .1 * np.sin(2*np.pi*(hz+1)*t)))
            clean += .03 * np.cos(2*np.pi*2*hz*t)[:, None]
            hum = .2 * np.column_stack((np.sin(2*np.pi*hz*t), np.cos(2*np.pi*hz*t)))
            x = (clean + hum).astype('f')
            before = x.copy()
            y = reduce_hum(x, rate, hz)
            np.testing.assert_array_equal(x, before)
            self.assertEqual(y.dtype, x.dtype)
            self.assertEqual(y.shape, x.shape)
            np.testing.assert_allclose(y[4*rate:8*rate], clean[4*rate:8*rate], atol=1e-7)
            np.testing.assert_allclose(y.mean(0, dtype=float), x.mean(0, dtype=float), atol=1e-8)
            # One second in, the first Hann has amplitude 1/2 and overlap weight 1/2.
            for i, removed in [(0, 0), (rate, .25), (2*rate, .75),
                               (10*rate, .75), (11*rate, .25)]:
                np.testing.assert_allclose(y[i], before[i] - removed*hum[i], atol=1e-7)
            np.testing.assert_array_equal(y[-111:], before[-111:])

    def test_exact_length_and_input_at_cutoff(self):
        rate = 8000
        t = np.arange(4*rate)/rate
        x = np.column_stack((.2 * np.cos(2*np.pi*60*t), np.zeros_like(t))).astype('f')
        # Only one complete window, removed with half its Hann weight.
        expected = x * (.75 + .25 * np.cos(2 * np.pi * t / 4))[:, None]
        np.testing.assert_allclose(reduce_hum(x, rate, 60), expected, atol=1e-7)
        np.testing.assert_array_equal(reduce_hum(x[:-1], rate, 60), x[:-1])

    def test_gain_after_projection_uses_double_precision(self):
        # A renderer may defer rounding until after a final gain change.
        rate = 44100
        t = np.arange(rate*5)/rate
        x = np.column_stack((np.sin(2*np.pi*50*t), .1*np.cos(2*np.pi*131*t)))
        y = reduce_hum(x, rate, 50)
        self.assertEqual(y.dtype, x.dtype)
        np.testing.assert_allclose(y[:, 1], x[:, 1], rtol=0, atol=1e-13)
        # In the third second, exactly two Hann tapers overlap.
        phase = np.pi * t[:rate] / 2
        residual = (2 - np.sin(phase) - np.cos(phase)) / 4
        np.testing.assert_allclose(y[2*rate:3*rate, 0], x[2*rate:3*rate, 0]*residual,
                                   rtol=0, atol=1e-12)

    def test_invalid_and_short(self):
        x = np.zeros((100, 2), dtype='f')
        y = reduce_hum(x, 8000, 50)
        np.testing.assert_array_equal(y, x)
        self.assertFalse(np.shares_memory(x, y))
        for args in ((x, 0, 50), (x, 8000, 55), (x[:, 0], 8000, 50),
                     (x + np.nan, 8000, 50)):
            with self.assertRaises(ValueError):
                reduce_hum(*args)


if __name__ == '__main__':
    unittest.main()
