import unittest,io,zipfile
from collect_europe_pmc_media import xml,licence,media_bindings,read_asset,checked_url
class EPMC(unittest.TestCase):
    def test_licence_and_caption_binding(self):
        r=xml(b'<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta><permissions><license xlink:href="https://creativecommons.org/licenses/by/4.0/"/></permissions></article-meta></front><body><fig><caption><p>Clinical photograph of a mannequin</p></caption><graphic xlink:href="a.jpg"/></fig><fig><caption><p>Photograph reproduced with permission</p></caption><graphic xlink:href="b.jpg"/></fig><supplementary-material><caption><p>Training video</p></caption><media xlink:href="v.mp4"/></supplementary-material></body></article>')
        self.assertIn("/by/4.0",licence(r))
        self.assertEqual([x[0] for x in media_bindings(r,"photo")],["a.jpg"])
        self.assertEqual([x[0] for x in media_bindings(r,"video")],["v.mp4"])
        with self.assertRaises(ValueError):licence(xml(b'<article/>'))
    def test_restricted_licence(self):
        r=xml(b'<article xmlns:xlink="http://www.w3.org/1999/xlink"><front><article-meta><permissions><license xlink:href="https://creativecommons.org/licenses/by-nc/4.0/"/></permissions></article-meta></front></article>')
        with self.assertRaises(ValueError):licence(r)
    def test_asset_binding_and_url(self):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:z.writestr("x.jpg",b"x"*2000)
        with zipfile.ZipFile(b) as z:
            self.assertEqual(len(read_asset(z,"x.jpg")),2000)
            with self.assertRaises(ValueError):read_asset(z,"absent.jpg")
        with self.assertRaises(ValueError):checked_url("https://example.invalid/test")
if __name__=="__main__":unittest.main()
