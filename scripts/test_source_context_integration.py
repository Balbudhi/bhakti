"""Local comparison snapshots enter the actual audit request once, before audio."""
import copy
import json
import unittest
from unittest.mock import patch

import bhakti_pipeline as pipeline
import bhakti_source_context as context
import bhakti_source_stages as stages
import test_source_bootstrap_design as fixtures


class SourceContextIntegration(unittest.TestCase):
    def setUp(self):
        self.f = fixtures.SourceStageTests(methodName='runTest')
        self.f.setUp()
        self.addCleanup(self.f.doCleanups)
        self.raw = self.f.transcribe()
        self.path = self.f.song / '.transcription/pipeline/local-source-context.json'
        self.comparisons = [{'slug': 'parallel', 'source_file': 'songs/parallel/data.js',
                             'passages': [{'line_id': 'speech', 'source_text': 'सभी भक्त जन हाथ ऊपर'}]}]

    def test_fresh_audit_freezes_context_before_dispatch(self):
        original = self.f.provider
        def provider(model, key, prompt, **kwargs):
            self.assertTrue(self.path.is_file())
            self.assertEqual(json.loads(self.path.read_text())['comparisons'], self.comparisons)
            self.assertIn('सभी भक्त जन हाथ ऊपर', prompt)
            self.assertIn('Reconsider the whole phrase', prompt)
            return original(model, key, prompt, **kwargs)
        with patch.object(context, 'source_context', return_value=self.comparisons) as lookup, \
                patch.object(pipeline.gemini, 'call', side_effect=provider):
            result = self.f.audit(self.raw)
        self.assertFalse(result['packet']['uncertainties'])
        lookup.assert_called_once()

    def test_cached_audit_reuses_snapshot_without_rescanning_library(self):
        with patch.object(context, 'source_context', return_value=self.comparisons):
            accepted = self.f.audit(self.raw)
        before = self.path.read_bytes()
        unrelated = self.f.song.parent / 'unrelated/data.js'
        unrelated.parent.mkdir(); unrelated.write_text('new unrelated reader')
        with patch.object(context, 'source_context', side_effect=AssertionError('No rescan')), \
                patch.object(pipeline.gemini, 'call', side_effect=AssertionError('No paid replay')):
            self.assertEqual(self.f.audit(self.raw), accepted)
        self.assertEqual(self.path.read_bytes(), before)

    def test_historical_audit_route_retains_original_request_identity(self):
        witness = None
        local = copy.copy(self.f.options)
        local.source_stage_request = pipeline.audited_source_request_contract(self.raw, witness, untrusted_draft=False)
        inputs = {'draft': self.raw['packet'], 'witness': witness, 'untrusted_draft': False}
        accepted = stages._run(pipeline, self.f.song, self.f.audio, 'audit', inputs, local,
                               lambda _: {'packet': fixtures.packet(audit=True)})
        target = self.f.song / '.transcription/pipeline/02-transcript-audit.json'
        before = target.read_bytes()
        with patch.object(context, 'source_context', side_effect=AssertionError('Historical route must not rescan')), \
                patch.object(pipeline.gemini, 'call', side_effect=AssertionError('Historical route must not replay')):
            self.assertEqual(self.f.audit(self.raw), accepted)
        self.assertFalse(self.path.exists())
        self.assertEqual(target.read_bytes(), before)

    def test_corrupted_or_deleted_snapshot_refuses_cached_acceptance(self):
        with patch.object(context, 'source_context', return_value=self.comparisons):
            self.f.audit(self.raw)
        original = self.path.read_bytes()
        snapshot = json.loads(original)
        snapshot['comparisons'] = []
        self.path.write_text(json.dumps(snapshot))
        with patch.object(context, 'source_context', side_effect=AssertionError('No rescan')), \
                patch.object(pipeline.gemini, 'call', side_effect=AssertionError('No paid replay')):
            with self.assertRaisesRegex(ValueError, 'snapshot changed'):
                self.f.audit(self.raw)
            self.path.unlink()
            with self.assertRaisesRegex(ValueError, 'inputs changed'):
                self.f.audit(self.raw)


if __name__ == '__main__':
    unittest.main()
