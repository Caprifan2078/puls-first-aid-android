import json,re,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class MedicalSourceAudit(unittest.TestCase):
    def test_guide_inventory_and_bilingual_steps(self):
        h=(ROOT/"app/src/main/assets/index.html").read_text(encoding="utf-8")
        pages,_=json.JSONDecoder().raw_decode(h.split("const PAGES=",1)[1])
        self.assertEqual(len(pages),162)
        self.assertEqual(sum(p["level"]=="critical" for p in pages),73)
        for p in pages:self.assertEqual(len(p["stepsRu"]),len(p["stepsEn"]),p["id"])
        by={p["id"]:p for p in pages}
        self.assertIn("аспирин",by["stroke"]["avoidRu"])
        self.assertIn("five initial rescue breaths",by["drowning"]["stepsEn"][2])
        self.assertIn("Stop immediately",by["infant-choking"]["stepsEn"][3])
        self.assertIn("emergency department",by["head-injury-anticoagulant"]["stepsEn"][0])
        for name in ("media-inventory-20261126.json","media-inventory-expansion-20261126.json"):
            for row in json.loads((ROOT/name).read_text(encoding="utf-8"))["targets"]:
                if row["kind"]!="guide":continue
                p=by[row["id"].removeprefix("guide:")]
                self.assertEqual([s["ru"] for s in row["steps"]],p["stepsRu"],p["id"])
                self.assertEqual([s["en"] for s in row["steps"]],p["stepsEn"],p["id"])
    def test_audit_does_not_claim_independent_approval(self):
        a=json.loads((ROOT/"research/medical-source-audit-20261129.json").read_text(encoding="utf-8"))
        self.assertEqual(a["media"]["clinical_approval_count"],0)
        self.assertEqual(len(a["reviewed"])+len(a["remaining_guides"]),162)
