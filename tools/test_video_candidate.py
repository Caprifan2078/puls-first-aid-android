import json
from pathlib import Path
import shutil
import tempfile
import unittest
from video_candidate import candidate, digest, probe, run


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg required')
class VideoCandidateTest(unittest.TestCase):
    def test_candidate_retains_source_and_properties(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / 'source.mp4'
            run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=320x240:rate=25',
                 '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=44100', '-t', '3',
                 '-c:v', 'libx264', '-crf', '0', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(source)])
            sha = digest(source)
            before = probe(source)
            with self.assertRaises(ValueError):
                candidate(source, root)
            report = candidate(source, root / 'qa')
            self.assertTrue(report['accepted_candidate'])
            self.assertGreaterEqual(report['reduction_pct'], 10)
            self.assertEqual(digest(source), sha)
            self.assertFalse(report['clinical_approval'])
            self.assertEqual(report['visual_review'], 'pending')
            output = root / 'qa' / (sha + '.mp4')
            self.assertEqual(digest(output), report['candidate_sha256'])
            self.assertEqual(probe(output)['width'], before['width'])
            self.assertEqual(probe(output)['audio'], before['audio'])
            with self.assertRaises(FileExistsError):
                candidate(source, root / 'qa')
            print('SYNTHETIC QA ONLY:', json.dumps(report))

    def test_reject_invalid_source(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            p = root / 'bad.mp4'
            p.write_bytes(b'not a video')
            import subprocess
            with self.assertRaises(subprocess.CalledProcessError):
                candidate(p, root / 'qa')
            self.assertFalse((root / 'qa').exists())


if __name__ == '__main__':
    unittest.main()
