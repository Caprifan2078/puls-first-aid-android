#!/usr/bin/env python3
"""Technical audit of original local media; flags are review prompts, never clinical approval."""
import argparse
import collections
import concurrent.futures
import hashlib
import io
import json
import math
import re
from pathlib import Path
import subprocess
from PIL import Image, ImageDraw, ImageOps, ImageStat


def command(args, timeout=30):
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, check=True)
    return p.stdout


def geometry_flags(w, h, *, video=False):
    """Separate narrow diagrams from genuinely small originals, retaining legacy flags."""
    if min(w, h) <= 0:
        raise ValueError("invalid media geometry")
    short, long = min(w, h), max(w, h)
    flags = []
    if short < (360 if video else 320) or (not video and long < 640):
        flags.append("low_original_resolution")
        flags.append("low_long_edge" if long < 640 else "low_short_edge_only")
    if long / short >= 4:
        flags.append("extreme_aspect_ratio")
    return flags


def photo_metrics(img):
    w, h = img.size
    small = ImageOps.grayscale(img.copy())
    small.thumbnail((256, 256))
    tiny = small.resize((9, 8), Image.Resampling.LANCZOS)
    px = list(tiny.getdata())
    dhash = sum((px[y*9+x] > px[y*9+x+1]) << (y*8+x) for y in range(8) for x in range(8))
    flags = geometry_flags(w, h)
    if ImageStat.Stat(small).stddev[0] < 8:
        flags.append("low_contrast_or_flat")
    return {"width": w, "height": h, "dhash": f"{dhash:016x}", "flags": flags}


def thumbnail(img, size=(240, 150)):
    img = img.convert("RGB")
    img.thumbnail(size, Image.Resampling.LANCZOS)
    return img


def inspect_file(item):
    path, category, meta = item
    result = {"category": category, "file": path.name, "title": str(meta.get("title", meta.get("id", path.stem))),
              "labels": meta.get("labels", []), "bytes": path.stat().st_size, "flags": [], "error": None}
    thumb = None
    try:
        with path.open("rb") as f:
            result["sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
        if meta.get("sha256") and result["sha256"] != meta["sha256"]:
            raise ValueError("manifest checksum mismatch")
        if path.suffix == ".jpg":
            with Image.open(path) as img:
                img.verify()
            with Image.open(path) as img:
                img.load()
                if img.format != "JPEG":
                    raise ValueError("not a JPEG")
                # Match browser/preview display orientation without modifying the original.
                display = ImageOps.exif_transpose(img)
                result.update(photo_metrics(display))
                thumb = thumbnail(display)
        else:
            info = json.loads(command(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]))
            stream = next(s for s in info["streams"] if s["codec_type"] == "video")
            w, h = int(stream["width"]), int(stream["height"])
            duration = float(stream.get("duration") or info["format"]["duration"])
            if not math.isfinite(duration) or duration <= 0 or min(w, h) <= 0:
                raise ValueError("invalid video geometry or duration")
            result.update(width=w, height=h, duration_seconds=round(duration, 3), codec=stream.get("codec_name"))
            result["flags"].extend(geometry_flags(w, h, video=True))
            # Single-frame / extremely short MP4s are not useful instructional clips.
            # Decode their first frame without seeking past it; preserve integrity checks.
            too_short = duration < 1.0
            if too_short:
                result["flags"].append("too_short_for_video")
            frames = []
            for fraction in ((0.0,) if too_short else (0.1, 0.5, 0.9)):
                raw = command(["ffmpeg", "-v", "error", "-nostdin", "-threads", "1", "-ss", str(duration*fraction), "-i", str(path), "-frames:v", "1", "-vf", "scale=240:150:force_original_aspect_ratio=decrease", "-f", "image2pipe", "-vcodec", "png", "-threads", "1", "pipe:1"])
                with Image.open(io.BytesIO(raw)) as frame:
                    frame.load()
                    frames.append(thumbnail(frame, (78, 150)))
            thumb = Image.new("RGB", (240, 150), "#222222")
            for i, frame in enumerate(frames):
                thumb.paste(frame, (80*i+(80-frame.width)//2, (150-frame.height)//2))
            result["sampled_frames"] = len(frames)
    except (OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError) as exc:
        result["error"] = str(exc)[:300]
        result["flags"].append("decode_or_integrity_error")
    return result, thumb


def inventory(main, review):
    if main.is_symlink():
        raise ValueError("unsafe main media root")
    groups = [("review", review)] + [(c, main / c) for c in ("firstaid", "medicines", "kits")]
    for category, root in groups:
        if root.is_symlink():
            raise ValueError(f"{category}: unsafe media root")
        if not root.exists():
            continue
        manifest = root / "manifest.json"
        if manifest.is_symlink():
            raise ValueError(f"{category}: unsafe media manifest")
        data = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else ({"review_only": []} if category == "review" else [])
        if category == "review":
            data = data.get("review_only", [])
        if not isinstance(data, list):
            raise ValueError(f"{category}: invalid media manifest")
        meta = {}
        for r in data:
            if not isinstance(r, dict):
                raise ValueError(f"{category}: invalid media record")
            name = r.get("file", str(r.get("id", ""))+".jpg")
            if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z0-9_-]+\.(?:jpg|mp4)", name) or name in meta:
                raise ValueError(f"{category}: invalid or duplicate manifest filename")
            path = root / name
            if not path.is_file() or path.is_symlink():
                raise ValueError(f"{category}/{name}: registered media missing or unsafe")
            meta[name] = r
        for path in sorted(root.iterdir()):
            if path.suffix not in (".jpg", ".mp4"):
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"{category}/{path.name}: unsafe media entry")
            yield path, category, meta.get(path.name, {})


def save_sheet(sheet, out, number):
    sheet.save(out / f"sheet-{number:03d}.jpg", quality=88)


def hidden_quarantined(row, quarantine):
    # Only an exact, fully quarantined guide-only record may be excluded from
    # the visible-video duration gate. No checksum or decoding failure is waived.
    labels = row.get("labels", [])
    return (row.get("category") == "review" and bool(labels)
            and all(isinstance(l, dict) and l.get("group") == "guide"
                    and isinstance(l.get("id"), str) and l["id"].startswith("guide:")
                    and row["file"][:16] in quarantine.get(l["id"][6:], [])
                    for l in labels))


def audit(main, review, out, workers=4, quarantine=None):
    quarantine = quarantine or {}
    out.mkdir(parents=True, exist_ok=True)
    items = list(inventory(main, review))
    records, hashes, photo_hashes = [], collections.defaultdict(list), []
    sheet = None
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        for i, (row, thumb) in enumerate(pool.map(inspect_file, items)):
            if i % 24 == 0:
                if sheet is not None:
                    save_sheet(sheet, out, (i-1)//24+1)
                sheet = Image.new("RGB", (4*260, 6*192), "white")
            x, y = (i%24)%4*260, (i%24)//4*192
            draw = ImageDraw.Draw(sheet)
            draw.text((x+4, y+3), f'{i+1} {row["category"]}/{row["file"][:16]}', fill="black")
            if thumb is not None:
                sheet.paste(thumb, (x+(260-thumb.width)//2, y+20+(150-thumb.height)//2))
            draw.text((x+4, y+172), f'{row.get("width",0)}x{row.get("height",0)} {"REVIEW" if row["flags"] else ""}', fill="red" if row["flags"] else "black")
            row["fully_quarantined"] = hidden_quarantined(row, quarantine)
            records.append(row)
            if row.get("sha256"):
                hashes[row["sha256"]].append(i)
            if row.get("dhash"):
                photo_hashes.append((i, int(row["dhash"], 16)))
    if sheet is not None:
        save_sheet(sheet, out, (len(items)-1)//24+1)
    exact = [[records[i]["category"]+"/"+records[i]["file"] for i in indices] for indices in hashes.values() if len(indices)>1]
    near = []
    low_information_pairs = []
    for j, (i, h) in enumerate(photo_hashes):
        for k, other in photo_hashes[j+1:]:
            if records[i].get("sha256") != records[k].get("sha256") and (h^other).bit_count() <= 4:
                pair = [records[i]["category"]+"/"+records[i]["file"], records[k]["category"]+"/"+records[k]["file"]]
                if any("low_contrast_or_flat" in records[idx]["flags"] for idx in (i, k)):
                    low_information_pairs.append(pair)
                else:
                    near.append(pair)
    summary = {"files": len(records), "photos": sum(r["file"].endswith(".jpg") for r in records),
               "videos": sum(r["file"].endswith(".mp4") for r in records), "decode_errors": sum(r["error"] is not None for r in records),
               "low_resolution": sum("low_original_resolution" in r["flags"] for r in records),
               "low_long_edge": sum("low_long_edge" in r["flags"] for r in records),
               "low_short_edge_only": sum("low_short_edge_only" in r["flags"] for r in records),
               "extreme_aspect_ratio": sum("extreme_aspect_ratio" in r["flags"] for r in records),
               "low_contrast": sum("low_contrast_or_flat" in r["flags"] for r in records),
               "exact_duplicate_groups": len(exact), "near_duplicate_pairs": len(near), "low_information_hash_pairs": len(low_information_pairs),
               "too_short_videos": sum("too_short_for_video" in r["flags"] for r in records),
               "visible_too_short_videos": sum("too_short_for_video" in r["flags"] and not r["fully_quarantined"] for r in records)}
    report = {"schema": 1, "notice": "Technical triage only. Sampled video frames are not full playback or clinical review. Low resolution/contrast and perceptual hashes require human inspection.",
              "summary": summary, "records": records, "exact_duplicates": exact, "near_duplicate_candidates": near, "low_information_hash_pairs": low_information_pairs}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(summary))
    return report


def gate_failures(report):
    """Report exact blocking records, without changing the technical gate."""
    summary = report["summary"]
    failures = []
    if not summary["files"]:
        failures.append("No media files found")
    for row in report["records"]:
        key = f'{row["category"]}/{row["file"]}'
        if row.get("error") is not None:
            failures.append(f'{key}: decode/integrity failure: {row["error"]}')
        if "too_short_for_video" in row["flags"] and not row["fully_quarantined"]:
            failures.append(f'{key}: visible short video ({row.get("duration_seconds", "?")} s)')
    # Preserve the original summary-based gate even if evidence is inconsistent.
    if (summary["decode_errors"] or summary["visible_too_short_videos"]) and not failures:
        failures.append("Technical failure reported without a matching record")
    return failures


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--main", type=Path, required=True)
    p.add_argument("--review", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--html", type=Path, required=True, help="App HTML with exact quarantine map")
    p.add_argument("--workers", type=int, default=4, choices=range(1,9))
    args = p.parse_args()
    html = args.html.read_text(encoding="utf-8")
    m = re.search(r"const REVIEW_QUARANTINE\s*=\s*", html)
    quarantine = json.JSONDecoder().raw_decode(html[m.end():])[0] if m else {}
    result = audit(args.main, args.review, args.out, args.workers, quarantine)
    failures = gate_failures(result)
    if failures:
        raise SystemExit("Media audit blocked:\n" + "\n".join(failures))
