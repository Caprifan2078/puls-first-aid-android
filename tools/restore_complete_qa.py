#!/usr/bin/env python3
"""Restore a previously tested complete QA APK without redownloading media from the web."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile

from audit_media_rights import audit, validate_record, require
from package_guide_example_pilot import pins_from, pin_geometry, jpeg_geometry, FIELDS
from restore_review_media import restore
from verify_media_preservation import read_inventory, compare
from verify_native_assets import canonical_assets, verify as verify_native

ROOT = Path(__file__).resolve().parents[1]
MAIN = ROOT / "app/src/main/assets"
DEBUG = ROOT / "app/src/debug/assets/media"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read_lock(lock):
    raw = json.loads(lock.read_text(encoding="utf-8"))
    require(raw.get("schema") == 1 and raw.get("review_only") is True, "invalid baseline inventory")
    records = raw["files"]
    require(len(records) == 1242 and sum(n.endswith(".jpg") for n in records) == 1018
            and sum(n.endswith(".mp4") for n in records) == 224, "incomplete baseline inventory")
    return records


def verify_pins(rows, review, html):
    pins, _ = pins_from(html)
    by_name = {r["file"]: r for r in rows}
    for file, entries in pins.items():
        pin = entries[0]
        row = by_name.get(file)
        require(row is not None and all(row.get(k) == pin[k] for k in FIELDS),
                "missing or changed inline original: " + file)
        if file.endswith(".jpg"):
            require(jpeg_geometry((review / file).read_bytes()) == pin_geometry(pin),
                    "inline geometry changed: " + file)
    return sum(map(len, pins.values()))


def restore_main(z, main):
    # Only manifest-registered primary media; never extract executable or unrelated ZIP entries.
    for category in ("medicines", "kits", "firstaid"):
        prefix = "assets/media/" + category + "/"
        manifest = prefix + "manifest.json"
        if manifest not in z.namelist():
            continue
        data = z.read(manifest)
        rows = json.loads(data)
        require(isinstance(rows, list), "invalid primary media manifest")
        folder = main / "media" / category
        folder.mkdir(parents=True, exist_ok=True)
        names = set()
        for row in rows:
            name = validate_record(row, category, "qa")
            require(re.fullmatch(r"[a-z0-9-]+\.(jpg|mp4)", name) and name not in names,
                    "invalid primary media filename")
            names.add(name)
            content = z.read(prefix + name)
            require(digest(content) == row["sha256"] and len(content) == row["bytes"],
                    "primary media hash mismatch: " + name)
            dest = folder / name
            require(not dest.exists() or dest.read_bytes() == content, "existing media differs: " + name)
            dest.write_bytes(content)
        dest = folder / "manifest.json"
        # Empty tracked manifests are placeholders in the compact source checkout.
        if dest.exists():
            existing = json.loads(dest.read_bytes())
            require(existing == [] or existing == rows, "existing primary manifest differs")
        dest.write_bytes(data)
        require({n for n in z.namelist() if n.startswith(prefix) and not n.endswith("/")}
                == {manifest} | {prefix + n for n in names}, "unregistered primary files")


def restore_full(apk, lock, main=MAIN, debug=DEBUG):
    old = read_lock(lock)
    require(read_inventory(apk) == old, "baseline APK differs from recorded inventory")
    with zipfile.ZipFile(apk) as z:
        old_html = z.read("assets/index.html").decode("utf-8")
        new_html = (main / "index.html").read_text(encoding="utf-8")
        require(canonical_assets(old_html) == canonical_assets(new_html), "guide or search corpus changed")
        medicine = lambda html: json.JSONDecoder().raw_decode(html.split("const MEDICINES=", 1)[1])[0]
        require(medicine(old_html) == medicine(new_html), "medicine database changed")
        restore_main(z, main)
    report = restore(apk, debug / "review")
    rows = json.loads((debug / "review/manifest.json").read_text(encoding="utf-8"))["review_only"]
    report["inline_bindings"] = verify_pins(rows, debug / "review", main / "index.html")
    report["primary_media"] = len(audit(main, "qa"))
    require(report["restored"] == 1242, "restore count mismatch")
    return report


def verify_full(apk, lock, main=MAIN, debug=DEBUG):
    old = read_lock(lock)
    new = read_inventory(apk)
    report = compare(old, new)
    require(report["passed"] and old == new, "original archive changed")
    verify_native(apk, main / "index.html")
    with zipfile.ZipFile(apk) as z:
        rows = json.loads(z.read("assets/media/review/manifest.json"))["review_only"]
        report["inline_bindings"] = verify_pins(rows, debug / "review", main / "index.html")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["restore", "verify"])
    p.add_argument("--apk", required=True, type=Path)
    p.add_argument("--lock", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    result = (restore_full if a.mode == "restore" else verify_full)(a.apk, a.lock)
    a.out.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False))
