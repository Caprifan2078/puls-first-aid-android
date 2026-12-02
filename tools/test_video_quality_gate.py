import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from video_candidate import candidate, digest, probe, run


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg required')
class VideoQualityGateTest(unittest.TestCase):
    def test_quality_and_atomic_publication(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / 'source.mp4'
            run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=320x240:rate=25',
                 '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=44100', '-t', '3',
                 '-vf', 'setsar=4/3', '-c:v', 'libx264', '-crf', '0', '-pix_fmt', 'yuv420p',
                 '-c:a', 'aac', str(source)])
            before = probe(source)
            self.assertEqual(before['frames'], 75)
            self.assertEqual(before['sample_aspect_ratio'], '4:3')
            self.assertEqual(before['audio_properties']['sample_rate'], '44100')
            sha = digest(source)
            out = root / 'qa'
            # Simulate the last publication step failing: no partial output may survive.
            with patch('video_candidate.os.link', side_effect=OSError('synthetic publication failure')):
                with self.assertRaises(OSError):
                    candidate(source, out)
            self.assertEqual(list(out.glob('*.mp4')), [])
            self.assertEqual(digest(source), sha)
            report = candidate(source, out)
            self.assertTrue(report['accepted_candidate'])
            self.assertEqual(report['properties']['frames'], before['frames'])
            self.assertEqual(report['properties']['sample_aspect_ratio'], before['sample_aspect_ratio'])
            self.assertTrue(report['audio_packet_hash_match'])
            self.assertGreaterEqual(report['ssim'], 0.98)
            self.assertFalse(report['clinical_approval'])
            self.assertEqual(report['visual_review'], 'pending')
            self.assertEqual(digest(out / (sha + '.mp4')), report['candidate_sha256'])
            self.assertEqual(digest(source), sha)
            print('QA synthetic only: reduction %.2f%%, SSIM %.6f' % (report['reduction_pct'], report['ssim']))

    def test_low_metric_never_publishes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / 'source.mp4'
            run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x120:rate=15',
                 '-t', '1', '-c:v', 'libx264', '-crf', '0', '-pix_fmt', 'yuv420p', str(source)])
            sha = digest(source)
            with patch('video_candidate.structural_similarity', return_value=0.90):
                report = candidate(source, root / 'qa')
            self.assertFalse(report['accepted_candidate'])
            self.assertFalse(report['quality_gate_passed'])
            self.assertEqual(list((root / 'qa').glob('*.mp4')), [])
            self.assertEqual(digest(source), sha)


if __name__ == '__main__':
    unittest.main()
