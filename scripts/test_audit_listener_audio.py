import hashlib
import json
from pathlib import Path
import tempfile
import subprocess
import sys
import unittest
import wave

import numpy as np

import audit_listener_audio as qc


class Screen(unittest.TestCase):
    def test_signals(self):
        rng = np.random.default_rng(472)
        x, other = rng.normal(0, .05, (2, 8 * 12000)).astype('f')
        def result(y):
            return qc.analyze([np.stack([x, y], axis=1)], 12000)
        self.assertEqual(result(x)['flags'], [])
        self.assertIn('one-sided', result(x * 0)['flags'])
        self.assertIn('phase', result(-x)['flags'])
        self.assertNotIn('phase', result(other)['flags'])
        for y in [x * .5, x * 2]:
            r = result(y)
            self.assertIn('steady-offset', r['flags'])
            self.assertAlmostEqual(abs(r['balanceDb']), 6.0206, places=3)
        for y in [x * np.repeat([1, .5], 48000), other * .5, np.roll(x, 7) * .5]:
            self.assertNotIn('steady-offset', result(y)['flags'])
        self.assertIn('silent', qc.analyze([np.zeros((2048, 2), 'f')], 8000)['flags'])
        with self.assertRaises(ValueError):
            qc.analyze([np.full((1024, 2), np.nan)], 8000)

    def test_loud_minute_across_reads(self):
        x = np.ones((64 * 8000 + 4000, 2), 'f') * .02
        x[3 * 8000:63 * 8000] *= 4
        r = qc.analyze([x[:1789], x[1789:410000], x[410000:]], 8000)
        self.assertEqual(r['peakStart'], 3)
        self.assertEqual(r['seconds'], 64.5)
        self.assertIn('dc', r['flags'])
        json.dumps(r, allow_nan=False)

    def test_real_decode_and_cache_identity(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / 'music.wav'
            with wave.open(str(p), 'wb') as f:
                f.setparams((2, 2, 16000, 0, 'NONE', ''))
                x = (np.sin(np.arange(16000) * .1) * 4000).astype('<i2')
                f.writeframes(np.column_stack((x, x)).tobytes())
            before = p.read_bytes()
            sha = hashlib.sha256(before).hexdigest()
            cache = Path(td) / 'cache'
            r = qc.measure(p, sha, cache)
            self.assertEqual(r['seconds'], 1)
            self.assertEqual(r['hum']['flag'], 'insufficient')
            self.assertEqual(r, qc.measure(p, sha, cache))
            self.assertEqual(before, p.read_bytes())
            p.write_bytes(before[:-16])
            with self.assertRaises(ValueError):
                qc.measure(p, sha, cache)

    def test_unknown_song_fails_closed(self):
        cli = [sys.executable, qc.__file__, '--song']
        result = subprocess.run([*cli, 'nonexistent-for-audio-test'], capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(result.stdout, b'')

    def test_very_short_silence_is_not_a_good_recording(self):
        with self.assertRaises(ValueError):
            qc.analyze([np.zeros((30, 2), 'f')], 48000)

    def test_periodic_clipping(self):
        # A fixed sampling phase misses every peak of these aligned tones.
        for f in (500, 1000):
            t = np.arange(48000 * 15) / 48000
            x = np.sin(2 * np.pi * f * t)
            clipped = np.clip(x, -.7, .7)
            data = np.column_stack([clipped, clipped]).astype('f')
            self.assertTrue(qc.analyze([data], 48000)['peaks']['joint_density'])

    def test_registered_playback_is_accepted_with_or_without_an_index(self):
        with tempfile.TemporaryDirectory() as td:
            path = Path(td) / 'audio.m4a'
            path.write_bytes(b'normalized')
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
            other = 'f' * 64
            for index in ({}, {sha: str(path)}, {other: '/missing', sha: str(path)}):
                self.assertEqual(qc.locate(path, index, other, sha), (path, sha))
            with self.assertRaises(ValueError):
                qc.locate(path, {}, other, 'b' * 64)

    def test_levels(self):
        level = {'steps': -256, 'lufs': -18, 'peak': -.2}
        self.assertEqual(qc.playback(level, '.webm'), {'lufs': -19, 'peak': -1.2})
        level['steps'] = -1
        self.assertAlmostEqual(qc.playback(level, '.m4a')['lufs'], -19.505, places=3)


if __name__ == '__main__':
    unittest.main()
