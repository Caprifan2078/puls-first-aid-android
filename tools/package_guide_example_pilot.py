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


def digest(data):
    return hashlib.sha256(data).hexdigest()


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
        p = topics[pin["topic"]]
        i = pin["step_index"]
        if type(i) is not int or i < 0 or i >= len(p["stepsRu"]) or pin["step_ru"] != p["stepsRu"][i] or pin["step_en"] != p["stepsEn"][i]:
            raise ValueError("stale guide binding")
        key = (pin["topic"], i, file)
        if key in bindings:
            raise ValueError("duplicate step binding")
        bindings.add(key)
        if file in result and any(result[file][0][k] != pin[k] for k in FIELDS):
            raise ValueError("conflicting media provenance")
        result.setdefault(file, []).append(pin)
    return result, topics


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
               "bytes": size, "approved": 0, "step_examples": sum(map(len, pins.values()))}
    (dest / "manifest.json").write_text(json.dumps({"schema": 1, "review_only": records, "summary": summary}, ensure_ascii=False), encoding="utf-8")
    return summary


def verify_apk(apk, dest, html=HTML):
    pins, _ = pins_from(html)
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
            if digest(z.read(name)) != sha:
                raise ValueError("pilot APK digest mismatch " + name)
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
