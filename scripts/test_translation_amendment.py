"""Test the command against synthetic committed readers and the real profile consumer."""
import copy
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import bhakti_shuffle_profiles as profiles
import search_song_subjects as subjects
import song_moves
import test_shuffle_profiles
import translation_amendment as amend


def write_reader(path, reader):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(''.join(f'window.{key} = {json.dumps(value)};\n' for key, value in reader.items()))


class AmendmentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        (self.root / 'data').mkdir()
        fixture = test_shuffle_profiles.ProfileContractTests()
        fixture.setUp()
        self.fixture = fixture
        self.old = fixture.reader
        self.old['SONG_META'].update(credit='', writer='', singer='', composer='',
                                     timingStatus='start-only-reviewed', translationStatus='gloss-derived literal',
                                     sourceStatus='reviewed')
        self.old['SONG_LINES']['a'].update(english='{0:mind}', sourceWords=[{'text': 'मन', 'wordIndices': [0]}])
        self.new = copy.deepcopy(self.old)
        self.new['SONG_LINES']['a']['words'][0]['gloss'] = 'the mind'
        self.path = self.root / 'songs/example/data.js'

    def test_name_table_joins_exact_visible_glosses_with_middle_dots(self):
        before = copy.deepcopy(self.old)
        line = before["SONG_LINES"]["a"]
        line.update(nameTable=True, english="{0:Lord} · {1:friend}",
                    words=[dict(roman='īśa', gloss='Lord'), dict(roman='mitra', gloss='friend')])
        after = copy.deepcopy(before)
        line = after["SONG_LINES"]["a"]
        line["words"][1]["gloss"] = "companion"
        line["english"] = "{0:Lord} · {1:companion}"
        self.assertIn('a', amend.changes(before, after))
        for value in ("{0:Lord} · {1:friend}", "{1:companion} · {0:Lord}",
                      "{0:Lord} aside {1:companion}", "{0:Lord}"):
            line["english"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                amend.changes(before, after)

    def test_scope(self):
        for change in (lambda r: r['SONG_META'].update(title='Edited'),
                       lambda r: r['SONG_TIMINGS'][0].update(start=False),
                       lambda r: r['SONG_SEQUENCE'][0].update(repeats=True),
                       lambda r: r['SONG_LINES']['a'].update(source='तन'),
                       lambda r: r['SONG_LINES']['a'].update(sourceLanguage='sa'),
                       lambda r: r['SONG_LINES']['a']['words'][0].update(roman='mana'),
                       lambda r: r['SONG_LINES']['a']['words'][0].update(gloss=' '),
                       lambda r: r['SONG_LINES']['a'].update(english='{1:heart}')):
            new = copy.deepcopy(self.new)
            change(new)
            with self.subTest(new=new), self.assertRaises(ValueError):
                amend.changes(self.old, new)
        for reader in self.old, self.new:
            reader['SONG_SEQUENCE'][0]['section'] = 'spoken'
        with self.assertRaisesRegex(ValueError, 'spoken'):
            amend.changes(self.old, self.new)

    def test_a_question_mark_travels_with_its_line_only(self):
        self.new['SONG_META'] = {**self.new['SONG_META'], 'imageNotes': {'a': 'Why the mind is a bird.'}}
        self.assertEqual(amend.changes(self.old, self.new)['a']['imageNote'], [None, 'Why the mind is a bird.'])
        with self.assertRaisesRegex(ValueError, 'only together with its line'):
            amend.changes({**self.old, 'SONG_LINES': self.new['SONG_LINES']}, self.new)
        self.new['SONG_META']['imageNotes'] = {'elsewhere': 'A line that is not being corrected.'}
        with self.assertRaisesRegex(ValueError, 'elsewhere'):
            amend.changes(self.old, self.new)

    def test_failure_after_replace_restores_all_our_edits(self):
        names = amend.WRITABLE[:3]
        before = {name: b'original' for name in names}
        for name in names:
            (self.root / name).write_bytes(before[name])
        atomic = profiles.atomic_text
        def interrupted(path, text):
            atomic(path, text)
            if path.name == Path(names[-1]).name and text == 'new':
                (self.root / names[1]).write_text('external')
                raise OSError('after replacement')
        with patch.object(profiles, 'atomic_text', interrupted), self.assertRaises((OSError, RuntimeError)):
            amend.install(self.root, before, dict.fromkeys(names, 'new'))
        self.assertEqual([(self.root / name).read_text() for name in names],
                         ['original', 'external', 'original'])

    def test_concurrent_change_to_an_earlier_output_is_reported(self):
        a, b = amend.WRITABLE[:2]
        for name in a, b:
            (self.root / name).write_text('old')
        atomic = profiles.atomic_text
        def replace(path, text):
            atomic(path, text)
            if path == self.root / b and text == 'new':
                (self.root / a).write_text('another writer')
        with patch.object(profiles, 'atomic_text', replace), self.assertRaisesRegex(RuntimeError, a):
            amend.install(self.root, {a: b'old', b: b'old'}, {a: 'new', b: 'new'})
        self.assertEqual((self.root / a).read_text(), 'another writer')
        self.assertEqual((self.root / b).read_text(), 'old')

    def git(self, *args):
        subprocess.run(['git', '-c', 'user.name=Fixture', '-c', 'user.email=test@example.invalid',
                        '-c', 'commit.gpgsign=false', '-c', 'core.hooksPath=/dev/null', *args],
                       cwd=self.root, env=self.env, check=True, capture_output=True)

    def checkout(self, *, locked=False, supplement=False):
        self.env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
        scripts = self.root / 'scripts'
        scripts.mkdir()
        for module in ('song', 'translation_amendment', 'song_moves', 'reader_languages',
                       'editorial_baselines', 'search_song_subjects', 'tag_taxonomy',
                       'audit_bhakti_contract', 'gloss_policy', 'source_word_map',
                       'normalize_embedded_repeats', 'repair_deity_glosses',
                       'naming', 'bhakti_boundary_timebase', 'bhakti_shuffle_profiles'):
            shutil.copy(Path(__file__).with_name(module + '.py'), scripts)
        f = self.fixture
        if supplement:
            f.install_language_case()
            self.new['SONG_META'] = copy.deepcopy(self.old['SONG_META'])
        baseline = {'policy': 'preserve_english', 'englishSha256': 'a' * 64,
                    'plainEnglishByLine': {'a': 'mind'}}
        self.queue = song_moves.queue_id('example')
        tables = {
            profiles.REVIEWS: {'schemaVersion': 1, 'profiles': {self.queue: f.record}},
            profiles.POLICY: dict(f.qualification, schemaVersion=1, legacySongs={}),
            profiles.TAXONOMY: f.taxonomy,
            profiles.TEXT_REPAIRS: {'version': 1, 'songs': {}},
            profiles.LANGUAGE_REVISIONS: {'version': 1, 'songs': {}},
            amend.SUBJECTS: {'schemaVersion': 1, 'decisions': {}},
            amend.BASELINES: {'version': 1, 'songs': {'example': baseline} if locked else {}},
            'data/media.json': {'songs': {'example': [{'src': self.old['SONG_META']['audioSources'][0]['src'],
                                                      'sha256': f.media_hash}]}},
            'data/playback-levels.json': {}, 'data/song_moves.json': {}, 'data/preserved_terms.json': {},
            'data/song_tag_overrides.json': {'version': 1, 'songs': {}},
        }
        for name, table in tables.items():
            (self.root / name).write_text(json.dumps(table))
        write_reader(self.path, self.old)
        self.git('init')
        self.commit()
        write_reader(self.path, self.new)

    def commit(self):
        self.git('add', 'data', 'songs')
        self.git('commit', '-m', 'Synthetic assessment and reader')

    def cli(self, *args, error=None):
        result = subprocess.run([sys.executable, '-B', 'scripts/song.py', 'amend', *args],
                                cwd=self.root, capture_output=True, text=True, env=self.env)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertNotIn('Traceback', result.stderr)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

    def packet(self, binding=None):
        if binding is None:
            binding = self.cli('--inspect', 'example')['example']['binding']
        return {'binding': binding, 'reason': 'Check the mind in context.',
                'lineEvidence': {'a': 'मन here is the mind.'},
                'featureDispositions': [{'id': 'inner-search', 'facet': 'themes', 'factor': 1,
                                         'disposition': 'retain', 'sourceLineIds': ['a'],
                                         'reason': 'The focus remains inwards.'}]}

    def save(self, item):
        path = self.root / 'packet.json'
        path.write_text(json.dumps({'example': item}))
        return path

    def snapshot(self):
        return {path.name: path.read_bytes() for path in (self.root / 'data').iterdir()}

    def test_partitioned_receipts_only_read_and_write_the_selected_group(self):
        self.checkout()
        index = self.root / profiles.TEXT_REPAIRS
        manifest = {'version': 2, 'groups': ['0-c', 'd-g', 'h-i', 'j-l', 'm-o', 'p-r', 's', 't-z']}
        index.write_text(json.dumps(manifest))
        target = self.root / 'data/translation-repair-reviews-d-g.json'
        target.write_text('{"version":1,"songs":{}}')
        # No other groups are available in this partial checkout.
        packet = self.save(self.packet())
        expected = {'data/translation-repair-reviews-d-g.json', profiles.REVIEWS}
        self.assertEqual(set(self.cli(packet)['wouldWrite']), expected)
        self.assertEqual(profiles.read_json(target)['songs'], {})
        prior = target.rename(self.root / 'saved')
        target.symlink_to(prior)
        self.cli('--apply', packet, error='symlink')
        target.unlink()
        prior.rename(target)
        self.assertEqual(set(self.cli('--apply', packet)['applied']), expected)
        self.assertEqual(index.read_text(), json.dumps(manifest))
        self.assertEqual(profiles.read_json(target)['songs']['example']['afterLines'], self.new['SONG_LINES'])
        self.assertIn('semantic', profiles.require_song_profile(self.root, 'example', self.new))
        index.write_text(json.dumps(dict(manifest, groups=['../saved'])))
        with self.assertRaisesRegex(ValueError, 'registry'):
            profiles.require_song_profile(self.root, 'example', self.new)

    def test_cli_rehearse_apply_and_extend(self):
        self.checkout()
        before = self.snapshot()
        item = self.packet()
        self.assertEqual(item['binding'], profiles.digest(
            [self.old, self.new, self.fixture.record, None, {}, None]))
        item['featureDispositions'][0].update(factor=0.5, disposition='reduce')
        packet = self.save(item)
        expected = {profiles.TEXT_REPAIRS, profiles.REVIEWS}
        self.assertEqual(set(self.cli(packet)['wouldWrite']), expected)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(set(self.cli('--apply', packet)['applied']), expected)
        after = self.snapshot()
        self.assertEqual({f'data/{k}' for k in before if before[k] != after[k]}, expected)
        self.assertIn('semantic', profiles.require_song_profile(self.root, 'example', self.new))
        updated = profiles.read_json(self.root / profiles.REVIEWS)['profiles'][self.queue]
        updated['semantic'].pop('editorialTextRevision')
        self.assertEqual(updated, self.fixture.record)
        self.commit()
        self.new['SONG_LINES']['a']['english'] = '{0:the mind}'
        write_reader(self.path, self.new)
        item = self.packet()
        self.cli('--apply', self.save(item), error='increase')
        item.pop('featureDispositions')
        item.update(confirmFeatures=['inner-search'], lineEvidence={'a': 'Second reading.'})
        self.cli('--apply', self.save(item))
        receipt = profiles.read_json(self.root / profiles.TEXT_REPAIRS)['songs']['example']
        self.assertEqual(receipt['beforeLines'], self.old['SONG_LINES'])
        self.assertEqual(receipt['afterLines'], self.new['SONG_LINES'])
        self.assertEqual(receipt['lineEvidence']['a'], 'मन here is the mind. Second reading.')
        profile = profiles.require_song_profile(self.root, 'example', self.new)
        self.assertEqual(profile['semantic']['themes'][0]['weight'], 0.4)

    def test_cli_refuses_bad_final_member_and_redirected_writes(self):
        self.checkout()
        second = self.root / 'songs/other/data.js'
        write_reader(second, self.old)
        self.git('add', 'songs/other/data.js')
        self.git('commit', '-m', 'Second reader without assessment')
        write_reader(second, self.new)
        before = self.snapshot()
        packet = self.save(self.packet())
        invalid = self.root / 'other.json'
        invalid.write_text('{"other":{}}')
        self.cli('--apply', packet, invalid, error='other')
        self.assertEqual(self.snapshot(), before)
        target = self.root / profiles.REVIEWS
        saved = target.rename(self.root / 'saved')
        target.symlink_to(saved)
        self.cli('--apply', packet, error='symlink')
        self.assertEqual(self.snapshot(), before)

    def test_cli_rejects_gloss_that_merely_respells_the_word(self):
        for reader, gloss in [(self.old, 'follower of the Hindu tradition'), (self.new, 'Hindu')]:
            reader['SONG_LINES']['a'].update(
                source='हिन्दू', roman='hindū', english='{0:Hindu}',
                sourceWords=[{'text': 'हिन्दू', 'wordIndices': [0]}],
                words=[{'roman': 'hindū', 'gloss': gloss}])
        self.fixture.record['semantic']['inputHash'] = profiles.semantic_input_hash(self.old, self.fixture.taxonomy)
        self.checkout()
        before = self.snapshot()
        # A matching packet from the older tool must not be allowed to bypass the check.
        item = self.packet(profiles.digest([self.old, self.new, self.fixture.record, None, {}, None]))
        item.update(reason='Fixture review.', lineEvidence={'a': 'A shorter gloss.'})
        packet = self.save(item)
        for args in [('--apply', packet), (packet,), ('--inspect', 'example')]:
            self.cli(*args, error='gloss repeats')
        self.assertEqual(self.snapshot(), before)

    def test_cli_does_not_bypass_owner(self):
        self.checkout(locked=True)
        self.cli('--inspect', 'example', error='protected')
        (self.root / amend.BASELINES).write_text('{"version":1,"songs":{}}')
        self.cli('--inspect', 'example', error='baseline')

    def test_cli_requires_fresh_complete_evidence(self):
        self.new['SONG_LINES']['a']['words'][0]['gloss'] = 'mind like a flute'
        self.checkout(supplement=True)
        before = self.snapshot()
        item = self.packet()
        self.cli('--apply', self.save(item), error='subject')
        item['dismiss'] = {'Kṛṣṇa': 'Flute only occurs in a comparison.'}
        self.cli('--apply', self.save(item), error='languageReason')
        item['languageReason'] = 'The full mixed reading supports the interpretation.'
        self.cli('--apply', self.save(dict(item, lineEvidence={})), error='lineEvidence')
        self.cli('--apply', self.save(dict(item, featureDispositions=[])), error='feature')
        self.cli('--apply', self.save(item), self.save(item), error='duplicate')
        self.new['SONG_LINES']['a']['grammarNote'] = 'another change'
        write_reader(self.path, self.new)
        self.cli('--apply', self.save(item), error='stale')
        self.assertEqual(before, self.snapshot())
        item['binding'] = self.packet()['binding']
        self.cli('--apply', self.save(item))
        readers = subjects.load_readers(self.root, slugs=['example'])
        checked = subjects.check_candidates(readers, profiles.read_json(self.root / amend.SUBJECTS))
        self.assertEqual(checked['reviewedGroups'], 1)
        self.assertIn('semantic', profiles.require_song_profile(self.root, 'example', readers['example']))


    def test_separate_spoken_review(self):
        import hashlib
        for reader in self.old, self.new:
            reader['SONG_SEQUENCE'][0]['section'] = 'spoken'
        rows = [[r['ref'], r.get('repeats') or 1, self.new['SONG_LINES'][r['ref']]['source'],
                 self.new['SONG_LINES'][r['ref']]['english']]
                for r in self.new['SONG_SEQUENCE'] if r['section'] == 'spoken']
        receipt = dict(reason='The answer completes the prayer.',
                       sha256=hashlib.sha256(json.dumps(rows, ensure_ascii=False,
                                                       separators=(',', ':')).encode()).hexdigest())
        for invalid in (None, {}, dict(receipt, reason=''), dict(receipt, sha256='stale')):
            with self.assertRaises(ValueError):
                amend.changes(self.old, self.new, spoken_review=invalid)
        self.assertIn('a', amend.changes(self.old, self.new, spoken_review=receipt))
        self.new['SONG_LINES']['a']['english'] = '{0:heart}'
        with self.assertRaises(ValueError):
            amend.changes(self.old, self.new, spoken_review=receipt)


if __name__ == '__main__':
    unittest.main()
