#!/usr/bin/env python3
"""Reject incorrect or ambiguous compact QA packages before publication."""
import argparse
from pathlib import Path
import zipfile

MAX_APK = 50_000_000
MAX_EXPANDED = 100_000_000
REQUIRED = {'AndroidManifest.xml', 'classes.dex', 'assets/index.html',
            'assets/fallback-guides.json', 'assets/fallback-search-phrases.json'}


def verify_structure(apk):
    apk = Path(apk)
    if not apk.is_file() or apk.is_symlink() or not 0 < apk.stat().st_size <= MAX_APK:
        raise ValueError('compact APK size or path invalid')
    with zipfile.ZipFile(apk) as archive:
        entries = archive.infolist()
        names = [e.filename for e in entries]
        if len(set(names)) != len(names):
            raise ValueError('duplicate APK entries')
        if any(n.startswith('/') or '\\' in n or '..' in n.split('/') for n in names):
            raise ValueError('unsafe APK entry path')
        if not REQUIRED <= set(names):
            raise ValueError('missing required APK entries')
        if any(n.startswith(('assets/media/review/', 'assets/media/review-previews/')) for n in names):
            raise ValueError('review media included in compact APK')
        if sum(e.file_size for e in entries) > MAX_EXPANDED:
            raise ValueError('expanded compact APK exceeds limit')
        if archive.testzip() is not None:
            raise ValueError('corrupt APK entry')
    return len(entries)


def verify(apk, source):
    count = verify_structure(apk)
    with zipfile.ZipFile(apk) as archive:
        if archive.read('assets/index.html') != Path(source).read_bytes():
            raise ValueError('packaged web interface differs from source')
    return count


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('apk', type=Path)
    parser.add_argument('--source', type=Path, default=Path('app/src/main/assets/index.html'))
    args = parser.parse_args()
    count = verify(args.apk, args.source)
    print(f'PASS: compact QA package, {count} unique CRC-checked entries, exact web interface, no review media')
