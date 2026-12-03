#!/usr/bin/env python3
"""Build a small debug-only guide example pack from exact archived media, not keyword search."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile

from package_review_media import validate
from verify_native_assets import verify as verify_native

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "app/src/main/assets/index.html"
DEST = ROOT / "app/src/debug/assets/media/review"
FIELDS = ("sha256", "source", "author", "license", "license_url")
MAX_BYTES = 10_000_000
MAX_IMAGE_SIDE = 4096
MAX_IMAGE_PIXELS = 8_000_000


def digest(data):
    return hashlib.sha256(data).hexdigest()


def jpeg_geometry(data):
    """Read JPEG frame dimensions without dependencies or full pixel allocation."""
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        raise ValueError("invalid JPEG header")
    i = 2
    sof = {0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf}
    while i < len(data):
        if data[i] != 0xff:
            break
        while i < len(data) and data[i] == 0xff:
            i += 1
        if i >= len(data):
            break
        marker = data[i]
        i += 1
        if marker in (0xd9, 0xda):
            break
        if marker == 0x01 or 0xd0 <= marker <= 0xd7:
            continue
        if i + 2 > len(data):
            break
        length = int.from_bytes(data[i:i+2], "big")
        if length < 2 or i + length > len(data):
            break
        if marker in sof:
            if length < 8:
                break
            height = int.from_bytes(data[i+3:i+5], "big")
            width = int.from_bytes(data[i+5:i+7], "big")
            if not (0 < width <= MAX_IMAGE_SIDE and 0 < height <= MAX_IMAGE_SIDE
                    and width * height <= MAX_IMAGE_PIXELS):
                raise ValueError("JPEG geometry outside pilot budget")
            return width, height
        i += length
    raise ValueError("missing or truncated JPEG frame")


def pin_geometry(pin):
    if pin["file"].endswith(".mp4"):
        if "width" in pin or "height" in pin:
            raise ValueError("unexpected photo geometry on video")
        return None
    w, h = pin.get("width"), pin.get("height")
    if (type(w) is not int or type(h) is not int or not 0 < w <= MAX_IMAGE_SIDE
            or not 0 < h <= MAX_IMAGE_SIDE or w*h > MAX_IMAGE_PIXELS):
        raise ValueError("invalid pinned photo geometry")
    return w, h


def pins_from(html):
    text = html.read_text(encoding="utf-8")
    marker = "const GUIDE_STEP_EXAMPLES="
    if text.count(marker) != 1:
        raise ValueError("ambiguous example table")
    pins, _ = json.JSONDecoder().raw_decode(text.split(marker, 1)[1])
    pages = json.loads(text.split("const PAGES=", 1)[1].split(";\nconst NAV=", 1)[0])
    topics = {p["id"]: p for p in pages}
    if not isinstance(pins, list) or not pins or len(pins) > 40:
        raise ValueError("invalid pilot example count")
    result = {}
    bindings = set()
    for pin in pins:
        file = pin["file"]
        if not re.fullmatch(r"[a-f0-9]{40}\.(jpg|mp4)", file):
            raise ValueError("invalid pilot filename")
        if not re.fullmatch(r"[a-f0-9]{64}", pin["sha256"]):
            raise ValueError("invalid pilot digest")
        geometry = pin_geometry(pin)
        p = topics[pin["topic"]]
        i = pin["step_index"]
        if type(i) is not int or i < 0 or i >= len(p["stepsRu"]) or pin["step_ru"] != p["stepsRu"][i] or pin["step_en"] != p["stepsEn"][i]:
            raise ValueError("stale guide binding")
        key = (pin["topic"], i, file)
        if key in bindings:
            raise ValueError("duplicate step binding")
        bindings.add(key)
        if file in result and (any(result[file][0][k] != pin[k] for k in FIELDS)
                               or pin_geometry(result[file][0]) != geometry):
            raise ValueError("conflicting media provenance")
        result.setdefault(file, []).append(pin)
    return result, topics


def coverage_summary(pins, topics):
    """Count unique bound steps, not files or repeated associations."""
    bound = {(pin["topic"], pin["step_index"]) for rows in pins.values() for pin in rows}
    return {
        "guide_count": len(topics),
        "total_steps": sum(len(p["stepsRu"]) for p in topics.values()),
        "guides_with_examples": len({topic for topic, _ in bound}),
        "steps_with_examples": len(bound),
        "critical_steps": sum(len(p["stepsRu"]) for p in topics.values() if p.get("level") == "critical"),
        "critical_steps_with_examples": sum(topics[topic].get("level") == "critical" for topic, _ in bound),
        "approved_pilot_steps": 0,
    }


def validate_pilot_manifest(payload, pins, topics):
    """Independently verify the manifest semantics, not just its ZIP digest."""
    if not isinstance(payload, dict) or type(payload.get("schema")) is not int or payload["schema"] != 1:
        raise ValueError("invalid pilot manifest schema")
    rows = payload.get("review_only")
    if not isinstance(rows, list) or len(rows) != len(pins):
        raise ValueError("pilot manifest row count mismatch")
    seen = set()
    total_bytes = 0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("invalid pilot row")
        file = row.get("file")
        if not isinstance(file, str) or file not in pins or file in seen:
            raise ValueError("unexpected or duplicate pilot row")
        seen.add(file)
        if any(row.get(k) != pins[file][0][k] for k in FIELDS):
            raise ValueError("pilot manifest provenance mismatch")
        if (row.get("publication") != "debug-review-only" or row.get("clinical_approval") is not False
                or row.get("visual_review") != "pending" or row.get("rights_review") != "pending"):
            raise ValueError("pilot review state changed")
        labels = [{"id": "guide:"+p, "group": "guide", "ru": topics[p]["ru"], "en": topics[p]["en"]}
                  for p in sorted({x["topic"] for x in pins[file]})]
        if row.get("labels") != labels:
            raise ValueError("pilot manifest labels differ from exact bindings")
        size = row.get("bytes")
        if type(size) is not int or not 0 < size <= MAX_BYTES:
            raise ValueError("invalid pilot row size")
        total_bytes += size
    expected = {"photos": sum(f.endswith(".jpg") for f in pins), "videos": sum(f.endswith(".mp4") for f in pins),
                "bytes": total_bytes, "approved": 0, "step_examples": sum(map(len, pins.values())),
                "coverage": coverage_summary(pins, topics)}
    summary = payload.get("summary")
    if not 0 < total_bytes <= MAX_BYTES or summary != expected:
        raise ValueError("incorrect pilot coverage or size summary")
    return expected


def make_pack(source, dest, html=HTML):
    pins, topics = pins_from(html)
    if dest.exists():
        raise ValueError("pilot output must be new; never overwrite source archive")
    selected = {}
    for report in sorted(source.rglob("*report.json")):
        payload = json.loads(report.read_text(encoding="utf-8"))
        for row in payload.get("review_only", []):
            raw = row.get("file", "")
            if not isinstance(raw, str) or not re.fullmatch(r"[a-z0-9-]+\.(jpg|mp4)", raw):
                continue
            file = row.get("original_sha1", "") + Path(raw).suffix
            if file not in pins:
                continue
            if any(row.get(k) != pins[file][0][k] for k in FIELDS):
                raise ValueError("pilot source metadata mismatch " + file)
            path = report.parent / "files" / raw
            if not path.is_file():
                path = report.parent / raw
            validate(row, path)
            if file.endswith(".jpg") and jpeg_geometry(path.read_bytes()) != pin_geometry(pins[file][0]):
                raise ValueError("archived JPEG geometry mismatch " + file)
            if file in selected:
                raise ValueError("ambiguous pilot source " + file)
            selected[file] = (row, path)
    if set(selected) != set(pins):
        raise ValueError("missing exact pilot media: " + ", ".join(sorted(set(pins)-set(selected))))
    size = sum(path.stat().st_size for _, path in selected.values())
    if not 0 < size <= MAX_BYTES:
        raise ValueError("pilot size budget exceeded")
    dest.mkdir(parents=True)
    records = []
    for file, (row, path) in sorted(selected.items()):
        labels = [{"id": "guide:"+p, "group": "guide", "ru": topics[p]["ru"], "en": topics[p]["en"]}
                  for p in sorted({x["topic"] for x in pins[file]})]
        shutil.copyfile(path, dest / file)
        records.append({**row, "file": file, "labels": labels, "publication": "debug-review-only",
                        "clinical_approval": False, "visual_review": "pending", "rights_review": "pending"})
    summary = {"photos": sum(f.endswith(".jpg") for f in pins), "videos": sum(f.endswith(".mp4") for f in pins),
               "bytes": size, "approved": 0, "step_examples": sum(map(len, pins.values())),
               "coverage": coverage_summary(pins, topics)}
    payload = {"schema": 1, "review_only": records, "summary": summary}
    validate_pilot_manifest(payload, pins, topics)
    (dest / "manifest.json").write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return summary


def verify_apk(apk, dest, html=HTML):
    pins, topics = pins_from(html)
    verify_native(apk, html)
    root = "assets/media/review/"
    expected = {root + file: pins[file][0]["sha256"] for file in pins}
    expected[root + "manifest.json"] = digest((dest / "manifest.json").read_bytes())
    if apk.stat().st_size > 20_000_000:
        raise ValueError("pilot APK too large")
    with zipfile.ZipFile(apk) as z:
        names = z.namelist()
        if len(set(names)) != len(names):
            raise ValueError("duplicate APK entries")
        actual = {n for n in names if n.startswith(root) and not n.endswith("/")}
        if actual != set(expected) or any(n.startswith("assets/media/review-previews/") for n in names):
            raise ValueError("unexpected review assets in illustrated pilot")
        for name, sha in expected.items():
            data = z.read(name)
            if digest(data) != sha:
                raise ValueError("pilot APK digest mismatch " + name)
            if name.endswith(".jpg") and jpeg_geometry(data) != pin_geometry(pins[name[len(root):]][0]):
                raise ValueError("packaged JPEG geometry mismatch " + name)
        payload = json.loads(z.read(root + "manifest.json"))
        summary = validate_pilot_manifest(payload, pins, topics)
        for row in payload["review_only"]:
            if z.getinfo(root + row["file"]).file_size != row["bytes"]:
                raise ValueError("pilot APK media size metadata mismatch")
        print(json.dumps(summary["coverage"], ensure_ascii=False, sort_keys=True))
    return len(pins)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=ROOT/"pilot-input")
    p.add_argument("--dest", type=Path, default=DEST)
    p.add_argument("--apk", type=Path)
    a = p.parse_args()
    if a.apk:
        print("PASS exact archived pilot files in APK:", verify_apk(a.apk, a.dest))
    else:
        print(json.dumps(make_pack(a.source, a.dest), ensure_ascii=False))
