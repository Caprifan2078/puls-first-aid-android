import hashlib
import io
import json
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import reuse_verified_qa_media as reuse

class PreviewReuseTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.apk=self.root/"fixture.apk"
        self.review=self.root/"review"
        self.out=self.root/"previews"
        self.name="a"*40+".jpg"
        buf=io.BytesIO()
        Image.new("RGB",(32,24),(12,34,56)).save(buf,"JPEG")
        self.image=buf.getvalue()
        self.original={"sha256":"b"*64,"author":"Fixture","source":"https://commons.wikimedia.org/wiki/File:Fixture.jpg","license":"CC BY 4.0","license_url":"https://creativecommons.org/licenses/by/4.0/"}
        self.row={"file":self.name,"original_sha256":self.original["sha256"],
                  "sha256":hashlib.sha256(self.image).hexdigest(),"bytes":len(self.image),
                  "width":32,"height":24,"clinical_approval":False,
                  "rights_review":"pending","visual_review":"pending",
                  **{k:self.original[k] for k in ("author","source","license","license_url")}}
        # Real preview verification and JPEG decode; fixture substitutes only the
        # large original inventory (production has over a thousand originals).
        p=patch("generate_review_previews.originals",return_value={self.name:self.original})
        p.start();self.addCleanup(p.stop)

    def write(self,rows=None,image=None,extra=None):
        raw=json.dumps({"schema":1,"items":[self.row] if rows is None else rows}).encode()
        with zipfile.ZipFile(self.apk,"w") as z:
            z.writestr(reuse.MANIFEST,raw)
            z.writestr(reuse.PREVIEW+self.name,self.image if image is None else image)
            if extra:
                z.writestr(reuse.PREVIEW+extra,b"extra")
        return raw

    def assert_rejected(self,pattern):
        with self.assertRaisesRegex(ValueError,pattern):
            reuse.reuse_previews(self.apk,self.review,self.out)
        self.assertFalse(self.out.exists())

    def test_exact_bytes_and_no_source_changes(self):
        raw=self.write()
        before=self.apk.read_bytes()
        result=reuse.reuse_previews(self.apk,self.review,self.out)
        self.assertEqual(result,{"previews":1,"preview_bytes":len(self.image),"reencoded":0})
        self.assertEqual((self.out/self.name).read_bytes(),self.image)
        self.assertEqual((self.out/"manifest.json").read_bytes(),raw)
        self.assertEqual(self.apk.read_bytes(),before)

    def test_same_length_corruption_rejected(self):
        self.write(image=self.image[:-1]+bytes([self.image[-1]^1]))
        self.assert_rejected("checksum mismatch")

    def test_provenance_and_approval_rejected(self):
        for updates,reason in [({"author":"Changed"},"provenance mismatch"),
                               ({"original_sha256":"c"*64},"provenance mismatch"),
                               ({"clinical_approval":True},"approval state changed"),
                               ({"visual_review":"approved"},"approval state changed")]:
            with self.subTest(updates=updates):
                self.write([{**self.row,**updates}])
                self.assert_rejected(reason)

    def test_invalid_filenames_and_duplicate_records(self):
        for rows in [[{**self.row,"file":"../outside.jpg"}],[self.row,self.row]]:
            self.write(rows)
            self.assert_rejected("unsafe or duplicate preview")
        self.assertFalse((self.root/"outside.jpg").exists())

    def test_unregistered_and_duplicate_zip_entries(self):
        self.write(extra="unregistered.jpg")
        self.assert_rejected("unregistered preview entries")
        self.write()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore",UserWarning)
            with zipfile.ZipFile(self.apk,"a") as z:
                z.writestr(reuse.PREVIEW+self.name,self.image)
        self.assert_rejected("duplicate APK entries")

    def test_no_overwrite(self):
        self.write();self.out.mkdir()
        sentinel=self.out/"keep.txt";sentinel.write_text("unchanged")
        with self.assertRaisesRegex(ValueError,"destination must be new"):
            reuse.reuse_previews(self.apk,self.review,self.out)
        self.assertEqual(sentinel.read_text(),"unchanged")

    def test_production_and_symlink_parent_rejected(self):
        self.write()
        production=self.root/"production";production.mkdir()
        link=self.root/"alias";link.symlink_to(production,target_is_directory=True)
        with patch.object(reuse,"MAIN",production):
            for target in [production/"media"/"review-previews",link/"review-previews"]:
                with self.assertRaisesRegex(ValueError,"production assets"):
                    reuse.reuse_previews(self.apk,self.review,target)
                self.assertFalse(target.exists())

    def test_invalid_count(self):
        self.write([])
        self.assert_rejected("invalid preview count")

    def test_media_digest_covers_metadata_and_primary_assets(self):
        self.write()
        with zipfile.ZipFile(self.apk,"a") as z:
            z.writestr("assets/media/medicines/manifest.json","[]")
            z.writestr("assets/index.html","unrelated")
        result=reuse.media_digests(self.apk)
        self.assertEqual(set(result),{reuse.MANIFEST,reuse.PREVIEW+self.name,"assets/media/medicines/manifest.json"})
        self.assertEqual(result[reuse.PREVIEW+self.name],(len(self.image),self.row["sha256"]))


class ReviewedVisibilityTests(unittest.TestCase):
    target = "05ef0efb41752dc7065b7b7d9962c46e0fac88c1.mp4"
    traffic = "9fee00e06b91c279a8ec641b59524869181d471c.mp4"
    other = "a"*40 + ".mp4"
    existing = "b"*40 + ".mp4"

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.before = self.root/"before.apk"
        self.after = self.root/"after.apk"
        self.inventory = {
            self.target: {"labels": ["guide:dka", "guide:other"], "sha256": "c2640ff171db7badb58a9289dcecd238b521a38274ac24c4a8f1d903d9457fdc"},
            self.traffic: {"labels": ["guide:traffic-collision"], "sha256": "62982f917c248147b53137b390b5a48ecc17b172e081432454238d599748299a"},
        }
        self.write(self.before, [self.existing])

    def write(self, path, hidden, quarantine=None, *, changed_media=False, broken=False):
        from test_exact_media_coverage import candidate, reviewed
        pages = [{"id": ident, "ru": ident, "stepsRu": ["step"], "stepsEn": ["step"]}
                 for ident in ("dka", "other", "traffic-collision")]
        def row(name, *ids):
            return candidate(file=name, labels=[{"group": "guide", "id": "guide:"+ident} for ident in ids])
        rows = [row(self.target, "dka", "other", "dka"), row(self.other, "other"),
                row(self.existing, "dka"), row(self.traffic, "traffic-collision")]
        if broken:
            rows.append(candidate(file="c"*40+".mp4"))  # no corresponding bytes
        html = ("const PAGES="+json.dumps(pages)+";const MEDICINES=[];"
                "const REVIEW_HIDDEN_FILES="+json.dumps(hidden)+";"
                "const REVIEW_QUARANTINE="+json.dumps(quarantine or {})+";")
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("assets/index.html", html)
            z.writestr("assets/media/review/manifest.json", json.dumps({"review_only":rows}))
            for name in (self.target, self.other, self.existing, self.traffic):
                z.writestr("assets/media/review/"+name, b"changed" if changed_media and name==self.target else b"candidate")
            z.writestr("assets/media/firstaid/manifest.json", json.dumps([reviewed(topic="dka", step_index=0, step_ru="step", step_en="step")]))
            z.writestr("assets/media/firstaid/g.jpg", b"test")

    def compare(self, allowed=()):
        return reuse.verify_coverage(self.before, self.after, self.inventory, allowed)

    def test_explicit_hide_recomputes_full_exact_report(self):
        self.write(self.after, [self.existing, self.target])
        # The previous strict comparison reproduced the actual CI failure.
        before, after = reuse.audit(self.before), reuse.audit(self.after)
        self.assertNotEqual(before, after)
        with self.assertRaisesRegex(ValueError, "unexpected hidden-file change"):
            self.compare()
        result, changes, summary = self.compare([self.target])
        self.assertEqual(result, after)
        self.assertEqual(summary, before["summary"])
        self.assertEqual([x["file"] for x in changes], [self.target])
        self.assertEqual(result["guides"]["dka"]["candidate_videos"], 0)
        self.assertEqual(result["guides"]["other"]["candidate_videos"], 1)
        self.assertEqual(result["guides"]["dka"]["steps"][0]["photos"], 1)
        self.assertEqual(reuse.media_digests(self.before), reuse.media_digests(self.after))

    def test_identical_policy_still_strict(self):
        self.write(self.after, [self.existing])
        self.assertEqual(self.compare()[1], [])
        self.assertEqual(self.compare([self.target])[1], [])

    def test_extra_hide_and_unhide_rejected(self):
        for hidden in ([self.existing, self.target, self.other], [self.target]):
            with self.subTest(hidden=hidden):
                self.write(self.after, hidden)
                with self.assertRaisesRegex(ValueError, "unexpected hidden-file change"):
                    self.compare([self.target])

    def test_other_quarantine_change_is_not_allowed(self):
        self.write(self.after, [self.existing, self.target], {"other": [self.other[:16]]})
        with self.assertRaisesRegex(ValueError, "exact coverage changed"):
            self.compare([self.target])

    def test_unknown_allowlist_and_wrong_original_rejected(self):
        self.write(self.after, [self.existing, self.target])
        with self.assertRaisesRegex(ValueError, "unknown reviewed hide"):
            self.compare([self.other])
        self.inventory[self.target]["sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "not bound to the verified original"):
            self.compare([self.target])
        self.inventory[self.target]["sha256"] = "c2640ff171db7badb58a9289dcecd238b521a38274ac24c4a8f1d903d9457fdc"
        self.inventory[self.target]["labels"] = ["guide:other"]
        with self.assertRaisesRegex(ValueError, "not bound to the verified original"):
            self.compare([self.target])

    def test_two_reviewed_hides_are_independently_bound(self):
        self.write(self.after, [self.existing, self.target, self.traffic])
        with self.assertRaisesRegex(ValueError, "unexpected hidden-file change"):
            self.compare([self.target])
        result, changes, _ = self.compare([self.target, self.traffic])
        self.assertEqual({x["file"] for x in changes}, {self.target, self.traffic})
        self.assertEqual(result["guides"]["traffic-collision"]["candidate_videos"], 0)
        self.assertEqual(result["guides"]["other"]["candidate_videos"], 1)

    def test_malformed_archive_cannot_be_excused(self):
        self.write(self.after, [self.existing, self.target], broken=True)
        with self.assertRaisesRegex(ValueError, "coverage audit issues"):
            self.compare([self.target])

    def test_media_byte_change_is_rejected_before_visibility_check(self):
        self.write(self.after, [self.existing, self.target], changed_media=True)
        # Substitute only the large 1224-item inventory count; hash real ZIP entries.
        inventory = {**self.inventory, **{str(i): {} for i in range(1224-len(self.inventory))}}
        with patch.object(reuse, "read_inventory", return_value=inventory), patch.object(reuse, "verify_native"):
            with self.assertRaisesRegex(ValueError, "packaged media or metadata changed"):
                reuse.verify(self.before, self.after, allowed_hidden=[self.target])

if __name__=="__main__":unittest.main()
