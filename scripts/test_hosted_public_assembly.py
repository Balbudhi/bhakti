"""Exact hosted artifact population and shared workflow assembly contract."""
import importlib.util
import base64
import hashlib
import json
import re
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock
import unittest
import yaml

ROOT=Path(os.environ.get('BHAKTI_TEST_PIPELINE_ROOT',Path(__file__).resolve().parents[1]))
if not (ROOT/'.github/workflows').is_dir():ROOT=Path.cwd()

class HostedPublicAssembly(unittest.TestCase):
    def test_only_checked_main_can_publish(self):
        pages, intake = [yaml.safe_load((ROOT / ".github/workflows" / name).read_text())
                         for name in ("deploy-pages.yml", "run-bhakti-intake.yml")]
        self.assertIn("pull_request", pages[True])
        self.assertEqual(pages["permissions"], {"contents": "read"})
        self.assertEqual(set(intake[True]), {"workflow_dispatch"})
        self.assertIn("github.actor == github.repository_owner", intake["jobs"]["intake"]["if"])
        for workflow in (pages, intake):
            for job in workflow["jobs"].values():
                for step in job["steps"]:
                    if "uses" in step:
                        self.assertRegex(step["uses"], r"@[a-f0-9]{40}$")
                        if step["uses"].startswith("actions/checkout@"):
                            self.assertFalse(step["with"]["persist-credentials"])
                        if "pages" in step["uses"]:
                            self.assertIs(workflow, pages)
                            self.assertIn("refs/heads/main", job["if"])
        self.assertIn("check", pages["jobs"]["deploy"]["needs"])
        self.assertIn("python3 scripts/song.py check", [s.get("run") for s in pages["jobs"]["check"]["steps"]])
        self.assertIn("gh workflow run deploy-pages.yml", intake["jobs"]["dispatch"]["steps"][0]["run"])

    def test_actual_assembler_excludes_all_private_state_and_removes_stale_output(self):
        path=ROOT/'scripts/assemble_public_site.py'
        self.assertTrue(path.is_file(),'shared public site assembler is missing')
        spec=importlib.util.spec_from_file_location('boundary_site_assembler',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            allowed=['index.html','manifest.webmanifest','sw.js','robots.txt','sitemap.xml','CNAME',
                     'data/songs.js','assets/site.css','assets/library.js','assets/player-icons.svg',
                     'songs/fixture/index.html','songs/fixture/data.js']
            forbidden=['AGENTS.md','docs/private.md','scripts/review.py','data/editorial_baselines.json',
                       '.transcription/run/api-ledger.json','songs/fixture/.transcription/review.json',
                       'songs/fixture/audio.m4a','songs/fixture/source-notes.txt','songs/fixture/review-candidate.js',
                       'assets/local-backup.js', 'assets/app.js.orig', 'assets/private.json',
                       'assets/fonts/private.woff2', 'assets/shuffle-editions/1.js']
            for name in allowed+forbidden:
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(name)
            (root/'assets/library.js').write_bytes((ROOT/'assets/library.js').read_bytes())
            (root/'songs/fixture/data.js').write_text('window.SONG_META={};window.SONG_LINES={};window.SONG_SEQUENCE=[];')
            stale=root/'_site/private-from-old-build.json';stale.parent.mkdir();stale.write_text('private')
            module.assemble_public_site(root)
            actual={str(path.relative_to(root/'_site')) for path in (root/'_site').rglob('*') if path.is_file()}
            self.assertEqual(actual,set(allowed) | {"assets/release-map.js", "data/search-index.json"})
            for name in allowed:
                if name != 'sw.js':
                    self.assertEqual((root/'_site'/name).read_bytes(), (root/name).read_bytes())
            self.assertTrue((root/'_site/sw.js').read_text().endswith((root/'sw.js').read_text()))
            for name in forbidden:self.assertTrue((root/name).is_file(),'assembly must not remove source/private originals')

    def test_global_site_assembly_holds_pending_song_before_replacing_previous_artifact(self):
        path=ROOT/'scripts/assemble_public_site.py'
        self.assertTrue(path.is_file(),'shared public site assembler is missing')
        spec=importlib.util.spec_from_file_location('pending_site_assembler',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);marker=root/'songs/fixture/.transcription/trim-applied.json'
            marker.parent.mkdir(parents=True);marker.write_text('{"status":"pending","application_version":2}')
            previous=root/'_site/index.html';previous.parent.mkdir();previous.write_text('previous accepted artifact')
            with self.assertRaisesRegex((RuntimeError,ValueError),'(?i)(pending|recover|adoption)'):
                module.assemble_public_site(root)
            self.assertEqual(previous.read_text(),'previous accepted artifact')

    def test_completed_transition_between_copies_never_assembles_mixed_reader_bundle(self):
        from unittest import mock
        path=ROOT/'scripts/assemble_public_site.py'
        self.assertTrue(path.is_file())
        spec=importlib.util.spec_from_file_location('interleaved_site_assembler',path)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);song=root/'songs/fixture';song.mkdir(parents=True)
            for name in (*module.PUBLIC_ROOT_FILES,'data/songs.js','assets/site.css'):
                target=root/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_text(name)
            for name in ('index.html','data.js'):(song/name).write_text('old bundle')
            previous=root/'_site/index.html';previous.parent.mkdir();previous.write_text('previous artifact')
            marker=song/'.transcription/trim-applied.json';marker.parent.mkdir()
            marker.write_text('{"status":"applied","operation_id":"old"}')
            copy=module.shutil.copy2
            def transition(source,destination,*args,**kwargs):
                result=copy(source,destination,*args,**kwargs)
                if source==song/'index.html':
                    marker.write_text('{"status":"pending","operation_id":"new"}')
                    for name in ('index.html','data.js'):(song/name).write_text('new bundle')
                    marker.write_text('{"status":"applied","operation_id":"new"}')
                return result
            with mock.patch.object(module.shutil,'copy2',side_effect=transition):
                with self.assertRaisesRegex((RuntimeError,ValueError),'(?i)(changed|snapshot|transaction)'):
                    module.assemble_public_site(root)
            self.assertEqual(previous.read_text(),'previous artifact')


class AssemblySnapshot(unittest.TestCase):
    """Exercise the real filesystem, lock protocol, JS consumers and _site handoff."""

    def setUp(self):
        import assemble_public_site as assembly
        self.assembly = assembly
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        for name in (*assembly.PUBLIC_ROOT_FILES, 'data/songs.js', 'assets/library.js'):
            target = self.root / name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_text(name)
        (self.root / 'assets/library.js').write_bytes((ROOT / 'assets/library.js').read_bytes())
        self.previous = self.root / '_site/index.html'
        self.previous.parent.mkdir()
        self.previous.write_text('previous release')

    def reader(self, slug):
        song = self.root / 'songs' / slug
        song.mkdir(parents=True)
        (song / 'index.html').write_text(slug)
        (song / 'data.js').write_text('window.SONG_META={};window.SONG_LINES={};window.SONG_SEQUENCE=[];')
        return song

    def test_failed_site_install_restores_previous_complete_build(self):
        self.reader('sample')
        replace = Path.replace
        def fail_install(path, target):
            if path.name == 'site' and target == self.previous.parent:
                raise OSError('install failed')
            return replace(path, target)
        with mock.patch.object(Path, 'replace', fail_install), self.assertRaisesRegex(OSError, 'install failed'):
            self.assembly.assemble_public_site(self.root)
        self.assertEqual(self.previous.read_text(), 'previous release')
        self.assertFalse((self.previous.parent / 'songs').exists())

    def test_catalogue_can_exceed_the_process_descriptor_limit(self):
        for i in range(1100):
            self.reader(f'song-{i}')
        # Apply the lower limit only in the isolated build process.
        command = """
import resource, sys
from pathlib import Path
from assemble_public_site import assemble_public_site
_, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
resource.setrlimit(resource.RLIMIT_NOFILE, (256, hard))
assemble_public_site(Path(sys.argv[1]))
"""
        result = subprocess.run([sys.executable, '-c', command, str(self.root)],
                                cwd=ROOT / 'scripts', text=True, capture_output=True,
                                env={**os.environ, 'TMPDIR': str(self.root)})
        self.assertEqual(result.returncode, 0, result.stderr)
        index = json.loads((self.root / '_site/data/search-index.json').read_text())
        self.assertEqual(set(index['songs']), {f'song-{i}' for i in range(1100)})

    def test_generation_changed_while_rendering_even_when_reader_bytes_match(self):
        song = self.reader('changing')
        marker = song / '.transcription/trim-applied.json'
        marker.parent.mkdir()
        marker.write_text('{"status":"applied","operation_id":"old"}')
        prepare = self.assembly.prepare_release

        def changed_during_render(staged):
            prepare(staged)
            with self.assembly.boundary_transaction(song):
                marker.write_text('{"status":"applied","operation_id":"new"}')

        with mock.patch.object(self.assembly, 'prepare_release', side_effect=changed_during_render):
            with self.assertRaisesRegex(RuntimeError, 'changed'):
                self.assembly.assemble_public_site(self.root)
        self.assertEqual(self.previous.read_text(), 'previous release')

    def test_staged_copy_is_checked_as_a_complete_set(self):
        self.reader('first')
        self.reader('second')
        copy = self.assembly.shutil.copy2
        readers = []

        def corrupt_earlier_copy(source, target):
            copy(source, target)
            if source.name == 'data.js':
                readers.append(target)
                if len(readers) == 2:
                    readers[0].write_text('window.SONG_LINES={};window.SONG_SEQUENCE=[];window.unapproved=true;')

        with mock.patch.object(self.assembly.shutil, 'copy2', side_effect=corrupt_earlier_copy):
            with self.assertRaisesRegex(RuntimeError, 'snapshot changed'):
                self.assembly.assemble_public_site(self.root)
        self.assertEqual(self.previous.read_text(), 'previous release')

    def test_link_at_an_approved_asset_path_cannot_publish_private_bytes(self):
        self.reader('example')
        (self.root / 'assets/site.css').symlink_to(self.previous)
        with self.assertRaisesRegex(RuntimeError, 'linked'):
            self.assembly.assemble_public_site(self.root)
        self.assertEqual(self.previous.read_text(), 'previous release')


class ReleaseAssembly(unittest.TestCase):
    def test_revisioned_runtime_is_bound_to_copied_bytes_without_mutating_sources(self):
        import assemble_public_site as assembly
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            assets = {
                'index.html': '<html><head><link rel="preconnect" href="https://fonts.gstatic.com"><link rel="stylesheet" href="https://fonts.googleapis.com/css"></head><body><script src="/data/shuffle-profiles.js?v=old"></script><script src="/assets/shuffle.js?v=old"></script><script src="/assets/app.js?v=old"></script></body></html>',
                'songs/example/index.html': '<script src="data.js"></script><script src="/assets/app.js?v=old"></script>',
                'songs/example/data.js': 'window.SONG_LINES = ["preserved lyric"];',
                'assets/app.js': 'window.app = true;',
                'assets/shuffle.js': 'engine', 'assets/shuffle-client.js': 'client',
                'assets/shuffle-worker.js': 'worker', 'data/shuffle-profiles.js': 'profiles',
                'assets/fonts.css': '@font-face {src: url("fonts/extended.woff2");}',
                'assets/fonts/extended.woff2': 'font',
                'data/songs.js': 'catalogue',
                'sw.js': (ROOT / 'sw.js').read_text(),
            }
            for name in assembly.PUBLIC_ROOT_FILES:
                assets.setdefault(name, name)
            for name, body in assets.items():
                path = root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_text(body)
            # Exercise the transformation directly: pairing is independently
            # covered by integration tests; this fixture is not a song catalogue.
            assembly.prepare_release(root)
            config = json.loads((root/'sw.js').read_text().split(' = ', 1)[1].split(';\n', 1)[0])
            for path, url in config['paths'].items():
                self.assertEqual(url, path + '?v=' + hashlib.sha256((root/path.lstrip('/')).read_bytes()).hexdigest())
            html = (root/'index.html').read_text()
            self.assertNotIn('googleapis', html); self.assertNotIn('gstatic', html)
            for tag in re.findall(r'<(?:script|link)\b[^>]*>', html):
                if 'src=' in tag or 'rel="stylesheet"' in tag:
                    resource = re.search(r'(?:src|href)="([^?]+)', tag)[1]
                    expected = base64.b64encode(hashlib.sha256((root/resource.lstrip('/')).read_bytes()).digest()).decode()
                    self.assertIn('integrity="sha256-' + expected + '"', tag)
            self.assertNotRegex(html, r'<script src="/(?:assets/shuffle\.js|data/shuffle-profiles\.js)')
            self.assertLess(html.index('/assets/release-map.js'), html.index('/assets/shuffle-client.js'))
            self.assertLess(html.index('/assets/shuffle-client.js'), html.index('/assets/app.js'))
            self.assertIn(config['paths']['/assets/fonts.css'], html)
            self.assertIn(config['paths']['/assets/fonts/extended.woff2'], (root/'assets/fonts.css').read_text())
            self.assertIn(config['paths']['/songs/example/data.js'], (root/'songs/example/index.html').read_text())
            self.assertEqual((root/'songs/example/data.js').read_text(), assets['songs/example/data.js'])
            for lazy in ['/assets/shuffle.js', '/assets/shuffle-worker.js', '/data/shuffle-profiles.js', '/songs/example/data.js']:
                self.assertNotIn(config['paths'][lazy], config['shell'])
            self.assertIn(config['paths']['/assets/release-map.js'], config['shell'])
            self.assertNotIn('/sw.js', config['paths'])
            self.assertEqual(config['documents']['/index.html'], hashlib.sha256((root/'index.html').read_bytes()).hexdigest())


class IntakePublication(unittest.TestCase):
    """Publish only selected readers and their complete, reproducible shuffle inputs."""

    def setUp(self):
        workflow = yaml.safe_load((ROOT / '.github/workflows/run-bhakti-intake.yml').read_text())
        self.inputs = workflow[True]['workflow_dispatch']['inputs']  # PyYAML reads "on" as True.
        self.steps = workflow['jobs']['intake']['steps']

    def test_release_paths_include_new_editions_and_exclude_private_or_unrelated_files(self):
        from song import release_paths
        shared = {'data/media.json', 'data/playback-levels.json', 'data/songs.js',
                  'data/queue_numbers.json', 'data/shuffle-profiles.js', 'data/shuffle-profile-reviews.json',
                  'data/shuffle-editions.json', 'assets/shuffle-edition.js', 'assets/shuffle-editions/23.js',
                  'sitemap.xml'}
        selected = {'songs/new-song/data.js', 'songs/new-song/index.html'}
        other = {'songs/other/data.js'}
        excluded = {'data/translation-review-status.json', 'songs/new-song/audio.mp3',
                    'songs/new-song/.transcription/data.js', 'assets/shuffle-editions/notes.js'}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            for name in shared | selected | other | excluded:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(name)
            self.assertEqual(set(release_paths(root, ['new-song'])), shared | selected)
            paths = release_paths(root)
            subprocess.run(['git', 'add', '--', *paths], cwd=root, check=True)
            staged = subprocess.check_output(['git', 'ls-files'], cwd=root, text=True).splitlines()
            self.assertEqual(set(staged), shared | selected | other)

    def test_hosted_media_is_scoped_to_new_readers(self):
        import song
        import rebuild_public_readers as readers
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            old = root / "songs/old/data.js"
            old.parent.mkdir(parents=True)
            old.write_text("published")
            subprocess.run(["git", "add", "."], cwd=root, check=True)
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.org",
                            "commit", "-qm", "Initial", "--no-gpg-sign"], cwd=root, check=True)
            new = root / "songs/new"
            new.mkdir()
            (new / "audio.mp3").write_text("local only")
            with mock.patch.object(song, "ROOT", root), mock.patch.object(readers, "rebuild") as rebuild, \
                    mock.patch.object(readers.pipeline, "write_catalogue"), mock.patch.object(song, "upload_listeners") as upload:
                song.hosted_media()
                upload.assert_not_called()
                (new / "data.js").write_text("candidate")
                old.write_text("changed")
                with self.assertRaises(SystemExit):
                    song.hosted_media()
                upload.assert_not_called()
                old.write_text("published")
                song.hosted_media()
                upload.assert_called_once_with(["new"])
                rebuild.assert_called_once_with(new)

    def test_existing_archive_cannot_be_replaced_or_removed(self):
        from song import release_paths
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / 'assets/shuffle-editions/1.js'
            archive.parent.mkdir(parents=True)
            archive.write_text('published')
            subprocess.run(['git', 'init', '-q'], cwd=root, check=True)
            subprocess.run(['git', 'add', '--', str(archive)], cwd=root, check=True)
            subprocess.run(['git', '-c', 'user.name=Test', '-c', 'user.email=test@example.org',
                            'commit', '-qm', 'Initial edition', '--no-gpg-sign'], cwd=root, check=True)
            archive.write_text('replacement')
            with self.assertRaisesRegex(ValueError, 'published shuffle archive'):
                release_paths(root)
            archive.unlink()
            with self.assertRaisesRegex(ValueError, 'published shuffle archive'):
                release_paths(root)

    def test_hosted_pipeline_requires_explicit_budget_and_keeps_inputs_out_of_logs(self):
        import contextlib
        import io
        self.assertTrue(self.inputs['budget_usd']['required'])
        self.assertNotIn('default', self.inputs['budget_usd'])
        step = next(s for s in self.steps if 'scripts/bhakti_pipeline.py' in s.get('run', ''))
        self.assertNotIn('OPENROUTER_API_KEY', step['env'])
        self.assertIn('OPENROUTER_API_KEY_FILE', step['run'])
        self.assertNotIn('BHAKTI_WORKFLOW_SONGS', step['env'])
        source = step['run'].split("<<'PY'\n", 1)[1].split('\nPY', 1)[0]
        url = 'https://example.org/private-query'
        fixture = tempfile.TemporaryDirectory()
        self.addCleanup(fixture.cleanup)
        event = Path(fixture.name) / 'event.json'
        event.write_text(json.dumps({'inputs': {'songs': url}}))
        for amount in ['0', '-3', 'nan', 'inf', '1.25']:
            env = dict(BHAKTI_WORKFLOW_BUDGET=amount, GITHUB_EVENT_PATH=str(event), BHAKTI_WORKFLOW_WORKERS='2')
            output = io.StringIO()
            with self.subTest(amount=amount), mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch('socket.getaddrinfo', return_value=[(0, 0, 0, '', ('8.8.8.8', 443))]), \
                    mock.patch('subprocess.call', return_value=0) as launch, \
                    contextlib.redirect_stdout(output), self.assertRaises(SystemExit) as result:
                exec(source, {})
            self.assertNotIn(url, output.getvalue())
            if amount == '1.25':
                self.assertEqual(result.exception.code, 0)
                self.assertEqual(launch.call_args.kwargs['stdout'], subprocess.DEVNULL)
                self.assertEqual(launch.call_args.kwargs['stderr'], subprocess.DEVNULL)
                args = launch.call_args.args[0]
                self.assertEqual(args[args.index('--budget-usd') + 1], amount)
                self.assertEqual(args[args.index('--url') + 1], url)
            else:
                launch.assert_not_called()

    def test_hosted_pipeline_refuses_private_or_malformed_input_before_launch(self):
        step = next(s for s in self.steps if "scripts/bhakti_pipeline.py" in s.get("run", ""))
        source = step["run"].split("<<'PY'\n", 1)[1].split("\nPY", 1)[0]
        with tempfile.TemporaryDirectory() as folder:
            event = Path(folder) / "input.json"
            for songs in ("", "http://example.org/song", "https://user:pass@example.org/song",
                          "https://example.org/song\n" * 51, "https://example.org/private"):
                event.write_text(json.dumps({"inputs": {"songs": songs}}))
                env = dict(BHAKTI_WORKFLOW_BUDGET="1", GITHUB_EVENT_PATH=str(event), BHAKTI_WORKFLOW_WORKERS="1")
                with mock.patch.dict(os.environ, env, clear=True), \
                        mock.patch("socket.getaddrinfo", return_value=[(0, 0, 0, "", ("127.0.0.1", 443))]) as lookup, \
                        mock.patch("subprocess.call") as launch, self.assertRaises(SystemExit) as result:
                    exec(source, {})
                self.assertNotEqual(result.exception.code, 0)
                launch.assert_not_called()
                self.assertEqual(lookup.called, songs.endswith("/private"))

    def test_root_preflight_before_any_charge(self):
        paid = next(i for i, s in enumerate(self.steps) if "BHAKTI_RUNNER_KEY" in s.get("env", {}))
        preflight, = [s["run"] for s in self.steps[:paid] if "release_paths" in s.get("run", "")]
        env = os.environ.copy()
        env.pop("PYTHONPATH", None)
        subprocess.run(["bash", "-ec", preflight], cwd=ROOT, env=env, check=True)

    def test_clean_candidate_checked_before_push(self):
        steps = '\n'.join(s.get('run', s.get('uses', '')) for s in self.steps)
        sequence = ['scripts/build_shuffle_editions.py', 'release_paths(ROOT)', 'git diff --cached --check',
                    'git commit', 'git worktree add --detach', 'npm ci', 'python3 scripts/song.py check',
                    'git diff --quiet HEAD', 'git push']
        positions = []
        for command in sequence:
            positions.append(steps.index(command, positions[-1] + 1 if positions else 0))
        self.assertEqual(positions, sorted(positions))


if __name__ == '__main__':
    unittest.main()
