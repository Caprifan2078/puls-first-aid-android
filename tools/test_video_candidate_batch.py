import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from video_candidate import digest
from video_candidate_batch import batch


class BatchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'source'
        self.root.mkdir()
        self.out = self.root.parent / 'qa'
        self.manifest = self.root / 'report.json'

    def row(self, name, data=b'video-data'):
        source = self.root / name
        source.write_bytes(data)
        return {'file': name, 'sha256': digest(source), 'bytes': len(data), 'clinical_approval': False,
                'visual_review': 'pending', 'rights_review': 'pending'}

    def manifest_with(self, rows):
        self.manifest.write_text(json.dumps({'review_only': rows}))

    def fake_candidate(self, source, out, crf):
        out.mkdir(exist_ok=True)
        sha = digest(source)
        dest = out / (sha + '.mp4')
        dest.write_bytes(b'qa')
        return {'source_sha256': sha, 'source_bytes': source.stat().st_size,
                'candidate_sha256': digest(dest), 'candidate_bytes': 2, 'accepted_candidate': True,
                'clinical_approval': False, 'publication': 'qa-only'}

    def test_isolate_failed_source_and_duplicate_content(self):
        good = self.row('good.mp4')
        duplicate = self.row('copy.mp4')
        tampered = self.row('bad.mp4', b'other')
        tampered['sha256'] = '0' * 64
        failed = self.row('failed.mp4', b'failed')
        rejected = self.row('rejected.mp4', b'rejected')
        self.manifest_with([good, duplicate, tampered, failed, rejected])
        before = {p.name: digest(p) for p in self.root.iterdir()}
        def process(source, out, crf):
            if source.name == 'failed.mp4':
                raise ValueError('quality check failed')
            if source.name == 'rejected.mp4':
                return {'source_sha256': digest(source), 'source_bytes': source.stat().st_size,
                        'accepted_candidate': False}
            return self.fake_candidate(source, out, crf)
        with patch('video_candidate_batch.candidate', side_effect=process) as run:
            report = batch(self.manifest, self.out, ['good.mp4', 'copy.mp4', 'bad.mp4', 'failed.mp4', 'rejected.mp4'])
        self.assertEqual(run.call_count, 3)
        self.assertEqual([r['status'] for r in report['results']],
                         ['accepted_qa_candidate', 'duplicate_content', 'rejected_input', 'error', 'rejected_quality_or_size'])
        self.assertEqual(report['state'], 'complete')
        self.assertEqual(report['summary']['accepted'], 1)
        self.assertEqual(report['summary']['accepted_candidate_bytes'], 2)
        self.assertEqual(before, {p.name: digest(p) for p in self.root.iterdir()})
        self.assertEqual(json.loads((self.out / 'report.json').read_text()), report)
        self.assertFalse((self.out / '.report.tmp').exists())

    def test_invalid_selection_or_output_never_writes(self):
        self.manifest_with([self.row('good.mp4')])
        for names in ([], ['good.mp4'] * 2, ['../good.mp4'], [f'{i}.mp4' for i in range(21)]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                batch(self.manifest, self.out, names)
            self.assertFalse(self.out.exists())
        with self.assertRaises(ValueError):
            batch(self.manifest, self.root / 'nested', ['good.mp4'])
        self.assertFalse((self.root / 'nested').exists())
        self.out.mkdir()
        with self.assertRaises(ValueError):
            batch(self.manifest, self.out, ['good.mp4'])

    def test_ambiguous_and_non_pending_manifest_rows_are_not_processed(self):
        row = self.row('good.mp4')
        approved = self.row('approved.mp4', b'approved')
        approved['clinical_approval'] = True
        self.manifest_with([row, row, approved])
        with patch('video_candidate_batch.candidate') as run:
            report = batch(self.manifest, self.out, ['good.mp4', 'approved.mp4', 'missing.mp4'])
        run.assert_not_called()
        self.assertTrue(all(r['status'] == 'rejected_input' for r in report['results']))

    def test_source_mutation_stops_batch_and_records_failure(self):
        self.manifest_with([self.row('good.mp4'), self.row('next.mp4', b'next')])
        def mutate(source, out, crf):
            source.write_bytes(b'mutated')
            raise ValueError('fixture mutation')
        with patch('video_candidate_batch.candidate', side_effect=mutate) as run, self.assertRaisesRegex(RuntimeError, 'source changed'):
            batch(self.manifest, self.out, ['good.mp4', 'next.mp4'])
        self.assertEqual(run.call_count, 1)
        self.assertEqual(json.loads((self.out / 'report.json').read_text())['results'][0]['status'], 'source_changed')
        self.assertEqual(json.loads((self.out / 'report.json').read_text())['state'], 'aborted')

    def test_incomplete_progress_is_explicit(self):
        self.manifest_with([self.row('good.mp4')])
        def interrupt(source, out, crf):
            snapshot = json.loads((self.out / 'report.json').read_text())
            self.assertEqual(snapshot['state'], 'running')
            self.assertEqual(snapshot['results'][0]['status'], 'processing')
            raise KeyboardInterrupt()
        with patch('video_candidate_batch.candidate', side_effect=interrupt), self.assertRaises(KeyboardInterrupt):
            batch(self.manifest, self.out, ['good.mp4'])
        report = json.loads((self.out / 'report.json').read_text())
        self.assertEqual(report['state'], 'running')
        self.assertNotIn('summary', report)

    def test_fake_accepted_report_is_not_counted(self):
        row = self.row('good.mp4')
        self.manifest_with([row])
        with patch('video_candidate_batch.candidate', return_value={'source_sha256': row['sha256'],
                   'source_bytes': row['bytes'], 'accepted_candidate': True}):
            report = batch(self.manifest, self.out, ['good.mp4'])
        self.assertEqual(report['results'][0]['status'], 'error')
        self.assertEqual(report['summary']['accepted'], 0)


if __name__ == '__main__':
    unittest.main()
