import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import generate_review_previews as p

class PreviewTest(unittest.TestCase):
    def test_preview_preserves_original_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"review";root.mkdir();out=Path(d)/"previews"
            name="a"*40+".jpg";src=root/name
            Image.new("RGB",(1200,900),"red").save(src)
            original=src.read_bytes();row={"sha256":p.digest(src),"source":"fixture","author":"fixture","license":"fixture","license_url":"fixture"}
            with patch.object(p,"originals",return_value={name:row}):
                p.generate(root,out)
                self.assertEqual(src.read_bytes(),original)
                self.assertEqual(Image.open(out/name).size,(640,480))
                self.assertEqual(len(p.verify(root,out)),2)
                (out/name).write_bytes(b"broken")
                with self.assertRaisesRegex(ValueError,"checksum"):p.verify(root,out)
