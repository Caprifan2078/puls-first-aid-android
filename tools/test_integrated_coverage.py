import unittest
from check_integrated_coverage import audit
class IntegratedCoverage(unittest.TestCase):
    def fixture(self):
        counts={f"g{i}":{"photo":int(i<159),"video":int(i<109)} for i in range(162)}
        rows=[{"topic":t,"format":k,"file":t+"."+k,"decision":"pending"} for t,c in counts.items() for k,n in c.items() if n]
        return {"coverage":counts,"rows":rows},{"photos":1018,"videos":224,"approved":0}
    def test_report_matches_rows(self):
        d,c=self.fixture();r=audit(d,c)
        self.assertEqual(len(r["missing_photo_topics"]),3)
        self.assertEqual(len(r["missing_video_topics"]),53)
    def test_media_loss_detected(self):
        d,c=self.fixture();c["videos"]=223
        with self.assertRaisesRegex(ValueError,"regression"):audit(d,c)
    def test_added_photo_loss_detected(self):
        d,c=self.fixture();c["photos"]=1017
        with self.assertRaisesRegex(ValueError,"regression"):audit(d,c)
    def test_fake_approval_and_duplicate_rejected(self):
        d,c=self.fixture();d["rows"][0]["decision"]="approved"
        with self.assertRaisesRegex(ValueError,"automatic approvals"):audit(d,c)
        d,c=self.fixture();d["rows"].append(d["rows"][0])
        with self.assertRaisesRegex(ValueError,"duplicate"):audit(d,c)
