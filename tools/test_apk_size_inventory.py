import tempfile,unittest,zipfile
from pathlib import Path
from apk_size_inventory import inspect,video_budget

class SizeTest(unittest.TestCase):
    def test_breakdown_and_payload_totals(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.apk"
            with zipfile.ZipFile(p,"w",compression=zipfile.ZIP_STORED) as z:
                z.writestr("assets/media/review/a.mp4",b"x"*100)
                z.writestr("assets/media/review-previews/a.jpg",b"x"*20)
                z.writestr("assets/media/firstaid/a.jpg",b"x"*5)
                z.writestr("assets/index.html",b"x"*2)
                z.writestr("classes.dex",b"x"*4)
            r=inspect(p)
            self.assertEqual(r["zip_payload_bytes"],131)
            self.assertEqual(r["apk_bytes"],131+r["zip_overhead_bytes"])
            self.assertEqual(r["groups"]["media/review"]["compressed_bytes"],100)
            self.assertEqual(r["groups"]["media/review-previews"]["compressed_bytes"],20)
            self.assertEqual(r["largest_entries"][0]["name"],"assets/media/review/a.mp4")
            self.assertEqual(r["media_formats"][".mp4"]["compressed_bytes"],100)
            self.assertEqual(r["media_formats"][".jpg"]["compressed_bytes"],25)
            self.assertEqual(r["media_formats"][".jpg"]["entries"],2)
            self.assertEqual(set(r["media_formats"]),{".mp4",".jpg"})
    def test_video_budget_bands_and_targets(self):
        rows=[{"name":"assets/media/review/"+name,"compressed_bytes":size} for name,size in
              [("a.mp4",4_999_999),("b.mp4",5_000_000),("c.MP4",10_000_000),("d.mp4",20_000_000),("photo.jpg",99_000_000)]]
        report=video_budget(rows,1_100_000_000)
        self.assertEqual(report["entries"],4)
        self.assertEqual(report["bytes"],39_999_999)
        self.assertEqual([x["entries"] for x in report["size_bands"].values()],[1,1,1,1])
        self.assertTrue(report["largest_video_candidates"][0]["name"].endswith("d.mp4"))
        self.assertFalse(report["hypothetical_targets"][0]["possible_from_video_bytes_alone"])
        self.assertIsNone(video_budget([],1)["hypothetical_targets"][0]["required_video_reduction_pct"])
    def test_video_budget_is_read_only(self):
        rows=[{"name":"assets/media/review/a.mp4","compressed_bytes":123}]
        before=[dict(r) for r in rows]
        result=video_budget(rows,1000)
        self.assertEqual(rows,before)
        self.assertEqual(result["hypothetical_targets"][0]["required_reduction_bytes"],0)
    def test_unsafe_path_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.apk"
            with zipfile.ZipFile(p,"w") as z:z.writestr("../outside",b"x")
            with self.assertRaises(ValueError):inspect(p)
if __name__=="__main__":unittest.main()
