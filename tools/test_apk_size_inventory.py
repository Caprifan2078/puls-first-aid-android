import tempfile,unittest,zipfile
from pathlib import Path
from apk_size_inventory import inspect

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
    def test_unsafe_path_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"test.apk"
            with zipfile.ZipFile(p,"w") as z:z.writestr("../outside",b"x")
            with self.assertRaises(ValueError):inspect(p)
if __name__=="__main__":unittest.main()
