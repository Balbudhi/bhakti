"""The local release runner executes the same explicit argv as the workflow."""
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import song


class SongCheckTests(unittest.TestCase):
    def test_manifest_keeps_subject_audit_flag_exactly_once(self):
        commands=song.check_commands()
        subject=[c for c in commands if len(c)>1 and c[1]=='scripts/search_song_subjects.py']
        self.assertEqual(subject,[('python3','scripts/search_song_subjects.py','--check')])
        self.assertEqual(commands[0],('python3','scripts/assemble_public_site.py'))
        self.assertEqual(len(commands),len(set(commands)))
        compile_commands=[c for c in commands if c[:3]==('python3','-m','py_compile')]
        self.assertEqual(len(compile_commands),1)
        self.assertIn('scripts/song.py',compile_commands[0])
        self.assertFalse(any('*' in a for a in compile_commands[0]))

    def test_failed_assembly_cannot_test_stale_files(self):
        with patch.object(song.subprocess, "run", return_value=SimpleNamespace(
                returncode=1, stdout="", stderr="bad snapshot")) as run:
            with self.assertRaises(SystemExit):
                song.check()
        run.assert_called_once()
        self.assertIn("scripts/assemble_public_site.py", run.call_args.args[0])

    def test_manifest_includes_native_cache_and_checked_reader(self):
        commands = song.check_commands()
        self.assertIn(("node", "scripts/test_reader_identity.js"), commands)
        self.assertTrue(any(c[0] == "deno" and c[-1] == "scripts/test_service_worker_cache.mjs"
                            for c in commands))


if __name__ == "__main__":
    unittest.main()
