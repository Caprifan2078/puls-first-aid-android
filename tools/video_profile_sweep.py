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
from review_guide_media import hidden_files

ROOT = Path(__file__).resolve().parents[1]
PROFILES = (20, 23, 26)
MAX_SOURCES = 2
MAX_SCANNED = 8
MAX_BYTES = 50_000_000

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

def rank_sources(z, index, hidden):
    if len(z.namelist()) != len(set(z.namelist())):
        raise ValueError("duplicate APK entry")
    candidates = []
    for name, row in index.items():
        if not re.fullmatch(r"[a-f0-9]{40}\.mp4", name) or name in hidden:
            continue
        if not any(isinstance(l, dict) and l.get("group") == "guide"
                   and isinstance(l.get("id"), str) and l["id"].startswith("guide:")
                   for l in row.get("labels", [])):
            continue
        size = row.get("bytes")
        if type(size) is not int or not 1_000_000 <= size <= MAX_BYTES:
            continue
        entry = "assets/media/review/" + name
        if z.getinfo(entry).file_size != size:
            raise ValueError("archive entry size mismatch")
        record = {"path": "review/" + name, "bytes": size, "sha256": row["sha256"]}
        provenance = source_provenance(index, record)
        candidates.append((name, record, provenance))
    return sorted(candidates, key=lambda item: (-item[1]["bytes"], item[0]))

def sweep(apk, html, out):
    checked_destination(out)
    hidden = hidden_files(html)
    if not hidden:
        raise ValueError("missing visibility policy")
    out.parent.mkdir(parents=True, exist_ok=True)
    before = sha(apk)
    results, scanned, attempted, savings = [], 0, 0, 0
    with tempfile.TemporaryDirectory(prefix=".puls-sweep-", dir=out.parent) as temp:
        stage = Path(temp) / "report"; stage.mkdir()
        work = Path(temp) / "work"; work.mkdir()
        with zipfile.ZipFile(apk) as z:
            ranked = rank_sources(z, provenance_index(z), hidden)
            for name, record, provenance in ranked[:MAX_SCANNED]:
                if attempted >= MAX_SOURCES:
                    break
                scanned += 1
                source = work / "source.mp4"
                with z.open("assets/media/" + record["path"]) as src, source.open("wb") as dst:
                    shutil.copyfileobj(src, dst, 1024 * 1024)
                if sha(source) != record["sha256"]:
                    raise ValueError("source checksum mismatch")
                entry = {"path": record["path"], "source_bytes": record["bytes"],
                         "source_sha256": record["sha256"], "provenance": provenance, "profiles": []}
                try:
                    info = probe(source)
                    # Keep this experiment cheap: use only bounded, short source clips.
                    if not eligible(info) or float(info["format"]["duration"]) > 90:
                        entry["status"] = "unsupported_or_long_source"
                        results.append(entry)
                        continue
                except (subprocess.SubprocessError, OSError, ValueError, KeyError) as exc:
                    entry.update(status="probe_failed", error=type(exc).__name__)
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
                  "accepted": sum(r["status"] == "candidate" for r in results),
                  "candidate_savings_bytes": savings, "results": results}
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
    args = p.parse_args()
    sweep(args.apk, args.html, args.out)
