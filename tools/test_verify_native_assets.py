from pathlib import Path
import json
import tempfile
import unittest
import warnings
import zipfile
from verify_native_assets import canonical_assets, validate_tables, verify

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "app/src/main/assets/index.html"


class VerifyNativeAssetsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.apk = Path(self.temp.name) / "fixture.apk"
        self.assets = canonical_assets(SOURCE.read_text(encoding="utf-8"))
        self.assets["assets/index.html"] = SOURCE.read_bytes()

    def write(self, extra=()):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(self.apk, "w") as archive:
                for name, data in [*self.assets.items(), *extra]:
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

    def test_stale_web_interface_fails(self):
        self.assets["assets/index.html"] += b" "
        self.write()
        with self.assertRaisesRegex(ValueError, "index.html"):
            verify(self.apk, SOURCE)

    def test_duplicate_entries_fail_even_if_last_copy_matches(self):
        for name in ("assets/index.html", "assets/fallback-guides.json", "assets/fallback-search-phrases.json"):
            with self.subTest(name=name):
                self.write([(name, self.assets[name])])
                with self.assertRaisesRegex(ValueError, "Duplicate"):
                    verify(self.apk, SOURCE)

    def test_ambiguous_or_missing_table_boundaries(self):
        html = SOURCE.read_text(encoding="utf-8")
        for marker in ("const PAGES=", ";\nconst NAV=", "const SEARCH_PHRASES=", ";\nlet normalizedSearchPhrases"):
            for broken in (html + marker, html.replace(marker, "", 1)):
                with self.assertRaisesRegex(ValueError, "canonical boundary"):
                    canonical_assets(broken)

    def test_invalid_guides_fail_even_when_assets_match(self):
        key = "assets/fallback-guides.json"
        for change in (lambda rows: rows.append(rows[0]),
                       lambda rows: rows[0].update(level="unknown"),
                       lambda rows: rows[0].update(en=" "),
                       lambda rows: rows[0].update(stepsEn=[])):
            rows = json.loads(self.assets[key])
            change(rows)
            with self.assertRaises(ValueError):
                validate_tables({**self.assets, key: json.dumps(rows).encode()})

    def test_invalid_phrase_targets_fail_even_when_assets_match(self):
        key = "assets/fallback-search-phrases.json"
        for change in (lambda rows: rows[0][0].append("not-a-guide"),
                       lambda rows: rows[0][0].append(rows[0][0][0]),
                       lambda rows: rows[0][1].append(" "),
                       lambda rows: rows.append([[], ["test"]])):
            rows = json.loads(self.assets[key])
            change(rows)
            with self.assertRaisesRegex(ValueError, "search"):
                validate_tables({**self.assets, key: json.dumps(rows).encode()})


if __name__ == "__main__":
    unittest.main()
