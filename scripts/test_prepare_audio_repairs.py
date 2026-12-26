import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import wave

import numpy as np

import audit_listener_audio as audit
import prepare_audio_repairs as repairs
from bhakti_hum import reduce_hum


class Candidates(unittest.TestCase):
    rate = 8000

    def test_hold_ambiguous_or_conflicting_evidence(self):
        row = dict(channels=2, hum={'flag': 'none'}, medianDb=4, balanceDb=4,
                   negativeSeconds=0, extremeSeconds=0, seconds=55, flags=['steady-offset'])
        self.assertEqual(repairs.choose(row), 'gain')
        for edit in [dict(flags=[]), dict(channels=1), dict(negativeSeconds=1),
                     dict(medianDb=-4), dict(hum={'flag': 'review'}),
                     dict(flags=['phase']), dict(flags=['steady-offset', 'peaks']),
                     dict(flags=['one-sided']), dict(hum={'flag': 'stable', 'frequency': 50})]:
            self.assertIsNone(repairs.choose(row | edit))
        row.update(flags=[], hum={'flag': 'stable', 'frequency': 60})
        self.assertEqual(repairs.choose(row), 'hum')

    def test_bass_only_rejection_and_sum(self):
        t = np.arange(self.rate * 42) / self.rate
        bass = .01*np.cos(2*np.pi*180*t)
        main = .1*np.sin(2*np.pi*720*t)
        for i in (0, 1):
            x = np.column_stack([bass, main])
            if i:
                x = x[:, ::-1]
            self.assertTrue(repairs.separate_bass(x, self.rate, i))
            y = repairs.transform(x, self.rate, 'center', dict(balanceDb=-20 if not i else 20))
            np.testing.assert_allclose(y.sum(axis=1), x.sum(axis=1), atol=1e-8)
            np.testing.assert_allclose(y[:, i] - y[:, 1-i], bass, atol=1e-8)
        for other in (main/10, bass*0, np.where(t<19, bass, main/10)):
            self.assertFalse(repairs.separate_bass(np.column_stack([other, main]), self.rate, 0))

    def test_silence_has_no_balance_measurements(self):
        row = dict(channels=2, seconds=60, flags=['silent'], hum={'flag': 'insufficient'})
        self.assertIsNone(repairs.choose(row))

    def test_shared_or_cancelled_bass_is_held(self):
        t = np.arange(self.rate * 42) / self.rate
        bass = .01*np.cos(2*np.pi*180*t)
        main = .1*np.sin(2*np.pi*720*t)
        for overlapping in (2*bass, -2*bass, np.where(t > 37, -2*bass, 0)):
            x = np.column_stack([bass, main + overlapping])
            for i in (0, 1):
                self.assertFalse(repairs.separate_bass(x if not i else x[:, ::-1], self.rate, i))

    def test_clips_include_the_affected_part(self):
        with tempfile.TemporaryDirectory() as td:
            x = np.random.default_rng(10).normal(0, .1, (self.rate*60, 2)).astype('f')
            x[self.rate*42:] *= .5
            y = x.copy()
            y[self.rate*42:, 0] *= .8
            start = repairs.matched_pair(x, y, self.rate, Path(td))
            self.assertGreaterEqual(start, 42)

    def test_continuity(self):
        x = np.random.default_rng(12).normal(0, .05, (self.rate*51+19, 2)).astype('f')
        out = np.empty_like(x)
        repairs.apply_blocks(x, out, self.rate, 'hum', {'hum': {'frequency': 50}})
        np.testing.assert_array_equal(out, reduce_hum(x, self.rate, 50))

    def test_real_stereo_candidate_and_matched_pair(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            p = root / 'input.wav'
            x = np.random.default_rng(12).normal(0, 1500, self.rate*43).astype('<i2')
            with wave.open(str(p), 'wb') as f:
                f.setparams((2, 2, self.rate, 0, 'NONE', ''))
                f.writeframes(np.column_stack([x, 2*x]).tobytes())
            sha = audit.sha256(p)
            row = dict(measured=sha, **audit.measure(p, sha, root/'cache'))
            self.assertEqual(row['flags'], ['steady-offset'])
            dest = root/'private'
            self.assertEqual(repairs.prepare(p, row, dest), 'gain')
            folder = dest/sha
            receipt = json.loads((folder/'review.json').read_text())
            self.assertEqual(receipt['measured'], sha)
            def read(name):
                raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', folder/name,
                                               '-f', 'f32le', '-'])
                return np.frombuffer(raw, '<f4').reshape(-1, 2)
            full = read('candidate.flac')
            self.assertEqual(full.shape, (len(x), 2))
            np.testing.assert_allclose(full[:, 0], full[:, 1], atol=2e-7)
            clips = [read(n+'.wav') for n in ('before', 'after')]
            self.assertTrue(all(len(c)==12*self.rate for c in clips))
            self.assertAlmostEqual(*(float(c.std()) for c in clips), places=5)
            with self.assertRaises(FileExistsError):
                repairs.prepare(p, row, dest)
            self.assertEqual(audit.sha256(p), sha)
            p.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                repairs.prepare(p, row, root/'fresh')
            self.assertFalse((root/'fresh'/sha).exists())


if __name__ == '__main__':
    unittest.main()
