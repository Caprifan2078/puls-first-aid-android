from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import warnings
import zipfile
from verify_compact_apk import REQUIRED, LITE_MANIFESTS, verify, verify_structure


class CompactApkTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.apk = Path(self.temp.name) / 'fixture.apk'
        self.source = Path(self.temp.name) / 'index.html'
        self.source.write_bytes(b'web')
        self.rows = [(n, b'web' if n == 'assets/index.html' else b'fixture') for n in sorted(REQUIRED)]

    def write(self, extra=()):
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', UserWarning)
            with zipfile.ZipFile(self.apk, 'w', compression=zipfile.ZIP_DEFLATED) as z:
                for name, data in self.rows + list(extra):
                    z.writestr(name, data)

    def test_exact_package(self):
        self.write()
        self.assertEqual(verify(self.apk, self.source), len(REQUIRED))

    def test_duplicate_entry_rejected(self):
        self.write([('assets/index.html', b'other')])
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            verify_structure(self.apk)

    def test_review_assets_rejected(self):
        for path in ('assets/media/review/x.mp4', 'assets/media/review-previews/x.jpg'):
            self.write([(path, b'payload')])
            with self.assertRaisesRegex(ValueError, 'review media'):
                verify_structure(self.apk)

    def test_lite_requires_exact_empty_manifests(self):
        self.write(list(LITE_MANIFESTS.items()))
        self.assertEqual(verify(self.apk, self.source, lite=True), len(REQUIRED)+2)
        with self.assertRaisesRegex(ValueError, 'review media'):
            verify_structure(self.apk)
        for extra in ([], [('assets/media/review/manifest.json', b'{}')],
                      [*LITE_MANIFESTS.items(), ('assets/media/review/extra.mp4', b'x')],
                      [(n, b'{}' if n.endswith('review/manifest.json') else raw) for n, raw in LITE_MANIFESTS.items()]):
            self.write(extra)
            with self.assertRaisesRegex(ValueError, 'exact empty manifests'):
                verify_structure(self.apk, lite=True)

    def test_required_entry_missing(self):
        self.rows.pop()
        self.write()
        with self.assertRaisesRegex(ValueError, 'missing required'):
            verify_structure(self.apk)

    def test_mismatched_ui(self):
        self.write()
        self.source.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError, 'differs from source'):
            verify(self.apk, self.source)

    def test_size_limits(self):
        self.write()
        with patch('verify_compact_apk.MAX_APK', 1), self.assertRaisesRegex(ValueError, 'size'):
            verify_structure(self.apk)
        with patch('verify_compact_apk.MAX_EXPANDED', 1), self.assertRaisesRegex(ValueError, 'expanded'):
            verify_structure(self.apk)

    def test_unsafe_path(self):
        self.write([('assets/../index.html', b'payload')])
        with self.assertRaisesRegex(ValueError, 'unsafe'):
            verify_structure(self.apk)

if __name__ == '__main__':
    unittest.main()
