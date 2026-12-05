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



    def test_manifest_missing_media_duplicate_and_unsafe_names_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            review = root / "review"
            review.mkdir()
            main = root / "main"
            main.mkdir()
            name = "a"*40 + ".jpg"
            Image.new("RGB", (800,480), "white").save(review/name)
            manifest = review/"manifest.json"
            for rows in ([{"file": "b"*40+".jpg"}],
                         [{"file": name}, {"file": name}],
                         [{"file": "../escape.jpg"}],
                         [{"file": 123}]):
                manifest.write_text(json.dumps({"review_only":rows}))
                with self.assertRaises(ValueError):
                    list(audit.inventory(main, review))
            manifest.write_text(json.dumps({"review_only":[{"file":name}]}))
            self.assertEqual(len(list(audit.inventory(main, review))),1)

    def test_inventory_rejects_symlinked_inputs(self):
        for mode in ("media", "broken", "manifest", "category", "review", "main", "regular"):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                main = root / "main"
                review = root / "review"
                outside = root / "outside"
                for directory in (main, review, outside):
                    directory.mkdir()
                (outside / "sample.jpg").write_bytes(b"synthetic fixture")
                (outside / "manifest.json").write_text('{"review_only":[]}')
                if mode == "media":
                    (review / "linked.jpg").symlink_to(outside / "sample.jpg")
                elif mode == "broken":
                    (review / "linked.jpg").symlink_to(outside / "missing.jpg")
                elif mode == "manifest":
                    (review / "manifest.json").symlink_to(outside / "manifest.json")
                elif mode == "category":
                    (outside / "manifest.json").write_text("[]")
                    (main / "firstaid").symlink_to(outside, target_is_directory=True)
                elif mode in ("review", "main"):
                    target = review if mode == "review" else main
                    target.rmdir()
                    target.symlink_to(outside, target_is_directory=True)
                else:
                    (review / "regular.jpg").write_bytes(b"fixture")
                if mode == "regular":
                    self.assertEqual(len(list(audit.inventory(main, review))), 1)
                else:
                    with self.assertRaisesRegex(ValueError, "unsafe"):
                        list(audit.inventory(main, review))

    def test_gate_diagnostics_preserve_blocking_rules(self):
        def report(rows, files=None, decode_errors=None, visible_short=None):
            return {"summary": {
                "files": len(rows) if files is None else files,
                "decode_errors": sum(r["error"] is not None for r in rows) if decode_errors is None else decode_errors,
                "visible_too_short_videos": sum("too_short_for_video" in r["flags"] and not r["fully_quarantined"] for r in rows) if visible_short is None else visible_short,
            }, "records": rows}
        short = {"category": "review", "file": "clip.mp4", "error": None,
                 "flags": ["too_short_for_video"], "fully_quarantined": False,
                 "duration_seconds": 0.58}
        hidden = dict(short, fully_quarantined=True)
        broken = {"category": "review", "file": "broken.jpg", "error": "checksum mismatch",
                  "flags": ["decode_or_integrity_error"], "fully_quarantined": True}
        self.assertEqual(audit.gate_failures(report([hidden])), [])
        self.assertEqual(audit.gate_failures(report([short])), ["review/clip.mp4: visible short video (0.58 s)"])
        self.assertEqual(audit.gate_failures(report([broken, hidden])), ["review/broken.jpg: decode/integrity failure: checksum mismatch"])
        self.assertEqual(len(audit.gate_failures(report([short, broken]))), 2)
        self.assertEqual(audit.gate_failures(report([])), ["No media files found"])
        self.assertTrue(audit.gate_failures(report([hidden], decode_errors=1)))
        self.assertTrue(audit.gate_failures(report([hidden], visible_short=1)))

    def test_photo_audit_uses_display_orientation_without_mutating_original(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for orientation in (1, 2, 3, 4, 5, 6, 7, 8):
                with self.subTest(orientation=orientation):
                    path = root / f"orientation-{orientation}.jpg"
                    img = Image.new("RGB", (800, 480), "white")
                    draw = ImageDraw.Draw(img)
                    draw.rectangle((0, 0, 399, 239), fill="red")
                    exif = img.getexif()
                    exif[274] = orientation
                    img.save(path, exif=exif)
                    original = path.read_bytes()
                    row, thumb = audit.inspect_file((path, "review", {}))
                    expected = (480, 800) if orientation >= 5 else (800, 480)
                    self.assertIsNone(row["error"])
                    self.assertEqual((row["width"], row["height"]), expected)
                    self.assertEqual(row["sha256"], hashlib.sha256(original).hexdigest())
                    self.assertEqual(path.read_bytes(), original)
                    from PIL import ImageOps
                    with Image.open(path) as raw:
                        display = ImageOps.exif_transpose(raw)
                        self.assertEqual(row["dhash"], audit.photo_metrics(display)["dhash"])
                        self.assertEqual(thumb.tobytes(), audit.thumbnail(display).tobytes())

    def test_geometry_triage_keeps_resolution_warning(self):
        for size in [(1280, 157), (157, 1280)]:
            flags = audit.geometry_flags(*size)
            self.assertIn("low_original_resolution", flags)
            self.assertIn("low_short_edge_only", flags)
            self.assertIn("extreme_aspect_ratio", flags)
            self.assertNotIn("low_long_edge", flags)
        self.assertEqual(audit.geometry_flags(200, 120), ["low_original_resolution", "low_long_edge"])
        self.assertEqual(audit.geometry_flags(800, 480), [])
        self.assertEqual(audit.geometry_flags(1280, 260, video=True), ["low_original_resolution", "low_short_edge_only", "extreme_aspect_ratio"])
        self.assertEqual(audit.geometry_flags(1280, 320, video=True), ["low_original_resolution", "low_short_edge_only", "extreme_aspect_ratio"])
        self.assertEqual(audit.geometry_flags(1280, 320), ["extreme_aspect_ratio"])
        self.assertEqual(audit.geometry_flags(640, 360, video=True), [])
        with self.assertRaises(ValueError):
            audit.geometry_flags(0, 480)
        image = Image.new("RGB", (1280, 157), "white")
        self.assertIn("low_short_edge_only", audit.photo_metrics(image)["flags"])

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
