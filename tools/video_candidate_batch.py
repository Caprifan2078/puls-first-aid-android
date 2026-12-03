#!/usr/bin/env python3
"""Bounded QA-only batch of manifest-bound MP4 candidates; never replace sources."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from video_candidate import candidate, digest


def write_report(root, report):
    pending = root / '.report.tmp'
    pending.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.replace(pending, root / 'report.json')


def batch(manifest, out_dir, names, crf=26):
    manifest, out_dir = Path(manifest), Path(out_dir)
    if manifest.is_symlink() or not manifest.is_file():
        raise ValueError('expected a regular source manifest')
    root = manifest.resolve().parent
    out_dir = out_dir.resolve()
    if out_dir == root or root in out_dir.parents or out_dir in root.parents or out_dir.exists():
        raise ValueError('use a new QA directory outside the source tree')
    if type(crf) is not int or not 18 <= crf <= 30:
        raise ValueError('invalid CRF')
    names = list(names)
    if not 1 <= len(names) <= 20 or any(not isinstance(n, str) for n in names) or len(set(names)) != len(names):
        raise ValueError('select 1–20 unique source filenames')
    if any(not re.fullmatch(r'[a-zA-Z0-9_-]+\.mp4', n) for n in names):
        raise ValueError('invalid source filename')
    manifest_bytes = manifest.read_bytes()
    rows = json.loads(manifest_bytes).get('review_only')
    if not isinstance(rows, list):
        raise ValueError('invalid review manifest')
    by_name = {n: [] for n in names}
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get('file'), str) and row['file'] in by_name:
            by_name[row['file']].append(row)
    out_dir.mkdir(parents=True, exist_ok=False)
    report = {'schema': 1, 'publication': 'qa-only', 'clinical_approval': False,
              'visual_review': 'pending', 'rights_review': 'pending', 'crf': crf,
              'manifest_sha256': hashlib.sha256(manifest_bytes).hexdigest(),
              'state': 'running', 'requested': names, 'results': []}
    write_report(out_dir, report)
    seen = set()
    for name in names:
        entry = {'file': name, 'status': 'rejected_input'}
        report['results'].append(entry)
        source = root / name
        before = None
        try:
            if len(by_name[name]) != 1:
                raise ValueError('missing or ambiguous manifest row')
            row = by_name[name][0]
            if (row.get('clinical_approval') is not False or row.get('visual_review') != 'pending'
                    or row.get('rights_review') != 'pending'):
                raise ValueError('not a pending review source')
            sha = row.get('sha256')
            if not isinstance(sha, str) or not re.fullmatch(r'[a-f0-9]{64}', sha):
                raise ValueError('invalid source digest')
            if (source.is_symlink() or not source.is_file() or type(row.get('bytes')) is not int
                    or row['bytes'] <= 0 or source.stat().st_size != row['bytes']):
                raise ValueError('missing source or size mismatch')
            before = digest(source)
            if before != sha:
                raise ValueError('source checksum mismatch')
            entry.update(source_sha256=sha, source_bytes=row['bytes'], author=row.get('author'),
                         source=row.get('source'), license=row.get('license'), license_url=row.get('license_url'))
            if sha in seen:
                entry['status'] = 'duplicate_content'
                continue
            seen.add(sha)
            entry['status'] = 'processing'
            write_report(out_dir, report)
            result = candidate(source, out_dir / 'candidates', crf)
            if result.get('source_sha256') != sha or result.get('source_bytes') != row['bytes']:
                raise ValueError('candidate source report mismatch')
            entry['metrics'] = result
            if result.get('accepted_candidate') is True:
                path = out_dir / 'candidates' / (sha + '.mp4')
                if (not path.is_file() or path.is_symlink() or digest(path) != result.get('candidate_sha256')
                        or path.stat().st_size != result.get('candidate_bytes')
                        or result.get('clinical_approval') is not False
                        or result.get('publication') != 'qa-only'):
                    raise ValueError('candidate publication integrity failure')
                entry['status'] = 'accepted_qa_candidate'
            else:
                entry['status'] = 'rejected_quality_or_size'
        except Exception as exc:
            if entry['status'] == 'processing':
                entry['status'] = 'error'
            entry['error'] = type(exc).__name__ + ': ' + str(exc)[:300]
        finally:
            if before is not None and (not source.is_file() or source.is_symlink() or digest(source) != before):
                entry['status'] = 'source_changed'
                report['state'] = 'aborted'
                write_report(out_dir, report)
                raise RuntimeError('source changed; stop batch and investigate')
            write_report(out_dir, report)
    accepted = [r for r in report['results'] if r['status'] == 'accepted_qa_candidate']
    report['summary'] = {'processed': len(report['results']), 'accepted': len(accepted),
                         'accepted_source_bytes': sum(r['source_bytes'] for r in accepted),
                         'accepted_candidate_bytes': sum(r['metrics']['candidate_bytes'] for r in accepted)}
    report['state'] = 'complete'
    write_report(out_dir, report)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path)
    parser.add_argument('out_dir', type=Path)
    parser.add_argument('files', nargs='+')
    parser.add_argument('--crf', type=int, default=26, choices=range(18, 31))
    args = parser.parse_args()
    print(json.dumps(batch(args.manifest, args.out_dir, args.files, args.crf), ensure_ascii=False, indent=2))
