#!/usr/bin/env python3
"""Technical audit of original local media; flags are review prompts, never clinical approval."""
import argparse
import collections
import concurrent.futures
import hashlib
import io
import json
import math
from pathlib import Path
import subprocess
from PIL import Image, ImageDraw, ImageOps, ImageStat


def command(args, timeout=30):
    p = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, check=True)
    return p.stdout


def photo_metrics(img):
    w, h = img.size
    small = ImageOps.grayscale(img.copy())
    small.thumbnail((256, 256))
    tiny = small.resize((9, 8), Image.Resampling.LANCZOS)
    px = list(tiny.getdata())
    dhash = sum((px[y*9+x] > px[y*9+x+1]) << (y*8+x) for y in range(8) for x in range(8))
    flags = []
    if min(w, h) < 320 or max(w, h) < 640:
        flags.append("low_original_resolution")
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
                result.update(photo_metrics(img))
                thumb = thumbnail(img)
        else:
            info = json.loads(command(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]))
            stream = next(s for s in info["streams"] if s["codec_type"] == "video")
            w, h = int(stream["width"]), int(stream["height"])
            duration = float(stream.get("duration") or info["format"]["duration"])
            if not math.isfinite(duration) or duration <= 0 or min(w, h) <= 0:
                raise ValueError("invalid video geometry or duration")
            result.update(width=w, height=h, duration_seconds=round(duration, 3), codec=stream.get("codec_name"))
            if min(w, h) < 360:
                result["flags"].append("low_original_resolution")
            frames = []
            for fraction in (0.1, 0.5, 0.9):
                raw = command(["ffmpeg", "-v", "error", "-nostdin", "-threads", "1", "-ss", str(duration*fraction), "-i", str(path), "-frames:v", "1", "-vf", "scale=240:150:force_original_aspect_ratio=decrease", "-f", "image2pipe", "-vcodec", "png", "-threads", "1", "pipe:1"])
                with Image.open(io.BytesIO(raw)) as frame:
                    frame.load()
                    frames.append(thumbnail(frame, (78, 150)))
            thumb = Image.new("RGB", (240, 150), "#222222")
            for i, frame in enumerate(frames):
                thumb.paste(frame, (80*i+(80-frame.width)//2, (150-frame.height)//2))
            result["sampled_frames"] = 3
    except (OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError) as exc:
        result["error"] = str(exc)[:300]
        result["flags"].append("decode_or_integrity_error")
    return result, thumb


def inventory(main, review):
    groups = [("review", review)] + [(c, main / c) for c in ("firstaid", "medicines", "kits")]
    for category, root in groups:
        if not root.exists():
            continue
        manifest = root / "manifest.json"
        data = json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else ({"review_only": []} if category == "review" else [])
        if category == "review":
            data = data.get("review_only", [])
        meta = {r.get("file", str(r.get("id", ""))+".jpg"): r for r in data}
        for path in sorted(root.iterdir()):
            if path.is_file() and path.suffix in (".jpg", ".mp4"):
                yield path, category, meta.get(path.name, {})


def save_sheet(sheet, out, number):
    sheet.save(out / f"sheet-{number:03d}.jpg", quality=88)


def audit(main, review, out, workers=4):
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
            records.append(row)
            if row.get("sha256"):
                hashes[row["sha256"]].append(i)
            if row.get("dhash"):
                photo_hashes.append((i, int(row["dhash"], 16)))
    if sheet is not None:
        save_sheet(sheet, out, (len(items)-1)//24+1)
    exact = [[records[i]["category"]+"/"+records[i]["file"] for i in indices] for indices in hashes.values() if len(indices)>1]
    near = []
    for j, (i, h) in enumerate(photo_hashes):
        for k, other in photo_hashes[j+1:]:
            if records[i].get("sha256") != records[k].get("sha256") and (h^other).bit_count() <= 4:
                near.append([records[i]["category"]+"/"+records[i]["file"], records[k]["category"]+"/"+records[k]["file"]])
    summary = {"files": len(records), "photos": sum(r["file"].endswith(".jpg") for r in records),
               "videos": sum(r["file"].endswith(".mp4") for r in records), "decode_errors": sum(r["error"] is not None for r in records),
               "low_resolution": sum("low_original_resolution" in r["flags"] for r in records),
               "low_contrast": sum("low_contrast_or_flat" in r["flags"] for r in records),
               "exact_duplicate_groups": len(exact), "near_duplicate_pairs": len(near)}
    report = {"schema": 1, "notice": "Technical triage only. Sampled video frames are not full playback or clinical review. Low resolution/contrast and perceptual hashes require human inspection.",
              "summary": summary, "records": records, "exact_duplicates": exact, "near_duplicate_candidates": near}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps(summary))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--main", type=Path, required=True)
    p.add_argument("--review", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workers", type=int, default=4, choices=range(1,9))
    args = p.parse_args()
    result = audit(args.main, args.review, args.out, args.workers)
    if not result["summary"]["files"] or result["summary"]["decode_errors"]:
        raise SystemExit("No media or technical failures; inspect quality report before distribution")
