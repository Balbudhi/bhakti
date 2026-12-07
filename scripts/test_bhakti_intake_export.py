"""Manual-authoring handoff: real packets, parser, and protected existing files."""
import copy
import contextlib
import io
import json
import shutil
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import bhakti_intake_export as export
import song


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / 'private' / 'test-song'
        self.out = self.root / 'work' / 'test-song'
        self.packet_dir = self.source / '.transcription' / 'pipeline'
        self.packet_dir.mkdir(parents=True)
        self.audit = {'packet': {'metadata': {'languages': ['Hindi']},
            'verified_lines': [
                {'id': 'a', 'source_text': 'जय माता', 'roman': 'jaya mātā', 'kind': 'refrain', 'language': 'hi'},
                {'id': 'b', 'source_text': 'नमो नमः', 'roman': 'namo namaḥ', 'kind': 'verse', 'language': 'sa'}],
            'performance_order': [{'line_id': x, 'occurrence': n} for x, n in [('a', 1), ('a', 2), ('b', 1), ('a', 3)]],
            'uncertainties': []}}
        self.gloss = {'packet': {'glosses': [
            {'id': 'a', 'word_glosses': [{'roman': 'jaya', 'gloss': 'victory'}, {'roman': 'mātā', 'gloss': 'Mother'}], 'uncertainty': '', 'grammar_note': ''},
            {'id': 'b', 'word_glosses': [{'roman': 'namo', 'gloss': 'homage'}, {'roman': 'namaḥ', 'gloss': 'homage'}], 'uncertainty': '', 'grammar_note': ''}]}}
        self.timing = {'duration_seconds': 30, 'validation_errors': [], 'uncertain_occurrence_ids': [],
            'sequence': [{'occurrence_id': f'occ-{i:03}', 'ref': ref, 'repeats': repeats, 'section': section, 'start': start, 'end': end}
                         for i, (ref, repeats, section, start, end) in enumerate([
                             ('a', 2, 'refrain', 1.2, 12), ('b', 1, 'verse', 12, 20), ('a', 1, 'refrain', 20, 30)])]}
        self.write_packets()

    def write_packets(self):
        source = {'source_url': 'https://example.org/audio', 'title': 'unreviewed upload title'}
        job = {'slug': 'test-song', 'title': 'Jaya Mātā', 'singer': 'Verified Singer', 'subjectTags': ['Śakti']}
        for path, value in [(self.source / '.transcription/source.json', source),
                            (self.source / '.transcription/intake-job.json', job),
                            (self.packet_dir / '02-transcript-audit.json', self.audit),
                            (self.packet_dir / '03-timing.json', self.timing),
                            (self.packet_dir / '04-glosses.json', self.gloss)]:
            path.write_text(json.dumps(value, ensure_ascii=False))

    def test_real_parser_gets_refrain_returns_blank_english_and_all_word_rows(self):
        result = export.export_song(self.source, self.out)
        self.assertEqual(result['status'], 'manual-translation-required')
        with patch.object(song, 'WORK', self.out.parent):
            meta, lines, order = song.parse('test-song')
            self.assertEqual(meta['title'], 'Jaya Mātā')
            self.assertEqual(meta['singer'], 'Verified Singer')
            self.assertEqual(order, ['a*2', 'b*1', 'a*1'])
            self.assertEqual(lines['a']['tokens'], [['jaya', 'victory', 'जय'], ['mātā', 'Mother', 'माता']])
            self.assertEqual(lines['b']['lang'], 'sa')
            self.assertTrue(all(line['en'] == '' for line in lines.values()))
            with self.assertRaisesRegex(SystemExit, 'en: leaves out'):
                song.compile_song('test-song')

    def test_measured_starts_survive_existing_build_preroll_adjustment(self):
        export.export_song(self.source, self.out)
        timing = json.loads((self.out / 'align.json').read_text())
        self.assertEqual(timing['order'], ['a*2', 'b*1', 'a*1'])
        self.assertEqual([max(0, round(s - .02, 2)) for s in timing['starts']], [1.2, 12, 20])

    def test_true_instrumental_preserves_empty_source_and_performed_position(self):
        self.audit['packet']['verified_lines'].append({'id': 'interlude', 'kind': 'instrumental',
            'language': 'und', 'source_text': '', 'roman': ''})
        self.audit['packet']['performance_order'].insert(2, {'line_id': 'interlude', 'occurrence': 1})
        self.gloss['packet']['glosses'].append({'id': 'interlude', 'word_glosses': [], 'uncertainty': ''})
        self.timing['sequence'].insert(1, {'occurrence_id': 'instrumental-1', 'ref': 'interlude', 'repeats': 1,
            'section': 'instrumental', 'start': 6, 'end': 12})
        self.write_packets()
        result = export.export_song(self.source, self.out)
        self.assertEqual(result['status'], 'manual-translation-required', result)
        with patch.object(song, 'WORK', self.out.parent):
            _, lines, order = song.parse('test-song')
        self.assertEqual(order, ['a*2', 'interlude*1', 'b*1', 'a*1'])
        self.assertEqual(lines['interlude']['tokens'], [])
        self.assertEqual(lines['interlude']['lang'], 'und')
        self.assertEqual(lines['interlude']['src'], '')
        self.assertEqual(lines['interlude']['en'], '')
        draft = (self.out / 'song.txt').read_text()
        completed = draft.replace('\nen:\n', '\nen: {0:Victory, }{1:Mother}\n', 1)
        completed = completed.replace('[b verse lang=sa]\nnamo | homage | नमो\nnamaḥ | homage | नमः\nen:',
            '[b verse lang=sa]\nnamo | homage | नमो\nnamaḥ | homage | नमः\nen: {0:Homage, }{1:homage.}')
        (self.out / 'song.txt').write_text(completed)
        with patch.object(song, 'WORK', self.out.parent):
            _, compiled, sequence = song.compile_song('test-song')
        self.assertEqual(compiled['interlude']['words'], [])
        self.assertEqual(compiled['interlude']['sourceLanguage'], 'und')
        self.assertEqual(sequence[1], {'ref': 'interlude', 'section': 'instrumental', 'repeats': 1})
        (self.out / 'song.txt').write_text(completed.replace('[interlude instrumental lang=und]\nen:',
            '[interlude instrumental lang=und]\nen: instrumental music'))
        with patch.object(song, 'WORK', self.out.parent), self.assertRaisesRegex(SystemExit, 'instrumental must'):
            song.compile_song('test-song')
        # A vocal row cannot obtain an empty-word exemption by changing kind.
        self.audit['packet']['verified_lines'][0]['kind'] = 'instrumental'
        self.write_packets()
        held = export.export_song(self.source, self.root / 'vocal-mislabeled')
        self.assertEqual(held['status'], 'held')
        self.assertIn('instrumental', str(held['issues']))

    def test_agent_completed_draft_builds_with_original_measured_starts(self):
        import bhakti_intake as intake
        # Actual Tere Hawale onsets crossed opposite rounding boundaries when
        # +20ms export compensation was subtracted by the real song.py build.
        self.timing['duration_seconds'] = 60
        for row, start, end in zip(self.timing['sequence'], [17.025, 23.275, 42.075], [23.275, 42.075, 60]):
            row.update(start=start, end=end)
        self.write_packets()
        export.export_song(self.source, self.out)
        exported = json.loads((self.out / 'align.json').read_text())
        self.assertEqual(exported['intake_measured_starts'], [17.025, 23.275, 42.075])
        text = (self.out / 'song.txt').read_text()
        text = text.replace('\nen:\n', '\nen: {0:Victory, }{1:Mother}\n', 1)
        text = text.replace('\nen:\n', '\nen: {0:Homage, }{1:homage.}\n', 1)
        (self.out / 'song.txt').write_text(text)
        run = self.root / 'run'
        prepared = run / 'songs/test-song'
        shutil.copytree(self.source, prepared)
        with wave.open(str(prepared / 'audio.wav'), 'wb') as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(8000)
            audio.writeframes(b'\0\0' * 8000 * 60)
        jobs = intake._jobs(self.root, [{'slug': 'test-song', 'source': str(prepared / 'audio.wav')}])
        options = intake.make_options(run)
        intake.write(run / 'intake.json', {'version': 1, 'jobs': jobs, 'options': intake._settings(options)})
        intake.write(prepared / '.transcription/media-ready.json', intake._media_identity(prepared))
        intake.write(run / 'statuses/test-song.json', {'stage': 'export', 'packet_sha256': intake._packet_identity(prepared)})
        adopted = intake.adopt(self.root, run, 'test-song')
        self.assertEqual(adopted['status'], 'adopted')
        reader = self.root / 'songs/test-song'
        self.assertEqual((reader / 'audio.wav').read_bytes(), (prepared / 'audio.wav').read_bytes())
        (self.root / 'data').mkdir()
        (self.root / 'data/media.json').write_text('{"songs": {}}')
        (self.root / 'data/song_tag_overrides.json').write_text('{"version": 1, "songs": {}}')
        with patch.object(song, 'WORK', self.out.parent), patch.object(song, 'ROOT', self.root), \
                patch.object(song, 'MAIN', self.root), contextlib.redirect_stdout(io.StringIO()):
            song.build('test-song')
        data = (reader / 'data.js').read_text()
        timings = json.loads(data.split('window.SONG_TIMINGS = ')[1].split(';')[0])
        self.assertEqual([row['start'] for row in timings], [17.02, 23.27, 42.08])
        self.assertTrue((reader / 'index.html').is_file())

    def test_cached_export_with_rounding_drift_is_replaced_by_private_candidate(self):
        self.timing['sequence'][0]['start'] = .015
        self.write_packets()
        first = export.export_song(self.source, self.out)
        align_path = self.out / 'align.json'
        align = json.loads(align_path.read_text())
        align['starts'][0] = round(.015 + .02, 5)  # Old exporter encoding.
        align_path.write_text(json.dumps(align))
        receipt_path = Path(first['review_json'])
        receipt = json.loads(receipt_path.read_text())
        receipt['generated_hashes']['align.json'] = export._hash(align_path)
        receipt_path.write_text(json.dumps(receipt))
        old_align = align_path.read_bytes()
        old_draft = (self.out / 'song.txt').read_bytes()
        result = export.export_song(self.source, self.out)
        self.assertNotIn('cached', result)
        corrected = json.loads(Path(result['candidate_align_json']).read_text())
        self.assertEqual(max(0, round(corrected['starts'][0] - .02, 2)), .01)
        self.assertEqual(corrected['intake_measured_starts'][0], .015)
        self.assertEqual(align_path.read_bytes(), old_align)
        self.assertEqual((self.out / 'song.txt').read_bytes(), old_draft)

    def test_existing_manual_text_and_alignment_are_never_overwritten(self):
        self.out.mkdir(parents=True)
        (self.out / 'song.txt').write_text('OWNER ENGLISH')
        (self.out / 'align.json').write_text('OWNER TIMING')
        result = export.export_song(self.source, self.out)
        self.assertEqual(result['status'], 'held')
        self.assertEqual((self.out / 'song.txt').read_text(), 'OWNER ENGLISH')
        self.assertEqual((self.out / 'align.json').read_text(), 'OWNER TIMING')
        self.assertTrue(Path(result['candidate_song_txt']).is_file())

    def test_unchanged_export_resumes_but_manual_edits_and_refreshed_packets_do_not(self):
        first = export.export_song(self.source, self.out)
        second = export.export_song(self.source, self.out)
        self.assertEqual(second['status'], 'manual-translation-required')
        self.assertEqual(second['review_json'], first['review_json'])
        self.assertTrue(second['cached'])
        (self.out / 'song.txt').write_text('MANUAL EDIT')
        self.assertEqual(export.export_song(self.source, self.out)['status'], 'held')
        self.assertEqual((self.out / 'song.txt').read_text(), 'MANUAL EDIT')
        # Identical draft output does not certify freshness of changed evidence.
        another = self.root / 'another'
        export.export_song(self.source, another)
        self.audit['packet']['changes'] = ['Reviewed source again']
        self.write_packets()
        result = export.export_song(self.source, another)
        self.assertEqual(result['status'], 'held')
        self.assertIn('candidate_song_txt', result)

    def test_compound_alignment_is_not_guessed_or_whitespace_zipped(self):
        self.audit['packet']['verified_lines'][0]['source_text'] = 'जयमाता'
        self.write_packets()
        result = export.export_song(self.source, self.out)
        self.assertEqual(result['status'], 'held')
        self.assertTrue(any('source' in issue for issue in result['issues']))
        self.assertTrue((self.out / 'song.txt').exists())
        self.assertTrue((self.out / 'align.json').exists())
        with patch.object(song, 'WORK', self.out.parent):
            _, lines, _ = song.parse('test-song')
            self.assertEqual([row[2] for row in lines['a']['tokens']], ['', ''])
            self.assertEqual(lines['a']['src'], 'जयमाता')

    def test_timing_cannot_erase_returning_refrain_or_disguise_uncertainty(self):
        original = copy.deepcopy(self.timing)
        for alteration in ('missing-return', 'uncertain', 'repeats', 'nonfinite'):
            with self.subTest(alteration=alteration):
                self.timing = copy.deepcopy(original)
                if alteration == 'missing-return':
                    self.timing['sequence'].pop()
                elif alteration == 'uncertain':
                    self.timing['uncertain_occurrence_ids'] = ['occ-000']
                elif alteration == 'repeats':
                    self.timing['sequence'][0]['repeats'] = 3
                else:
                    self.timing['sequence'][0]['start'] = float('nan')
                self.write_packets()
                self.assertEqual(export.export_song(self.source, self.out)['status'], 'held')
                self.assertFalse((self.out / 'song.txt').exists())

    def test_gloss_cannot_drop_a_source_word(self):
        self.gloss['packet']['glosses'][0]['word_glosses'][1]['roman'] = 'devī'
        self.write_packets()
        result = export.export_song(self.source, self.out)
        self.assertEqual(result['status'], 'held')
        self.assertIn('gloss roman tokens differ', '\n'.join(result['issues']))

    def test_empty_packet_is_a_hold_without_a_partial_draft(self):
        (self.packet_dir / '04-glosses.json').write_text('{}')
        result = export.export_song(self.source, self.out)
        self.assertEqual(result['status'], 'held')
        self.assertFalse((self.out / 'song.txt').exists())

    def test_url_only_job_exports_blank_metadata_for_manual_review(self):
        (self.source / '.transcription/intake-job.json').write_text('{"slug": "test-song", "source": "https://example.org/audio"}')
        result = export.export_song(self.source, self.out)
        self.assertEqual(result['status'], 'manual-translation-required')
        with patch.object(song, 'WORK', self.out.parent):
            metadata, _, _ = song.parse('test-song')
            self.assertEqual(metadata['title'], '')
            self.assertEqual(metadata['subjects'], '')
            self.assertEqual(metadata['languages'], 'Hindi')
        review = json.loads(Path(result['review_json']).read_text())
        self.assertEqual(review['manual_metadata_fields'], ['title', 'subjects'])

    def test_merged_long_source_preserves_each_lines_source_language(self):
        for line in self.audit['packet']['verified_lines']:
            line['sourceLanguage'] = line.pop('language')
        self.write_packets()
        result = export.export_song(self.source, self.out)
        self.assertEqual(result['status'], 'manual-translation-required')
        with patch.object(song, 'WORK', self.out.parent):
            _, lines, _ = song.parse('test-song')
            self.assertEqual(lines['a']['lang'], 'hi')
            self.assertEqual(lines['b']['lang'], 'sa')
        self.audit['packet']['verified_lines'][1]['language'] = 'Punjabi'
        self.write_packets()
        result = export.export_song(self.source, self.root / 'conflict')
        self.assertEqual(result['status'], 'held')
        self.assertIn('conflicting sourceLanguage', '\n'.join(result['issues']))

    def test_unknown_source_or_gloss_remains_a_visible_hold(self):
        self.gloss['packet']['glosses'][0]['uncertainty'] = 'second word unclear'
        self.write_packets()
        result = export.export_song(self.source, self.out)
        self.assertEqual(result['status'], 'held')
        self.assertIn('second word unclear', '\n'.join(result['issues']))
        self.assertTrue(Path(result['review_json']).is_file())


if __name__ == '__main__':
    unittest.main()
