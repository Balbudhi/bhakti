"""Exercise admission, no-clobber publication and the scope of the reviewed DSP."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import numpy as np

import render_reviewed_audio as audio


class Admission(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.source = self.folder / 'audio.webm'
        self.dest = self.folder / 'review.webm'
        self.source.write_bytes(b'unreviewed')

    def test_unapproved_bytes_never_reach_a_decoder(self):
        with mock.patch('subprocess.Popen', side_effect=AssertionError('ran a decoder')):
            with self.assertRaisesRegex(ValueError, 'SHA-256'):
                audio.render(self.source, self.dest)
        self.assertFalse(self.dest.exists())

    def test_refuse_aliases_and_existing_files(self):
        self.dest.write_bytes(b'previous')
        link = self.folder / 'alias.webm'
        link.symlink_to(self.source)
        for path in (self.source, link, self.dest):
            with self.assertRaises(FileExistsError):
                audio.render(self.source, path)
        self.assertEqual(self.dest.read_bytes(), b'previous')
        self.assertEqual(self.source.read_bytes(), b'unreviewed')

    def test_exact_allowlist(self):
        self.assertEqual(set(audio.RECIPES), {
            '070742810129b477c2a3d4e4031e5bab7f7c78647888697b3efd4ef5d32f14e6',
            '780b55b77351dd5b7c7a9ad941615dcbc4d2b96bddf14369c10ef66ea2c7d3c5',
            '4cb9b0bc6b4c3dfdb6ce04c77682a7aef536ce0e9e951b29cf0af8085f1ca500',
            '133f3df7b973c83f77dde55ce505debc93731bfe3229bf3a89c3505e48cc5bf3',
        })

    def approve_fixture(self):
        # Restrict the substitution to this test. Exercise the real codec checks.
        tum = audio.RECIPES['4cb9b0bc6b4c3dfdb6ce04c77682a7aef536ce0e9e951b29cf0af8085f1ca500']
        digest = hashlib.sha256(self.source.read_bytes()).hexdigest()
        return mock.patch.dict(audio.RECIPES, {digest: tum})

    def test_wrong_format_on_either_path(self):
        renamed = self.source.with_suffix('.m4a')
        renamed.write_bytes(self.source.read_bytes())
        with self.approve_fixture(), mock.patch('subprocess.Popen', side_effect=AssertionError):
            with self.assertRaises(ValueError):
                audio.render(self.source, self.dest.with_suffix('.m4a'))
            with self.assertRaises(ValueError):
                audio.render(renamed, self.dest)

    def test_failure_or_racing_writer_never_replaced(self):
        def encode(source, destination, recipe):
            self.assertNotEqual(source, self.source)
            self.assertEqual(source.read_bytes(), self.source.read_bytes())
            destination.write_bytes(b'partial')
            raise OSError('interrupted')

        with self.approve_fixture(), mock.patch.object(audio, '_check_stream'), \
                mock.patch.object(audio, '_encode', side_effect=encode), \
                self.assertRaisesRegex(OSError, 'interrupted'):
            audio.render(self.source, self.dest)
        self.assertEqual(list(self.folder.iterdir()), [self.source])

        def race(source, destination, recipe):
            destination.write_bytes(b'ours')
            self.dest.write_bytes(b'competing')

        with self.approve_fixture(), mock.patch.object(audio, '_check_stream'), \
                mock.patch.object(audio, '_encode', side_effect=race), \
                self.assertRaises(FileExistsError):
            audio.render(self.source, self.dest)
        self.assertEqual(self.dest.read_bytes(), b'competing')

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'needs FFmpeg')
    def test_real_wrong_codec_and_tum_gains(self):
        def decode(p):
            raw = subprocess.check_output(['ffmpeg', '-v', 'error', '-i', p, '-f', 'f32le', '-'])
            return np.frombuffer(raw, '<f4').reshape(-1, 2)

        cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
               'aevalsrc=0.3*sin(2*PI*300*t)|0.3*sin(2*PI*700*t):s=48000:d=2']
        subprocess.run(cmd + ['-c:a', 'aac', '-f', 'mp4', self.source], check=True)
        with self.approve_fixture(), self.assertRaises(ValueError):
            audio.render(self.source, self.dest)
        self.assertFalse(self.dest.exists())
        subprocess.run(cmd + ['-c:a', 'libopus', self.source], check=True)
        before = decode(self.source)
        with self.approve_fixture():
            digest = audio.render(self.source, self.dest)
        self.assertEqual(digest, hashlib.sha256(self.dest.read_bytes()).hexdigest())
        after = decode(self.dest)
        self.assertEqual(after.shape, before.shape)
        gain = 10 * np.log10(np.mean(after**2, axis=0) / np.mean(before**2, axis=0))
        np.testing.assert_allclose(gain, [-6.11, -1.80], atol=.1)
        for i in (0, 1):
            self.assertGreater(np.corrcoef(before[:, i], after[:, i])[0, 1], .995)


class PeakRepair(unittest.TestCase):
    def test_local_repair_protects_opening_right_channel_and_undamaged_signal(self):
        for hz in (44100, 48000):
            t = np.arange(2 * hz) / hz
            clean = (1.28 * np.sin(2*np.pi*440*t)).astype('f')
            x = np.column_stack((np.clip(clean, -1, 1), clean / 1.69))
            original = x.copy()
            y = audio._restore(x, hz)
            np.testing.assert_array_equal(x, original)
            np.testing.assert_array_equal(y[:int(.7 * hz)], x[:int(.7 * hz)])
            np.testing.assert_array_equal(y[:, 1], x[:, 1])
            def error(z):
                return np.mean((z[hz:, 0] - clean[hz:])**2)

            def harmonics(z):
                # The unclipped 440 Hz reference has no treble in this band.
                fft = np.fft.rfft(z[hz:, 0] * np.hanning(hz))
                return np.sum(abs(fft[6300:])**2)

            self.assertLess(error(y), error(x) * .25)
            self.assertLess(harmonics(y), harmonics(x) * .01)
            for scale in ((.4, .4), (1, 0), (1, -1)):
                safe = x * np.array(scale, dtype='f')
                np.testing.assert_array_equal(audio._restore(safe, hz), safe)

    def test_skip_unsupported_reference_and_long_plateau(self):
        x = np.zeros((96000, 2), dtype='f')
        x[50000:50016] = [1, .99]
        x[55000:55096] = [1, .8]
        x[60000:60002] = [1, .8]
        np.testing.assert_array_equal(audio._restore(x, 48000), x)


if __name__ == '__main__':
    unittest.main()
