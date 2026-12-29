"""Build real readers from local media; verify the browser's emitted source list."""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import bhakti_pipeline as pipeline
import song


class SongAudioSourcesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.media = tempfile.TemporaryDirectory()
        cls.samples = Path(cls.media.name)
        for suffix, codec in [('wav','pcm_s16le'),('webm','libopus'),('m4a','aac'),('opus','libopus'),('aac','aac'),('aiff','pcm_s16be')]:
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=0.3',
                            '-c:a',codec,str(cls.samples/f'audio.{suffix}')],check=True)

    @classmethod
    def tearDownClass(cls):
        cls.media.cleanup()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.reader = self.root/'songs/test-song'
        self.work = self.root/'.transcription/songs'
        self.reader.mkdir(parents=True)
        (self.work/'test-song').mkdir(parents=True)
        (self.work/'test-song/song.txt').write_text(
            'title: Jaya Mātā\nlanguages: Hindi\nsubjects: Śakti\n\n[a refrain]\n'
            'jaya | victory | जय\nmātā | Mother | माता\nen: {0:Victory, }{1:Mother.}\n\norder: a\n')
        (self.work/'test-song/align.json').write_text('{"order":["a*1"],"starts":[0.02]}')
        (self.root/'data').mkdir()
        (self.root/'data/editorial_baselines.json').write_text('{"version":1,"songs":{}}')
        (self.root/'data/media.json').write_text('{"songs":{}}')
        (self.root/'data/subject-tag-review.json').write_text('{"schemaVersion":1,"decisions":{}}')
        (self.root/'data/song_tag_overrides.json').write_text('{"version":1,"songs":{}}')

    def build(self):
        with patch.object(song,'ROOT',self.root), patch.object(song,'MAIN',self.root), \
                patch.object(song,'WORK',self.work), contextlib.redirect_stdout(io.StringIO()):
            song.build('test-song')
        content = (self.reader/'data.js').read_text()
        return json.JSONDecoder().raw_decode(content.split('window.SONG_META = ',1)[1])[0]['audioSources']

    def copy(self, suffix):
        shutil.copy2(self.samples/f'audio.{suffix}',self.reader/f'audio.{suffix}')

    def test_wav_build_declares_wav(self):
        self.copy('wav')
        self.assertEqual(self.build(),[{'src':'audio.wav','type':'audio/wav'}])

    def test_native_webm_build_retains_aac_fallback_and_verified_order(self):
        self.copy('webm'); self.copy('m4a')
        url='https://www.youtube.com/watch?v=abcdefghijk'
        source={'id':'abcdefghijk','source_url':url,'native_audio':{
            'version':1,'status':'ready','source_id':'abcdefghijk','source_url':url,'sources':[
                pipeline.native_audio_receipt_entry(self.reader/'audio.webm','primary'),
                pipeline.native_audio_receipt_entry(self.reader/'audio.m4a','compatibility')]}}
        pipeline.write_json(self.reader/'.transcription/source.json',source)
        self.assertEqual(self.build(),[{'src':'audio.webm','type':'audio/webm; codecs=opus'},
                                       {'src':'audio.m4a','type':'audio/mp4'}])

    def test_opus_build_declares_ogg_opus(self):
        self.copy('opus')
        self.assertEqual(self.build(),[{'src':'audio.opus','type':'audio/ogg; codecs=opus'}])

    def test_supplied_aac_and_aiff_original_order_reaches_reader_and_listener(self):
        for suffix,mime in [('aac','audio/aac'),('aiff','audio/aiff')]:
            with self.subTest(suffix=suffix):
                for path in self.reader.iterdir():
                    if path.is_dir():shutil.rmtree(path)
                    else:path.unlink()
                pipeline.intake({'slug':'test-song','source':str(self.samples/f'audio.{suffix}')},force=False,song_dir=self.reader)
                with patch.object(song,'ROOT',self.root),patch.object(song,'MAIN',self.root):
                    self.assertEqual(song.listener('test-song').name,f'audio.{suffix}')
                self.assertEqual(self.build(),[{'src':f'audio.{suffix}','type':mime},
                                               {'src':'audio.m4a','type':'audio/mp4'}])

    def test_listener_reuses_only_verified_bytes_and_preserves_earlier_media(self):
        previous = self.work / "test-song/audio.m4a"
        previous.write_bytes(b"earlier")
        current = b"current listener"
        source = {"src": "https://example.invalid/recording.m4a",
                  "sha256": hashlib.sha256(current).hexdigest()}
        (self.root / "data/media.json").write_text(json.dumps({"songs": {"test-song": [source]}}))
        with patch.object(song, "ROOT", self.root), patch.object(song, "MAIN", self.root), \
             patch.object(song, "WORK", self.work), patch.object(song.urllib.request, "urlretrieve") as retrieve:
            retrieve.side_effect = lambda url, path: Path(path).write_bytes(b"partial")
            with self.assertRaisesRegex(SystemExit, "digest"):
                song.listener("test-song")
            retrieve.side_effect = lambda url, path: Path(path).write_bytes(current)
            for _ in range(2):
                self.assertEqual(song.listener("test-song").read_bytes(), current)
            self.assertEqual(retrieve.call_count, 2)
            self.assertEqual(previous.read_bytes(), b"earlier")

    def test_hosted_registry_remains_authoritative(self):
        self.copy('wav')
        sources=[{'src':'https://media.example/audio.webm','type':'audio/webm; codecs=opus'},
                 {'src':'https://media.example/audio.m4a','type':'audio/mp4'}]
        (self.root/'data/media.json').write_text(json.dumps({'songs':{'test-song':sources}}))
        self.assertEqual(self.build(),sources)


if __name__ == '__main__': unittest.main()
