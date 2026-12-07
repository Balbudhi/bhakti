"""Resolved finding echoes retain history without admitting new defects."""
import copy
import json
import unittest
import bhakti_translation_repair as repair
import test_scoped_translation_repair as scoped


class ReviewFindingHistoryTests(unittest.TestCase):
    def setUp(self):
        self.fixture = scoped.ScopedRepairTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.snapshot = self.fixture.prepare()
        self.prior = self.fixture.prior['findings']

    def packet(self):
        packet = self.fixture.review()
        packet['findings'] = copy.deepcopy(self.prior)
        return packet

    def validate(self, packet):
        repair.validate_response(self.snapshot, 'review', packet, findings=self.prior)

    def test_identical_resolved_or_rejected_echo_is_history(self):
        for status in ('resolved', 'rejected'):
            packet = self.packet()
            packet['dispositions'][0]['status'] = status
            before = copy.deepcopy(packet)
            self.validate(packet)
            self.assertEqual(packet, before)

    def test_changed_identity_content_is_rejected_for_every_verdict(self):
        for verdict in ('ready', 'needs-revision', 'needs-evidence'):
            packet = self.packet()
            packet['verdict'] = verdict
            packet['findings'][0]['detail'] += ' Changed claim.'
            with self.subTest(verdict=verdict), self.assertRaises(ValueError):
                self.validate(packet)

    def test_ready_blocks_new_retained_missing_duplicate_and_evidence(self):
        for kind in ('new', 'mixed', 'retained', 'missing', 'duplicate', 'evidence'):
            packet = self.packet()
            if kind in ('new', 'mixed'):
                new = {**self.prior[0], 'id': 'new-defect'}
                packet['findings'] = [new] if kind == 'new' else packet['findings'] + [new]
            elif kind == 'retained':
                packet['dispositions'][0]['status'] = 'retained'
            elif kind == 'missing':
                packet['dispositions'] = []
            elif kind == 'duplicate':
                packet['findings'] *= 2
            else:
                self.prior[0]['needs_evidence'] = True
                packet['findings'] = copy.deepcopy(self.prior)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                self.validate(packet)

    def test_integrated_run_and_export_preserve_raw_review(self):
        packet = self.packet()
        state, calls = self.fixture.run_packets([self.fixture.repaired(), packet])
        self.assertEqual(state['status'], 'reviewed-candidate', state)
        self.assertEqual(len(calls), 2)
        self.assertEqual(repair._read(self.fixture.run_dir / 'review.json'), packet)
        exported = repair.export_candidate(self.fixture.root, self.fixture.run_dir,
            contract=self.snapshot['contract'], catalog=self.fixture.catalog)
        self.assertEqual(exported['candidate']['SONG_LINES']['c'], self.snapshot['reader']['SONG_LINES']['c'])

    def next_round(self, disposition_status):
        fixture = scoped.ScopedRepairTests()
        fixture.setUp(); self.addCleanup(fixture.doCleanups)
        fixture.scope['editable_line_ids'] = ['a', 'b']
        fixture.prepare()
        first = fixture.repaired()
        new = {**fixture.finding(), 'id': 'new-b', 'line_id': 'b',
               'detail': 'The contextual Name popup needs clarification.'}
        reviewed = fixture.review()
        reviewed.update(verdict='needs-revision', findings=[fixture.finding(), new])
        reviewed['dispositions'][0]['status'] = disposition_status
        second = copy.deepcopy(first)
        second['patches'] = [{'line_id': 'b', 'words': [{'index': 0, 'gloss': 'the devotional Name'}]}]
        second['sense_decisions'][0]['contextual_reason'] = 'A newly asserted interpretation of the unchanged vehicle.'
        decision_b = copy.deepcopy(first['sense_decisions'][0])
        decision_b.update(line_id='b', chosen_meaning='the devotional Name',
                          contextual_reason='Name is the devotional object here.')
        decision_b['rendering']['active_meanings'][0]['text'] = 'the devotional Name'
        second['sense_decisions'].append(decision_b)
        second['dispositions'].append({'finding_id': 'new-b', 'line_id': 'b', 'status': 'resolved',
                                       'reason': 'The Name popup now gives its contextual meaning.'})
        final = fixture.review(); final['dispositions'] = copy.deepcopy(second['dispositions'])
        state, calls = fixture.run_packets([first, reviewed, second, final], max_calls=4, max_rounds=2)
        next_context = json.loads(calls[2]['prompt'].split('\nCONTEXT_JSON\n', 1)[1])
        return fixture, first, reviewed, state, calls, next_context

    def test_settled_echo_cannot_reopen_unchanged_sense_in_actual_next_repair(self):
        for status in ('resolved', 'rejected'):
            with self.subTest(status=status):
                fixture, first, review, state, calls, context = self.next_round(status)
                self.assertEqual(context['active_decision_finding_ids'], ['new-b'])
                self.assertEqual(context['prior_sense_decisions'], first['sense_decisions'])
                self.assertIn('preserve untouched prior rows exactly', calls[2]['prompt'])
                self.assertEqual([row['id'] for row in context['prior_findings']], ['image-a', 'new-b'])
                self.assertEqual(state['status'], 'failed', state)
                self.assertIn('untouched', state['reason'].lower())
                self.assertEqual(len(calls), 3)  # Refuse before a fresh review dispatch.
                self.assertEqual(repair._read(fixture.run_dir/'review.json'), review)

    def test_retained_history_and_new_finding_remain_active_in_actual_next_repair(self):
        fixture, first, review, state, calls, context = self.next_round('retained')
        self.assertEqual(context['active_decision_finding_ids'], ['image-a', 'new-b'])
        self.assertEqual(state['status'], 'reviewed-candidate', state)
        self.assertEqual(len(calls), 4)

    def test_active_history_helper_retains_unrepeated_open_findings(self):
        review = self.packet()
        review['findings'] = [{**self.prior[0], 'id': 'new-b'}]
        review['dispositions'][0]['status'] = 'retained'
        self.assertEqual(repair.active_review_finding_ids(review), ['image-a', 'new-b'])
        review['dispositions'][0]['status'] = 'resolved'
        self.assertEqual(repair.active_review_finding_ids(review), ['new-b'])


if __name__ == '__main__':
    unittest.main()
