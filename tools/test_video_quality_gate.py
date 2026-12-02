import shutil
import json
from decimal import Decimal
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from video_candidate import candidate, digest, probe, run, structural_similarity, parse_frame_similarity, parse_frame_timestamps, compare_timestamps, audio_packet_hash, audio_packet_timing, compare_audio_timing, parse_audio_packet_timing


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
            self.assertLessEqual(report['audio_timing_max_drift_ms'], 1.0)
            self.assertGreater(report['audio_packet_count'], 0)
            self.assertLessEqual(report['frame_timing_max_drift_ms'], 1.0)
            self.assertGreaterEqual(report['ssim'], 0.98)
            self.assertGreaterEqual(report['ssim_min'], 0.95)
            self.assertEqual(report['ssim_frames'], before['frames'])
            self.assertFalse(report['clinical_approval'])
            self.assertEqual(report['visual_review'], 'pending')
            self.assertEqual(digest(out / (sha + '.mp4')), report['candidate_sha256'])
            self.assertEqual(digest(source), sha)
            print('QA synthetic only: reduction %.2f%%, SSIM %.6f' % (report['reduction_pct'], report['ssim']))

    def test_invalid_crf_rejected_before_io(self):
        for crf in (17, 31, 23.0, True, '26', None):
            with self.subTest(crf=crf), self.assertRaisesRegex(ValueError, 'CRF'):
                candidate('not-a-file.mp4', 'unused', crf)

    def test_explicit_profile_retains_quality_gate(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / 'source.mp4'
            run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x120:rate=25',
                 '-t', '2', '-c:v', 'libx264', '-crf', '0', '-pix_fmt', 'yuv420p', str(source)])
            sha = digest(source)
            report = candidate(source, root / 'qa', crf=26)
            self.assertEqual(report['crf'], 26)
            self.assertEqual(report['ssim_frames'], 50)
            self.assertEqual(digest(source), sha)
            if report['accepted_candidate']:
                self.assertGreaterEqual(report['ssim'], 0.98)
                self.assertGreaterEqual(report['ssim_min'], 0.95)
                self.assertGreaterEqual(report['reduction_pct'], 10)
            else:
                self.assertEqual(list((root / 'qa').glob('*.mp4')), [])

    def test_one_damaged_frame_hidden_by_mean(self):
        with tempfile.TemporaryDirectory() as d:
            source, damaged = Path(d) / 'source.mp4', Path(d) / 'damaged.mp4'
            run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x120:rate=25',
                 '-t', '4', '-c:v', 'libx264', '-crf', '0', '-pix_fmt', 'yuv420p', str(source)])
            run(['ffmpeg', '-v', 'error', '-i', str(source), '-vf',
                 "drawbox=x=0:y=0:w=iw:h=ih:color=black:t=fill:enable='eq(n,50)'",
                 '-c:v', 'libx264', '-crf', '0', str(damaged)])
            scores = structural_similarity(source, damaged, 100)
            self.assertGreater(scores['mean'], 0.98)
            self.assertLess(scores['min'], 0.95)
            self.assertEqual(scores['worst_frame'], 51)
            self.assertEqual(scores['frames'], 100)
            print('QA one damaged frame: mean %.6f, minimum %.6f' % (scores['mean'], scores['min']))

    def test_missing_duplicate_and_invalid_scores_fail_closed(self):
        row = 'n:1 Y:1.0 U:1.0 V:1.0 All:1.0 (inf)'
        self.assertEqual(parse_frame_similarity(row, 1)['min'], 1.0)
        for data, count in (('', 1), (row, 2), (row+'\n'+row, 2),
                            (row.replace('All:1.0', 'All:nan'), 1),
                            (row.replace('All:1.0', 'All:1.1'), 1)):
            with self.subTest(data=data, count=count), self.assertRaises(ValueError):
                parse_frame_similarity(data, count)

    def test_timestamp_integrity_rejects_retimed_frames(self):
        def parse(values, count=None):
            return parse_frame_timestamps(json.dumps({'frames': [
                {'best_effort_timestamp_time': v} for v in values
            ]}), len(values) if count is None else count)
        before = parse(['0', '0.040', '0.080', '0.120'])
        self.assertEqual(compare_timestamps(before, before), 0.0)
        self.assertEqual(compare_timestamps(before, parse(['0', '0.040', '0.0805', '0.120'])), 0.5)
        # Identical first/last timestamps, duration and frame count are insufficient.
        with self.assertRaisesRegex(ValueError, 'timing changed'):
            compare_timestamps(before, parse(['0', '0.040', '0.090', '0.120']))
        for bad in (['0', '0'], ['0', '-0.04'], ['0', 'NaN'], ['0', 'Infinity'], ['0', 'N/A'], []):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse(bad)
        with self.assertRaises(ValueError):
            parse(['0'], 2)
        with self.assertRaises(ValueError):
            parse_frame_timestamps('{"frames":[{}]}', 1)
        with self.assertRaises(ValueError):
            compare_timestamps(before, [Decimal('0')])

    def test_retimed_candidate_is_not_published(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / 'source.mp4'
            run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x120:rate=25',
                 '-t', '1', '-c:v', 'libx264', '-crf', '0', '-pix_fmt', 'yuv420p', str(source)])
            sha = digest(source)
            with patch('video_candidate.compare_timestamps', side_effect=ValueError('frame presentation timing changed')):
                with self.assertRaisesRegex(ValueError, 'timing changed'):
                    candidate(source, root / 'qa')
            self.assertEqual(list((root / 'qa').glob('*.mp4')), [])
            self.assertEqual(digest(source), sha)

    def test_audio_offset_is_invisible_to_hash_but_rejected_by_timing(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source, shifted = root / 'source.mp4', root / 'shifted.mp4'
            run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x120:rate=25:duration=3',
                 '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=44100:duration=2',
                 '-c:v', 'libx264', '-crf', '0', '-pix_fmt', 'yuv420p', '-c:a', 'aac', str(source)])
            run(['ffmpeg', '-v', 'error', '-i', str(source), '-itsoffset', '0.06', '-i', str(source),
                 '-map', '0:v:0', '-map', '1:a:0', '-c', 'copy', str(shifted)])
            self.assertEqual(audio_packet_hash(source), audio_packet_hash(shifted))
            self.assertEqual(probe(source)['duration'], probe(shifted)['duration'])
            before, after = audio_packet_timing(source), audio_packet_timing(shifted)
            self.assertEqual(len(before), len(after))
            self.assertEqual(compare_audio_timing(before, before), 0.0)
            with self.assertRaisesRegex(ValueError, 'audio packet timing changed'):
                compare_audio_timing(before, after)
            self.assertGreater(abs(before[0][0][0]-after[0][0][0]), Decimal('0.05'))
            sha = digest(source)
            with patch('video_candidate.compare_audio_timing', side_effect=ValueError('audio packet timing changed')):
                with self.assertRaisesRegex(ValueError, 'audio packet timing changed'):
                    candidate(source, root / 'qa')
            self.assertEqual(list((root / 'qa').glob('*.mp4')), [])
            self.assertEqual(digest(source), sha)
            print('QA identical audio payload with shifted presentation timing rejected')

    def test_audio_packet_metadata_integrity(self):
        def row(t, **kwargs):
            return {'pts_time': str(t), 'dts_time': str(t), 'duration_time': '0.02', 'size': '128', **kwargs}
        def parse(rows):
            return parse_audio_packet_timing(json.dumps({'packets': rows}))
        first = row('-0.02', side_data_list=[{'side_data_type': 'Skip Samples', 'skip_samples': 1024, 'discard_padding': 0}])
        second = row('0')
        before = parse([first, second])
        self.assertEqual(compare_audio_timing(before, before), 0)
        self.assertEqual(compare_audio_timing(before, parse([first, row('0.0005')])), 0.5)
        for changed in ([row('-0.02'), second], [first, row('0', size='127')],
                        [first, row('0', duration_time='0.03')], [first]):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                compare_audio_timing(before, parse(changed))
        for bad in ([], [first, first], [row('NaN')], [row('0', duration_time='0')],
                    [row('0', size='0')], [row('0', side_data_list=[{'side_data_type': 'unknown'}])]):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse(bad)
        many = parse([row(Decimal(i)/50) for i in range(10000)])
        self.assertEqual(compare_audio_timing(many, many), 0)
        print('PASS: 10,000 audio packets and malformed metadata cases')

    def test_low_metric_never_publishes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            source = root / 'source.mp4'
            run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'testsrc2=size=160x120:rate=15',
                 '-t', '1', '-c:v', 'libx264', '-crf', '0', '-pix_fmt', 'yuv420p', str(source)])
            sha = digest(source)
            with patch('video_candidate.structural_similarity', return_value={'mean': 0.99, 'min': 0.90, 'worst_frame': 1, 'frames': 15}):
                report = candidate(source, root / 'qa')
            self.assertFalse(report['accepted_candidate'])
            self.assertFalse(report['quality_gate_passed'])
            self.assertEqual(list((root / 'qa').glob('*.mp4')), [])
            self.assertEqual(digest(source), sha)


if __name__ == '__main__':
    unittest.main()
