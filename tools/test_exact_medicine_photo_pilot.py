import json
import unittest
from collect_exact_medicine_photo_pilot import TARGETS, selected, match_description

class ExactMedicinePhotoPilot(unittest.TestCase):
    def setUp(self):
        ids=[t[0] for t in TARGETS]
        ids += ["fixture-"+str(i) for i in range(534-len(ids))]
        self.html="const MEDICINES="+json.dumps([{"id":i} for i in ids])+";"
        self.coverage={"medicines":{i:{"local_photo":False,"candidate_photos":0} for i in ids}}
    def test_select_only_missing_targets(self):
        self.coverage["medicines"][TARGETS[0][0]]["local_photo"]=True
        self.coverage["medicines"][TARGETS[1][0]]["candidate_photos"]=1
        self.assertEqual(selected(self.coverage,self.html),list(TARGETS[2:]))
    def test_mismatched_inventory_fails_closed(self):
        self.coverage["medicines"].pop(TARGETS[0][0])
        with self.assertRaises(ValueError):
            selected(self.coverage,self.html)
    def test_exact_ingredient_description(self):
        def page(text):
            return {"imageinfo":[{"extmetadata":{"ImageDescription":{"value":text}}}]}
        words=("ciclosporin","cyclosporine")
        self.assertTrue(match_description(page("<p>Equoral contains ciclosporin.</p>"),words))
        self.assertFalse(match_description(page("Unrelated cyclosporineX product"),words))
        self.assertFalse(match_description(page("Equoral package"),words))
if __name__=="__main__":
    unittest.main()
