import json,tempfile,unittest
from pathlib import Path
from close_media_gaps import tasks,medicine_match,summarize
class Gaps(unittest.TestCase):
    def test_only_missing(self):
        html='const PAGES=[{"id":"cpr","en":"CPR","ru":"СЛР"}];const MEDICINES=[{"id":"a","en":"A drug","ru":"А"},{"id":"b","en":"B drug","ru":"Б"}];'
        r={"guides":{"cpr":{"candidate_photos":1}},"medicines":{"a":{"local_photo":True}}}
        self.assertEqual([(t["target"],t["kind"]) for t in tasks(r,html)],[("guide:cpr","video"),("medicine:b","photo")])
    def test_medicine_metadata(self):
        self.assertTrue(medicine_match({"title":"File:Paracetamol tablets.jpg"},"Paracetamol"))
        self.assertFalse(medicine_match({"title":"File:Ibuprofen.jpg"},"Paracetamol"))
        self.assertFalse(medicine_match({"title":"File:Metoprolol.jpg"},"Prolol"))
    def test_summary_rejects_incomplete_shard(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):summarize([{"target":"guide:cpr","kind":"video"}],Path(d))
if __name__=="__main__":unittest.main()
