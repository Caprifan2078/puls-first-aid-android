import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch
from video_profile_sweep import checked_destination, rank_sources, winner, PROFILES, ROOT
from video_compression_pilot import compress
from test_video_compression_provenance import ROW, NAME

def result(crf=20, size=800, **changes):
    return {"status": "candidate", "crf": crf, "original_bytes": 1000, "candidate_bytes": size,
            "ssim": .99, "min_frame_ssim": .97, "clinical_approval": False,
            "visual_review": "pending", "rights_review": "pending", "candidate_sha256": "a"*64, **changes}

class SweepTests(unittest.TestCase):
    def test_select_smallest_passing_candidate(self):
        a,b,c = result(20,800),result(23,700),result(26,600,status="quality_or_savings_gate")
        self.assertEqual(winner([a,b,c]),b)
        self.assertIsNone(winner([c]))
        self.assertEqual(winner([result(23,700),result(20,700,ssim=.995)])["crf"],20)

    def test_independent_gate(self):
        for changes in ({"clinical_approval":True},{"rights_review":"approved"},{"visual_review":"approved"},
                        {"candidate_bytes":900},{"ssim":.984},{"min_frame_ssim":.949},
                        {"candidate_sha256":"bad"},{"crf":29}):
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    winner([{**result(),**changes}])

    def test_invalid_profiles_rejected_before_probe(self):
        for crf in (True,19,21,29,100,None):
            with self.assertRaises(ValueError):
                compress(Path("missing"),Path("missing"),crf)

    def test_output_guard(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            self.assertEqual(checked_destination(root/"new"),root/"new")
            with self.assertRaises(ValueError):
                checked_destination(root)
            with self.assertRaises(ValueError):
                checked_destination(ROOT/"app"/"src"/"debug"/"assets"/"sweep")
            (root/"alias").symlink_to(ROOT/"app"/"src",target_is_directory=True)
            with self.assertRaises(ValueError):
                checked_destination(root/"alias"/"new")

    def test_rank_only_visible_guide_videos_and_size(self):
        size=1_000_000
        def row(name,**changes):
            return {**ROW,"file":name,"original_sha1":name[:40],"bytes":size,
                    "labels":[{"group":"guide","id":"guide:cpr"}],**changes}
        names=[ch*40+".mp4" for ch in "abcd"]
        index={names[0]:row(names[0]),names[1]:row(names[1],labels=[{"group":"medicine","id":"medicine:x"}]),
               names[2]:row(names[2]),names[3]:row(names[3],bytes=size-1)}
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"fixture.apk"
            with zipfile.ZipFile(p,"w") as z:
                for n,r in index.items():
                    z.writestr("assets/media/review/"+n,b"x"*r["bytes"])
            with zipfile.ZipFile(p) as z, patch("video_profile_sweep.source_provenance",return_value={"fixture":True}) as check:
                self.assertEqual([x[0] for x in rank_sources(z,index,{names[2]})],[names[0]])
                self.assertEqual(check.call_count,1)

if __name__=="__main__":
    unittest.main()
