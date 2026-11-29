import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from restore_review_media import restore
from verify_media_preservation import PREFIX,MANIFEST

class RestoreTest(unittest.TestCase):
    def fixture(self,root,broken=False,extra=False):
        apk=root/"test.apk";name="a"*40+".jpg";payload=b"photo bytes"
        row={"file":name,"original_sha1":"a"*40,"sha256":hashlib.sha256(payload).hexdigest(),"bytes":len(payload),"clinical_approval":False,"rights_review":"pending","visual_review":"pending","source":"fixture","author":"fixture","license":"fixture","license_url":"fixture","labels":[{"id":"guide:test"}]}
        manifest=json.dumps({"schema":1,"review_only":[row],"summary":{"photos":1,"videos":0,"approved":0}}).encode()
        with zipfile.ZipFile(apk,"w") as z:
            z.writestr(MANIFEST,manifest);z.writestr(PREFIX+name,b"bad content" if broken else payload)
            if extra:z.writestr(PREFIX+"unexpected.jpg",b"unregistered")
        return apk,name,payload,manifest
    def test_preserve_bytes_manifest_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);apk,name,payload,manifest=self.fixture(root);out=root/"recovered"
            self.assertEqual(restore(apk,out)["restored"],1)
            self.assertEqual((out/name).read_bytes(),payload)
            self.assertEqual((out/"manifest.json").read_bytes(),manifest)
            with self.assertRaisesRegex(ValueError,"already exists"):restore(apk,out)
    def test_corrupt_or_unregistered_never_restores_partial_library(self):
        for broken,extra in [(True,False),(False,True)]:
            with tempfile.TemporaryDirectory() as d:
                root=Path(d);apk,*_=self.fixture(root,broken,extra);out=root/"recovered"
                with self.assertRaises(ValueError):restore(apk,out)
                self.assertFalse(out.exists())
    def test_production_path_rejected(self):
        from restore_review_media import ROOT
        with self.assertRaisesRegex(ValueError,"production"):restore(Path("missing.apk"),ROOT/"app/src/main/assets/media/review")
