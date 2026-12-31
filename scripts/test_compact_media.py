"""Audio publication uses the actual bytes sent to listeners, once per format."""
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import bhakti_shuffle_profiles as profiles
import playback_levels as levels
import publish_media_release as media


class CompactMedia(unittest.TestCase):
    def test_publish_once_and_bind_master(self):
        with TemporaryDirectory() as temp:
            site = Path(temp).resolve()
            page = site/'songs/example'
            page.mkdir(parents=True)
            (site/'data').mkdir()
            ledger = site/'data/media.json'
            previous = {'other': [{'src':'unchanged'}]}
            ledger.write_text(json.dumps({'songs':previous}))
            (site/levels.MANIFEST).write_text('{}')
            audio = page/'audio.m4a'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=440:duration=2',
                            '-af','volume=-8dB','-ac','2','-c:a','aac',audio],check=True)
            master = media.sha256(audio)
            args = SimpleNamespace(repository='test/example',tag='media-v2',manifest_only=False)
            saved = {}
            def upload(*cmd, **kw):
                self.assertEqual(cmd[:4], ('gh','release','upload','media-v2'))
                for filename in cmd[6:]:
                    path = Path(filename)
                    saved[path.name] = path.read_bytes()
            with patch.object(media,'ROOT',site),patch.object(media,'MANIFEST',ledger), \
                    patch.object(media,'release_assets',return_value={}),patch.object(media,'command',upload), patch.object(levels,'publish_copies',side_effect=AssertionError('unexpected duplicate upload')), \
                    patch.object(media,'remote_digests',create=True,side_effect=lambda *a: {
                        k:'sha256:'+hashlib.sha256(v).hexdigest() for k,v in saved.items()}):
                media.publish_locked(args,{'example'},[page])
                first = ledger.read_bytes()
                ledger.write_text(json.dumps({'songs': previous}))
                with patch.object(media,'command',side_effect=AssertionError('duplicate upload')):
                    media.publish_locked(args,{'example'},[page])
                    self.assertEqual(ledger.read_bytes(),first)
                    media.publish_locked(args,{'example'},[page])
                    self.assertEqual(ledger.read_bytes(),first)
                    with self.assertRaises(ValueError):
                        media.publish_locked(SimpleNamespace(**{**vars(args),'repository':'other/project'}),{'example'},[page])
                legacy = SimpleNamespace(**{**vars(args),'tag':'media-v1','manifest_only':True})
                with self.assertRaisesRegex(ValueError,'compact'):
                    media.publish_locked(legacy,{'example'},[page])
                second = site/'songs/second'
                second.mkdir()
                (second/'audio.m4a').write_bytes(audio.read_bytes())
                with self.assertRaisesRegex(ValueError,'compact'):
                    media.publish_locked(legacy,{'second'},[second])
                self.assertEqual(ledger.read_bytes(),first)
            self.assertEqual(len(saved),1)
            data = json.loads(ledger.read_text())
            self.assertEqual(data['songs']['other'],previous['other'])
            entry, = data['songs']['example']
            digest = hashlib.sha256(next(iter(saved.values()))).hexdigest()
            self.assertNotEqual(master,digest)
            self.assertEqual(media.sha256(audio),master)
            self.assertEqual(entry['sha256'],digest)
            self.assertEqual(entry['masterSha256'],master)
            self.assertTrue(entry['src'].endswith('/'+next(iter(saved))))
            reader = {'SONG_META':{'audioSources':[entry]}}
            self.assertEqual(profiles.recording_sha256(site,'example',reader),master)
            text = 'window.BHAKTI_SONGS = '+json.dumps([{'slug':'example','audioSources':[entry]}],indent=2)+';'
            (site/'data/songs.js').write_text(text)
            html = '<source src="'+entry['src']+'" type="audio/mp4">'
            (page/'index.html').write_text(html)
            records = json.loads((site/levels.MANIFEST).read_text())
            levels.apply_to_site(site,data,records)
            self.assertEqual((page/'index.html').read_text(),html)
            compact = json.dumps([{'slug':'example','audioSources':[entry]}],separators=(',',':'))
            self.assertEqual((site/'data/songs.js').read_text(),'window.BHAKTI_SONGS = '+compact+';')
            records[master]['sha256']='0'*64
            (site/levels.MANIFEST).write_text(json.dumps(records))
            with self.assertRaises(ValueError):
                profiles.recording_sha256(site,'example',reader)
            with self.assertRaises(ValueError):
                levels.apply_to_site(site,data,records)

    def test_no_derivative_uploaded_for_original_mp3(self):
        with TemporaryDirectory() as temp:
            site = Path(temp).resolve()
            page = site/'songs/example'
            page.mkdir(parents=True)
            (site/'data').mkdir()
            ledger = site/'data/media.json'
            ledger.write_text('{"songs":{}}')
            (site/levels.MANIFEST).write_text('{}')
            (page/'audio.mp3').write_bytes(b'native mp3')
            (page/'audio.m4a').write_bytes(b'derivative')
            digest = media.sha256(page/'audio.mp3')
            args = SimpleNamespace(repository='test/example',tag='media-v2',manifest_only=False)
            with patch.object(media,'ROOT',site),patch.object(media,'MANIFEST',ledger), \
                    patch.object(media,'release_assets',return_value={}), \
                    patch.object(levels,'measure',return_value=(-19,-4)), \
                    patch.object(media,'remote_digests',return_value={digest+'.mp3':'sha256:'+digest}), \
                    patch.object(media,'command',side_effect=AssertionError('unneeded AAC upload')):
                media.publish_locked(args,{'example'},[page])
            row, = json.loads(ledger.read_bytes())['songs']['example']
            self.assertEqual(row['sha256'],digest)
            self.assertNotIn('masterSha256',row)
            self.assertEqual((page/'audio.m4a').read_bytes(),b'derivative')

    def test_primary_and_compatibility(self):
        mp3 = {'type':'audio/mpeg','src':'track.mp3'}
        aac = {'type':'audio/mp4','src':'track.m4a'}
        opus = {'type':'audio/webm','src':'track.webm'}
        self.assertEqual(levels.listener_sources([mp3,aac]),[mp3])
        for rows in ([mp3],[aac],[opus,aac],[aac,mp3]):
            self.assertEqual(levels.listener_sources(rows),rows)
