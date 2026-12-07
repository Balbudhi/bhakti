"""Facade contract: private preparation, immutable run limits and scoped refresh.

Real files/ledger/CLI are exercised; only acquisition, audio analysis and paid
provider stages are replaced. These tests do not certify provider quality.
"""
import argparse
import contextlib
import io
import json
import os
import subprocess
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import bhakti_intake as intake


class IntakeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / 'voice.m4a'
        self.source.write_bytes(b'local-test-audio')
        self.jobs = [{'slug': 'test-song', 'source': str(self.source), 'title': 'Test'}]
        self.run = self.root / '.transcription/intake-runs/test'
        self.options = intake.make_options(self.run, model='google/gemini-4-neon', workers=2, budget_usd=5)
        self.calls = []
        self.patches = []
        self.addCleanup(self.tmp.cleanup)
        self.mock('gemini.provider_name', return_value='openrouter')
        self.mock('pipeline.intake', side_effect=self.acquire)
        for name in ('detect_youtube_trim', 'require_trim_adoption', 'apply_lossless_trim'):
            self.mock('pipeline.' + name, return_value={})
        self.mock('pipeline.preferred_listener_audio', side_effect=lambda p:p/'audio.m4a')
        self.mock('pipeline.transcript', side_effect=lambda *a:self.stage('source', a[0], '01-transcript.json'))
        self.mock('pipeline.audit_transcript', side_effect=lambda *a:self.stage('audit', a[0], '02-transcript-audit.json'))
        self.mock('pipeline.align', side_effect=lambda *a:self.stage('timing', a[0], '03-timing.json'))
        self.mock('pipeline.gloss', side_effect=lambda *a:self.stage('gloss', a[0], '04-glosses.json'))
        self.mock('export_one', return_value={'status':'manual-translation-required'})
        self.mock('pipeline.complete_semantics', side_effect=AssertionError('automatic English forbidden'))
        self.mock('pipeline.generate', side_effect=AssertionError('public reader forbidden'))

    def mock(self, target, **kw):
        p = patch('bhakti_intake.' + target, **kw)
        obj = p.start(); self.addCleanup(p.stop)
        return obj

    def acquire(self, job, *, force, song_dir, acquisition_deadline_at):
        self.assertTrue(job['_keep_original'])
        song_dir.mkdir(parents=True, exist_ok=True)
        (song_dir/'audio.m4a').write_bytes(b'local-test-audio')
        return song_dir, {'source_file':'voice.m4a'}

    def stage(self, name, song_dir, filename):
        target = song_dir/'.transcription/pipeline'/filename
        if target.exists():
            return json.loads(target.read_text())
        self.calls.append(name)
        result = {'packet': {'verified_lines': []}, 'status':'review-required'}
        intake.write(target, result)
        return result

    def start(self):
        return intake.prepare(self.root, self.jobs, self.options)

    def test_private_prepare_resume_no_translation_and_stable_ledger(self):
        self.start()
        self.assertFalse((self.root/'songs').exists())
        before = intake.read(self.run/'run.json')
        intake.resume(self.root, self.run)
        after = intake.read(self.run/'run.json')
        self.assertEqual(before, after)
        self.assertEqual(self.calls, ['source','audit','timing','gloss'])
        status = intake.status(self.run)
        self.assertEqual(status['songs'][0]['status'], 'manual-translation-required')
        self.assertEqual(status['budget_usd'], 5)
        self.assertEqual(status['calls'], 0)

    def test_language_review_is_scoped_and_does_not_replay_paid_stages(self):
        self.start()
        song_dir = self.run / 'songs/test-song'
        audit_path = song_dir / '.transcription/pipeline/02-transcript-audit.json'
        intake.write(audit_path, {'packet': {'verified_lines': [
            {'id': 'inv', 'source_text': 'ਜੈਕਾਰਾ ਸ਼ੇਰਾਂਵਾਲੀ ਦਾ',
             'roman': 'jaikārā śerāṃvālī dā', 'language': 'pa-hi', 'kind': 'invocation'}]}})
        state_path = self.run / 'statuses/test-song.json'
        state = intake.read(state_path)
        state['packet_sha256'] = intake._packet_identity(song_dir)
        intake.write(state_path, state)
        before = audit_path.read_bytes()
        calls = list(self.calls)
        with self.assertRaisesRegex(ValueError, 'not in this run'):
            intake.review_language(self.root, self.run, 'other', line_id='inv',
                                   language='pa', reason='Punjabi construction')
        intake.review_language(self.root, self.run, 'test-song', line_id='inv',
                               language='pa', reason='Punjabi construction ending in dā')
        from bhakti_handoff_annotations import project_audit
        projected = project_audit(song_dir, intake.read(audit_path))
        self.assertEqual(projected['packet']['verified_lines'][0]['language'], 'pa')
        self.assertEqual(audit_path.read_bytes(), before)
        self.assertEqual(self.calls, calls)
        staged = self.run / 'staging/test-song/state.json'
        intake.write(staged, {'status': 'staged'})
        with self.assertRaisesRegex(ValueError, 'staged'):
            intake.review_language(self.root, self.run, 'test-song', line_id='inv',
                                   language='hi', reason='Must not alter staged input')

    def test_preflight_conflicts_before_effects(self):
        published = self.root/'songs/test-song/data.js'
        published.parent.mkdir(parents=True); published.write_text('keep')
        with self.assertRaisesRegex(ValueError, 'published'):
            self.start()
        self.assertFalse(self.run.exists())
        self.assertEqual(published.read_text(), 'keep')

    def test_changed_source_rejected_before_reuse(self):
        self.start()
        self.source.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'changed'):
            intake.resume(self.root, self.run)
        self.assertEqual(self.calls, ['source','audit','timing','gloss'])

    def test_targeted_refresh_preserves_unaffected_and_history(self):
        self.start()
        ledger = intake.read(self.run/'api-ledger.json')
        intake.refresh(self.root, self.run, 'test-song', 'timing')
        self.assertEqual(self.calls, ['source','audit','timing','gloss','timing'])
        intake.refresh(self.root, self.run, 'test-song', 'gloss')
        self.assertEqual(self.calls[-1], 'gloss')
        intake.refresh(self.root, self.run, 'test-song', 'source')
        self.assertEqual(self.calls[-4:], ['source','audit','timing','gloss'])
        self.assertEqual(ledger, intake.read(self.run/'api-ledger.json'))
        self.assertEqual(len(list((self.run/'history/test-song').iterdir())), 3)

    def test_unknown_charge_blocks_refresh_without_mutation(self):
        self.start()
        ledger = intake.read(self.run/'api-ledger.json')
        ledger['blocked'] = True
        intake.write(self.run/'api-ledger.json', ledger)
        with self.assertRaisesRegex(ValueError, 'blocked'):
            intake.refresh(self.root, self.run, 'test-song', 'source')
        self.assertFalse((self.run/'history').exists())

    def test_failed_song_is_held_and_other_work_completes(self):
        self.mock('pipeline.transcript', side_effect=RuntimeError('source uncertain'))
        self.start()
        state = intake.status(self.run)
        self.assertEqual(state['songs'][0]['status'], 'held')
        self.assertIn('source uncertain', state['songs'][0]['error'])

    def test_unresolved_timing_exposes_exact_issue_and_retained_evidence(self):
        evidence = self.run / 'songs/test-song/.transcription/pipeline/route-state.json'
        issues = [{'kind':'timing_uncertainty', 'timing_id':'occ-013-r03', 'detail':'First syllable unresolved'}]
        failure = intake.routes.UnitUnresolved('timing:occ-000:occ-050', 'quality failure', issues, evidence)
        self.mock('pipeline.align', side_effect=failure)
        result = self.start()
        row = intake.status(self.run)['songs'][0]
        self.assertEqual(row['status'], 'held')
        self.assertEqual(row['error'], str(failure))
        self.assertEqual(row['error_type'], 'UnitUnresolved')
        self.assertEqual(row['category'], 'review_required')
        self.assertEqual(row['issues'], issues)
        self.assertEqual(row['evidence_path'], str(evidence))
        self.assertEqual(row['unit_id'], failure.unit_id)
        self.assertEqual(intake.status(self.run)['calls'], 0)
        self.assertNotIn('gloss', self.calls)

    def test_source_escalation_retains_run_limits_and_prepared_peer_state(self):
        self.start()
        before_run = intake.read(self.run / 'run.json')
        before_state = intake.read(self.run / 'statuses/test-song.json')
        def evidence_only(song_dir, raw, audio, options, **span):
            self.assertEqual(options.model, 'google/gemini-4-neon')
            self.assertEqual(options.budget_usd, 5)
            self.assertEqual(options.unit_deadline_at, before_run['deadline_at'])
            self.assertEqual(span, {'start': 75, 'end': 98, 'line_ids': ['speech'],
                                    'model': 'google/gemini-4-carbon'})
            self.assertEqual(audio, song_dir / 'audio.m4a')
            self.assertEqual(raw, intake.read(song_dir / '.transcription/pipeline/01-transcript.json'))
        with patch('bhakti_source_escalation.escalate_source_span', side_effect=evidence_only) as operation:
            intake.escalate_source(self.root, self.run, 'test-song', start=75, end=98, line_ids=['speech'])
        operation.assert_called_once()
        self.assertEqual(intake.read(self.run / 'run.json'), before_run)
        self.assertEqual(intake.read(self.run / 'statuses/test-song.json'), before_state)
        self.assertEqual(self.calls, ['source', 'audit', 'timing', 'gloss'])

    def test_source_escalation_blocks_unknown_ledger_before_dispatch(self):
        self.start()
        ledger = intake.read(self.run / 'api-ledger.json')
        ledger['blocked'] = True
        intake.write(self.run / 'api-ledger.json', ledger)
        with patch('bhakti_source_escalation.escalate_source_span') as operation:
            with self.assertRaisesRegex(ValueError, 'blocked'):
                intake.escalate_source(self.root, self.run, 'test-song', start=75, end=98, line_ids=['speech'])
        operation.assert_not_called()

    def test_timing_resolution_uses_original_allowance_and_marks_only_changed_packet(self):
        self.start()
        before_run = intake.read(self.run / 'run.json')
        before_ledger = intake.read(self.run / 'api-ledger.json')
        before_status = intake.read(self.run / 'statuses/test-song.json')
        calls = []
        def resolve(song_dir, audited, audio, options, **span):
            calls.append(span)
            self.assertEqual(options.unit_deadline_at, before_run['deadline_at'])
            self.assertEqual(options.budget_usd, 5)
            self.assertEqual(options.run_dir, self.run.resolve())
            self.assertEqual(audited, intake.read(song_dir / '.transcription/pipeline/02-transcript-audit.json'))
            self.assertEqual(audio, song_dir / 'audio.m4a')
            if len(calls) == 2:
                intake.write(song_dir / '.transcription/pipeline/03-timing.json', {'resolved': ['occ-013-r03']})
            return {'resolved': ['occ-013-r03']}
        with patch.dict('sys.modules', {'bhakti_timing_resolution': SimpleNamespace(resolve_timing=resolve)}):
            intake.resolve_timing(self.root, self.run, 'test-song', start=104, end=148.5, timing_ids=['occ-013-r03'])
            self.assertEqual(intake.read(self.run / 'statuses/test-song.json'), before_status)
            result = intake.resolve_timing(self.root, self.run, 'test-song', start=104, end=148.5, timing_ids=['occ-013-r03'])
        self.assertEqual(result['songs'][0]['status'], 'timing-reviewed')
        self.assertEqual(result['songs'][0]['next'], 'resume')
        self.assertEqual(calls, [{'start':104, 'end':148.5, 'timing_ids':['occ-013-r03']}] * 2)
        self.assertEqual(intake.read(self.run / 'run.json'), before_run)
        self.assertEqual(intake.read(self.run / 'api-ledger.json'), before_ledger)
        self.assertEqual(self.calls, ['source', 'audit', 'timing', 'gloss'])

    def test_timing_resolution_refuses_staging_before_dispatch(self):
        self.start()
        intake.write(self.run / 'staging/test-song/state.json', {'status':'pending'})
        def forbidden(*args, **kwargs):
            self.fail('staged song reached timing helper')
        with patch.dict('sys.modules', {'bhakti_timing_resolution': SimpleNamespace(resolve_timing=forbidden)}):
            with self.assertRaisesRegex(ValueError, 'staged'):
                intake.resolve_timing(self.root, self.run, 'test-song', start=104, end=148.5, timing_ids=['occ-013-r03'])

    def test_timing_resolution_cli_forwards_repeatable_ids(self):
        with patch.object(intake, 'resolve_timing', create=True, return_value={'songs':[{'status':'timing-reviewed'}]}) as resolve, \
                contextlib.redirect_stdout(io.StringIO()):
            code = intake.main(['resolve-timing', str(self.run), 'test-song', '--start', '104', '--end', '148.5',
                '--timing-id', 'occ-013-r03', '--timing-id', 'occ-013-r04'])
        self.assertEqual(code, 0)
        resolve.assert_called_once_with(intake.ROOT, self.run, 'test-song', start=104., end=148.5,
                                        timing_ids=['occ-013-r03', 'occ-013-r04'])

    def test_timing_resolution_cli_forwards_context_and_partial_hold_preserves_status(self):
        context = self.root / 'pickup-context.json'
        with patch.object(intake, 'resolve_timing', return_value={}) as resolve, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(intake.main(['resolve-timing', str(self.run), 'test-song', '--start', '104', '--end', '148.5',
                '--timing-id', 'occ-013-r03', '--context-file', str(context)]), 0)
        self.assertEqual(resolve.call_args.kwargs['context_file'], context)
        self.start()
        before = intake.read(self.run / 'statuses/test-song.json')
        with patch('bhakti_timing_resolution.resolve_timing', side_effect=ValueError('Remaining held timing IDs: other')) as operation:
            with self.assertRaisesRegex(ValueError, 'Remaining held'):
                intake.resolve_timing(self.root, self.run, 'test-song', start=104, end=148.5,
                    timing_ids=['occ-013-r03'], context_file=context)
        self.assertEqual(operation.call_args.kwargs['context_file'], context)
        self.assertEqual(intake.read(self.run / 'statuses/test-song.json'), before)

    def test_external_ledger_status_and_resume_without_environment(self):
        external = self.root/'.transcription/shared/ledger.json'
        with patch.dict(os.environ, {'BHAKTI_API_RUN_LEDGER':str(external)}):
            self.start()
        before = intake.read(external)
        self.assertEqual(intake.status(self.run)['budget_usd'], 5)
        intake.resume(self.root, self.run)
        self.assertEqual(intake.read(external), before)
        self.assertFalse((self.run/'api-ledger.json').exists())

    def test_unknown_cached_media_refused_and_known_media_tamper_held(self):
        folder = self.run/'songs/test-song'
        folder.mkdir(parents=True)
        (folder/'audio.m4a').write_bytes(b'other recording')
        self.start()
        self.assertIn('unowned', intake.status(self.run)['songs'][0]['error'])
        self.assertEqual(self.calls, [])
        # A subsequent clean run detects modification after a valid acquisition.
        self.run = self.root/'.transcription/intake-runs/clean'
        self.options = intake.make_options(self.run)
        self.start()
        (self.run/'songs/test-song/audio.m4a').write_bytes(b'tampered')
        intake.resume(self.root, self.run)
        self.assertIn('media', intake.status(self.run)['songs'][0]['error'])

    def test_adoption_copies_only_media_and_is_idempotent(self):
        self.start()
        result = intake.adopt(self.root, self.run, 'test-song')
        self.assertEqual(result['status'], 'adopted')
        self.assertEqual((self.root/'songs/test-song/audio.m4a').read_bytes(), b'local-test-audio')
        self.assertFalse((self.root/'songs/test-song/data.js').exists())
        self.assertFalse((self.root/'songs/test-song/.transcription/pipeline').exists())
        self.assertTrue(intake.adopt(self.root, self.run, 'test-song')['cached'])
        (self.root/'songs/test-song/keep.txt').write_text('owner work')
        with self.assertRaisesRegex(ValueError, 'conflict'):
            intake.adopt(self.root, self.run, 'test-song')


    def test_rate_limit_pauses_queued_acquisition_and_export_rejects_changed_packets(self):
        attempted = []
        def limited(job, **kwargs):
            attempted.append(job['slug'])
            raise RuntimeError('HTTP 429 rate limited')
        self.mock('pipeline.intake', side_effect=limited)
        intake.prepare(self.root, self.jobs + [{**self.jobs[0], 'slug':'other-song'}], self.options)
        self.assertEqual(len(attempted), 1)
        self.assertTrue(all(row['category']=='rate_limited' for row in intake.status(self.run)['songs']))

    def test_refresh_focus_is_bound_retained_per_stage_and_cleared_downstream(self):
        self.start()
        intake.refresh(self.root,self.run,'test-song','source',focus='Check whether the opening word repeats.')
        first = intake._song_dir(self.run,'test-song')
        focus = intake.read(first/'.transcription/review-focus.json')
        self.assertEqual(focus['source']['text'],'Check whether the opening word repeats.')
        intake.refresh(self.root,self.run,'test-song','timing',focus='Check occ-004 first syllable.')
        second = intake._song_dir(self.run,'test-song')
        self.assertEqual(set(intake.read(second/'.transcription/review-focus.json')), {'source','timing'})
        intake.refresh(self.root,self.run,'test-song','source',focus='Check the final response.')
        third = intake._song_dir(self.run,'test-song')
        self.assertEqual(set(intake.read(third/'.transcription/review-focus.json')), {'source'})
        self.assertEqual(intake.read(first/'.transcription/review-focus.json'),focus)
        with self.assertRaisesRegex(ValueError,'4000'):
            intake.refresh(self.root,self.run,'test-song','source',focus='x'*4001)
        self.assertEqual(intake._song_dir(self.run,'test-song'),third)

    def test_invalid_workers_and_duplicate_slug(self):
        with self.assertRaises(ValueError):
            intake.make_options(self.run, workers=6)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            intake.prepare(self.root, self.jobs+self.jobs, self.options)
        self.assertFalse(self.run.exists())


class ActualAcquisitionTest(unittest.TestCase):
    def test_real_pending_receipt_resumes_missing_compatibility_and_rejects_conflict(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = 'https://www.youtube.com/watch?v=abcdefghijk'
            song_dir = root/'song'
            fixture = root/'fixture'
            fixture.mkdir()
            for name, codec in [('audio.webm','libopus'),('audio.m4a','aac')]:
                subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=frequency=440:duration=0.2',
                                '-c:a',codec,str(fixture/name)],check=True)
            calls = []
            fail_compatibility = True
            def download(arguments, **kwargs):
                nonlocal fail_compatibility
                self.assertIsNotNone(kwargs['deadline_at'])
                calls.append(arguments)
                filename = 'audio.m4a' if 'bestaudio[ext=m4a]' in arguments else 'audio.webm'
                if filename == 'audio.m4a' and fail_compatibility:
                    raise RuntimeError('HTTP 429')
                (song_dir/filename).write_bytes((fixture/filename).read_bytes())
            job = {'slug':'song','source':source,'_keep_original':True,
                   '_source_metadata':{'id':'abcdefghijk','webpage_url':source}}
            intake.write(song_dir/'.transcription/acquisition-job.json', job)
            with patch('bhakti_pipeline.acquisition_command', side_effect=download):
                with self.assertRaisesRegex(RuntimeError, '429'):
                    intake.pipeline.intake(job, force=False, song_dir=song_dir, acquisition_deadline_at=9999999999)
                original = (song_dir/'audio.webm').read_bytes()
                with self.assertRaisesRegex(ValueError, 'identity changed'):
                    intake.pipeline.intake({**job,'source':'https://www.youtube.com/watch?v=zyxwvutsrqp'},
                        force=False, song_dir=song_dir, acquisition_deadline_at=9999999999)
                fail_compatibility = False
                _, receipt = intake.pipeline.intake(job, force=False, song_dir=song_dir, acquisition_deadline_at=9999999999)
            self.assertEqual(receipt['native_audio']['status'], 'ready')
            self.assertEqual((song_dir/'audio.webm').read_bytes(), original)
            self.assertEqual(sum('bestaudio' in call for call in calls), 1)
            self.assertEqual(len(calls), 3)
            intake.pipeline.native_audio_sources(song_dir, receipt, required=True)

    def test_adopted_media_builds_with_real_manual_reader(self):
        import contextlib
        import io
        import wave
        import song
        import bhakti_intake_export
        from test_bhakti_intake_export import ExportTests
        fixture = ExportTests()
        fixture.setUp()
        try:
            root = fixture.root
            run = root/'.transcription/intake-runs/example'
            prepared = run/'songs/test-song'
            prepared.parent.mkdir(parents=True)
            fixture.source.rename(prepared)
            fixture.source = prepared
            with wave.open(str(prepared/'audio.wav'), 'wb') as audio:
                audio.setnchannels(1); audio.setsampwidth(2); audio.setframerate(8000)
                audio.writeframes(b'\0\0' * 8000 * 30)
            original = root/'original.wav'
            original.write_bytes((prepared/'audio.wav').read_bytes())
            jobs = intake._jobs(root, [{'slug':'test-song','source':str(original)}])
            intake.write(run/'intake.json', {'version':1,'jobs':jobs,'options':intake._settings(intake.make_options(run))})
            intake.write(prepared/'.transcription/media-ready.json', intake._media_identity(prepared))
            intake.write(run/'statuses/test-song.json', {'stage':'export','packet_sha256':intake._packet_identity(prepared)})
            out = root/'.transcription/songs/test-song'
            bhakti_intake_export.export_song(prepared, out)
            text = (out/'song.txt').read_text().replace('\nen:\n','\nen: {0:Victory, }{1:Mother}\n',1)
            text = text.replace('\nen:\n','\nen: {0:Homage, }{1:homage.}\n',1)
            (out/'song.txt').write_text(text)
            intake.adopt(root,run,'test-song')
            (root/'data').mkdir()
            (root/'data/media.json').write_text('{"songs":{}}')
            (root/'data/song_tag_overrides.json').write_text('{"version":1,"songs":{}}')
            with patch.object(song,'ROOT',root), patch.object(song,'MAIN',root), patch.object(song,'WORK',out.parent), contextlib.redirect_stdout(io.StringIO()):
                song.build('test-song')
            content = (root/'songs/test-song/data.js').read_text()
            starts = json.loads(content.split('window.SONG_TIMINGS = ')[1].split(';')[0])
            self.assertEqual([row['start'] for row in starts], [1.2,12,20])
        finally:
            fixture.doCleanups()

    def test_downloader_is_pinned_and_deadline_bounded(self):
        with patch.dict(os.environ, {}, clear=False), patch('bhakti_pipeline.shutil.which',return_value='/bin/uv'), \
                patch('bhakti_pipeline.subprocess.run',return_value=subprocess.CompletedProcess([],0,'{}','')) as call:
            os.environ.pop('BHAKTI_YTDLP',None)
            intake.pipeline.acquisition_command(['--skip-download','URL'], deadline_at=intake.time.time()+5)
            arguments = call.call_args
            self.assertIn('yt-dlp==2026.12.06', arguments.args[0])
            self.assertLessEqual(arguments.kwargs['timeout'], 5)


class ReviewFocusRequestTests(unittest.TestCase):
    def test_source_whole_segment_prompt_and_fingerprint_are_bound(self):
        import copy
        import bhakti_source_stages as stages
        from types import SimpleNamespace
        options = SimpleNamespace(model='google/gemini-4-neon', timeout=1,
            review_focus={'source':'Was the final response omitted?'})
        request = intake.pipeline.transcript_request_contract({})
        focused = intake.pipeline.focused_request(request,options,'source')
        self.assertIn('Was the final response omitted?', focused['prompt'])
        self.assertIn('not authoritative evidence', focused['prompt'])
        self.assertNotIn('review_focus',request)
        self.assertIs(intake.pipeline.focused_request(request,SimpleNamespace(),'source'),request)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary); audio = path/'audio.m4a'; audio.write_bytes(b'identity')
            a = copy.copy(options); a.source_stage_request=request
            b = copy.copy(options); b.source_stage_request=focused
            self.assertNotEqual(stages._state_identity(intake.pipeline,path,audio,'transcript',{},a),
                                stages._state_identity(intake.pipeline,path,audio,'transcript',{},b))
            captured = []
            def stop_before_provider(*args):
                captured.append(args[-1].source_stage_request)
                raise RuntimeError('captured segment')
            with patch.object(stages,'_state_identity',side_effect=stop_before_provider), self.assertRaisesRegex(RuntimeError,'captured segment'):
                stages.segment_request(intake.pipeline,path,audio,audio,'transcript-segment',{'index':0},request,options)
            self.assertEqual(captured[0],focused)
        with patch.object(intake.pipeline.gemini,'key',return_value='test'), patch.object(intake.pipeline.gemini,'call',return_value={}) as call:
            intake.pipeline.source_request_call(focused,Path('unused.m4a'),options)
            self.assertEqual(call.call_args.args[2],focused['prompt'])

    def test_gloss_actual_request_and_cache_identity_include_disputed_question(self):
        from test_translation_cache_identity import TranslationCacheIdentityTests
        fixture = TranslationCacheIdentityTests()
        fixture.setUp()
        try:
            before = fixture.gloss()
            fixture.options.review_focus = {'gloss':'Does this word mean longing in this line?'}
            after = fixture.gloss()
            self.assertNotEqual(before['fingerprint'],after['fingerprint'])
            self.assertIn('Does this word mean longing in this line?',fixture.calls[-1][1])
            count = len(fixture.calls)
            self.assertEqual(after,fixture.gloss())
            self.assertEqual(count,len(fixture.calls))
            fixture.options.review_focus = {}
            self.assertEqual(before['fingerprint'],fixture.gloss()['fingerprint'])
        finally:
            fixture.doCleanups()

    def test_alignment_cache_identity_binds_focus_without_changing_legacy_identity(self):
        from types import SimpleNamespace
        options = SimpleNamespace(model='test',force=False,timeout=1,timing_deadline_at=9999999999)
        audited = {'packet':{'verified_lines':[{'id':'a','source_text':'जय','roman':'jaya','kind':'verse'}],
                            'performance_order':[{'line_id':'a','occurrence':1}]}}
        with tempfile.TemporaryDirectory() as temporary:
            song_dir=Path(temporary); audio=song_dir/'audio.m4a'; audio.write_bytes(b'fingerprint')
            with patch.object(intake.pipeline.gemini,'duration_seconds',return_value=30), \
                    patch.object(intake.pipeline,'canonical_timing_audio',return_value=audio), \
                    patch.object(intake.pipeline,'align_long_segments',return_value=([],[],[])), \
                    patch.object(intake.pipeline.gemini,'call',side_effect=AssertionError('no provider')):
                before=intake.pipeline.align(song_dir,audited,audio,options)
                options.review_focus={'timing':'Check occ-000 pickup syllable.'}
                after=intake.pipeline.align(song_dir,audited,audio,options)
                self.assertNotEqual(before['input_fingerprint'],after['input_fingerprint'])
                self.assertEqual(after['source_identity']['source_identity']['review_focus'],'Check occ-000 pickup syllable.')
                options.review_focus={}
                self.assertEqual(before['input_fingerprint'],intake.pipeline.align(song_dir,audited,audio,options)['input_fingerprint'])

    def test_actual_single_onset_request_contains_focus(self):
        from types import SimpleNamespace
        focus = 'Check occ-000: the response may start before the lead.'
        options = SimpleNamespace(model='test',timeout=1,review_focus={'timing':focus})
        occurrence = {'occurrence_id':'occ-000','ref':'a','source_text':'जय','roman':'jaya','repeats':1,'section':'verse'}
        response = {'packet':{'occurrence_id':'occ-000','start':1.0,'uncertainty':'','onset_at_clip_start':False}}
        with tempfile.TemporaryDirectory() as temporary, patch.object(intake.pipeline.subprocess,'run'), \
                patch.object(intake.pipeline.gemini,'key',return_value='test'), \
                patch.object(intake.pipeline.gemini,'call',return_value=response) as call:
            intake.pipeline.refine_single_start(Path('unused'),[occurrence],0,[1.0],10,options,Path(temporary))
            self.assertIn(focus,call.call_args.args[2])
            self.assertIn('Do not force a suggested reading',call.call_args.args[2])


if __name__ == '__main__': unittest.main()
