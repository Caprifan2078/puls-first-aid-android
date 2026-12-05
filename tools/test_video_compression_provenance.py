import io
import json
import unittest
import zipfile
from video_compression_pilot import provenance_index, source_provenance, pilot
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

NAME = "a"*40+".mp4"
ROW = dict(file=NAME, id="sample", title="Synthetic", author="QA",
           source="https://commons.wikimedia.org/wiki/File:Synthetic.mp4",
           license="CC BY-SA 4.0", license_url="https://creativecommons.org/licenses/by-sa/4.0/",
           source_license_url="https://creativecommons.org/licenses/by-sa/4.0/",
           derivative_license="CC BY-SA 4.0", modifications="None",
           original_sha1="a"*40, sha256="b"*64, original_sha256="b"*64,
           reviewed_at="2026-12-05", bytes=1234, clinical_approval=False,
           rights_review="pending", visual_review="pending")
CANDIDATE = dict(path="review/"+NAME, sha256="b"*64, bytes=1234)

class ProvenanceTests(unittest.TestCase):
    def index(self, rows):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            z.writestr("assets/media/review/manifest.json", json.dumps({"schema":1,"review_only":rows}))
        with zipfile.ZipFile(data) as z:
            return provenance_index(z)

    def test_retains_attribution_and_sharealike(self):
        p = source_provenance(self.index([ROW]), CANDIDATE)
        self.assertEqual(p["author"], "QA")
        self.assertEqual(p["source"], ROW["source"])
        self.assertEqual(p["derivative_license"], "CC BY-SA 4.0")
        self.assertEqual(p["original_sha256"], "b"*64)

    def test_duplicate_manifest_entry_rejected(self):
        with self.assertRaises(ValueError):
            self.index([ROW, ROW])

    def test_wrong_hash_or_size_rejected(self):
        for changes in ({"sha256":"c"*64}, {"bytes":1}):
            with self.assertRaises(ValueError):
                source_provenance(self.index([ROW]), {**CANDIDATE, **changes})

    def test_review_and_license_must_remain_valid(self):
        for changes in ({"clinical_approval":True},{"rights_review":"approved"},
                        {"visual_review":"approved"},{"derivative_license":"CC0 1.0"},
                        {"source":"https://example.com/file"}):
            with self.assertRaises(ValueError):
                source_provenance(self.index([{**ROW, **changes}]), CANDIDATE)

    def test_hidden_original_not_encoded_or_deleted(self):
        import hashlib
        payload = b"fixture not a real video"
        digest = hashlib.sha256(payload).hexdigest()
        row = {**ROW, "bytes": len(payload), "sha256": digest}
        candidate = {**CANDIDATE, "bytes": len(payload), "sha256": digest}
        with TemporaryDirectory() as folder:
            root = Path(folder)
            apk, budget, html = root/"app.apk", root/"budget.json", root/"index.html"
            with zipfile.ZipFile(apk, "w") as z:
                z.writestr("assets/media/review/manifest.json", json.dumps({"schema":1,"review_only":[row]}))
                z.writestr("assets/media/review/"+NAME, payload)
            budget.write_text(json.dumps({"largest_video_candidates":[candidate]}))
            html.write_text("const REVIEW_HIDDEN_FILES="+json.dumps([NAME])+";")
            original = apk.read_bytes()
            with patch("video_compression_pilot.compress") as encode:
                r = pilot(apk, budget, root/"out", html)
                encode.assert_not_called()
            self.assertEqual(r["attempts"], 0)
            self.assertEqual(r["results"][0]["status"], "excluded_by_visibility_policy")
            self.assertEqual(apk.read_bytes(), original)
            self.assertEqual([x.name for x in (root/"out").iterdir()], ["report.json"])

if __name__ == "__main__":
    unittest.main()
