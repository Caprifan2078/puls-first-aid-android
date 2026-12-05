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

if __name__=="__main__":unittest.main()
