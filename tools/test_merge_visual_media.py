import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from merge_visual_media import merge
def sha(b):return hashlib.sha256(b).hexdigest()
class Merge(unittest.TestCase):
    def test_keeps_old_file_and_excludes_rejected_association(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);dest=root/"dest";dest.mkdir();ins=root/"ins";ins.mkdir()
            old={"file":"a.jpg","original_sha1":"a"*40,"sha256":sha(b"old"),"bytes":3,"labels":[{"id":"medicine:old"}]}
            (dest/"a.jpg").write_bytes(b"old");(dest/"manifest.json").write_text(json.dumps({"review_only":[old],"summary":{}}))
            raw={"file":"new.jpg","original_sha1":"b"*40,"sha256":sha(b"new"),"bytes":3,"matches":[{"target":"medicine:good"},{"target":"medicine:bad"}]}
            (ins/"new.jpg").write_bytes(b"new");(ins/"report.json").write_text(json.dumps({"review_only":[raw]}))
            report={"retained_for_review":[{"target":"medicine:good","original_sha1":raw["original_sha1"],"sha256":raw["sha256"]}],"rejected":1}
            def verify(p):return {"assets/media/review/"+f.name:sha(f.read_bytes()) for f in p.iterdir()}
            targets={k:{"kind":"medicine"} for k in ("medicine:old","medicine:good","medicine:bad")}
            with patch("merge_visual_media.verify_pack",side_effect=verify),patch("merge_visual_media.verify_triage",return_value=report),patch("merge_visual_media.validate"):
                result=merge(dest,ins,{},targets)
            self.assertEqual(result["new_files"],1);self.assertEqual((dest/"a.jpg").read_bytes(),b"old")
            rows=json.loads((dest/"manifest.json").read_text())["review_only"]
            self.assertEqual(rows[1]["labels"][0]["id"],"medicine:good")
            self.assertEqual(len(rows[1]["labels"]),1);self.assertFalse(rows[1]["clinical_approval"])
if __name__=="__main__":unittest.main()
