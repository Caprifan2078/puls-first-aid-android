import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import collect_guide_media as m

class GuideMediaTests(unittest.TestCase):
    def test_all_guides_and_critical_priority(self):
        rows=m.topics()
        self.assertEqual(len(rows),162)
        self.assertEqual(sum(r["priority"]=="critical" for r in rows),73)
        self.assertTrue(all(m.search_terms(r).strip() for r in rows))
        self.assertEqual(len({r["id"] for i in range(m.SHARDS) for r in rows[i::m.SHARDS]}),162)
        self.assertEqual(m.search_terms({"id":"stroke"}),"stroke FAST signs")

    def test_reject_wrong_mime_or_license(self):
        page={"title":"File:Test.jpg","imageinfo":[{"mime":"image/jpeg","size":2000,"sha1":"a"*40,"extmetadata":{"LicenseShortName":{"value":"CC BY 4.0"},"LicenseUrl":{"value":"https://creativecommons.org/licenses/by/4.0/"},"Artist":{"value":"Synthetic QA"}}}]}
        self.assertEqual(m.candidate(page,"photo")["id"],"guide-"+"a"*40)
        with self.assertRaises(ValueError):m.candidate(page,"video")
        page["imageinfo"][0]["extmetadata"]["LicenseUrl"]["value"]="https://example.org/"
        with self.assertRaises(ValueError):m.candidate(page,"photo")

    def test_summary_rejects_partial_and_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"report.json"
            rows=[{"topic":"guide:"+r["id"],"priority":r["priority"],"photo":[],"video":[]} for r in m.topics()]
            p.write_text(json.dumps({"topics":rows[:-1]}))
            with self.assertRaises(ValueError):m.summarize(Path(tmp))
            p.write_text(json.dumps({"topics":rows[:-1]+[rows[0]]}))
            with self.assertRaises(ValueError):m.summarize(Path(tmp))
            rows[0]["photo"]=["test"]
            p.write_text(json.dumps({"topics":rows}))
            result=m.summarize(Path(tmp))
            self.assertEqual(result["photo_targets"],1)
            self.assertEqual(result["critical_photo_targets"],1)
            self.assertEqual(result["clinical_approval"],0)

    def test_search_error_and_empty_are_not_counted(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(m,"topics",return_value=[{"id":"stroke","priority":"critical"}]),patch.object(m,"search",side_effect=[ValueError("rate limit"),[]]),patch.object(m.time,"sleep"):
            rows=m.acquire(0,Path(tmp))
            self.assertEqual(rows[0]["photo"],[])
            self.assertEqual(rows[0]["video"],[])
            self.assertIn("rate limit",rows[0]["errors"][0])
