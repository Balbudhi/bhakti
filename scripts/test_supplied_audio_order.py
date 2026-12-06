"""Local intake retains originals as originals through trim and media publication."""
import contextlib
import copy
import io
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import bhakti_pipeline as pipeline
import publish_media_release as media
from test_boundary_application import accepted_crop


class SuppliedAudioOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary = tempfile.TemporaryDirectory()
        cls.samples = Path(cls.temporary.name)
        for suffix, codec in [('webm','libopus'),('opus','libopus'),('m4a','aac')]:
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','anoisesrc=color=pink:duration=3:sample_rate=48000',
                            '-c:a',codec,'-b:a','64k',str(cls.samples/f'original.{suffix}')],check=True)

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.song = self.root/'songs/example'
        (self.root/'data').mkdir()

    def acquire(self, suffix):
        original = self.samples/f'original.{suffix}'
        return pipeline.intake({'slug':'example','source':str(original)},force=False,song_dir=self.song)[1]

    def test_webm_and_opus_originals_precede_higher_bitrate_derivative(self):
        for suffix in ('webm','opus'):
            with self.subTest(suffix=suffix):
                self.song = self.root/'songs'/suffix
                source = self.acquire(suffix)
                self.assertNotIn('native_audio',source)
                self.assertEqual(source['supplied_audio']['sources'][0]['role'],'original')
                self.assertEqual(source['supplied_audio']['sources'][1]['role'],'compatibility')
                self.assertGreater(pipeline.audio_stream_quality(self.song/'audio.m4a')[0],
                                   pipeline.audio_stream_quality(self.song/f'audio.{suffix}')[0])
                self.assertEqual(pipeline.preferred_listener_audio(self.song).name,f'audio.{suffix}')
                self.assertEqual((self.song/f'audio.{suffix}').read_bytes(),(self.samples/f'original.{suffix}').read_bytes())
                self.assertEqual([row['src'] for row in pipeline.listener_audio_sources(self.song)],
                                 [f'audio.{suffix}','audio.m4a'])

    def test_m4a_is_one_original_and_existing_unreceipted_intake_is_not_rewritten(self):
        source = self.acquire('m4a')
        self.assertEqual(len(source['supplied_audio']['sources']),1)
        self.assertEqual(source['supplied_audio']['sources'][0]['role'],'original')
        del source['supplied_audio']
        path=self.song/'.transcription/source.json'
        pipeline.write_json(path,source)
        before=path.read_bytes()
        self.acquire('m4a')
        self.assertEqual(path.read_bytes(),before)

    def test_receipt_identity_derivation_and_population_reject_changes(self):
        source=self.acquire('webm')
        source_path=self.song/'.transcription/source.json'
        invalid=[]
        bad=copy.deepcopy(source);bad['supplied_audio']['sources'][1]['derived_from_sha256']='0'*64;invalid.append(bad)
        bad=copy.deepcopy(source);bad['supplied_audio']['sources'][0]['type']='audio/mp4';invalid.append(bad)
        bad=copy.deepcopy(source);bad['supplied_audio']['sources'].reverse();invalid.append(bad)
        for bad in invalid:
            pipeline.write_json(source_path,bad)
            with self.assertRaises(ValueError):pipeline.listener_audio_sources(self.song)
        pipeline.write_json(source_path,source)
        with (self.song/'audio.m4a').open('ab') as f:f.write(b'changed')
        with self.assertRaisesRegex(ValueError,'identity'):pipeline.listener_audio_sources(self.song)

    def test_trim_custody_and_interrupted_application_keep_original_first(self):
        self.acquire('opus')
        duration=pipeline.gemini.duration_seconds(self.song/'audio.opus')
        artifact=accepted_crop(self.song,start=.15,end=duration-.15)
        self.assertEqual(artifact['status'],'reviewed')
        second=self.song/'audio.m4a'
        real_replace=Path.replace
        interrupted=False
        def fail_second(path,destination):
            nonlocal interrupted
            if Path(destination)==second and not interrupted:
                interrupted=True
                raise OSError('interrupted trim')
            return real_replace(path,destination)
        with patch.object(Path,'replace',fail_second),self.assertRaisesRegex(OSError,'interrupted'):
            pipeline.apply_lossless_trim(self.song,artifact)
        with self.assertRaisesRegex(ValueError,'pending'):
            pipeline.listener_audio_sources(self.song)
        pipeline.apply_lossless_trim(self.song,artifact)
        self.assertEqual(pipeline.preferred_listener_audio(self.song).name,'audio.opus')
        original=self.song/'.transcription/original-audio/audio.opus'
        self.assertEqual(original.read_bytes(),(self.samples/'original.opus').read_bytes())
        with original.open('ab') as f:f.write(b'changed')
        with self.assertRaisesRegex(ValueError,'identity'):pipeline.listener_audio_sources(self.song)

    def test_supplied_bytes_must_match_frozen_job_hash(self):
        with self.assertRaisesRegex(ValueError,'frozen input identity'):
            pipeline.intake({'slug':'example','source':str(self.samples/'original.m4a'),'source_sha256':'0'*64},
                            force=False,song_dir=self.song)
        self.assertFalse((self.song/'.transcription/source.json').exists())

    def test_owned_interrupted_local_acquisition_recovers_receipt_without_promoting_derivative(self):
        original=self.samples/'original.opus'
        job={'slug':'example','source':str(original),'source_sha256':hashlib.sha256(original.read_bytes()).hexdigest()}
        pipeline.write_json(self.song/'.transcription/acquisition-job.json',job)
        write=pipeline.write_json
        def interrupted(path,value):
            if path.name=='source.json':raise OSError('interrupted receipt write')
            return write(path,value)
        with patch.object(pipeline,'write_json',side_effect=interrupted),self.assertRaisesRegex(OSError,'interrupted'):
            pipeline.intake(job,force=False,song_dir=self.song)
        self.assertFalse((self.song/'.transcription/source.json').exists())
        (self.song/'audio.m4a').write_bytes(b'incomplete derivative')
        _,source=pipeline.intake(job,force=False,song_dir=self.song)
        self.assertEqual(source['supplied_audio']['sources'][0]['role'],'original')
        self.assertEqual(pipeline.preferred_listener_audio(self.song).name,'audio.opus')
        self.assertEqual((self.song/'audio.opus').read_bytes(),original.read_bytes())
        self.assertEqual(next((self.song/'.transcription/incomplete-audio').iterdir()).read_bytes(),b'incomplete derivative')

    def test_owned_interrupted_acquisition_rejects_changed_original(self):
        original=self.samples/'original.opus'
        job={'slug':'example','source':str(original),'source_sha256':hashlib.sha256(original.read_bytes()).hexdigest()}
        pipeline.write_json(self.song/'.transcription/acquisition-job.json',job)
        (self.song/'audio.opus').write_bytes(b'other bytes')
        with self.assertRaisesRegex(ValueError,'frozen input identity'):
            pipeline.intake(job,force=False,song_dir=self.song)
        self.assertEqual((self.song/'audio.opus').read_bytes(),b'other bytes')
        self.assertFalse((self.song/'audio.m4a').exists())

    def test_unreceipted_legacy_publisher_order_is_unchanged(self):
        self.acquire('webm')
        (self.song/'.transcription/source.json').unlink()
        # Legacy pipeline quality ranking may prefer the higher-bitrate AAC;
        # publisher preserves its previous WebM-first order for existing songs.
        with patch.object(media,'ROOT',self.root):
            rows=media.local_audio({'example'})['example']
        self.assertEqual([row[0].name for row in rows],['audio.webm','audio.m4a'])

    def test_real_release_staging_uses_validated_order_including_opus(self):
        self.acquire('opus')
        manifest=self.root/'data/media.json'
        with patch.object(media,'ROOT',self.root),patch.object(media,'MANIFEST',manifest), \
                patch('sys.argv',['publish_media_release.py','--manifest-only','--repository','fixture/repo','--song','example']), \
                patch.object(media,'command',side_effect=AssertionError('network is forbidden')),contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(media.main(),0)
        sources=json.loads(manifest.read_text())['songs']['example']
        self.assertTrue(sources[0]['src'].endswith('.opus'))
        self.assertEqual([row['type'] for row in sources],['audio/ogg; codecs=opus','audio/mp4'])


if __name__=='__main__': unittest.main()
