"""Use real Git revisions and reader parsing at the last point before upload."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import passage_review
import song
from test_song import GOOD


class Release(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.project = project = song.ROOT
        self.work = self.root / 'work'
        for key, value in [('ROOT', self.root), ('WORK', self.work)]:
            patcher = patch.object(song, key, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.git('init', '-q')
        (self.root/'data').mkdir()
        for path in (project / 'data').glob('*.json'):
            if path.name != 'media.json':
                (self.root / 'data' / path.name).symlink_to(path)
        (self.root/'data/media.json').write_text('{"songs":{"live":{}}}')
        self.write('live', 'name')
        self.commit()
        self.git('update-ref', 'refs/remotes/origin/main', 'HEAD')

    def git(self, *args):
        subprocess.run(['git', *args], check=True, cwd=self.root, capture_output=True)

    def commit(self):
        self.git('add','songs')
        self.git('-c','user.name=Tester','-c','user.email=test@example.org','commit','-qm','fixture')

    def write(self, slug, gloss):
        folder = self.root/'songs'/slug
        folder.mkdir(parents=True, exist_ok=True)
        (folder/'data.js').write_text('window.SONG_META={"languages":["Sanskrit"]};\n'
            'window.SONG_LINES={"a":{"sourceLanguage":"sa","words":[{"roman":"nāma","gloss":'
            + json.dumps(gloss) + '}]}};\nwindow.SONG_SEQUENCE=[{"ref":"a","repeats":1}];\n'
            'window.SONG_TIMINGS=[];\n')

    def approve(self, slug, draft=False):
        reader = passage_review.load_reader(slug, self.root, draft=draft)
        packet = passage_review.template(slug, reader, self.work)
        packet.update(status='reviewed', reviewer='tester', reading='Chant the name of Śiva.')
        passage_review.record(slug, reader, self.work, packet)

    def draft(self, text):
        folder = self.work / 'new'
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'song.txt').write_text(text)

    def test_last_edit_blocks_upload_even_after_local_commit(self):
        self.draft(GOOD)
        self.approve('new', True)
        self.write('live','the sacred Name')
        for commit in (False, True):
            if commit:
                self.commit()
            with patch.object(song, 'upload_listeners', side_effect=AssertionError('early upload')):
                with self.assertRaisesRegex(SystemExit, 'live: missing passage review'):
                    song.release(['new','live'])
        self.approve('live')
        song.preflight_reviews(['new','live'])
        self.write('live','renown')
        with self.assertRaisesRegex(SystemExit, 'reader changed'):
            song.preflight_reviews(['live'])

    def test_no_inherited_label_on_mixed_draft(self):
        self.draft(GOOD.replace('languages: Sanskrit','languages: Sanskrit, Hindi'))
        with self.assertRaisesRegex(SystemExit, 'lang='):
            song.preflight_reviews(['new'])

    def test_private_decision_cannot_replace_owner_english(self):
        slug = 'koi-hor-nahi'
        path = Path('songs', slug, 'data.js')
        (self.root/path).parent.mkdir(parents=True)
        reader = passage_review.load_reader(slug, self.project)
        reader['SONG_LINES']['invocation']['english'] += ' altered'
        (self.root/path).write_text(''.join(f'window.{k}={json.dumps(v)};\n'
                                            for k,v in reader.items()))
        self.approve(slug)
        with self.assertRaisesRegex(SystemExit, 'owner-designated English'):
            song.preflight_reviews([slug])
        with patch.object(song, 'compile_song', return_value=(
                reader['SONG_META'], reader['SONG_LINES'], reader['SONG_SEQUENCE'])):
            with self.assertRaisesRegex(SystemExit, 'owner-designated English'):
                song.build(slug)

    def test_edition_may_not_replace_locked_english_or_drop_language(self):
        for slug in ('koi-hor-nahi', 'beet-gaya-mera-aur-ek-din'):
            r = passage_review.load_reader(slug, self.project)
            ref = next(iter(r['SONG_LINES']))
            if slug == 'koi-hor-nahi':
                override = {'english':r['SONG_LINES'][ref]['english'] + ' changed'}
                message = 'owner-designated English'
            else:
                r['SONG_META']['languages'] = ['Hindi', 'Braj']
                override = {'sourceLanguage':''}
                message = 'confirm the line language'
            r['SONG_META'].update(editionDefault='main', editionVariants={
                'main': {}, 'alt': {'lines': {ref: override}}})
            packet = passage_review.template(slug, r, self.work)
            packet.update(status='reviewed', reviewer='fixture', reading='base and variant')
            passage_review.record(slug, r, self.work, packet)
            with self.subTest(slug=slug), patch.object(passage_review,'load_reader',return_value=r):
                with self.assertRaisesRegex(SystemExit, message):
                    song.preflight_reviews([slug])

    def test_committed_outgoing_hold_outside_selection(self):
        self.write('different', 'another song')
        self.approve('different')
        self.write('live', 'held reader')
        self.commit()
        self.write('live', 'name')  # Different content in worktree and HEAD.
        self.approve('live')
        with self.assertRaisesRegex(SystemExit, 'live'):
            song.preflight_reviews(['different'])

    def test_removing_tracked_owner_locks_does_not_disable_protection(self):
        path = self.root / 'data/editorial_baselines.json'
        baseline = path.read_text()
        path.unlink()
        path.write_text(baseline)
        self.git('add', '--', 'data/editorial_baselines.json')
        self.git('-c','user.name=Tester','-c','user.email=test@example.org','commit','-qm','baseline')
        self.git('update-ref', 'refs/remotes/origin/main', 'HEAD')
        path.write_text('{"version":1,"songs":{}}')
        for committed in (False, True):
            if committed:
                self.git('-c','user.name=Tester','-c','user.email=test@example.org','commit','-am','drop')
            with self.subTest(committed=committed), self.assertRaisesRegex(SystemExit, 'owner-designated'):
                song.preflight_reviews(['live'])

    def test_local_amendment_companions_are_reported(self):
        paths = ['data/translation-repair-reviews.json', 'data/subject-tag-review.json',
                 'data/shuffle-profile-policy.json']
        for name in paths:
            path = self.root/name
            path.unlink(missing_ok=True)
            path.write_text('{}')
        self.git('add', '--', *paths)
        group = 'data/translation-repair-reviews-d-g.json'
        (self.root / group).unlink(missing_ok=True)
        (self.root / group).write_text('{}')
        paths.append(group)
        self.assertTrue(set(paths) <= set(song.release_companions(self.root)))
        # Hosted intake has its own selection policy. Keep it isolated.
        for linked in (self.root/'data').glob('*.json'):
            if linked.is_symlink():
                linked.unlink()
        self.assertFalse(set(song.release_paths(self.root)) & set(paths))

    def test_direct_mixed_and_missing_base(self):
        self.write('fresh','name')
        path = self.root/'songs/fresh/data.js'
        path.write_text(path.read_text().replace('["Sanskrit"]', '["Sanskrit","Hindi"]')
                        .replace('"sourceLanguage":"sa",', ''))
        self.approve('fresh')
        with self.assertRaisesRegex(SystemExit, 'language'):
            song.preflight_reviews(['fresh'])
        self.git('update-ref', '-d', 'refs/remotes/origin/main')
        with self.assertRaisesRegex(SystemExit, 'missing passage review'):
            song.preflight_reviews(['live'])

    def test_wordless_instrumental_has_no_lexical_language(self):
        slug = "aisa-pyar-baha-de-maiya"
        reader = passage_review.load_reader(slug, self.project)
        self.assertEqual(reader["SONG_SEQUENCE"][18]["ref"], "alap")
        path = self.root / "songs" / slug / "data.js"
        path.parent.mkdir(parents=True)
        def write():
            path.write_text("".join(f"window.{k}={json.dumps(v)};\n" for k,v in reader.items()))
            self.approve(slug)
        write()
        song.preflight_reviews([slug])
        reader["SONG_SEQUENCE"][18]["section"] = "verse"
        write()
        with self.assertRaisesRegex(SystemExit, "confirm the line language"):
            song.preflight_reviews([slug])

    def test_direct_edit_overwritten_by_new_draft(self):
        self.draft(GOOD)
        self.approve('new', True)
        self.write('new', 'renown')
        with self.assertRaisesRegex(SystemExit, 'differs from'):
            song.preflight_reviews(['new'])

    def test_codes(self):
        self.draft(GOOD.replace('refrain]', 'refrain lang=inc-x-sahaskri]'))
        self.assertEqual(song.compile_song('new')[1]['r-1']['sourceLanguage'], 'inc-x-sahaskri')
        self.draft(GOOD.replace('refrain]', 'refrain lang=zz]'))
        with self.assertRaisesRegex(SystemExit, 'language'):
            song.compile_song('new')

    def test_unmodified_legacy_metadata_rebuild_and_new_direct(self):
        song.preflight_reviews(['live'])
        path = self.root/'songs/live/data.js'
        path.write_text(path.read_text().replace('TIMINGS=[]','TIMINGS=[{}]'))
        song.preflight_reviews(['live'])
        self.write('fresh','name')
        with self.assertRaisesRegex(SystemExit, 'fresh: missing passage review'):
            song.preflight_reviews(['fresh'])


if __name__ == '__main__':
    unittest.main()
