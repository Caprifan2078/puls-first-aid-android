import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from build_offline_review_workspace import build,digest

class OfflineWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.apk=self.root/"sample.apk"
        self.dossier=self.root/"dossier.json"
        self.out=self.root/"output"
        self.name="a"*40+".jpg"
        self.video="b"*40+".mp4"
        self.pages=[{"id":"cpr","ru":"Тест <script>","en":"Test","level":"critical","stepsRu":["Первый"],"stepsEn":["First"]},
                    {"id":"burn","ru":"Ожог","en":"Burn","level":"urgent","stepsRu":["Шаг"],"stepsEn":["Step"]},
                    {"id":"other","ru":"Другое","en":"Other","level":"normal","stepsRu":["Шаг"],"stepsEn":["Step"]}]
        self.payload={self.name:b"fixture image",self.video:b"fixture video"}
        self.records=[]
        for name,ids in [(self.name,["cpr","burn"]),(self.video,["cpr"])]:
            data=self.payload[name]
            self.records.append({"file":name,"sha256":hashlib.sha256(data).hexdigest(),"bytes":len(data),
                "title":"<script>alert(1)</script>","author":"Fixture","license":"Fixture",
                "clinical_approval":False,"visual_review":"pending","rights_review":"pending",
                "labels":[{"group":"guide","id":"guide:"+i} for i in ids]})
        self.rows=[{"file":r["file"],"topic":p["id"],"media_sha256":r["sha256"],
                   "guide_sha256":digest(p),"format":"photo" if r["file"].endswith(".jpg") else "video",
                   "decision":"pending"} for r in self.records for p in self.pages
                   if any(l["id"]=="guide:"+p["id"] for l in r["labels"])]
        self.write()

    def write(self):
        with zipfile.ZipFile(self.apk,"w") as z:
            z.writestr("assets/index.html","const PAGES="+json.dumps(self.pages,ensure_ascii=False)+";")
            z.writestr("assets/media/review/manifest.json",json.dumps({"schema":1,"review_only":self.records}))
            for name,data in self.payload.items():
                z.writestr("assets/media/review/"+name,data)
        self.dossier.write_text(json.dumps({"schema":1,"rows":self.rows}),encoding="utf-8")

    def test_build_local_and_deduplicate(self):
        before=self.apk.read_bytes()
        result=build(self.apk,self.dossier,self.out)
        self.assertEqual(result,{"guides":3,"unique_media":2,"associations":3,"missing_photo_topics":1,"missing_video_topics":2,"approved":0})
        self.assertEqual(self.apk.read_bytes(),before)
        self.assertEqual((self.out/"media"/self.name).read_bytes(),self.payload[self.name])
        page=(self.out/"guides/cpr.html").read_text(encoding="utf-8")
        self.assertIn("Первый",page)
        self.assertIn("First",page)
        self.assertIn("../media/"+self.video,page)
        self.assertIn("&lt;script&gt;",page)
        self.assertNotIn("<script>",page)
        rows=json.loads((self.out/"decisions.json").read_text())["rows"]
        self.assertEqual(len(rows),3)
        self.assertTrue(all(r["decision"]=="pending" and not r["medical_review_ref"] for r in rows))

    def test_critical_only(self):
        r=build(self.apk,self.dossier,self.out,True)
        self.assertEqual((r["guides"],r["associations"]),(1,2))
        self.assertFalse((self.out/"guides/burn.html").exists())

    def test_missing_association_fails_atomically(self):
        self.rows.pop()
        self.write()
        with self.assertRaisesRegex(ValueError,"omits"):
            build(self.apk,self.dossier,self.out)
        self.assertFalse(self.out.exists())

    def test_altered_file_rejected(self):
        self.payload[self.name]=b"fixture IMAGE"
        self.write()
        with self.assertRaisesRegex(ValueError,"digest mismatch"):
            build(self.apk,self.dossier,self.out)
        self.assertFalse(self.out.exists())

    def test_stale_guide_rejected(self):
        self.pages[0]["stepsRu"]=["Changed"]
        self.write()
        with self.assertRaisesRegex(ValueError,"Stale dossier"):
            build(self.apk,self.dossier,self.out)
        self.assertFalse(self.out.exists())

    def test_claimed_approval_rejected(self):
        self.rows[0]["decision"]="approved"
        self.write()
        with self.assertRaisesRegex(ValueError,"pending dossiers"):
            build(self.apk,self.dossier,self.out)
        self.assertFalse(self.out.exists())

    def test_duplicate_association_rejected(self):
        self.rows.append(dict(self.rows[0]))
        self.write()
        with self.assertRaisesRegex(ValueError,"duplicate association"):
            build(self.apk,self.dossier,self.out)
        self.assertFalse(self.out.exists())

    def test_existing_destination_preserved(self):
        self.out.mkdir()
        (self.out/"keep.txt").write_text("keep")
        with self.assertRaisesRegex(ValueError,"Destination"):
            build(self.apk,self.dossier,self.out)
        self.assertEqual((self.out/"keep.txt").read_text(),"keep")

if __name__=="__main__":
    unittest.main()
