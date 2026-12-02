#!/usr/bin/env python3
"""Generate a separate QA-only video candidate; never replace or approve a source."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile


def run(args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=180)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def probe(path):
    data = json.loads(run(['ffprobe', '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)]).stdout)
    streams = data['streams']
    video = [s for s in streams if s['codec_type'] == 'video']
    audio = [s for s in streams if s['codec_type'] == 'audio']
    if len(video) != 1 or len(audio) > 1 or len(streams) != len(video) + len(audio):
        raise ValueError('unsupported stream layout; manual review required')
    v = video[0]
    if v.get('pix_fmt') != 'yuv420p' or v.get('side_data_list') or v.get('tags', {}).get('rotate'):
        raise ValueError('unsupported pixel format or side data; manual review required')
    duration = float(data['format']['duration'])
    if not 0 < duration <= 600:
        raise ValueError('unsupported duration')
    return {'width': v['width'], 'height': v['height'], 'duration': duration,
            'audio': len(audio), 'fps': v['avg_frame_rate'],
            'color': {k: v.get(k) for k in ('color_range', 'color_space', 'color_transfer', 'color_primaries')}}


def candidate(source, out_dir):
    source, out_dir = Path(source), Path(out_dir)
    if source.is_symlink() or not source.is_file() or source.suffix.lower() != '.mp4':
        raise ValueError('expected a regular MP4 file')
    source = source.resolve()
    out_dir = out_dir.resolve()
    if out_dir == source.parent:
        raise ValueError('use a separate candidate directory')
    before = probe(source)
    original_hash = digest(source)
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / (original_hash + '.mp4')
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=out_dir) as d:
        tmp = Path(d) / 'candidate.mp4'
        args = ['ffmpeg', '-nostdin', '-v', 'error', '-i', str(source), '-map', '0:v:0', '-map', '0:a:0?',
                '-c:v', 'libx264', '-preset', 'medium', '-crf', '23', '-pix_fmt', 'yuv420p',
                '-c:a', 'copy', '-movflags', '+faststart']
        for key, option in [('color_range', '-color_range'), ('color_space', '-colorspace'),
                            ('color_transfer', '-color_trc'), ('color_primaries', '-color_primaries')]:
            value = before['color'][key]
            if value and value != 'unknown':
                args += [option, value]
        run(args + [str(tmp)])
        after = probe(tmp)
        if any(before[k] != after[k] for k in ('width', 'height', 'audio', 'fps', 'color')) or abs(before['duration'] - after['duration']) > 0.1:
            raise ValueError('candidate stream properties changed')
        run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', str(tmp), '-f', 'null', '-'])
        if digest(source) != original_hash:
            raise ValueError('source changed during processing')
        old_size, new_size = source.stat().st_size, tmp.stat().st_size
        report = {'source_sha256': original_hash, 'candidate_sha256': digest(tmp), 'source_bytes': old_size,
                  'candidate_bytes': new_size, 'reduction_pct': round(100*(old_size-new_size)/old_size, 2),
                  'properties': after, 'clinical_approval': False, 'visual_review': 'pending', 'rights_review': 'pending',
                  'publication': 'qa-only', 'accepted_candidate': new_size <= old_size * 0.9}
        if report['accepted_candidate']:
            # Exclusive create, never overwrite even if another process races.
            with tmp.open('rb') as src, dest.open('xb') as dst:
                import shutil
                shutil.copyfileobj(src, dst)
        return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('out_dir', type=Path)
    args = parser.parse_args()
    print(json.dumps(candidate(args.source, args.out_dir), ensure_ascii=False, indent=2))
