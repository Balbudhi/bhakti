"""Test the public install assets without changing any reader data."""
import json
from pathlib import Path
import struct
import unittest
ROOT = Path(__file__).resolve().parents[1]


class AppIconTests(unittest.TestCase):
    def test_install_identity(self):
        manifest = json.loads((ROOT/'manifest.webmanifest').read_text())
        self.assertEqual(manifest['id'], '/?app-id=bhakti')
        self.assertEqual(manifest['short_name'], 'Bhakti')
        sizes = set()
        for icon in manifest['icons']:
            path = ROOT/icon['src'].split('?')[0]
            size = struct.unpack('>II', path.read_bytes()[16:24])
            self.assertEqual('%dx%d' % size, icon['sizes'])
            sizes.add((size[0], icon['purpose']))
        self.assertTrue({(192, 'any'), (512, 'any'), (512, 'maskable')} <= sizes)
        self.assertIn('favicon.svg', (ROOT/'index.html').read_text())
        self.assertIn('bhakti-mark', (ROOT/'assets/site.css').read_text())


if __name__ == '__main__':
    unittest.main()
