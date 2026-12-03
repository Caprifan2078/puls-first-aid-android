import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from PIL import Image, ImageDraw
import media_quality_audit as audit


class MediaQualityAuditTest(unittest.TestCase):
    def test_real_image_video_decode_and_quality_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            review = root / "review"
            review.mkdir()
            main = root / "main"
            main.mkdir()
            img = Image.new("RGB", (800, 480), "white")
            d = ImageDraw.Draw(img)
            d.rectangle((10,20,400,300), fill="red")
            d.ellipse((300,100,700,400), fill="blue")
            img.save(review / "good.jpg")
            shutil.copyfile(review / "good.jpg", review / "duplicate.jpg")
            img.resize((200,120)).save(review / "small.jpg")
            Image.new("RGB", (800,480), "gray").save(review / "flat.jpg")
            (review / "broken.jpg").write_bytes(b"bad jpeg")
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=640x360:rate=15","-t","2","-c:v","libx264","-pix_fmt","yuv420p","-y",str(review/"sample.mp4")],check=True,timeout=30)
            report = audit.audit(main, review, root/"out", workers=2)
            self.assertEqual(report["summary"]["files"], 6)
            self.assertEqual(report["summary"]["decode_errors"], 1)
            self.assertEqual(report["summary"]["low_resolution"], 1)
            self.assertEqual(report["summary"]["low_contrast"], 1)
            self.assertEqual(report["summary"]["exact_duplicate_groups"], 1)
            self.assertGreaterEqual(report["summary"]["near_duplicate_pairs"], 1)
            rows = {r["file"]:r for r in report["records"]}
            self.assertEqual(rows["sample.mp4"]["sampled_frames"], 3)
            self.assertEqual(rows["sample.mp4"]["width"], 640)
            self.assertEqual(rows["small.jpg"]["height"], 120)
            self.assertIn("decode_or_integrity_error",rows["broken.jpg"]["flags"])
            self.assertTrue((root/"out/sheet-001.jpg").is_file())
            self.assertEqual(json.loads((root/"out/report.json").read_text())["summary"],report["summary"])


if __name__ == "__main__":
    unittest.main()
