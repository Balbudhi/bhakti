"""Gain policy boundaries, actual codec edits and timing preservation."""
import hashlib
import json
import math
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

import playback_levels as levels


class PlaybackLevels(unittest.TestCase):
    def test_choose_nearest_safe_step(self):
        # Same peak, very different programme loudness. No peak normalization.
        self.assertEqual(levels.steps('.m4a', -10, 0), -6)
        self.assertEqual(levels.steps('.mp3', -19, -2), 0)
        self.assertEqual(levels.steps('.m4a', -28, -14), 6)
        self.assertEqual(levels.steps('.mp3', -24, -2), 0)
        self.assertEqual(levels.steps('.m4a', -19, 0), -1)
        self.assertEqual(levels.steps('.webm', -15, 1), -1024)
        self.assertLessEqual(levels.steps('.webm', -24, -2) / 256, .9)
        for lufs, peak in [(math.nan, -2), (-70, -50), (-18, math.inf)]:
            with self.assertRaises(ValueError):
                levels.steps('.m4a', lufs, peak)

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('mp3rgain'), 'requires gain tools')
    def test_real_codecs(self):
        # A varying signal catches missed frames, shifts, truncation and double gain.
        with tempfile.TemporaryDirectory() as folder:
            for ext, codec in [('.m4a', 'aac'), ('.mp3', 'libmp3lame'), ('.webm', 'libopus')]:
                with self.subTest(ext=ext):
                    src = Path(folder) / ('source' + ext)
                    dest = Path(folder) / ('copy' + ext)
                    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                                    'sine=frequency=670:duration=4', '-af', 'afade=t=in:d=2',
                                    '-ac', '2', '-c:a', codec, src], check=True)
                    before = src.read_bytes()
                    for db in [-6, 3]:
                        units = round(db / levels.quantum(ext))
                        levels.adjust(src, dest, units)
                        self.assertEqual(src.read_bytes(), before)
                        levels.verify_gain(src, dest, units * levels.quantum(ext))
                        self.assertAlmostEqual(levels.measure(dest)[0] - levels.measure(src)[0],
                                               db, delta=.2)
                        with self.assertRaises(ValueError):
                            levels.verify_gain(src, dest, 0)
                        dest.unlink()

    def test_assembly_matches_by_original_hash_and_rejects_stale_gain(self):
        with tempfile.TemporaryDirectory() as folder:
            site = Path(folder)
            (site / 'data').mkdir()
            page = site / 'songs' / 'sample' / 'index.html'
            page.parent.mkdir(parents=True)
            link = 'https://github.com/owner/repo/releases/download/media-v1/sample.m4a'
            source = dict(src=link, type='audio/mp4', sha256='a' * 64)
            media = {'repository': 'owner/repo', 'songs': {'sample': [source]}}
            row = dict(lufs=-10, peak=0, steps=-6, sha256='b' * 64)
            catalogue = site / 'data/songs.js'
            text = 'window.BHAKTI_SONGS = ' + json.dumps([
                {'slug': 'sample', 'audioSources': [source]}], indent=2) + ';\nwindow.REVISION = "unchanged";'
            html = f'<audio><source src="{link}" type="audio/mp4"></audio>'
            for invalid in [{}, {'a'*64: dict(row, steps=6)}, {'a'*64: dict(row, sha256='../bad')}]:
                catalogue.write_text(text)
                page.write_text(html)
                with self.assertRaises(ValueError):
                    levels.apply_to_site(site, media, invalid)
            levels.apply_to_site(site, media, {'a'*64: row})
            expected = 'https://github.com/owner/repo/releases/download/playback-v1/' + 'b'*64 + '.m4a'
            self.assertEqual(page.read_text(), html.replace(link, expected))
            deployed = dict(source, src=expected, sha256='b' * 64)
            compact = json.dumps([{'slug': 'sample', 'audioSources': [deployed]}], separators=(',', ':'))
            self.assertEqual(catalogue.read_text(), 'window.BHAKTI_SONGS = ' + compact +
                             ';\nwindow.REVISION = "unchanged";')

    def test_publication_recovery_verifies_remote_content(self):
        # An interrupted upload may already be present on retry.
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / ('a' * 64 + '.mp3')
            path.write_bytes(b'fixture')
            assets = {path.name: 'sha256:' + 'b' * 64}
            with self.assertRaises(ValueError):
                levels.pending_uploads([path], assets)
            self.assertEqual(levels.pending_uploads([path], {}), [path])
            assets[path.name] = 'sha256:' + path.stem
            self.assertEqual(levels.pending_uploads([path], assets), [])

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('mp3rgain'), 'requires gain tools')
    def test_new_publication_only_records_verified_copy(self):
        # Exercise production measurement, edit and verification. Only remote
        # storage is substituted here. A retry must adopt a completed upload.
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            src = root / 'sample.m4a'
            subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                            'sine=frequency=440:duration=2', '-af', 'volume=-8dB',
                            '-ac', '2', '-c:a', 'aac', src], check=True)
            digest = hashlib.sha256(src.read_bytes()).hexdigest()
            assets = []
            run = subprocess.run

            def storage(command, **kwargs):
                if command[:3] == ['gh', 'release', 'view']:
                    return subprocess.CompletedProcess(command, 0, json.dumps({'assets': assets}).encode())
                if command[:3] == ['gh', 'release', 'upload']:
                    copy = command[-1]
                    checksum = hashlib.sha256(copy.read_bytes()).hexdigest()
                    assets.append({'name': copy.name, 'digest': 'sha256:' + checksum})
                    raise OSError('lost reply')
                return run(command, **kwargs)

            with mock.patch.object(subprocess, 'run', side_effect=storage):
                with self.assertRaisesRegex(OSError, 'lost reply'):
                    levels.publish_copies('a/b', {digest: src}, {}, root)
                with tempfile.TemporaryDirectory() as retry:
                    records = levels.publish_copies('a/b', {digest: src}, {}, Path(retry))
                self.assertEqual(len(assets), 1)
                self.assertEqual(records[digest]['sha256'] + '.m4a', assets[0]['name'])
                self.assertGreater(records[digest]['steps'], 0)
                self.assertEqual(hashlib.sha256(src.read_bytes()).hexdigest(), digest)


if __name__ == "__main__":
    unittest.main()
