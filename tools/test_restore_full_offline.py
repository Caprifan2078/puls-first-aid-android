import tempfile,unittest,zipfile
from pathlib import Path
from restore_full_offline import checked_entries,destination_safe,ROOT

class FullRestoreTest(unittest.TestCase):
    def test_unsafe_paths_and_unknown_files_rejected(self):
        for name in ("assets/media/review/../bad.jpg","assets/media/review/extra.exe","assets/evil.jpg","assets/media/review//a.jpg"):
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)/"test.apk"
                with zipfile.ZipFile(p,"w") as z:z.writestr(name,b"x")
                with zipfile.ZipFile(p) as z:
                    with self.assertRaises(ValueError):checked_entries(z)
    def test_no_source_or_overwrite(self):
        with self.assertRaises(ValueError):destination_safe(ROOT/"app/src/debug/assets")
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):destination_safe(Path(d))
