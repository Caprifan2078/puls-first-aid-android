import unittest
from collect_external_cdc import phil_url,video_url,safe_url
class CDC(unittest.TestCase):
    def test_phil_exact_image_and_explicit_license(self):
        src="https://wwwn.cdc.gov/phil/Details.aspx?pid=12"
        page=b'<p>None - This image is in the public domain</p><img src="/phil/PHIL_Images/12/12_lores.jpg">'
        self.assertIn("12_lores.jpg",phil_url(page,src,12))
        with self.assertRaises(ValueError):phil_url(page,src,13)
        with self.assertRaises(ValueError):phil_url(page.replace(b"public domain",b"copyright protected"),src,12)
    def test_video_direct_only(self):
        src="https://www.cdc.gov/test.html"
        self.assertEqual(video_url(b'<a href="/a.mp4">download</a>',src),"https://www.cdc.gov/a.mp4")
        with self.assertRaises(ValueError):video_url(b'<a href="https://evil.invalid/a.mp4">x</a>',src)
        with self.assertRaises(ValueError):video_url(b'<a href="/a.mp4">x</a><a href="/b.mp4">y</a>',src)
if __name__=="__main__":unittest.main()
