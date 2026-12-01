import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from exact_media_coverage import audit,review_queue,write_review_queue
def reviewed(**extra):
    return dict({"topic":"g","file":"g.jpg","rights_review":"approved","visual_review":"approved","review_ref":"test","clinical_approval":True,"author":"Test Author","license":"CC0","license_url":"https://creativecommons.org/publicdomain/zero/1.0/","source":"https://commons.wikimedia.org/wiki/File:Test.jpg","ru":"Фото","en":"Photo","sha256":hashlib.sha256(b"test").hexdigest()},**extra)

class Coverage(unittest.TestCase):
    def test_candidate_is_not_approved_and_topic_is_not_step(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.apk"
            pages=[{"id":"g","ru":"Guide","stepsRu":["step"],"stepsEn":["step"]}]
            meds=[{"id":"m","ru":"Medicine"}]
            approved=reviewed()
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
                z.writestr("assets/media/firstaid/manifest.json",json.dumps([reviewed(step_index=0,step_ru="wrong",step_en="step")]))
                z.writestr("assets/media/firstaid/g.jpg",b"test")
            r=audit(p)
            self.assertEqual(r["summary"]["medicines_with_local_photo"],0)
            self.assertEqual(r["summary"]["guides_with_approved_photo"],0)
            self.assertEqual(len(r["issues"]),2)
            self.assertFalse(r["complete"])
    def test_strict_metadata_checksum_and_review_priority(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.apk"
            pages=[{"id":"g","ru":"Guide","level":"critical","stepsRu":["step"],"stepsEn":["step"]},{"id":"other","ru":"Other","level":"common","stepsRu":["another"],"stepsEn":["another"]}]
            with zipfile.ZipFile(p,"w") as z:
                z.writestr("assets/index.html","const PAGES="+json.dumps(pages)+";const MEDICINES=[];")
                z.writestr("assets/media/firstaid/manifest.json",json.dumps([
                    reviewed(license_url="https://invalid.example/"),reviewed(file="bad.jpg",sha256="0"*64),reviewed(step_index=0,step_ru="step",step_en="step")
                ]))
                z.writestr("assets/media/firstaid/g.jpg",b"test")
                z.writestr("assets/media/firstaid/bad.jpg",b"test")
                z.writestr("assets/media/review/manifest.json",json.dumps({"review_only":[{"file":"candidate.mp4","labels":[{"group":"guide","id":"guide:g"}]}]}))
                z.writestr("assets/media/review/candidate.mp4",b"candidate")
            report=audit(p)
            self.assertEqual(report["summary"]["steps_with_approved_photo"],1)
            self.assertEqual(report["summary"]["guides_with_approved_video"],0)
            self.assertEqual({i["category"] for i in report["issues"]},{"firstaid","checksum"})
            queue=review_queue(report)
            self.assertEqual(len(queue),6)
            self.assertEqual([x["priority"] for x in queue[:2]],["critical","critical"])
            self.assertTrue(all(x["format"]=="video" and x["topic_candidates"]==1 for x in queue[:2]))
            self.assertEqual(queue[1]["step_text"],"step")
            output=Path(d)/"queue.tsv"
            write_review_queue(report,output)
            self.assertEqual(len(output.read_text(encoding="utf-8-sig").splitlines()),7)
if __name__=="__main__":unittest.main()
