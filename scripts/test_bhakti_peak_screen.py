"""Deterministic peak-screen controls with no recordings or external services."""

import json
import unittest

import numpy as np

from bhakti_peak_screen import inspect_window


class PeakScreenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rng = np.random.default_rng(700)
        cls.x = rng.normal(0, .25, 160_000)
        cls.y = rng.normal(0, .25, 160_000)
        cls.a = rng.normal(0, 1, 160_000)
        cls.b = rng.normal(0, 1, 160_000)

    def check(self, left, right, flag):
        pcm = np.column_stack((left, right)).astype(np.float32)
        before = pcm.copy()
        pcm.flags.writeable = False
        report = inspect_window(pcm)
        np.testing.assert_array_equal(pcm, before)
        json.dumps(report, allow_nan=False)
        self.assertEqual(report['flag'], flag, report)
        self.assertIsInstance(report['joint_density'], bool)
        return report

    def test_scale_swap_and_codec_noise(self):
        # The same damaged channel should be identified even after balancing.
        clipped = np.clip(self.x, -.55, .55) + .005 * self.a
        for gain in (1., .60, .1):
            with self.subTest(gain=gain):
                result = self.check(gain * clipped, .6 * self.x, 'left')
                self.assertFalse(result['joint_density'])
                self.assertGreater(result['left_density'], 2)
                self.assertGreater(result['rho'], .95)
                self.check(.6 * self.x, gain * clipped, 'right')

    def test_shared_clipping_and_blurred_plateaus(self):
        clipped = np.clip(self.x, -.36, .36)
        identical = self.check(clipped, clipped, 'none')
        self.assertTrue(identical['joint_density'])
        blurred = self.check(clipped + .02 * self.a, clipped + .02 * self.b, 'both')
        self.assertTrue(blurred['joint_density'])

    def test_unrelated_inverted_delayed_and_linear_channels(self):
        clipped = np.clip(self.x, -.55, .55)
        for right in (self.y, -self.x, np.roll(self.x, 1)):
            self.check(clipped, right, 'none')
        for right in (self.x, .6 * self.x, .6 * self.x + .005 * self.b):
            self.assertFalse(self.check(self.x, right, 'none')['joint_density'])

    def test_one_polarity_cannot_establish_a_bilateral_plateau(self):
        report = self.check(np.minimum(self.x, .55), .6 * self.x, 'none')
        self.assertFalse(report['joint_density'])

    def test_clean_tone_can_have_dense_peaks_without_transfer_loss(self):
        tone = np.sin(2 * np.pi * 50 * np.arange(len(self.x)) / 48000)
        self.assertTrue(self.check(tone, tone, 'none')['joint_density'])

    def test_short_silent_and_unipolar(self):
        for x in (self.x[:0], self.x[:29999], np.zeros_like(self.x), abs(self.x)):
            result = self.check(x, x, 'insufficient')
            self.assertFalse(result['joint_density'])
        self.check(self.x, self.x * 0, 'insufficient')

    def test_loud_float_decode_without_clipping_and_strided_view(self):
        # Float decoder overshoots are distinct from an observed transfer plateau.
        pcm = np.column_stack((self.x, .61 * self.x + .004 * self.a)).astype('f') * 5
        self.assertGreater(np.max(np.abs(pcm)), 1)
        report = inspect_window(pcm[::2])
        self.assertEqual(report['flag'], 'none')
        self.assertFalse(report['joint_density'])
        self.assertAlmostEqual(report['curves']['left']['positive']['gain'], 1 / .61,
                               delta=.02)

    def test_degenerate_quantiles_and_low_signal(self):
        self.check(self.x * 1e-8, self.x * 1e-8, 'insufficient')
        signed = np.sign(self.x)
        # Tied donor quantiles leave no reliable estimate of the upper slope.
        report = self.check(signed, signed + .01 * self.a, 'none')
        self.assertNotIn('right', report['curves'])

    def test_bad_input_rejected(self):
        for bad in (self.x, np.zeros((4, 1)), np.zeros((4, 3)), np.zeros((4, 2, 2)),
                    np.zeros((4, 2), dtype=np.int16), np.array([[np.nan, 0.]]),
                    np.array([[1., np.inf]])):
            with self.subTest(shape=bad.shape), self.assertRaises(ValueError):
                inspect_window(bad)


if __name__ == '__main__':
    unittest.main()
