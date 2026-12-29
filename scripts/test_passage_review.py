"""Contract for song.py review, called again before build/release.

template(slug, reader, work) is a read-only pending JSON proposal. A reviewer
supplies status (reviewed or hold), identity, the reading with taps closed
and any exceptional passages. record(slug, reader, work, decision) accepts
only a current template, binds its context and dependencies and atomically
supersedes one private review. Concurrent writers have to reopen the template.
check(slug, reader, work, required=False) is read-only. It returns errors on
stale, malformed or held reviews, or missing reviews when required. No operation
rewrites a reader, changes approval marks or decides the meaning of a word.
"""
import copy
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import os
import tempfile
import unittest
from unittest.mock import patch

import passage_review as review
import sensebank

ROOT = Path(__file__).resolve().parents[1]
SLUG = 'beet-gaya-mera-aur-ek-din'


class PassageReview(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reader = review.load_reader(SLUG, ROOT)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        self.packet = review.template(SLUG, self.reader, self.work)
        self.pending = copy.deepcopy(self.packet)
        self.packet.update(status='reviewed', reviewer='A',
                           reading='The singer pleads for release from repeated birth.')
        self.use = dict(words=[['stop', [0]], ['birth', [4, 6, 7]]],
                        senses=['hi.birth'], mode='translate', speaker='supplicant',
                        reason='Read the plea with the following birth line.',
                        alternative='A request to stop travelling.')
        self.index = self.work / 'core.txt'
        self.rows = sensebank.HEADER + '\n' + '\n'.join([
            'bn.samsar.world\tbn\tসংসার\tsaṃsār\tworld\tcue\tsource',
            'hi.world\thi\tसंसार\tsaṃsār\tworld\tcue\tsource',
            'hi.birth\thi\tसंसार\tsaṃsār\tbirth\tcue\tsource',
            'hi.coming\thi\tआना\tआना जाना\tcoming\tcue\tsource',
            'hi.travel\thi\tयात्रा\tyātrā\ttravel\tcue\tsource',
            'hi.phrase\thi\tसंसार आना\tsaṃsār ānā\tphrase\tcue\tsource',
            'sa.birth\tsa\tसंसार\tsaṃsār\tbirth\tcue\tsource',
            'awa.emphasis\tawa\tस्वयं\tsvayaṃ\thimself\tcue\tsource'])
        self.index.write_text(self.rows)
        for mocked in (patch.object(sensebank, 'CORE', self.index),
                       patch.dict(os.environ, BHAKTI_SENSES=str(self.work))):
            mocked.start()
            self.addCleanup(mocked.stop)

    def record(self, packet):
        review.record(SLUG, self.reader, self.work, packet)

    def check(self, reader=None):
        return review.check(SLUG, reader or self.reader, self.work, required=True)

    def test_highlight_fragments_are_not_sense_evidence(self):
        for slug, ref, index, sense in [
                ('dhoop-aarti', 'line-099', 5, 'sa.bhava.name'),
                ('kalabhairavashtakam', 'v5-a', 4, 'sa.dharma.order'),
                ('lalita-sahasranama', 'v30-b', 2, 'sa.loka.people')]:
            with self.subTest(slug=slug), patch.object(sensebank, 'CORE', ROOT/'data/contextual_senses.tsv'):
                r = review.load_reader(slug, ROOT)
                use = dict(self.use, words=[[ref, [index]]], languages=['sa'], senses=[sense])
                packet = dict(self.packet, slug=slug, readerHash=review.reader_hash(r), passages=[use])
                with self.assertRaisesRegex(ValueError, 'unmatched form'):
                    review.record(slug, r, self.work, packet)

    def test_monolingual_reading_inherits_only_blank_language(self):
        reader = copy.deepcopy(self.reader)
        reader['SONG_LINES']['birth']['sourceLanguage'] = ''
        packet = dict(self.packet, readerHash=review.reader_hash(reader), passages=[self.use])
        review.record(SLUG, reader, self.work, packet)
        self.assertEqual(self.check(reader), [])
        reader['SONG_LINES']['birth']['sourceLanguage'] = 'unknown'
        packet = dict(packet, readerHash=review.reader_hash(reader),
                      previous=review.template(SLUG, reader, self.work)['previous'])
        with self.assertRaises(ValueError):
            review.record(SLUG, reader, self.work, packet)

    def test_private_review_rejects_redirected_destinations(self):
        with tempfile.TemporaryDirectory() as other:
            root = self.work / SLUG
            victim = Path(other)
            root.symlink_to(victim, target_is_directory=True)
            with self.assertRaises(ValueError):
                self.record(self.packet)
            root.unlink()
            root.mkdir()
            for name in ('passage-review.json', 'passage-review.lock', 'passage-history'):
                path = root / name
                path.symlink_to(victim if name == 'passage-history' else victim/'other')
                with self.subTest(name=name), self.assertRaises(ValueError):
                    self.record(self.packet)
                path.unlink()
            self.assertFalse(list(victim.iterdir()))

    def test_no_implicit_approval(self):
        self.assertFalse(review.check(SLUG, self.reader, self.work))
        self.assertTrue(self.check())
        with self.assertRaises(ValueError):
            self.record(self.pending)
        self.assertEqual(list(self.work.iterdir()), [self.index])
        self.packet['status'] = 'hold'
        self.record(self.packet)
        self.assertTrue(review.check(SLUG, self.reader, self.work))
        self.packet['status'] = 'reviewed'
        with self.assertRaises(ValueError):
            self.record(self.packet)
        current = review.template(SLUG, self.reader, self.work)
        self.assertEqual(current['status'], 'pending')
        self.packet['previous'] = current['previous']
        self.record(self.packet)
        self.assertEqual(self.check(), [])

    def test_cli_pending_record_and_status(self):
        out = StringIO()
        with redirect_stdout(out):
            review.run([SLUG,'--template'], ROOT, self.work)
        self.assertEqual(json.loads(out.getvalue()), self.pending)
        with self.assertRaises(ValueError):
            review.run([SLUG], ROOT, self.work)
        with redirect_stdout(StringIO()), patch('sys.stdin', StringIO(json.dumps(self.packet))):
            review.run([SLUG,'--record','-'], ROOT, self.work)
            review.run([SLUG], ROOT, self.work)
        self.assertFalse(self.check())
        with patch.object(review, 'POLICY', -1):
            self.assertTrue(self.check())

    def test_duplicate_status_cannot_silently_replace_a_hold(self):
        malformed = json.dumps(self.packet).replace('"status":', '"status":"hold","status":')
        with redirect_stdout(StringIO()), patch('sys.stdin', StringIO(malformed)):
            with self.assertRaisesRegex(ValueError, 'duplicate'):
                review.run([SLUG, '--record', '-'], ROOT, self.work)
        self.assertTrue(self.check())

    def test_two_conflicting_decisions_on_same_passage(self):
        other = dict(self.use, positions=[6], mode='retain', checkedBy='B')
        with self.assertRaisesRegex(ValueError, 'overlap'):
            self.record(dict(self.packet, passages=[self.use, other]))
        response = dict(self.use, positions=[6], speaker='choir')
        self.record(dict(self.packet, passages=[dict(self.use, positions=[17, 28, 33]), response]))
        self.assertFalse(self.check())

    def test_language_override_needs_an_explanation_and_a_bound_witness(self):
        switched = dict(self.use, words=[['birth', [4]]], languages=['bn'],
                        senses=['bn.samsar.world'])
        witness = self.work / 'switch.txt'
        witness.write_text('Synthetic language change fixture')
        with self.assertRaisesRegex(ValueError, 'codeSwitch'):
            self.record(dict(self.packet, passages=[switched]))
        with self.assertRaisesRegex(ValueError, 'codeSwitch'):
            self.record(dict(self.packet, passages=[dict(switched, evidence=[str(witness)])]))
        switched['codeSwitch'] = 'The fixture quotes a Bengali prayer at this word.'
        with self.assertRaisesRegex(ValueError, 'evidence'):
            self.record(dict(self.packet, passages=[switched]))
        switched['evidence'] = [str(witness)]
        self.record(dict(self.packet, passages=[switched]))
        self.assertFalse(self.check())
        witness.write_text('Changed')
        self.assertTrue(self.check())

    def test_unlabelled_line_still_respects_known_song_language(self):
        reader = copy.deepcopy(self.reader)
        reader['SONG_LINES']['birth']['sourceLanguage'] = ''
        wrong = dict(self.use, words=[['birth', [4]]], languages=['bn'],
                     senses=['bn.samsar.world'])
        packet = dict(self.packet, readerHash=review.reader_hash(reader), passages=[wrong])
        with self.assertRaisesRegex(ValueError, 'codeSwitch'):
            review.record(SLUG, reader, self.work, packet)

    def test_subset_cannot_conflict_with_the_multiline_decision(self):
        other = dict(self.use, words=[['birth', [4]]], positions=[7])
        for mode in ('retain', 'form', 'name'):
            conflict = dict(other, mode=mode, checkedBy='B')
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, 'overlap'):
                self.record(dict(self.packet, passages=[self.use, conflict]))
        # Component sense in a longer construction, sharing the same mode.
        self.record(dict(self.packet, passages=[self.use, other]))
        self.assertFalse(self.check())

    def test_same_displayed_word_must_agree_across_returns(self):
        one = dict(self.use, positions=[6])
        two = dict(self.use, positions=[17])
        for edit in ({'senses':['hi.world']}, {'mode':'name'},
                     {'languages':['bn', 'hi', 'hi', 'hi'],
                      'codeSwitch':'A language switch in the fixture.',
                      'evidence':[str(self.index)]}):
            with self.subTest(edit=edit), self.assertRaisesRegex(ValueError, 'overlap'):
                self.record(dict(self.packet, passages=[one, dict(two, **edit)]))
        self.assertTrue(self.check())

    def test_attribution_and_edition_context_drift(self):
        self.record(self.packet)
        for key in ('sourceNote', 'editionNote', 'originalPoet', 'writerAttribution'):
            reader = copy.deepcopy(self.reader)
            reader['SONG_META'][key] = 'changed'
            with self.subTest(key=key):
                self.assertTrue(self.check(reader))

    def test_damaged_templates_do_not_get_approved(self):
        for patch in ({'ref':'unknown'}, {'repeats':True}, {'repeats':0}, {'repeats':-1}):
            reader = copy.deepcopy(self.reader)
            reader['SONG_SEQUENCE'][0].update(patch)
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                review.template(SLUG, reader, self.work)
        for field in self.packet:
            damaged = dict(self.packet)
            del damaged[field]
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.record(damaged)
        self.assertTrue(self.check())

    def test_returns_and_repeat_counts(self):
        self.packet['passages'] = [self.use]
        self.record(self.packet)
        record = json.loads((self.work / SLUG / 'passage-review.json').read_text())
        self.assertEqual(record['bindings']['locations'][0]['returns'],
                         [[6,[4,1]], [17,[2,1]], [28,[2,1]], [33,[2,1]]])

    def test_context_includes_neighbor_output_and_each_return(self):
        self.packet['passages'] = [self.use]
        self.record(self.packet)
        self.assertFalse(self.check())
        for change in ('source', 'english', 'roman', 'gloss', 'alignment', 'language',
                       'neighbor', 'repeat', 'return', 'note'):
            with self.subTest(change=change):
                r = copy.deepcopy(self.reader)
                line = r['SONG_LINES']['birth']
                if change in ('source', 'english', 'roman'):
                    line[change] += '!'
                elif change == 'gloss':
                    line['words'][6]['gloss'] += '!'
                elif change == 'alignment':
                    line['sourceWords'][0]['wordIndices'] = [2]
                elif change == 'language':
                    line['sourceLanguage'] = 'sa'
                elif change == 'neighbor':
                    r['SONG_LINES']['day']['english'] += '!'
                elif change == 'repeat':
                    r['SONG_SEQUENCE'][5]['repeats'] = 2
                elif change == 'return':
                    r['SONG_SEQUENCE'].pop(0)
                else:
                    r['SONG_META']['imageNotes'] = {'birth': 'new'}
                self.assertTrue(self.check(r))
        r = copy.deepcopy(self.reader)
        r['SONG_META'].update(searchAliases=['new'], audioSources=[], timingStatus='ok')
        r['SONG_TIMINGS'] = [123]
        self.assertEqual(self.check(r), [])

    def test_invalid_decisions_do_not_replace_review(self):
        self.record(self.packet)
        previous = review.template(SLUG, self.reader, self.work)['previous']
        for edit in ({'positions':[1]}, {'positions':[]}, {'positions':[6,6]},
                     {'words':[['birth',[-1]]]}, {'words':[['birth',[True]]]},
                     {'words':[['birth',[1,1]]]}, {'words':[['birth',[200]]]},
                     {'words':[['stop',[0]],['day',[1]]]},
                     {'senses':['invalid']}, {'edition':'unknown'}, {'languages':['hi']},
                     {'mode':'retain'}, {'mode':'retain','checkedBy':' A '},
                     {'alternative':''}, {'unknown':True}):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.record(dict(self.packet, previous=previous, passages=[dict(self.use, **edit)]))
        self.assertEqual(self.check(), [])

    def test_sense_and_file_drift(self):
        witness = self.work / 'test.txt'
        witness.write_text('first reading')
        self.packet['passages'] = [dict(self.use, evidence=[str(witness)], positions=[6],
                                        languages=['hi']*4, mode='retain', checkedBy='B')]
        self.record(self.packet)
        self.assertEqual(self.check(), [])
        self.index.write_text(self.rows.replace('\tbirth\t', '\tchanged\t'))
        self.assertTrue(self.check())
        self.index.write_text(sensebank.HEADER)
        self.assertTrue(self.check())
        self.index.write_text(self.rows)
        witness.write_text('second reading')
        self.assertTrue(self.check())
        witness.unlink()
        self.assertTrue(self.check())

    def test_wrong_language_and_unsupported_form(self):
        for edit in ({'senses':['sa.birth']}, {'senses':['hi.travel']},
                     {'senses':['sa.birth'], 'analysis':{'sa.birth':'related'}},
                     {'senses':['hi.phrase']},  # omitted word between indices 4 and 6
                     {'languages':['zzz']*4}, {'analysis':{'wrong.key':'inflection'}}):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.record(dict(self.packet, passages=[dict(self.use, **edit)]))
        edited = dict(self.use, senses=['hi.birth','hi.coming','hi.travel'],
                      analysis={'hi.travel':'A constructed fixture for a nonmatching form.'})
        self.record(dict(self.packet, passages=[edited]))
        self.assertFalse(self.check())

    def test_mixed_song_needs_explicit_selection(self):
        mixed = copy.deepcopy(self.reader)
        mixed['SONG_META']['languages'] = ['Hindi', 'Sanskrit']
        packet = dict(self.packet, readerHash=review.reader_hash(mixed), passages=[self.use])
        with self.assertRaises(ValueError):
            review.record(SLUG, mixed, self.work, packet)
        self.use['languages'] = ['hi'] * 4
        review.record(SLUG, mixed, self.work, packet)
        self.assertFalse(self.check(mixed))

    def test_edition_binding(self):
        slug = 'hanuman-chalisa'
        r = review.load_reader(slug, ROOT)
        use = dict(self.use, words=[['chaupai-06',[1]]], edition='rambhadracharya',
                   languages=['awa'], senses=['awa.emphasis'])
        packet = dict(self.packet, slug=slug, readerHash=review.reader_hash(r), passages=[use])
        if not r['SONG_LINES']['chaupai-06'].get('sourceLanguage'):
            missing = dict(use)
            del missing['languages']
            self.assertEqual(review._locate(r, missing)['languages'], ['awa'])
        review.record(slug, r, self.work, packet)
        self.assertEqual(review.check(slug, r, self.work, required=True), [])
        variant = r['SONG_META']['editionVariants']['rambhadracharya']['lines']['chaupai-06']
        missing = dict(use, edition='common')
        packet = dict(packet, previous=review.template(slug, r, self.work)['previous'],
                      passages=[missing])
        with self.assertRaises(ValueError):
            review.record(slug, r, self.work, packet)
        variant['wordEdits']['1']['gloss'] += '!'
        self.assertTrue(review.check(slug, r, self.work))

    def test_tampering_unknown_fields_and_invalid_reader(self):
        for edit in ({'readerHash':'bad'}, {'reviewer':''}, {'reading':''}, {'extra':1},
                     {'status':'approved'}, {'slug':'../invalid'}):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.record(dict(self.packet, **edit))
        self.record(self.packet)
        path = self.work / SLUG / 'passage-review.json'
        path.write_text(path.read_text().replace('pleads', 'refuses'))
        self.assertTrue(self.check())
        path.write_text('[]')
        self.assertTrue(self.check())
        with self.assertRaises(ValueError):
            review.template('../..', self.reader, self.work)

    def test_draft_and_build_match_reviewed_languages(self):
        import song
        from test_song import GOOD
        (self.work / 'x').mkdir()
        (self.work / 'x' / 'song.txt').write_text(GOOD)
        def apply(root, slug, meta, lines, sequence):
            lines['r-1']['sourceLanguage'] = 'bra'
        with patch.object(song, 'WORK', self.work), patch(
                'bhakti_shuffle_profiles.apply_reviewed_languages', side_effect=apply):
            draft = review.load_reader('x', ROOT, draft=True)
        self.assertEqual(draft['SONG_LINES']['r-1']['sourceLanguage'], 'bra')
        built = json.loads(json.dumps(draft))
        built['SONG_META'].update(timingStatus='ok', translationStatus='ok', sourceStatus='ok')
        self.assertEqual(review.reader_hash(draft), review.reader_hash(built))


if __name__ == '__main__':
    unittest.main()
