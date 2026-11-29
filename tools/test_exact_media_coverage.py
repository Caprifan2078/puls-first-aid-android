import json,tempfile,unittest,zipfile
from pathlib import Path
from exact_media_coverage import audit
class Coverage(unittest.TestCase):
    def test_candidate_is_not_approved_and_topic_is_not_step(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.apk"
            pages=[{"id":"g","ru":"Guide","stepsRu":["step"],"stepsEn":["step"]}]
            meds=[{"id":"m","ru":"Medicine"}]
            approved={"topic":"g","file":"g.jpg","rights_review":"approved","visual_review":"approved","review_ref":"test","clinical_approval":True}
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("assets/index.html","const PAGES="+json.dumps(pages)+";const MEDICINES="+json.dumps(meds)+";")
                z.writestr("assets/media/firstaid/manifest.json",json.dumps([approved]))
                z.writestr("assets/media/firstaid/g.jpg",b"test")
                z.writestr("assets/media/review/manifest.json",json.dumps({"review_only":[{"file":"candidate.mp4","labels":[{"group":"guide","id":"guide:g"}]}]}))
                z.writestr("assets/media/review/candidate.mp4",b"test")
            r=audit(p)
            self.assertEqual(r["summary"]["guides_with_approved_photo"],1)
            self.assertEqual(r["summary"]["steps_with_approved_photo"],0)
            self.assertEqual(r["summary"]["guides_with_candidate_video"],1)
            self.assertEqual(r["summary"]["guides_with_approved_video"],0)
            self.assertFalse(r["complete"])
    def test_missing_and_mismatched_step_not_counted(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.apk"
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("assets/index.html",'const PAGES=[{"id":"g","ru":"Guide","stepsRu":["step"],"stepsEn":["step"]}];const MEDICINES=[{"id":"m","ru":"Med"}];')
                z.writestr("assets/media/medicines/manifest.json",'[{"id":"m"}]')
                z.writestr("assets/media/firstaid/manifest.json",'[{"topic":"g","file":"g.jpg","rights_review":"approved","visual_review":"approved","review_ref":"test","clinical_approval":true,"step_index":0,"step_ru":"wrong","step_en":"step"}]')
                z.writestr("assets/media/firstaid/g.jpg",b"test")
            r=audit(p)
            self.assertEqual(r["summary"]["medicines_with_local_photo"],0)
            self.assertEqual(r["summary"]["guides_with_approved_photo"],0)
            self.assertEqual(len(r["issues"]),2)
            self.assertFalse(r["complete"])
if __name__=="__main__":unittest.main()
