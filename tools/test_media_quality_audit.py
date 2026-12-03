import json
import hashlib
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


    def test_single_frame_mp4_is_not_corruption_but_must_not_be_visible(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); review=root/"review";review.mkdir();main=root/"main";main.mkdir()
            name="a"*40+".mp4";p=review/name
            subprocess.run(["ffmpeg","-v","error","-f","lavfi","-i","testsrc2=size=1280x720:rate=25","-frames:v","1","-c:v","libx264","-pix_fmt","yuv420p","-y",str(p)],check=True,timeout=30)
            meta={"file":name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"labels":[{"group":"guide","id":"guide:burn"}]}
            def report(quarantine,out):
                (review/"manifest.json").write_text(json.dumps({"review_only":[meta]}))
                return audit.audit(main,review,root/out,1,quarantine)
            q={"burn":["a"*16]}
            hidden=report(q,"hidden");r=hidden["records"][0]
            self.assertEqual(r["duration_seconds"],0.04)
            self.assertEqual(r["sampled_frames"],1)
            self.assertIsNone(r["error"])
            self.assertEqual(hidden["summary"]["too_short_videos"],1)
            self.assertEqual(hidden["summary"]["visible_too_short_videos"],0)
            self.assertEqual(report({},"visible")["summary"]["visible_too_short_videos"],1)
            meta["labels"].append({"group":"medicine","id":"medicine:test"})
            self.assertEqual(report(q,"mixed")["summary"]["visible_too_short_videos"],1)
            meta["sha256"]="b"*64
            self.assertEqual(report(q,"bad-hash")["summary"]["decode_errors"],1)



    def test_flat_hash_collisions_are_reported_separately(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); review=root/"review";review.mkdir();main=root/"main";main.mkdir()
            for name,color in (("dark.jpg",0),("grey.jpg",100),("white.jpg",255)):
                Image.new("RGB",(800,480),(color,color,color)).save(review/name)
            report=audit.audit(main,review,root/"out",1)
            self.assertEqual(report["summary"]["low_contrast"],3)
            self.assertEqual(report["summary"]["near_duplicate_pairs"],0)
            self.assertEqual(report["summary"]["low_information_hash_pairs"],3)
            self.assertEqual(len(report["low_information_hash_pairs"]),3)
            self.assertEqual(len(report["records"]),3)


if __name__ == "__main__":
    unittest.main()
