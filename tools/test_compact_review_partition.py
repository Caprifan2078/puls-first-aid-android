import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from compact_review_partition import partition,verify_split
from verify_media_preservation import read_inventory,PREFIX,MANIFEST

class SplitTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.apk=self.root/"baseline.apk"
        self.names=["a"*40+".jpg","b"*40+".mp4","c"*40+".jpg"]
        rows=[]
        with zipfile.ZipFile(self.apk,"w") as z:
            for i,n in enumerate(self.names):
                data=("fixture"+str(i)).encode()
                rows.append(dict(file=n,original_sha1=n[:40],sha256=hashlib.sha256(data).hexdigest(),
                    bytes=len(data),clinical_approval=False,rights_review="pending",visual_review="pending",
                    labels=[{"id":"guide:cpr"}],source="source",author="author",license="license",license_url="url"))
                z.writestr(PREFIX+n,data)
            z.writestr(MANIFEST,json.dumps(dict(schema=1,review_only=rows,summary=dict(photos=2,videos=1,approved=0))))
        self.expected=read_inventory(self.apk)

    def test_exact_split_and_immutable_baseline(self):
        before=self.apk.read_bytes()
        out=self.root/"partition"
        hidden={self.names[1]}
        r=partition(self.apk,self.expected,hidden,out)
        self.assertEqual(r["retained_files"],2)
        compact=self.root/"compact.apk"
        with zipfile.ZipFile(compact,"w") as z:
            for f in (out/"review").iterdir():z.write(f,PREFIX+f.name)
        self.assertTrue(verify_split(compact,out/"excluded-originals.zip",self.expected,hidden)["passed"])
        self.assertEqual(self.apk.read_bytes(),before)
        with self.assertRaises(ValueError):verify_split(compact,out/"excluded-originals.zip",self.expected,{self.names[0]})

    def test_invalid_exclusion_and_destination(self):
        for hidden in (set(),set(self.names),{"absent.mp4"}):
            with self.assertRaises(ValueError):partition(self.apk,self.expected,hidden,self.root/"out")
        out=self.root/"out";out.mkdir()
        with self.assertRaises(ValueError):partition(self.apk,self.expected,{self.names[1]},out)
    def test_changed_lock_rejected(self):
        wrong={**self.expected,self.names[0]:{**self.expected[self.names[0]],"bytes":1}}
        with self.assertRaises(ValueError):partition(self.apk,wrong,{self.names[1]},self.root/"out")

if __name__=="__main__":unittest.main()
