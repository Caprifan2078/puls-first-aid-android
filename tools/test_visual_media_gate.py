import unittest,tempfile,json
from pathlib import Path
from visual_media_gate import verify,digest
class Gate(unittest.TestCase):
    def test_accept_only_reviewed_target_and_reject_changed_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);f=p/"x.jpg";f.write_bytes(b"fixture")
            r={"review_only":[{"file":"x.jpg","sha256":digest(b"fixture"),"original_sha1":"a"*40,"source":"https://example.invalid","matches":[{"target":"medicine:a"},{"target":"medicine:b"}]}]}
            b=json.dumps(r).encode();(p/"report.json").write_bytes(b)
            policy={"reports":[{"report_sha256":digest(b),"unique_files":1,"retain_for_review":["medicine:a"]}]}
            result=verify(p,policy);self.assertEqual((result["retained"],result["rejected"],result["approved"]),(1,1,0))
            f.write_bytes(b"changed")
            with self.assertRaises(ValueError):verify(p,policy)
    def test_missing_report_fails(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):verify(Path(d),{"reports":[{"report_sha256":"a"*64}]})
if __name__=="__main__":unittest.main()
