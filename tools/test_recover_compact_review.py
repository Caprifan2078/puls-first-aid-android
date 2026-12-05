import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from compact_review_partition import partition
from recover_compact_review import recover
from verify_media_preservation import read_inventory,PREFIX,MANIFEST


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.baseline=self.root/"baseline.apk"
        self.names=["a"*40+".jpg","b"*40+".mp4","c"*40+".jpg"]
        rows=[]
        with zipfile.ZipFile(self.baseline,"w") as z:
            for i,n in enumerate(self.names):
                data=("fixture"+str(i)).encode()
                rows.append(dict(file=n,original_sha1=n[:40],sha256=hashlib.sha256(data).hexdigest(),
                    bytes=len(data),clinical_approval=False,rights_review="pending",visual_review="pending",
                    labels=[{"id":"guide:cpr"}],source="source",author="author",license="license",license_url="url"))
                z.writestr(PREFIX+n,data)
            z.writestr(MANIFEST,json.dumps(dict(schema=1,review_only=rows,summary=dict(photos=2,videos=1,approved=0))))
        self.expected=read_inventory(self.baseline)
        self.hidden={self.names[1]}
        split=self.root/"split"
        partition(self.baseline,self.expected,self.hidden,split)
        self.compact=self.root/"compact.apk"
        self.excluded=split/"excluded-originals.zip"
        with zipfile.ZipFile(self.compact,"w") as z:
            for f in (split/"review").iterdir():z.write(f,PREFIX+f.name)

    def test_roundtrip_exact_original_bytes_and_manifest(self):
        out=self.root/"recovered"
        sources=[p.read_bytes() for p in (self.compact,self.excluded)]
        result=recover(self.compact,self.excluded,self.expected,self.hidden,out)
        self.assertEqual(result["recovered_files"],3)
        with zipfile.ZipFile(self.baseline) as z:
            self.assertEqual((out/"manifest.json").read_bytes(),z.read(MANIFEST))
            for n in self.names:self.assertEqual((out/n).read_bytes(),z.read(PREFIX+n))
        self.assertEqual(sources,[p.read_bytes() for p in (self.compact,self.excluded)])

    def test_existing_destination_rejected_without_overwrite(self):
        out=self.root/"existing"
        out.mkdir()
        sentinel=out/"keep.txt";sentinel.write_text("unchanged")
        with self.assertRaises(ValueError):recover(self.compact,self.excluded,self.expected,self.hidden,out)
        self.assertEqual(sentinel.read_text(),"unchanged")

    def test_corrupted_archive_fails_without_partial_output(self):
        bad=self.root/"bad.zip"
        with zipfile.ZipFile(self.excluded) as src,zipfile.ZipFile(bad,"w") as dst:
            for n in src.namelist():
                dst.writestr(n,b"corrupt" if n==PREFIX+self.names[1] else src.read(n))
        out=self.root/"recovered"
        with self.assertRaises(ValueError):recover(self.compact,bad,self.expected,self.hidden,out)
        self.assertFalse(out.exists())

    def test_wrong_visibility_policy_fails(self):
        out=self.root/"recovered"
        with self.assertRaises(ValueError):recover(self.compact,self.excluded,self.expected,{self.names[0]},out)
        self.assertFalse(out.exists())


if __name__=="__main__":unittest.main()
