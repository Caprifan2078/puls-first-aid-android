#!/usr/bin/env python3
"""Compare bounded H.264 profiles on the latest tested APK, never replace originals."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from video_compression_pilot import compress, eligible, probe, provenance_index, sha, source_provenance
from review_guide_media import hidden_files, quarantine_map, guides, excluded_association

ROOT = Path(__file__).resolve().parents[1]
PROFILES = (20, 23, 26)
MAX_SOURCES = 2
MAX_SCANNED = 24
MAX_BYTES = 12_000_000

def checked_destination(out):
    target = out.resolve()
    app = (ROOT / "app" / "src").resolve()
    if target == app or app in target.parents:
        raise ValueError("never publish experiment to app source/assets")
    if out.exists() or out.is_symlink():
        raise ValueError("output must be new")
    return target

def winner(results):
    accepted = []
    for row in results:
        if row.get("status") != "candidate":
            continue
        if (row.get("crf") not in PROFILES or row.get("clinical_approval") is not False
                or row.get("visual_review") != "pending" or row.get("rights_review") != "pending"
                or type(row.get("candidate_bytes")) is not int or row["candidate_bytes"] <= 0
                or type(row.get("original_bytes")) is not int or row["original_bytes"] <= 0
                or 1 - row["candidate_bytes"] / row["original_bytes"] < .15
                or not (.985 <= row.get("ssim", 0) <= 1)
                or not (.95 <= row.get("min_frame_ssim", 0) <= 1)
                or not re.fullmatch(r"[a-f0-9]{64}", row.get("candidate_sha256", ""))):
            raise ValueError("candidate failed independent acceptance check")
        accepted.append(row)
    return min(accepted, key=lambda r: (r["candidate_bytes"], -r["ssim"], r["crf"])) if accepted else None

def preflight(info):
    """Cheap stream-header rejection; full frame-count and quality gates still follow."""
    streams = info.get("streams", [])
    videos = [v for v in streams if v.get("codec_type") == "video"]
    audio = [v for v in streams if v.get("codec_type") == "audio"]
    if len(videos) != 1 or len(audio) > 2 or len(videos) + len(audio) != len(streams):
        return "unsupported_stream_layout"
    v = videos[0]
    try:
        duration = float(info["format"]["duration"])
        width, height = v["width"], v["height"]
        if not 1 <= duration <= 90:
            return "duration_outside_pilot_budget"
        if v.get("codec_name") != "h264" or v.get("pix_fmt") != "yuv420p":
            return "unsupported_codec_or_pixel_format"
        if not (0 < min(width, height) <= 1080 and max(width, height) <= 1920 and width % 2 == height % 2 == 0):
            return "unsupported_dimensions"
        if v.get("side_data_list") or v.get("tags", {}).get("rotate"):
            return "unsupported_rotation_or_side_data"
        if v.get("field_order", "progressive") not in ("progressive", "unknown") or v.get("color_transfer") in ("smpte2084", "arib-std-b67"):
            return "unsupported_interlace_or_hdr"
    except (KeyError, TypeError, ValueError):
        return "invalid_stream_metadata"
    return None

def probe_header(path):
    raw = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                         capture_output=True, text=True, check=True, timeout=20)
    return json.loads(raw.stdout)

def visible_guide_topics(name, row, quarantine, guide_ids):
    """Mirror the app/dossier's topic quarantine; an archived label is not visibility."""
    labels = row.get("labels", [])
    if not isinstance(labels, list):
        return []
    return sorted({
        l["id"][6:] for l in labels
        if isinstance(l, dict) and l.get("group") == "guide"
        and isinstance(l.get("id"), str) and l["id"].startswith("guide:")
        and l["id"][6:] in guide_ids
        and not excluded_association(name, l["id"][6:], quarantine)
    })

def rank_sources(z, index, hidden, quarantine, guide_ids):
    if len(z.namelist()) != len(set(z.namelist())):
        raise ValueError("duplicate APK entry")
    candidates = []
    for name, row in index.items():
        if not re.fullmatch(r"[a-f0-9]{40}\.mp4", name) or name in hidden:
            continue
        topics = visible_guide_topics(name, row, quarantine, guide_ids)
        if not topics:
            continue
        size = row.get("bytes")
        if type(size) is not int or not 1_000_000 <= size <= MAX_BYTES:
            continue
        entry = "assets/media/review/" + name
        if z.getinfo(entry).file_size != size:
            raise ValueError("archive entry size mismatch")
        record = {"path": "review/" + name, "bytes": size, "sha256": row["sha256"], "visible_guide_topics": topics}
        provenance = source_provenance(index, record)
        candidates.append((name, record, provenance))
    return sorted(candidates, key=lambda item: (abs(item[1]["bytes"] - 5_000_000), item[0]))

def measured_profile_count(results):
    """Do not confuse encoding attempts, unsupported inputs or errors with a measured result."""
    return sum(
        1 for entry in results for profile in entry.get("profiles", [])
        if profile.get("status") in ("candidate", "quality_or_savings_gate")
        and type(profile.get("frames")) is int and profile["frames"] > 0
        and all(type(profile.get(k)) in (int, float) and 0 <= profile[k] <= 1
                for k in ("ssim", "min_frame_ssim"))
    )


def completed_source_keys(report):
    """Reuse only complete three-profile measurements bound to the exact source bytes."""
    if (not isinstance(report, dict) or report.get("schema") != 1
            or report.get("profiles") != list(PROFILES)
            or not isinstance(report.get("results"), list)):
        raise ValueError("invalid prior sweep report")
    seen = set()
    for entry in report["results"]:
        if not isinstance(entry, dict):
            raise ValueError("invalid prior source row")
        path, digest, size = entry.get("path"), entry.get("source_sha256"), entry.get("source_bytes")
        if (not isinstance(path, str) or not re.fullmatch(r"review/[a-f0-9]{40}\.mp4", path)
                or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)
                or type(size) is not int or size <= 0):
            raise ValueError("invalid prior source identity")
        profiles = entry.get("profiles", [])
        if not isinstance(profiles, list) or not all(isinstance(p, dict) for p in profiles):
            raise ValueError("invalid prior profiles")
        if len(profiles) != len(PROFILES) or sorted(p.get("crf", -1) for p in profiles) != list(PROFILES):
            continue
        if measured_profile_count([entry]) != len(PROFILES):
            continue
        if any(p.get("original_sha256") != digest or p.get("original_bytes") != size for p in profiles):
            raise ValueError("prior profile differs from source identity")
        seen.add((path, digest, size))
    return seen


def next_sources(ranked, completed, largest_first=False):
    remaining = [row for row in ranked if (row[1]["path"], row[1]["sha256"], row[1]["bytes"]) not in completed]
    if largest_first:
        remaining.sort(key=lambda row: (-row[1]["bytes"], row[0]))
    return remaining


def load_prior_reports(paths):
    if len(paths) > 10:
        raise ValueError("too many prior sweep reports")
    completed, digests = set(), []
    for path in paths:
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_000_000:
            raise ValueError("invalid prior sweep report file")
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest in digests:
            continue
        completed.update(completed_source_keys(json.loads(data)))
        digests.append(digest)
    return completed, digests


def sample_visual(source, name, duration, stage):
    """Four bounded source stills for human review; never claim relevance from samples."""
    if not re.fullmatch(r"[a-f0-9]{40}\.mp4", name) or not 1 <= duration <= 90:
        raise ValueError("invalid visual sample source")
    parent = stage / "visual"
    parent.mkdir(exist_ok=True)
    target = parent / Path(name).stem
    if target.exists():
        raise ValueError("duplicate visual sample output")
    with tempfile.TemporaryDirectory(prefix=".visual-", dir=parent) as tmp:
        pending = Path(tmp) / "samples"
        pending.mkdir()
        rows = []
        for index, fraction in enumerate((.1, .35, .6, .85), 1):
            timestamp = round(duration * fraction, 3)
            file = pending / f"{index}.jpg"
            subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-xerror",
                            "-ss", str(timestamp), "-i", str(source), "-frames:v", "1",
                            "-vf", "scale=480:320:force_original_aspect_ratio=decrease",
                            "-q:v", "3", "-threads", "1", str(file)],
                           check=True, capture_output=True, timeout=30)
            if not file.is_file() or not 0 < file.stat().st_size <= 500_000:
                raise ValueError("missing or oversized visual sample")
            rows.append({"time_seconds": timestamp, "file": f"visual/{target.name}/{file.name}",
                         "sha256": sha(file), "bytes": file.stat().st_size})
        pending.rename(target)
    return rows


def sweep(apk, html, out, prior_reports=(), largest_first=False):
    checked_destination(out)
    hidden = hidden_files(html)
    quarantine = quarantine_map(html)
    guide_ids = set(guides(html))
    if not hidden or not quarantine or not guide_ids:
        raise ValueError("missing visibility policy")
    out.parent.mkdir(parents=True, exist_ok=True)
    before = sha(apk)
    results, scanned, attempted, savings = [], 0, 0, 0
    completed, prior_digests = load_prior_reports(prior_reports)
    skipped_previous = 0
    with tempfile.TemporaryDirectory(prefix=".puls-sweep-", dir=out.parent) as temp:
        stage = Path(temp) / "report"; stage.mkdir()
        work = Path(temp) / "work"; work.mkdir()
        with zipfile.ZipFile(apk) as z:
            ranked = rank_sources(z, provenance_index(z), hidden, quarantine, guide_ids)
            selected = next_sources(ranked, completed, largest_first)
            skipped_previous = len(ranked) - len(selected)
            for name, record, provenance in selected[:MAX_SCANNED]:
                if attempted >= MAX_SOURCES:
                    break
                scanned += 1
                source = work / "source.mp4"
                with z.open("assets/media/" + record["path"]) as src, source.open("wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
                if sha(source) != record["sha256"]:
                    raise ValueError("source checksum mismatch")
                entry = {"path": record["path"], "source_bytes": record["bytes"],
                         "source_sha256": record["sha256"], "visible_guide_topics": record["visible_guide_topics"],
                         "provenance": provenance, "profiles": []}
                try:
                    reason = preflight(probe_header(source))
                    if reason:
                        entry["status"] = reason
                        results.append(entry)
                        continue
                    info = probe(source)
                    if not eligible(info) or float(info["format"]["duration"]) > 90:
                        entry["status"] = "full_decode_eligibility_rejected"
                        results.append(entry)
                        continue
                except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
                    entry.update(status="probe_failed", error=type(exc).__name__)
                    results.append(entry)
                    continue
                try:
                    entry["visual_samples"] = sample_visual(source, name, float(info["format"]["duration"]), stage)
                    entry["visual_review"] = "pending"
                except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
                    entry.update(status="visual_sample_failed", error=type(exc).__name__)
                    results.append(entry)
                    continue
                attempted += 1
                for crf in PROFILES:
                    candidate = work / f"crf-{crf}.mp4"
                    candidate.unlink(missing_ok=True)
                    try:
                        result = compress(source, candidate, crf=crf)
                    except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
                        result = {"status": "failed", "error": type(exc).__name__}
                    entry["profiles"].append({**result, "crf": crf})
                best = winner(entry["profiles"])
                entry["status"] = "candidate" if best else "no_profile_passed"
                if best:
                    candidate = work / f"crf-{best['crf']}.mp4"
                    if (best["original_bytes"] != record["bytes"] or best.get("original_sha256") != record["sha256"]
                            or candidate.stat().st_size != best["candidate_bytes"] or sha(candidate) != best["candidate_sha256"]):
                        raise ValueError("selected candidate identity mismatch")
                    dest = stage / name
                    shutil.copyfile(candidate, dest)
                    if sha(dest) != best["candidate_sha256"]:
                        raise ValueError("candidate copy mismatch")
                    entry["selected_crf"] = best["crf"]
                    entry["candidate_file"] = name
                    savings += record["bytes"] - best["candidate_bytes"]
                if sha(source) != record["sha256"]:
                    raise ValueError("source modified")
                results.append(entry)
        if sha(apk) != before:
            raise ValueError("APK modified")
        report = {"schema": 1, "notice": "Isolated technical QA only. No clinical or visual/rights approval; originals unchanged.",
                  "apk_sha256": before, "profiles": list(PROFILES), "scanned": scanned, "attempted": attempted,
                  "skipped_previously_measured": skipped_previous, "ranking": "largest_first" if largest_first else "near_5MB",
                  "prior_report_sha256": prior_digests[0] if len(prior_digests) == 1 else None,
                  "prior_reports_sha256": prior_digests, "visibility_policy_sha256": sha(html),
                  "accepted": sum(r["status"] == "candidate" for r in results),
                  "candidate_savings_bytes": savings, "measured_profiles": measured_profile_count(results), "results": results}
        (stage / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        checked_destination(out)
        stage.rename(out)
    print(json.dumps(report, ensure_ascii=False))
    return report

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apk", required=True, type=Path)
    p.add_argument("--html", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--require-measured-profile", action="store_true", help="Fail after saving evidence if no real source profile could be measured")
    p.add_argument("--prior-report", type=Path, action="append", default=[], help="Skip fully measured exact source identities; repeat for cumulative history")
    p.add_argument("--largest-first", action="store_true", help="Prioritize largest eligible clips within existing source budgets")
    args = p.parse_args()
    report = sweep(args.apk, args.html, args.out, args.prior_report, args.largest_first)
    if args.require_measured_profile and report["measured_profiles"] == 0:
        raise SystemExit("No real-source quality measurement; inspect preserved report")
