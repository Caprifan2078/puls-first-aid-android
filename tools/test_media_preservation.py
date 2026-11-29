import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from verify_media_preservation import compare,read_inventory,PREFIX,MANIFEST
class PreservationTest(unittest.TestCase):
    def fixture(self):
        return {"a.jpg":{"sha256":"a","bytes":10,"labels":["guide:cpr"],"source":"s","author":"a","license":"l","license_url":"u"}}
    def test_new_file_and_label_allowed(self):
        a=self.fixture();b=self.fixture();b["a.jpg"]["labels"].append("guide:stroke");b["b.mp4"]=b["a.jpg"].copy()
        self.assertTrue(compare(a,b)["passed"])
    def test_loss_or_replacement_fails_even_when_counts_equal(self):
        a=self.fixture();b=self.fixture();b["b.jpg"]=b.pop("a.jpg")
        self.assertFalse(compare(a,b)["passed"])
        b=self.fixture();b["a.jpg"]["sha256"]="different"
        self.assertFalse(compare(a,b)["passed"])
    def test_lost_association_and_attribution(self):
        a=self.fixture();b=self.fixture();b["a.jpg"]["labels"]=[];b["a.jpg"]["author"]="different"
        r=compare(a,b);self.assertFalse(r["passed"]);self.assertEqual(len(r["lost_links"]),1);self.assertEqual(len(r["metadata_changed"]),1)
    def test_apk_digest_checks_real_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            apk=Path(d)/"fixture.apk";name="a"*40+".jpg";content=b"fixture"
            row={"file":name,"original_sha1":"a"*40,"sha256":hashlib.sha256(content).hexdigest(),"bytes":len(content),"clinical_approval":False,"rights_review":"pending","visual_review":"pending","source":"s","author":"a","license":"l","license_url":"u","labels":[]}
            manifest={"schema":1,"review_only":[row],"summary":{"photos":1,"videos":0,"approved":0}}
            def write(payload):
                with zipfile.ZipFile(apk,"w") as z:z.writestr(MANIFEST,json.dumps(manifest));z.writestr(PREFIX+name,payload)
            write(content);self.assertEqual(len(read_inventory(apk)),1)
            write(b"changed");self.assertRaisesRegex(ValueError,"digest mismatch",read_inventory,apk)
