#!/usr/bin/env python3
"""Generate a separate QA-only video candidate; never replace or approve a source."""
import argparse
import hashlib
import json
import math
import os
import re
import statistics
from decimal import Decimal, InvalidOperation
from pathlib import Path
import subprocess
import tempfile


def run(args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=180)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def probe(path):
    data = json.loads(run(['ffprobe', '-v', 'error', '-count_frames', '-show_streams', '-show_format', '-of', 'json', str(path)]).stdout)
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
    frames = int(v.get('nb_read_frames', 0))
    if frames <= 0:
        raise ValueError('no decoded video frames')
    sar = v.get('sample_aspect_ratio')
    return {'width': v['width'], 'height': v['height'], 'duration': duration,
            'audio': len(audio), 'fps': v['avg_frame_rate'], 'frames': frames,
            'sample_aspect_ratio': sar if sar not in (None, 'N/A', '0:1') else '1:1',
            'audio_properties': {k: audio[0].get(k) for k in
                                 ('codec_name', 'sample_rate', 'channels', 'channel_layout')} if audio else {},
            'color': {k: v.get(k) for k in ('color_range', 'color_space', 'color_transfer', 'color_primaries')}}


def parse_frame_timestamps(output, expected_frames):
    """Require one finite, strictly increasing presentation time per decoded frame."""
    rows = json.loads(output).get('frames')
    if not isinstance(rows, list) or not rows or len(rows) != expected_frames:
        raise ValueError('timestamp count does not match decoded frames')
    times = []
    for frame in rows:
        try:
            value = Decimal(str(frame['best_effort_timestamp_time']))
        except (InvalidOperation, KeyError, TypeError) as exc:
            raise ValueError('missing or invalid frame timestamp') from exc
        if not value.is_finite() or (times and value <= times[-1]):
            raise ValueError('nonfinite or nonmonotonic frame timestamp')
        times.append(value)
    return times


def frame_timestamps(path, expected_frames):
    output = run(['ffprobe', '-v', 'error', '-select_streams', 'v:0',
                  '-show_frames', '-show_entries', 'frame=best_effort_timestamp_time',
                  '-of', 'json', str(path)]).stdout
    return parse_frame_timestamps(output, expected_frames)


def compare_timestamps(before, after):
    """Reject presentation timing changes even when FPS and frame count match."""
    if not before or len(before) != len(after):
        raise ValueError('frame timing count changed')
    drift = max(abs(a - b) for a, b in zip(before, after))
    if drift > Decimal('0.001'):
        raise ValueError('frame presentation timing changed')
    return float(drift * 1000)


def parse_audio_packet_timing(output):
    """Retain packet timing, byte boundaries and AAC priming/padding metadata."""
    rows = json.loads(output).get('packets')
    if not isinstance(rows, list) or not rows:
        raise ValueError('missing audio packets')
    packets = []
    for row in rows:
        try:
            times = tuple(Decimal(str(row[k])) for k in ('pts_time', 'dts_time', 'duration_time'))
            size = int(row['size'])
        except (InvalidOperation, KeyError, TypeError, ValueError) as exc:
            raise ValueError('invalid audio packet metadata') from exc
        if not all(t.is_finite() for t in times) or times[2] <= 0 or size <= 0:
            raise ValueError('invalid audio packet duration or size')
        if packets and (times[0] <= packets[-1][0][0] or times[1] <= packets[-1][0][1]):
            raise ValueError('nonmonotonic audio packet timing')
        side = row.get('side_data_list', [])
        if not isinstance(side, list):
            raise ValueError('invalid audio side data')
        padding = []
        for entry in side:
            if not isinstance(entry, dict) or entry.get('side_data_type') != 'Skip Samples':
                raise ValueError('unsupported audio side data; manual review required')
            values = tuple(entry.get(k) for k in ('skip_samples', 'discard_padding'))
            if any(type(n) is not int or n < 0 for n in values):
                raise ValueError('invalid audio padding metadata')
            padding.append(values)
        packets.append((times, size, tuple(padding)))
    return packets


def audio_packet_timing(path):
    output = run(['ffprobe', '-v', 'error', '-select_streams', 'a:0', '-show_packets',
                  '-show_entries', 'packet=pts_time,dts_time,duration_time,size:packet_side_data=side_data_type,skip_samples,discard_padding',
                  '-of', 'json', str(path)]).stdout
    return parse_audio_packet_timing(output)


def compare_audio_timing(before, after):
    if not before or len(before) != len(after):
        raise ValueError('audio packet count changed')
    drift = max(abs(a - b) for old, new in zip(before, after) for a, b in zip(old[0], new[0]))
    if drift > Decimal('0.001'):
        raise ValueError('audio packet timing changed')
    if any(old[1:] != new[1:] for old, new in zip(before, after)):
        raise ValueError('audio packet boundaries or padding changed')
    return float(drift * 1000)


def audio_packet_hash(path):
    """Hash the actual encoded audio payload, not the surrounding MP4 metadata."""
    value = run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(path), '-map', '0:a:0',
                 '-c:a', 'copy', '-f', 'hash', '-hash', 'sha256', '-']).stdout.strip()
    if not re.fullmatch(r'SHA256=[a-fA-F0-9]{64}', value):
        raise ValueError('missing audio payload digest')
    return value.lower()


def structural_similarity(source, encoded, expected_frames):
    """Check every frame; a high average must not conceal a damaged frame."""
    result = run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(source), '-i', str(encoded),
                  '-filter_complex', '[0:v]settb=AVTB,setpts=PTS-STARTPTS[ref];'
                  '[1:v]settb=AVTB,setpts=PTS-STARTPTS[cand];'
                  '[cand][ref]ssim=stats_file=-:shortest=1:repeatlast=0',
                  '-an', '-f', 'null', '-'])
    return parse_frame_similarity(result.stdout, expected_frames)


def parse_frame_similarity(output, expected_frames):
    scores = []
    for number, line in enumerate(output.splitlines(), 1):
        match = re.fullmatch(r'n:(\d+) Y:[^ ]+ U:[^ ]+ V:[^ ]+ All:([^ ]+) \([^)]*\)', line.strip())
        if not match or int(match.group(1)) != number:
            raise ValueError('missing or out-of-order SSIM frame')
        score = float(match.group(2))
        if not math.isfinite(score) or not -1 <= score <= 1:
            raise ValueError('invalid per-frame SSIM measurement')
        scores.append(score)
    if not scores or len(scores) != expected_frames:
        raise ValueError('SSIM frame count does not match decoded source')
    worst = min(scores)
    return {'mean': statistics.fmean(scores), 'min': worst,
            'worst_frame': scores.index(worst) + 1, 'frames': len(scores)}


def candidate(source, out_dir, crf=23):
    if type(crf) is not int or not 18 <= crf <= 30:
        raise ValueError('CRF must be an integer from 18 to 30')
    source, out_dir = Path(source), Path(out_dir)
    if source.is_symlink() or not source.is_file() or source.suffix.lower() != '.mp4':
        raise ValueError('expected a regular MP4 file')
    source = source.resolve()
    out_dir = out_dir.resolve()
    if out_dir == source.parent:
        raise ValueError('use a separate candidate directory')
    original_hash = digest(source)
    before = probe(source)
    before_timestamps = frame_timestamps(source, before['frames'])
    before_audio = audio_packet_timing(source) if before['audio'] else []
    out_dir.mkdir(parents=True, exist_ok=True)
    dest = out_dir / (original_hash + '.mp4')
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=out_dir) as d:
        tmp = Path(d) / 'candidate.mp4'
        args = ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', str(source), '-map', '0:v:0', '-map', '0:a:0?',
                '-c:v', 'libx264', '-preset', 'medium', '-crf', str(crf), '-pix_fmt', 'yuv420p',
                '-fps_mode', 'passthrough', '-c:a', 'copy', '-movflags', '+faststart']
        for key, option in [('color_range', '-color_range'), ('color_space', '-colorspace'),
                            ('color_transfer', '-color_trc'), ('color_primaries', '-color_primaries')]:
            value = before['color'][key]
            if value and value != 'unknown':
                args += [option, value]
        run(args + [str(tmp)])
        after = probe(tmp)
        if any(before[k] != after[k] for k in ('width', 'height', 'audio', 'fps', 'color', 'frames',
                                                 'sample_aspect_ratio', 'audio_properties')) or abs(before['duration'] - after['duration']) > 0.1:
            raise ValueError('candidate stream properties changed')
        run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-i', str(tmp), '-f', 'null', '-'])
        timing_drift_ms = compare_timestamps(before_timestamps, frame_timestamps(tmp, after['frames']))
        audio_match = not before['audio'] or audio_packet_hash(source) == audio_packet_hash(tmp)
        if not audio_match:
            raise ValueError('encoded audio payload changed')
        audio_drift = compare_audio_timing(before_audio, audio_packet_timing(tmp)) if before['audio'] else None
        ssim = structural_similarity(source, tmp, before['frames'])
        quality_passed = ssim['mean'] >= 0.98 and ssim['min'] >= 0.95
        if digest(source) != original_hash:
            raise ValueError('source changed during processing')
        old_size, new_size = source.stat().st_size, tmp.stat().st_size
        report = {'source_sha256': original_hash, 'candidate_sha256': digest(tmp), 'source_bytes': old_size,
                  'candidate_bytes': new_size, 'reduction_pct': round(100*(old_size-new_size)/old_size, 2),
                  'properties': after, 'clinical_approval': False, 'visual_review': 'pending', 'rights_review': 'pending',
                  'publication': 'qa-only', 'crf': crf, 'ssim': ssim['mean'], 'ssim_threshold': 0.98,
                  'ssim_min': ssim['min'], 'ssim_min_threshold': 0.95,
                  'ssim_worst_frame': ssim['worst_frame'], 'ssim_frames': ssim['frames'],
                  'audio_packet_hash_match': audio_match, 'frame_timing_max_drift_ms': timing_drift_ms,
                  'frame_timing_limit_ms': 1.0, 'audio_timing_max_drift_ms': audio_drift,
                  'audio_packet_count': len(before_audio), 'audio_timing_limit_ms': 1.0,
                  'quality_gate_passed': quality_passed,
                  'accepted_candidate': quality_passed and new_size <= old_size * 0.9}
        if report['accepted_candidate']:
            # Publish the completed file atomically, on the same filesystem, without overwrite.
            # A failed publication cannot leave a partial destination.
            os.link(tmp, dest)
        return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('out_dir', type=Path)
    parser.add_argument('--crf', type=int, default=23, choices=range(18, 31))
    args = parser.parse_args()
    print(json.dumps(candidate(args.source, args.out_dir, args.crf), ensure_ascii=False, indent=2))
