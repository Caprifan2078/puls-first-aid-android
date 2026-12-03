import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import generate_review_previews as preview

class AtomicPreviewTest(unittest.TestCase):
    def test_failed_validation_then_retry(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"originals";root.mkdir()
            name="a"*40+".jpg"
            source=root/name
            Image.new("RGB",(800,400),(24,38,53)).save(source,"JPEG")
            initial=source.read_bytes()
            row={"sha256":hashlib.sha256(initial).hexdigest(),"author":"fixture","source":"fixture","license":"fixture","license_url":"fixture"}
            out=Path(d)/"previews"
            # Isolate a one-image fixture from the real inventory minimum of 800.
            with patch.object(preview,"originals",return_value={name:row}):
                with patch.object(preview,"verify",side_effect=ValueError("injected final verification failure")):
                    with self.assertRaisesRegex(ValueError,"injected"):preview.generate(root,out)
                self.assertFalse(out.exists())
                self.assertFalse(list(Path(d).glob(".puls-preview-*")))
                preview.generate(root,out)
                result=preview.verify(root,out)
                self.assertEqual(len(result),2)
                with Image.open(out/name) as image:self.assertEqual(image.size,(640,320))
                self.assertEqual(source.read_bytes(),initial)
                self.assertFalse(json.loads((out/"manifest.json").read_text())["items"][0]["clinical_approval"])
                with self.assertRaisesRegex(ValueError,"destination must be new"):preview.generate(root,out)
    def test_existing_directory_unchanged(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/"previews";out.mkdir();sentinel=out/"keep.txt";sentinel.write_text("keep")
            with self.assertRaisesRegex(ValueError,"destination must be new"):preview.generate(Path(d),out)
            self.assertEqual(sentinel.read_text(),"keep")

if __name__=="__main__":unittest.main()
