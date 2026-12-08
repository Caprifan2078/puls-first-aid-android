#!/usr/bin/env python3
"""Read-only, bounded QA video compression experiment. Never publish to app assets."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from audit_media_rights import validate_record
from review_guide_media import hidden_files
from video_candidate import (frame_timestamps, compare_timestamps, structural_similarity,
                             parse_audio_packet_timing, compare_audio_timing)


def run(args, timeout=180):
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       text=True, timeout=timeout, check=True)
    return p.stdout, p.stderr


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def probe(path):
    raw, _ = run(["ffprobe", "-v", "error", "-count_frames", "-show_streams",
                  "-show_format", "-of", "json", str(path)])
    return json.loads(raw)


def audio_hash(path, i):
    value = run(["ffmpeg", "-v", "error", "-i", str(path), "-map", f"0:a:{i}",
                 "-c", "copy", "-f", "hash", "-hash", "sha256", "-"])[0].strip()
    if not re.fullmatch(r"SHA256=[a-fA-F0-9]{64}", value):
        raise ValueError("missing encoded audio hash")
    return value.lower()


def audio_timing(path, i):
    raw, _ = run(["ffprobe", "-v", "error", "-select_streams", f"a:{i}",
                  "-show_packets", "-show_entries",
                  "packet=pts_time,dts_time,duration_time,size:packet_side_data=side_data_type,skip_samples,discard_padding",
                  "-of", "json", str(path)])
    return parse_audio_packet_timing(raw)


def verify_packet_timing(source, candidate, frames, audio_count):
    frame_drift = compare_timestamps(frame_timestamps(source, frames),
                                     frame_timestamps(candidate, frames))
    audio_drift = []
    for i in range(audio_count):
        if audio_hash(source, i) != audio_hash(candidate, i):
            raise ValueError("encoded audio payload changed")
        audio_drift.append(compare_audio_timing(audio_timing(source, i), audio_timing(candidate, i)))
    return frame_drift, audio_drift


def eligible(info):
    streams = info["streams"]
    v = [s for s in streams if s["codec_type"] == "video"]
    audio = [s for s in streams if s["codec_type"] == "audio"]
    if len(v) != 1 or len(audio) > 2 or len(v) + len(audio) != len(streams):
        return False
    s = v[0]
    duration = float(info["format"]["duration"])
    return (s["codec_name"] == "h264" and s["pix_fmt"] == "yuv420p"
            and 0 < min(s["width"], s["height"]) <= 1080
            and max(s["width"], s["height"]) <= 1920
            and s["width"] % 2 == s["height"] % 2 == 0
            and 1 <= duration <= 180 and 1 <= int(s["nb_read_frames"]) <= 10800
            and s.get("field_order", "progressive") in ("progressive", "unknown")
            and not s.get("side_data_list") and not s.get("tags", {}).get("rotate")
            and s.get("color_transfer") not in ("smpte2084", "arib-std-b67"))


def compress(source, candidate, crf=20):
    if type(crf) is not int or crf not in (20, 23, 26):
        raise ValueError("unsupported experimental CRF")
    old = probe(source)
    if not eligible(old):
        return {"status": "unsupported_source"}
    run(["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-i", str(source),
         "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264", "-preset", "medium",
         "-crf", str(crf), "-pix_fmt", "yuv420p", "-c:a", "copy", "-fps_mode", "passthrough",
         "-movflags", "+faststart", "-threads", "2", str(candidate)])
    new = probe(candidate)
    v0 = next(s for s in old["streams"] if s["codec_type"] == "video")
    v1 = next(s for s in new["streams"] if s["codec_type"] == "video")
    fields = ("width", "height", "nb_read_frames", "sample_aspect_ratio",
              "color_range", "color_space", "color_transfer", "color_primaries")
    if any(v0.get(k) != v1.get(k) for k in fields):
        return {"status": "video_metadata_changed"}
    if abs(float(old["format"]["duration"]) - float(new["format"]["duration"])) > 0.05:
        return {"status": "duration_changed"}
    for kind in ("video", "audio"):
        a = [s for s in old["streams"] if s["codec_type"] == kind]
        b = [s for s in new["streams"] if s["codec_type"] == kind]
        if len(a) != len(b):
            return {"status": "stream_count_changed"}
        for x, y in zip(a, b):
            if kind == "audio" and any(x.get(k) != y.get(k) for k in
                                       ("codec_name", "sample_rate", "channels", "channel_layout")):
                return {"status": "audio_metadata_changed"}
            if abs(float(x["duration"]) - float(y["duration"])) > 0.05:
                return {"status": "stream_duration_changed"}
            if abs(float(x.get("start_time", 0)) - float(y.get("start_time", 0))) > 0.05:
                return {"status": "stream_start_changed"}
    audio_count = sum(s["codec_type"] == "audio" for s in old["streams"])
    frame_drift, audio_drift = verify_packet_timing(source, candidate, int(v0["nb_read_frames"]), audio_count)
    run(["ffmpeg", "-v", "error", "-xerror", "-i", str(candidate),
         "-map", "0:v:0", "-map", "0:a?", "-f", "null", "-"])
    scores = structural_similarity(source, candidate, int(v0["nb_read_frames"]))
    overall, worst = scores["mean"], scores["min"]
    before, after = source.stat().st_size, candidate.stat().st_size
    ratio = 1 - after / before
    return {"status": "candidate" if ratio >= .15 and overall >= .985 and worst >= .95
            else "quality_or_savings_gate", "original_bytes": before, "candidate_bytes": after,
            "savings_percent": round(100 * ratio, 2), "ssim": overall, "min_frame_ssim": worst,
            "frames": scores["frames"], "audio_streams": audio_count,
            "worst_frame": scores["worst_frame"], "frame_timing_max_drift_ms": frame_drift,
            "audio_timing_max_drift_ms": audio_drift,
            "original_sha256": sha(source), "candidate_sha256": sha(candidate),
            "clinical_approval": False, "visual_review": "pending", "rights_review": "pending"}


def provenance_index(z):
    entry = "assets/media/review/manifest.json"
    if z.namelist().count(entry) != 1 or z.getinfo(entry).file_size > 32_000_000:
        raise ValueError("invalid review manifest entry")
    manifest = json.loads(z.read(entry))
    if manifest.get("schema") != 1 or not isinstance(manifest.get("review_only"), list):
        raise ValueError("invalid review manifest")
    index = {}
    for row in manifest["review_only"]:
        name = row["file"]
        if name in index:
            raise ValueError("duplicate manifest filename")
        index[name] = row
    return index


def source_provenance(index, candidate):
    name = candidate["path"].split("/")[-1]
    row = index[name]
    validate_record(row, "review", "qa")
    if (row["sha256"] != candidate["sha256"] or row["bytes"] != candidate["bytes"]
            or row["original_sha1"] != name.split(".")[0]
            or row["clinical_approval"] is not False
            or row["visual_review"] != "pending" or row["rights_review"] != "pending"):
        raise ValueError("candidate differs from quarantined source")
    fields = ("title", "author", "source", "license", "license_url", "source_license_url",
              "original_sha1", "original_sha256", "modifications")
    return {**{key: row[key] for key in fields},
            "derivative_license": row.get("derivative_license", row["license"]),
            "derivative_modifications": "H.264 re-encoding for isolated QA; original resolution and audio retained"}


def pilot(apk, budget, out, html):
    if out.exists():
        raise ValueError("output must be new")
    out.mkdir(parents=True)
    rows = json.loads(budget.read_text())["largest_video_candidates"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 20:
        raise ValueError("invalid candidate list")
    results = []
    seen = set()
    hidden = hidden_files(html)
    if not hidden:
        raise ValueError("missing visibility policy")
    attempts = 0
    with zipfile.ZipFile(apk) as z, tempfile.TemporaryDirectory(prefix="puls-video-") as work:
        index = provenance_index(z)
        for row in rows:
            if attempts >= 3:
                break
            name = row["path"]
            if not re.fullmatch(r"review/[a-f0-9]{40}\.mp4", name):
                raise ValueError("unexpected archive path")
            if name in seen:
                raise ValueError("duplicate candidate")
            seen.add(name)
            if type(row["bytes"]) is not int or not 0 < row["bytes"] <= 150_000_000:
                continue
            entry = "assets/media/" + name
            if z.namelist().count(entry) != 1 or z.getinfo(entry).file_size != row["bytes"]:
                raise ValueError("archive entry mismatch")
            provenance = source_provenance(index, row)
            if name.split("/")[-1] in hidden:
                results.append({"path": name, "provenance": provenance, "status": "excluded_by_visibility_policy", "original_bytes": row["bytes"]})
                continue
            attempts += 1
            source, candidate = Path(work)/"source.mp4", Path(work)/"candidate.mp4"
            candidate.unlink(missing_ok=True)
            with z.open(entry) as src, source.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            if sha(source) != row["sha256"]:
                raise ValueError("original checksum mismatch")
            try:
                result = compress(source, candidate)
                if result["status"] == "candidate":
                    # Publish a derivative to the review artifact only after a complete copy.
                    with tempfile.TemporaryDirectory(prefix=".staging-", dir=out) as stage:
                        tmp = Path(stage)/Path(name).name
                        shutil.copyfile(candidate, tmp)
                        if sha(tmp) != result["candidate_sha256"]:
                            raise ValueError("candidate copy mismatch")
                        tmp.replace(out/Path(name).name)
            except (subprocess.SubprocessError, ValueError, KeyError, OSError) as exc:
                result = {"status": "failed", "error": str(exc)[:240]}
            results.append({"path": name, "provenance": provenance, **result})
    report = {"schema": 1, "notice": "Technical QA candidates only; not clinical review or publication.",
              "attempts": attempts, "candidates": sum(r["status"] == "candidate" for r in results),
              "results": results}
    (out/"report.json").write_text(json.dumps(report, indent=2)+"\n")
    print(json.dumps(report))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apk", type=Path, required=True)
    p.add_argument("--budget", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--html", type=Path, required=True)
    a = p.parse_args()
    pilot(a.apk, a.budget, a.out, a.html)
