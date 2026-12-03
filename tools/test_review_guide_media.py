import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import review_guide_media as r
class ReviewImportTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.html=self.root/"index.html"
        self.page={"id":"cpr","ru":"СЛР","en":"CPR","level":"critical","stepsRu":["RU"],"stepsEn":["EN"]}
        self.html.write_text("const PAGES="+json.dumps([self.page])+";",encoding="utf-8")
        self.name="a"*40+".jpg";self.row={"file":self.name,"sha256":"b"*64,"title":"test","author":"test","license":"CC0 1.0","license_url":"https://creativecommons.org/publicdomain/zero/1.0/","source":"https://commons.wikimedia.org/wiki/File:Test.jpg","modifications":"test","labels":[{"id":"guide:cpr","group":"guide"}]}
        (self.root/self.name).write_bytes(b"fixture")
        self.addCleanup(patch.stopall)
        patch.object(r,"candidates",return_value={self.name:self.row}).start()
        patch.object(r,"validate_record").start()
        self.decisions=self.root/"review.json";r.dossier(self.root,self.html,self.decisions)
    def approve(self):
        data=r.read_json(self.decisions)
        data["rows"][0].update(decision="approved",medical_review_ref="fixture clinical",rights_review_ref="fixture rights",visual_review_ref="fixture visual",caption_ru="Фото",caption_en="Photo",step_index=0)
        return data
    def test_pending_never_imported(self):
        with self.assertRaisesRegex(ValueError,"no independently reviewed"):
            r.stage(self.root,self.html,self.decisions,self.root/"stage")
        self.assertFalse((self.root/"stage").exists())
    def test_exact_step_and_no_live_overwrite(self):
        r.write_json(self.decisions,self.approve())
        out=self.root/"stage";self.assertEqual(r.stage(self.root,self.html,self.decisions,out),1)
        rec=r.read_json(out/"manifest.json")[0]
        self.assertEqual((rec["step_ru"],rec["step_en"]),("RU","EN"))
        self.assertTrue(rec["clinical_approval"])
        with self.assertRaisesRegex(ValueError,"destination"):r.stage(self.root,self.html,self.decisions,out)
    def test_changed_guide_and_missing_review_fail(self):
        data=self.approve();data["rows"][0]["medical_review_ref"]="";r.write_json(self.decisions,data)
        with self.assertRaisesRegex(ValueError,"reviewer evidence"):r.stage(self.root,self.html,self.decisions,self.root/"stage")
        r.write_json(self.decisions,self.approve())
        self.page["stepsRu"]=["changed"];self.html.write_text("const PAGES="+json.dumps([self.page])+";")
        with self.assertRaisesRegex(ValueError,"changed since review"):r.stage(self.root,self.html,self.decisions,self.root/"stage")

    def test_blocked_recovery_video_cannot_be_staged(self):
        name="82689bebfa6a3c2fa9d6c7efbf78a5c542d60cb2.mp4"
        page={**self.page,"id":"unconscious"}
        self.html.write_text("const PAGES="+json.dumps([page])+";",encoding="utf-8")
        row={**self.row,"file":name,"labels":[{"group":"guide","id":"guide:unconscious"}]}
        with patch.object(r,"candidates",return_value={name:row}):
            self.assertEqual(r.dossier(self.root,self.html,self.decisions),0)
            data=r.read_json(self.decisions)
            data["rows"]=[{"file":name,"topic":"unconscious","decision":"approved"}]
            r.write_json(self.decisions,data)
            with self.assertRaisesRegex(ValueError,"invalid or duplicate"):
                r.stage(self.root,self.html,self.decisions,self.root/"blocked")
        self.assertFalse((self.root/"blocked").exists())


    def test_quarantine_exact_match_and_stage_rejection(self):
        self.html.write_text("const PAGES="+json.dumps([self.page])+";const REVIEW_QUARANTINE="+json.dumps({"cpr":[self.name[:16]]})+";")
        self.assertEqual(r.dossier(self.root,self.html,self.decisions,True),0)
        data=r.read_json(self.decisions)
        self.assertEqual(data["quarantined"][0]["file"],self.name)
        data["rows"]=[{"file":self.name,"topic":"cpr","decision":"approved"}]
        r.write_json(self.decisions,data)
        with self.assertRaisesRegex(ValueError,"invalid or duplicate"):
            r.stage(self.root,self.html,self.decisions,self.root/"blocked-new")
        with self.assertRaisesRegex(ValueError,"missing or ambiguous"):
            r.validate_quarantine_matches({},{"cpr":self.page},{"cpr":[self.name[:16]]})
        collision=self.name[:16]+"c"*24+".jpg"
        with self.assertRaisesRegex(ValueError,"missing or ambiguous"):
            r.validate_quarantine_matches({self.name:self.row,collision:self.row},{"cpr":self.page},{"cpr":[self.name[:16]]})


    def test_hidden_original_cannot_be_staged_or_counted(self):
        self.html.write_text("const PAGES="+json.dumps([self.page])+";const REVIEW_HIDDEN_FILES="+json.dumps([self.name])+";")
        self.assertEqual(r.dossier(self.root,self.html,self.decisions,True),0)
        data=r.read_json(self.decisions)
        self.assertEqual(data["hidden_files"],[self.name])
        data["rows"]=[{"file":self.name,"topic":"cpr","decision":"approved"}]
        r.write_json(self.decisions,data)
        with self.assertRaisesRegex(ValueError,"invalid or duplicate"):
            r.stage(self.root,self.html,self.decisions,self.root/"hidden-stage")
        with patch.object(r,"candidates",return_value={}):
            with self.assertRaisesRegex(ValueError,"missing hidden original"):
                r.dossier(self.root,self.html,self.decisions,True)
