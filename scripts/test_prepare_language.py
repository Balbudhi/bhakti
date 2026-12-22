"""Use real qualification, projection, semantic caches and storage with synthetic inputs."""
import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import bhakti_shuffle_audio as audio
import bhakti_shuffle_profiles as profiles
import bhakti_shuffle_semantics as semantics
import song


class LanguagePreparation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.folder = self.root / 'songs/example'
        self.cache = self.root / 'work/example'
        self.folder.mkdir(parents=True)
        (self.root / 'data').mkdir()
        (self.folder / 'audio.m4a').write_bytes(b'synthetic identity')
        self.reader = {
            'SONG_META': {'languages': ['Hindi', 'Dogri'], 'subjectTags': [],
                          'sourceStatus': 'reviewed', 'translationStatus': 'gloss-derived literal',
                          'audioSources': [{'src': 'audio.m4a'}]},
            'SONG_LINES': {'a': {'source': 'मन', 'sourceLanguage': 'doi', 'roman': 'man',
                                 'english': 'mind', 'words': [{'roman': 'man', 'gloss': 'mind'}]}},
            'SONG_SEQUENCE': [{'ref': 'a', 'section': 'verse', 'repeats': 1}],
            'SONG_TIMINGS': [{'start': 0, 'end': 60}],
        }
        self.policy = profiles.read_json(song.ROOT / profiles.POLICY)
        self.rule = self.policy['methods']['semantic']
        self.rule['languageSupplements'] = {}
        self.taxonomy = {'schemaVersion': 1, 'vocabularyVersion': 1, 'concepts': []}
        self.registry = self.root / profiles.REVIEWS
        self.registry.write_text(json.dumps({'schemaVersion': 1, 'profiles': {}}))
        self.calls = []
        stub = SimpleNamespace(call=self.dispatch, provider_name=lambda: 'openrouter', key=lambda: '')
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.dict(os.environ))
        stack.enter_context(patch.dict(sys.modules, process_song_gemini=stub))
        stack.enter_context(patch.object(song, 'ROOT', self.root))
        stack.enter_context(patch.object(song, 'WORK', self.cache.parent))
        stack.enter_context(patch.object(song, 'listener', return_value=self.folder / 'audio.m4a'))
        self.measure = stack.enter_context(patch.object(audio, 'analyze_audio', side_effect=self.analyze))
        stack.enter_context(patch.object(audio, 'audio_summary', side_effect=lambda receipt: receipt))

    def analyze(self, path, *, expected_sha256, cache_path):
        receipt = {'inputHash': profiles.audio_input_hash(expected_sha256), 'mediaSha256': expected_sha256,
                   'assessment': 'measured', 'outcome': 'known', 'methodFingerprint': 'a' * 64,
                   'method': {'id': 'physical', 'version': 'physical-2',
                              'fingerprint': self.policy['methods']['audio']['fingerprint']},
                   'domain': {'codec': 'aac', 'sampleRate': 44100, 'channels': 2, 'durationSeconds': 60},
                   'physical': {'whole': {'rmsDbfs': -18}, 'profiles': {}}}
        cache_path.write_text(json.dumps(receipt))
        return receipt

    def dispatch(self, model, key, prompt, **options):
        self.calls.append(options['schema_name'])
        self.assertEqual(model, 'google/gemini-3.7-flash')
        self.assertIsNone(options['audio'])
        self.assertLessEqual(options['deadline_at'] - time.time(), 900)
        self.assertEqual([os.environ['BHAKTI_API_' + key] for key in
                          ['RUN_BUDGET_USD', 'RUN_MAX_CALLS', 'MAX_CONCURRENCY']], ['0.25', '4', '1'])
        self.assertEqual(Path(os.environ['BHAKTI_API_RUN_LEDGER']).parent, self.cache)
        packet = ({'assertions': [], 'unresolved': [{'facet': 'theme', 'reason': 'No supported theme in this vocabulary.'}], 'newConcepts': []}
                  if options['schema_name'].endswith('extraction')
                  else {'decisions': [], 'omissions': [], 'subjectRoleChecks': []})
        return {'packet': dict(packet, coverage={'complete': True, 'lineCount': 1})}

    def invoke(self, command):
        (self.root / profiles.POLICY).write_text(json.dumps(self.policy))
        (self.root / profiles.TAXONOMY).write_text(json.dumps(self.taxonomy))
        (self.folder / 'data.js').write_text('\n'.join(
            'window.' + key + '=' + json.dumps(value) + ';' for key, value in self.reader.items()))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(song.main([command, 'example']), 0)
        return out.getvalue()

    def register(self):
        path, = self.cache.glob('semantic/*/assessment.json')
        raw = profiles.read_json(path)
        part = profiles.stamp_qualification(semantics.semantic_summary(self.reader, self.taxonomy, raw),
                                            'semantic', self.policy)
        case = {'slug': 'example', 'languages': ['Hindi', 'Dogri'],
                'recordHash': profiles.digest(raw), 'summaryHash': profiles.digest(part),
                'review': {'kind': 'assistant-source-review', 'verdict': 'accept-exact-input',
                           'reason': 'Synthetic exact input review.'}}
        self.rule['languageSupplements'][raw['inputHash']] = case
        return path, case

    def test_unregistered_assess_cannot_dispatch_or_measure(self):
        with self.assertRaisesRegex(SystemExit, 'language'):
            self.invoke('assess')
        self.assertFalse(self.calls)
        self.measure.assert_not_called()

    def test_private_preparation_then_cache_only_assessment(self):
        original = self.registry.read_bytes()
        for _ in range(2):
            self.assertIn('review', self.invoke('prepare-language'))
        self.assertEqual(self.registry.read_bytes(), original)
        self.assertEqual(profiles.read_json(self.root / profiles.POLICY), self.policy)
        self.assertTrue((self.cache / 'audio.json').is_file())
        self.assertEqual(self.calls, ['bhakti_shuffle_extraction', 'bhakti_shuffle_review'])
        self.calls.clear()
        self.measure.reset_mock()
        self.register()
        with self.assertRaises(SystemExit):
            self.invoke('prepare-language')
        self.invoke('assess')
        self.assertEqual(len(profiles.read_json(self.registry)['profiles']), 1)
        self.invoke('assess')
        self.measure.assert_not_called()
        self.assertFalse(self.calls)

    def test_missing_or_invalid_review_cannot_recharge(self):
        self.invoke('prepare-language')
        path, case = self.register()
        self.calls.clear()
        self.measure.reset_mock()
        case['slug'] = 'different'
        with self.assertRaises(SystemExit):
            self.invoke('assess')
        case['slug'] = 'example'
        summary = case['summaryHash']
        case['summaryHash'] = 'f' * 64
        with self.assertRaisesRegex(SystemExit, 'qualification'):
            self.invoke('assess')
        case['summaryHash'] = summary
        audio_path = self.cache / 'audio.json'
        original = audio_path.read_bytes()
        audio_path.unlink()
        with self.assertRaises(SystemExit):
            self.invoke('assess')
        audio_path.write_bytes(original)
        (self.folder / 'audio.m4a').write_bytes(b'changed synthetic identity')
        with self.assertRaisesRegex(SystemExit, 'audio'):
            self.invoke('assess')
        (self.folder / 'audio.m4a').write_bytes(b'synthetic identity')
        path.unlink()
        for command in ('prepare-language', 'assess'):
            with self.subTest(command=command), self.assertRaises(SystemExit):
                self.invoke(command)
        self.taxonomy['vocabularyVersion'] += 1
        for command in ('prepare-language', 'assess'):
            with self.subTest(changed=command), self.assertRaises(SystemExit):
                self.invoke(command)
        self.reader['SONG_META']['languages'] = ['Hindi']
        with self.assertRaises(SystemExit):
            self.invoke('assess')
        self.assertFalse(self.calls)
        self.measure.assert_not_called()
        self.assertFalse(profiles.read_json(self.registry)['profiles'])

    def test_preparation_requires_new_language_and_all_other_bounds(self):
        for languages in ([], ['Hindi'], ['Dogri', 'Unknown']):
            self.reader['SONG_META']['languages'] = languages
            with self.subTest(languages=languages), self.assertRaises(SystemExit):
                self.invoke('prepare-language')
        self.reader['SONG_META']['languages'] = ['Dogri']
        for field, value in [('model', 'wrong'), ('maxLines', 0), ('maxTextBytes', 1),
                             ('qualified', False), ('projectionVersion', 0)]:
            with self.subTest(field=field), patch.dict(self.rule, {field: value}), self.assertRaises(SystemExit):
                self.invoke('prepare-language')
        self.reader['SONG_META']['sourceStatus'] = 'unchecked'
        with self.assertRaises(SystemExit):
            self.invoke('prepare-language')
        self.assertFalse(self.calls)
        self.measure.assert_not_called()

    def test_recognized_languages_outside_general_domain_can_be_prepared(self):
        self.reader['SONG_META']['languages'] = [
            'Pāli', 'Prakrit', 'Dogri', 'Malvi', 'English', 'Haryanvi', 'Hindavi', 'Maithili']
        self.assertIn('review', self.invoke('prepare-language'))
        self.assertFalse(profiles.read_json(self.registry)['profiles'])

    def test_bhojpuri_mixed_reader_requires_exact_review(self):
        self.reader['SONG_META']['languages'] = ['Bhojpuri', 'Hindi', 'Sanskrit']
        self.reader['SONG_LINES']['a']['sourceLanguage'] = 'bho'
        with self.assertRaisesRegex(SystemExit, 'language'):
            self.invoke('assess')
        self.assertFalse(self.calls)
        self.measure.assert_not_called()
        self.assertIn('review', self.invoke('prepare-language'))
        self.assertFalse(profiles.read_json(self.registry)['profiles'])
        self.assertFalse(self.rule['languageSupplements'])

    def test_supported_assess_dispatches_and_stores_once(self):
        self.reader['SONG_META']['languages'] = ['Hindi']
        self.reader['SONG_LINES']['a']['sourceLanguage'] = 'hi'
        self.invoke('assess')
        self.invoke('assess')
        self.assertEqual(len(profiles.read_json(self.registry)['profiles']), 1)
        self.assertEqual(len(self.calls), 2)
        self.measure.assert_called_once()
