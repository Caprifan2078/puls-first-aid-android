import json
import hashlib
import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest
from collect_exact_medicine_photo_pilot import TARGETS, selected, match_description, collect_candidate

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
    def test_invalid_coverage_never_selects(self):
        ident=TARGETS[0][0]
        rows=json.loads(self.html.removeprefix("const MEDICINES=").removesuffix(";"))
        with self.assertRaises(ValueError):
            selected(self.coverage,"const MEDICINES="+json.dumps(rows+[rows[0]])+";")
        for field,bad in (("local_photo","false"),("candidate_photos",-1),("candidate_photos",False),("candidate_photos","0")):
            with self.subTest(field=field,bad=bad):
                row=self.coverage["medicines"][ident]
                original=row[field]
                row[field]=bad
                try:
                    with self.assertRaises(ValueError):
                        selected(self.coverage,self.html)
                finally:
                    row[field]=original

    def test_failed_output_removed_and_duplicate_preserved(self):
        slug="guide-"+"a"*40
        candidate={"id":slug,"reviewed_original_sha1":"a"*40}
        with tempfile.TemporaryDirectory() as td:
            out=Path(td)
            target=out/(slug+".jpg")
            seen=set()
            def fake(mode):
                def run(_):
                    target.write_bytes(b"fixture")
                    if mode=="decode_failure":
                        raise RuntimeError("decode failed")
                    return {"file":target.name,"original_sha1":"a"*40,
                            "clinical_approval":mode=="approved","rights_review":"pending",
                            "visual_review":"pending","review_ref":"","bytes":7,
                            "sha256":hashlib.sha256(b"fixture").hexdigest() if mode!="bad_hash" else "bad"}
                return run
            for mode in ("decode_failure","approved","bad_hash"):
                with self.subTest(mode=mode), patch("collect_exact_medicine_photo_pilot.base.collector.collect",side_effect=fake(mode)):
                    with self.assertRaises((ValueError,RuntimeError)):
                        collect_candidate(candidate,out,seen)
                    self.assertFalse(target.exists())
                    self.assertFalse(seen)
            with patch("collect_exact_medicine_photo_pilot.base.collector.collect",side_effect=fake("valid")) as collect:
                self.assertEqual(collect_candidate(candidate,out,seen)["file"],target.name)
                with self.assertRaises(ValueError):
                    collect_candidate(candidate,out,seen)
                self.assertEqual(collect.call_count,1)
                self.assertEqual(target.read_bytes(),b"fixture")

if __name__=="__main__":
    unittest.main()
