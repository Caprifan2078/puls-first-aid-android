from pathlib import Path
import tempfile
import unittest
import zipfile
from verify_native_assets import canonical_assets, verify

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "app/src/main/assets/index.html"


class VerifyNativeAssetsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.apk = Path(self.temp.name) / "fixture.apk"
        self.assets = canonical_assets(SOURCE.read_text(encoding="utf-8"))

    def write(self):
        with zipfile.ZipFile(self.apk, "w") as archive:
            for name, data in self.assets.items():
                archive.writestr(name, data)

    def test_exact_assets_pass(self):
        self.write()
        guides, phrases = verify(self.apk, SOURCE)
        self.assertGreaterEqual(guides, 162)
        self.assertGreaterEqual(phrases, 194)

    def test_changed_guide_fails(self):
        self.assets["assets/fallback-guides.json"] += b" "
        self.write()
        with self.assertRaisesRegex(ValueError, "fallback-guides"):
            verify(self.apk, SOURCE)

    def test_changed_phrase_fails(self):
        self.assets["assets/fallback-search-phrases.json"] += b" "
        self.write()
        with self.assertRaisesRegex(ValueError, "fallback-search-phrases"):
            verify(self.apk, SOURCE)

    def test_missing_phrase_fails(self):
        del self.assets["assets/fallback-search-phrases.json"]
        self.write()
        with self.assertRaises(KeyError):
            verify(self.apk, SOURCE)


if __name__ == "__main__":
    unittest.main()
