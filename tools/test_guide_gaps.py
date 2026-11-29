import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import collect_guide_gaps as g
class GapTests(unittest.TestCase):
    def test_alternatives(self):
        for r in g.base.topics():
            terms=g.alternatives(r)
            self.assertTrue(terms,r["id"])
            self.assertEqual(len(terms),len(set(terms)))
            self.assertNotIn(g.base.search_terms(r),terms)
    def test_skip_existing(self):
        with tempfile.TemporaryDirectory() as d, patch.object(g.base,"topics",return_value=[{"id":"stroke","priority":"critical","en":"Stroke","ru":"Инсульт"}]),patch.object(g.base,"search",return_value=[]) as search,patch.object(g.time,"sleep"):
            rows=g.run(0,Path(d),{"guide:stroke":{"photo":["a"],"video":["b"]}})
            search.assert_not_called()
            self.assertEqual(rows[0]["queries"],[])
    def test_merge_preserves_first_pass_and_rejects_partial(self):
        with tempfile.TemporaryDirectory() as d:
            old={"guide:a":{"priority":"critical","photo":["p"],"video":[]},"guide:b":{"priority":"urgent","photo":[],"video":["v"]}}
            p=Path(d)/"report.json"
            rows=[{"topic":"guide:a","priority":"critical","photo":[],"video":["x"]},{"topic":"guide:b","priority":"urgent","photo":["y"],"video":[]}]
            p.write_text(json.dumps({"topics":rows[:1]}))
            with self.assertRaises(ValueError):g.merge(old,Path(d))
            p.write_text(json.dumps({"topics":rows}))
            result=g.merge(old,Path(d))
            self.assertEqual(result["both_targets"],2)
            self.assertEqual(result["clinical_approval"],0)
