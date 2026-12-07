import hashlib
import json
from pathlib import Path
import tempfile
import unittest

import bhakti_source_context as context


class SourceContextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def recording(self, slug, rows, singer='Other Singer'):
        path = self.root / 'songs' / slug / 'data.js'
        path.parent.mkdir(parents=True)
        path.write_text('window.SONG_META = ' + json.dumps({'singer': singer, 'credit': singer}) + ';\n'
            + 'window.SONG_LINES = ' + json.dumps(rows, ensure_ascii=False) + ';\n')
        return path

    def test_related_announcement_found_across_singers_unrelated_and_current_excluded(self):
        text = 'ताली की आवाज़ माँ के दरबार तक पहुँचे सभी हाथ ऊपर उठाइए'
        path = self.recording('related', {'spoken': {'source': text, 'roman': 'tālī kī āvāz māṃ ke darbār tak pahuṃce sabhī hāth ūpar uṭhāie'}})
        self.recording('unrelated', {'hymn': {'source': 'जय माता जय राम जय श्याम'}})
        self.recording('current', {'spoken': {'source': text}})
        found = context.source_context(self.root, [{'id': 'query', 'source_text': text}], singer='Current Singer', exclude_slug='current')
        self.assertEqual([r['slug'] for r in found], ['related'])
        self.assertEqual(found[0]['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
        self.assertEqual(found[0]['passages'][0]['source'], text)
        self.assertEqual(found[0]['passages'][0]['matched_query_ids'], ['query'])

    def test_iast_case_and_diacritics_match_and_artist_breaks_tie(self):
        for slug, singer in [('a-other', 'Someone'), ('z-same', 'Known Singer')]:
            self.recording(slug, {'x': {'source': 'सभी हाथ ऊपर उठाइए', 'roman': 'sabhī hāth ūpar uṭhāie'}}, singer)
        rows = context.source_context(self.root, [{'roman': 'SABHI HATH UPAR UTHAIE'}], singer='known singer')
        self.assertEqual([row['slug'] for row in rows], ['z-same', 'a-other'])

    def test_repeats_deduplicated_and_limits_deterministic(self):
        text = ' '.join(['सभी हाथ ऊपर उठाइए'] * 60)
        for number in range(8):
            self.recording(str(number), {'first': {'source': text}, 'repeat': {'source': text}})
        query = [{'id': 'x', 'source_text': 'सभी हाथ ऊपर उठाइए'}] * 10
        first = context.source_context(self.root, query, limit=20)
        self.assertEqual(first, context.source_context(self.root, query, limit=20))
        self.assertEqual(len(first), 5)
        self.assertTrue(all(len(row['passages']) == 1 for row in first))
        self.assertTrue(all(len(row['passages'][0]['source'].split()) <= 120 for row in first))
        self.assertLessEqual(sum(len(p['source'].split()) for r in first for p in r['passages']), 1000)

    def test_unsupported_javascript_skipped_without_execution_and_generic_overlap_excluded(self):
        path = self.recording('bad', {'x': {'source': 'सभी हाथ ऊपर उठाइए'}})
        path.write_text('window.SONG_META = JSON.parse("{}");\nwindow.SONG_LINES = {};')
        self.recording('generic', {'x': {'source': 'माँ की जय जय सच्चे दरबार की जय'}})
        self.assertEqual(context.source_context(self.root, [{'source_text': 'माँ के चरणों में ध्यान लगाओ'}]), [])

    def test_current_sewa_announcement_pattern_outranks_short_generic_devotion(self):
        query = 'ताली सभी हाथ खोल के लगाएं, ढीली ताली नहीं, ताली की आवाज़ माँ के दरबार तक पहुंचे। [uncertain: मेरे] बहुत सारे भक्त जन अपने-अपने हाथ ऊपर उठा कर सभी माँ के चरणों में अपनी-अपनी हाजिरी दीजिए। हाथ सभी ऊपर। माँ भगवती आप भक्तों की हाजिरी स्वीकार करे, आपकी झोलियां भरे, आपकी मुरादें पूरी करे, आपका जीवन खुशियों से भर दे। ताली सभी।'
        parallel = 'लगातार सभी हाथ खोल कर के, ढीली ताली नहीं, ताली की आवाज़ माँ के दरबार तक पहुँचे, एक बार सभी भक्तजन अपने-अपने हाथ ऊपर उठा कर के सभी माँ के चरणों में अपनी-अपनी हाज़िरी दीजिए, हाथ सभी ऊपर, माँ भगवती आप भक्तों की हाज़िरी स्वीकार करें, आपकी झोलियाँ भरें, आपकी मुरादें पूरी करें, आपका जीवन खुशियों से भर दे।'
        self.recording('z-announcement', {'spoken': {'source': parallel}})
        self.recording('a-formula', {'short': {'source': 'बोल साँचे दरबार की जय'}})
        found = context.source_context(self.root, [{'id': 'spk-tali-haziri', 'source_text': query},
            {'source_text': 'बोल साँचे दरबार की जय'}], limit=1)
        self.assertEqual(found[0]['slug'], 'z-announcement')
        self.assertEqual(found[0]['passages'][0]['source'], parallel)


if __name__ == '__main__':
    unittest.main()
