#!/usr/bin/env python3
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import song_moves

ROOT = Path(__file__).resolve().parents[1]
digest = lambda slug: hashlib.blake2s(slug.encode(), digest_size=4).hexdigest()


class SongMoves(unittest.TestCase):
    def using(self, table):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "moves.json"
        path.write_text(json.dumps(table))
        patch = mock.patch.object(song_moves, "MOVES", path)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_moved_song_keeps_its_first_queue_id(self):
        self.using({"old-name": "new-name"})
        self.assertEqual(song_moves.queue_id("new-name"), digest("old-name"))
        self.assertEqual(song_moves.queue_id("other"), digest("other"))

    def test_chains_and_shared_destinations_are_refused(self):
        for table in ({"a": "b", "b": "c"}, {"a": "c", "b": "c"}):
            self.using(table)
            with self.assertRaises(ValueError):
                song_moves.moves()

    def test_the_old_address_keeps_a_shared_queue(self):
        page = song_moves.redirect_page("new-name")
        self.assertIn('location.replace("/songs/new-name/" + location.search + location.hash)', page)
        self.assertIn('url=/songs/new-name/', page)

    def test_published_moves_name_a_real_song_and_free_the_old_folder(self):
        for old, new in song_moves.moves().items():
            self.assertTrue((ROOT / "songs" / new / "data.js").is_file(), new)
            self.assertFalse((ROOT / "songs" / old).exists(), old)


if __name__ == "__main__":
    unittest.main()
