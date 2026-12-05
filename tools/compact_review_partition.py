#!/usr/bin/env python3
"""Build a reversible QA-only split of an exact verified review archive."""
import argparse
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from verify_media_preservation import read_inventory, require, PREFIX, MANIFEST
from restore_complete_qa import read_lock, verify_pins
from review_guide_media import hidden_files


def subset_manifest(original, rows):
    return {"schema": 1, "review_only": rows,
            "summary": {"photos": sum(r["file"].endswith(".jpg") for r in rows),
                        "videos": sum(r["file"].endswith(".mp4") for r in rows),
                        "bytes": sum(r["bytes"] for r in rows), "approved": 0},
            "notice": "QA-only exact subset; not clinically approved."}


def partition(apk, expected, hidden, out):
    require(not out.exists() and not out.is_symlink(), "destination must be new")
    require(bool(hidden) and hidden < expected.keys(), "invalid exclusion set")
    require(read_inventory(apk) == expected, "baseline inventory differs")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".puls-split-", dir=out.parent) as temp:
        stage = Path(temp)/"partition"
        stage.mkdir()
        visible = stage/"review"
        visible.mkdir()
        with zipfile.ZipFile(apk) as source:
            original = source.read(MANIFEST)
            payload = json.loads(original)
            kept, removed = [], []
            with zipfile.ZipFile(stage/"excluded-originals.zip", "w", compression=zipfile.ZIP_STORED) as archive:
                archive.writestr("original-manifest.json", original)
                for row in payload["review_only"]:
                    name = row["file"]
                    with source.open(PREFIX+name) as stream:
                        if name in hidden:
                            removed.append(row)
                            with archive.open(PREFIX+name, "w", force_zip64=True) as target:
                                shutil.copyfileobj(stream, target, 1024*1024)
                        else:
                            kept.append(row)
                            with (visible/name).open("xb") as target:
                                shutil.copyfileobj(stream, target, 1024*1024)
                archive.writestr(MANIFEST, json.dumps(subset_manifest(payload, removed), ensure_ascii=False))
            (visible/"manifest.json").write_text(json.dumps(subset_manifest(payload, kept), ensure_ascii=False), encoding="utf-8")
        require(read_inventory(stage/"excluded-originals.zip") == {k:v for k,v in expected.items() if k in hidden}, "excluded archive mismatch")
        require({p.name for p in visible.iterdir()} == (set(expected)-hidden)|{"manifest.json"}, "visible subset mismatch")
        require(not out.exists() and not out.is_symlink(), "destination appeared")
        stage.rename(out)
    return {"original_files": len(expected), "retained_files": len(expected)-len(hidden),
            "excluded_files": len(hidden), "excluded_original_bytes": sum(expected[k]["bytes"] for k in hidden),
            "clinical_approval": False}


def verify_split(apk, excluded, expected, hidden):
    require(bool(hidden) and hidden < expected.keys(), "invalid exclusion set")
    kept = read_inventory(apk)
    removed = read_inventory(excluded)
    require(set(removed) == hidden and set(kept) == set(expected)-hidden, "incorrect exact partition")
    require(not set(kept)&set(removed) and {**kept, **removed} == expected, "original preservation mismatch")
    with zipfile.ZipFile(excluded) as z:
        original = json.loads(z.read("original-manifest.json"))
        by_name = {r["file"]:r for r in original["review_only"]}
        require(len(by_name) == len(original["review_only"]) == len(expected), "original manifest incomplete")
        for path, subset in ((apk, kept), (excluded, removed)):
            with zipfile.ZipFile(path) as a:
                for r in json.loads(a.read(MANIFEST))["review_only"]:
                    require(r == by_name[r["file"]], "full source metadata changed: "+r["file"])
    return {"passed": True, "retained_files":len(kept), "excluded_files":len(removed),
            "excluded_original_bytes":sum(x["bytes"] for x in removed.values()), "compact_apk_bytes":apk.stat().st_size,
            "clinical_approval":False}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["partition","verify"])
    p.add_argument("--apk", type=Path, required=True)
    p.add_argument("--lock", type=Path, required=True)
    p.add_argument("--html", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--excluded", type=Path)
    p.add_argument("--review", type=Path)
    a=p.parse_args()
    expected=read_lock(a.lock)
    hidden=hidden_files(a.html)
    if a.mode=="partition":
        result=partition(a.apk,expected,hidden,a.out)
        print(json.dumps(result))
    else:
        require(a.excluded is not None and a.review is not None,"excluded archive and review root required")
        result=verify_split(a.apk,a.excluded,expected,hidden)
        rows=json.loads((a.review/"manifest.json").read_text(encoding="utf-8"))["review_only"]
        result["inline_bindings"]=verify_pins(rows,a.review,a.html)
        a.out.write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result))
