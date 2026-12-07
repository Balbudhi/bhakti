import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import bhakti_handoff_annotations as annotations


class HandoffAnnotationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.song = Path(self.tmp.name) / 'song'
        self.path = self.song / '.transcription/pipeline/02-transcript-audit.json'
        self.path.parent.mkdir(parents=True)
        self.audit = {'packet': {'verified_lines': [{'id': 'inv', 'language': 'pa-hi',
            'kind': 'invocation', 'source_text': 'ਜੈਕਾਰਾ ਮੇਰੀ ਸ਼ੇਰਾਂਵਾਲੀ ਮਈਆ ਜੀ ਦਾ', 'roman': 'Jaikārā merī Śerāṃvālī Maīā jī dā'}],
            'performance_order': [{'line_id': 'inv', 'occurrence': 1}]}}
        self.path.write_text(json.dumps(self.audit, ensure_ascii=False))

    def test_review_changes_only_projected_language_and_adds_bound_input(self):
        original = self.path.read_bytes()
        result = annotations.review_language(self.song, 'inv', 'pa', 'Punjabi grammatical construction ending dā')
        projected = annotations.project_audit(self.song, self.audit)
        expected = copy.deepcopy(self.audit)
        expected['packet']['verified_lines'][0].update(language='pa', sourceLanguage='pa')
        self.assertEqual(projected, expected)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertEqual(result['audit_sha256'], hashlib.sha256(original).hexdigest())
        self.assertIn('handoff-language-review.json', annotations.handoff_input_paths(self.song))
        self.assertEqual(annotations.review_language(self.song, 'inv', 'pa', 'Punjabi grammatical construction ending dā'), result)

    def test_changed_source_before_fields_or_extra_override_fields_hold(self):
        annotations.review_language(self.song, 'inv', 'pa', 'Punjabi construction')
        review_path = self.song / '.transcription/handoff-language-review.json'
        saved = json.loads(review_path.read_text())
        for mutate in [lambda r: r.update(audit_sha256='wrong'),
                       lambda r: r['corrections'][0]['before'].update(language='hi'),
                       lambda r: r['corrections'][0].update(source_text='invented')]:
            value = copy.deepcopy(saved); mutate(value); review_path.write_text(json.dumps(value))
            with self.assertRaises(ValueError): annotations.project_audit(self.song, self.audit)
        review_path.write_text(json.dumps(saved))
        self.path.write_text(self.path.read_text() + '\n')
        with self.assertRaises(ValueError): annotations.project_audit(self.song, self.audit)


if __name__ == '__main__': unittest.main()
