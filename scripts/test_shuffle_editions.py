"""Immutable replay editions are shared inputs, never saved playlist permutations."""
from pathlib import Path
import json
import subprocess
import tempfile
import unittest

import build_shuffle_editions as editions

ROOT = Path(__file__).resolve().parents[1]


class ShuffleEditionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        (self.root / 'assets').mkdir()
        (self.root / 'data').mkdir()
        (self.root / 'assets/shuffle.js').write_bytes((ROOT / 'assets/shuffle.js').read_bytes())
        self.songs = [{'queueId': '12345678', 'queueNumber': 3},
                      {'queueId': 'abcdef12', 'queueNumber': 7}]
        self.profiles = {'schemaVersion': 1, 'taxonomyVersion': 1, 'revision': 'editorial-a',
                         'profiles': {'12345678': {}, 'abcdef12': {}}}
        self.write_inputs()

    def write_inputs(self):
        (self.root / 'data/songs.js').write_text('window.BHAKTI_SONGS = ' + json.dumps(self.songs) + ';\n')
        (self.root / 'data/shuffle-profiles.js').write_text(
            'window.BHAKTI_SHUFFLE_PROFILES = ' + json.dumps(self.profiles) + ';\n')

    def archive(self, identifier):
        return self.root / f'assets/shuffle-editions/{identifier}.js'

    def test_frozen_facet_positions_track_membership_and_reuse_shared_labels(self):
        self.songs[0].update(languageTags=['Sanskrit'], writer='A & B', sectionPoets=['B'])
        self.songs[1].update(singers=['C', 'D'], writer='B')
        self.write_inputs()
        first = editions.build(self.root)
        self.assertEqual(first['facets'], [[0, 1], [0], [1]])
        old = self.archive(1).read_bytes()
        archived = json.loads(old.split(editions.MARKER.encode())[1][:-2])
        self.assertEqual(archived['facets'], first['facets'])
        self.songs[0]['languageTags'] = ['Hindi']
        self.write_inputs()
        self.assertEqual(editions.check(self.root), first)
        self.songs[1]['writer'] = 'C'
        self.write_inputs()
        with self.assertRaisesRegex(ValueError, 'stale'):
            editions.check(self.root)
        second = editions.build(self.root)
        self.assertEqual(second['id'], 2)
        self.assertEqual(second['facets'], [[0], [1]])
        self.assertEqual(self.archive(1).read_bytes(), old)

    def test_legacy_edition_keeps_original_digest_after_upgrade(self):
        engine = (self.root / 'assets/shuffle.js').read_bytes()
        value = {'numbers': [3, 7], 'queueIds': ['12345678', 'abcdef12'], 'profiles': self.profiles['profiles']}
        old = engine + editions.MARKER.encode() + editions.canonical(dict(value, id=1)).encode() + b';\n'
        self.archive(1).parent.mkdir()
        self.archive(1).write_bytes(old)
        fingerprint = editions.digest(len(engine).to_bytes(8, 'big') + engine + editions.canonical(value).encode())
        record = {'id': 1, 'inputDigest': fingerprint, 'archiveSha256': editions.digest(old)}
        (self.root / editions.REGISTRY).write_text(json.dumps({'schemaVersion': 1, 'editions': [record]}))
        self.assertEqual(editions.build(self.root)['id'], 2)
        self.assertEqual(editions.check(self.root)['facets'], [])
        self.assertEqual(self.archive(1).read_bytes(), old)

    def test_facet_bounds_and_canonical_order(self):
        for invalid in [[[2]], [[-1]], [[True]], [[]], [[0, 0]], [[1, 0]], [[0], [0]],
                        [[1], [0]], [[0], [0, 1]]]:
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, 'facet'):
                editions.input_digest(b'engine', [3, 7], ['12345678', 'abcdef12'],
                                      self.profiles['profiles'], invalid)

    def test_large_catalogue_boundary(self):
        self.songs = [{'queueId': f'{i:08x}', 'queueNumber': i, 'subjectTags': ['A']} for i in range(16384)]
        self.profiles['profiles'] = {s['queueId']: {} for s in self.songs}
        self.write_inputs()
        self.assertEqual(editions.build(self.root)['facets'], [list(range(16384))])
        with self.assertRaisesRegex(ValueError, 'numbers'):
            editions.identities(list(range(16385)), [f'{i:08x}' for i in range(16385)])

    def test_editorial_revision_and_presentation_reuse_shared_edition(self):
        first = editions.build(self.root)
        self.assertEqual(first['id'], 1)
        self.assertEqual(first['numbers'], [3, 7])
        before = self.archive(1).read_bytes()
        self.profiles['revision'] = 'editorial-b'
        self.songs[0]['title'] = 'New typography'
        self.write_inputs()
        self.assertEqual(editions.build(self.root), first)
        self.assertEqual(self.archive(1).read_bytes(), before)
        self.assertEqual(editions.check(self.root), first)

    def test_input_changes_allocate_and_old_archive_stays_replayable(self):
        editions.build(self.root)
        original = self.archive(1).read_bytes()
        for expected, change in [
            (2, lambda: self.profiles['profiles']['12345678'].update(semantic={'status': 'unknown'})),
            (3, lambda: self.songs.reverse()),
            (4, lambda: (self.root / 'assets/shuffle.js').write_text(
                (self.root / 'assets/shuffle.js').read_text() + '\n// New implementation\n')),
        ]:
            change(); self.write_inputs()
            with self.assertRaisesRegex(ValueError, 'stale'):
                editions.check(self.root)
            self.assertEqual(editions.build(self.root)['id'], expected)
            self.assertEqual(self.archive(1).read_bytes(), original)
        # Real JS consumer, old engine and its frozen identities survive new inputs.
        result = subprocess.run(['node', '-e', '''const fs=require('fs'),vm=require('vm');
          const c={}; c.window=c; vm.createContext(c); vm.runInContext(fs.readFileSync(process.argv[1],'utf8'),c);
          const a=c.window.BHAKTI_SHUFFLE_ARCHIVE;
          console.log(JSON.stringify({id:a.id,numbers:a.numbers,order:c.window.BHAKTI_SHUFFLE.order(
            a.queueIds.map(queueId=>({queueId})),{seed:123,profiles:a.profiles}).items.map(x=>x.queueId)}));''',
          str(self.archive(1))], check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout),
                         {'id': 1, 'numbers': [3, 7], 'order': ['12345678', 'abcdef12']})

    def test_archived_profiles_control_replay_after_current_profiles_change(self):
        self.songs = [{'queueId': f'{i:08x}', 'queueNumber': i + 1} for i in range(8)]
        self.profiles['profiles'] = {s['queueId']: {'semantic': {'status': 'accepted',
            'themes': [{'id': 'longing' if i < 4 else 'service', 'weight': 1}]}}
            for i, s in enumerate(self.songs)}
        self.write_inputs(); editions.build(self.root)
        self.profiles['profiles'] = {s['queueId']: {} for s in self.songs}
        self.write_inputs(); editions.build(self.root)
        result = subprocess.run(['node', '-e', """const fs=require('fs'),vm=require('vm');
          const results=process.argv.slice(1).map(file=>{const c={};c.window=c;vm.createContext(c);
            vm.runInContext(fs.readFileSync(file,'utf8'),c);const a=c.BHAKTI_SHUFFLE_ARCHIVE;
            return c.BHAKTI_SHUFFLE.order(a.queueIds.map(queueId=>({queueId})),
              {seed:123,profiles:a.profiles}).items.map(x=>x.queueId);});
          console.log(JSON.stringify(results));""", str(self.archive(1)), str(self.archive(2))],
          check=True, capture_output=True, text=True)
        old, current = json.loads(result.stdout)
        # Fixed existing-engine fixture: the old thematic groups remain together.
        self.assertEqual(old, [f'{i:08x}' for i in [0, 3, 2, 1, 5, 7, 6, 4]])
        self.assertNotEqual(old, current)

    def test_tampering_old_archive_or_registry_is_rejected_before_new_write(self):
        editions.build(self.root)
        self.archive(1).write_text(self.archive(1).read_text() + '// tamper')
        for operation in (editions.build, editions.check):
            with self.assertRaisesRegex(ValueError, 'integrity'):
                operation(self.root)
        self.assertFalse(self.archive(2).exists())

    def test_registry_and_manifest_corruption_are_not_silently_accepted(self):
        editions.build(self.root)
        manifest = self.root / editions.MANIFEST
        manifest.write_text('window.BHAKTI_SHUFFLE_EDITION = {"id":2};\n')
        with self.assertRaisesRegex(ValueError, 'manifest'):
            editions.check(self.root)
        editions.build(self.root)  # An explicit build repairs only the mutable pointer.
        registry = self.root / editions.REGISTRY
        data = json.loads(registry.read_text()); data['editions'][0]['id'] = 65536
        registry.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, 'registry'):
            editions.build(self.root)

    def test_deleted_or_duplicate_registry_entries_cannot_reuse_ids(self):
        editions.build(self.root)
        self.songs.reverse(); self.write_inputs(); editions.build(self.root)
        registry = self.root / editions.REGISTRY
        original = json.loads(registry.read_text())
        for records in [original['editions'][:1], list(reversed(original['editions'])),
                        [original['editions'][0], original['editions'][0]]]:
            registry.write_text(json.dumps({'schemaVersion': 1, 'editions': records}))
            with self.assertRaisesRegex(ValueError, 'registry'):
                editions.build(self.root)
        registry.write_text(json.dumps(original))
        self.archive(1).unlink()
        with self.assertRaisesRegex(ValueError, 'missing'):
            editions.check(self.root)

    def test_missing_registry_cannot_restart_numbering_for_installed_feature(self):
        editions.build(self.root)
        (self.root / editions.REGISTRY).unlink()
        self.archive(1).unlink()
        with self.assertRaisesRegex(ValueError, 'missing.*registry'):
            editions.build(self.root)
        self.assertFalse(self.archive(1).exists())

    def test_permanent_number_zero_is_valid(self):
        self.songs[0]['queueNumber'] = 0; self.write_inputs()
        self.assertEqual(editions.build(self.root)['numbers'], [0, 7])
        self.assertEqual(editions.check(self.root)['numbers'], [0, 7])

    def test_missing_edition_invalid_identity_and_duplicate_numbers_fail(self):
        with self.assertRaisesRegex(ValueError, 'missing'):
            editions.check(self.root)
        self.songs[1]['queueNumber'] = 3; self.write_inputs()
        with self.assertRaisesRegex(ValueError, 'numbers'):
            editions.build(self.root)
        self.songs[1]['queueNumber'] = 7
        self.songs[1]['queueId'] = '../bad'; self.write_inputs()
        with self.assertRaisesRegex(ValueError, 'identities'):
            editions.build(self.root)

    def test_public_assembly_rejects_stale_or_missing_installed_edition(self):
        from assemble_public_site import assemble_public_site
        editions.build(self.root)
        (self.root / 'songs').mkdir()
        engine = self.root / 'assets/shuffle.js'
        engine.write_text(engine.read_text() + '\n// changed\n')
        with self.assertRaisesRegex(ValueError, 'stale'):
            assemble_public_site(self.root)
        (self.root / editions.MANIFEST).unlink()
        with self.assertRaisesRegex(ValueError, 'missing'):
            assemble_public_site(self.root)

    def assembly_race(self, publish_edition):
        import assemble_public_site as assembly
        from unittest.mock import patch
        editions.build(self.root)
        (self.root / 'songs').mkdir()
        for name in assembly.PUBLIC_ROOT_FILES:
            (self.root / name).write_text(name)
        previous = self.root / '_site/index.html'
        previous.parent.mkdir(); previous.write_text('previous accepted site')
        def publish_after_initial_check(root):
            self.songs.reverse(); self.write_inputs()
            if publish_edition:
                editions.build(root)
            return True
        # Only unrelated profile qualification and rendering are stubbed: edition
        # validation, publication, real file enumeration, hashing and copy all run.
        with patch.object(assembly.shuffle_profiles, 'enabled', side_effect=publish_after_initial_check), \
             patch.object(assembly.shuffle_profiles, 'validate_public_profiles'), \
             patch.object(assembly, 'build_search_index'), patch.object(assembly, 'subprocess'):
            with self.assertRaisesRegex((ValueError, RuntimeError), 'stale|changed'):
                assembly.assemble_public_site(self.root)
        self.assertEqual(previous.read_text(), 'previous accepted site')

    def test_input_switch_before_fingerprints_cannot_publish_old_manifest(self):
        self.assembly_race(publish_edition=False)

    def test_complete_edition_switch_during_assembly_cannot_publish(self):
        self.assembly_race(publish_edition=True)

    def test_release_injects_manifest_before_app_and_keeps_archives_lazy(self):
        from assemble_public_site import prepare_release
        editions.build(self.root)
        (self.root / 'songs').mkdir()
        (self.root / 'assets/app.js').write_text('')
        (self.root / 'assets/shuffle-client.js').write_text('')
        (self.root / 'sw.js').write_text('')
        (self.root / 'index.html').write_text('<html><head></head><body><script src="/data/songs.js"></script>'
            '<script src="/assets/app.js"></script></body></html>')
        prepare_release(self.root)
        html = (self.root / 'index.html').read_text()
        self.assertLess(html.index('src="/data/songs.js'), html.index('src="/assets/shuffle-edition.js'))
        self.assertLess(html.index('src="/assets/shuffle-edition.js'), html.index('src="/assets/app.js'))
        release = json.JSONDecoder().raw_decode((self.root / 'sw.js').read_text().split(' = ', 1)[1])[0]
        self.assertFalse(any('/shuffle-editions/' in path for path in release['shell']))
        self.assertIn('/assets/shuffle-editions/1.js', release['paths'])


if __name__ == '__main__':
    unittest.main()
