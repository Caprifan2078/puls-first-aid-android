#!/usr/bin/env python3
"""Recover the complete review directory from compact QA APK + excluded ZIP."""
import argparse
import hashlib
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from verify_media_preservation import PREFIX, MANIFEST, require
from compact_review_partition import verify_split
from restore_complete_qa import read_lock
from review_guide_media import hidden_files


def recover(compact, excluded, expected, hidden, destination, manifest_sha256):
    require(not destination.exists() and not destination.is_symlink(),
            "recovery destination must be new")
    require(isinstance(manifest_sha256, str) and re.fullmatch(r"[a-f0-9]{64}", manifest_sha256),
            "trusted original manifest SHA-256 required")
    with zipfile.ZipFile(excluded) as source:
        require(hashlib.sha256(source.read("original-manifest.json")).hexdigest() == manifest_sha256,
                "original manifest differs from trusted digest")
    proof = verify_split(compact, excluded, expected, hidden)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".puls-rejoin-", dir=destination.parent) as temp:
        staging = Path(temp)/"review"
        staging.mkdir()
        with zipfile.ZipFile(compact) as kept, zipfile.ZipFile(excluded) as removed:
            original = removed.read("original-manifest.json")
            require(hashlib.sha256(original).hexdigest() == manifest_sha256, "original manifest changed during recovery")
            payload = json.loads(original)
            require(payload.get("schema") == 1, "invalid original manifest schema")
            rows = payload["review_only"]
            require({r["file"] for r in rows} == set(expected), "original manifest inventory mismatch")
            summary = payload["summary"]
            require(summary["photos"] == sum(n.endswith(".jpg") for n in expected)
                    and summary["videos"] == sum(n.endswith(".mp4") for n in expected)
                    and summary["approved"] == 0, "original manifest summary mismatch")
            for name, metadata in expected.items():
                source = removed if name in hidden else kept
                target = staging/name
                with source.open(PREFIX+name) as stream, target.open("xb") as output:
                    shutil.copyfileobj(stream, output, 1024*1024)
                with target.open("rb") as stream:
                    digest = hashlib.file_digest(stream, "sha256").hexdigest()
                require(digest == metadata["sha256"] and target.stat().st_size == metadata["bytes"],
                        "recovered file differs: "+name)
            (staging/"manifest.json").write_bytes(original)
        require({p.name for p in staging.iterdir()} == set(expected)|{"manifest.json"}, "unexpected recovery files")
        require(not destination.exists() and not destination.is_symlink(), "destination appeared during recovery")
        staging.rename(destination)
    return {"passed":True, "recovered_files":len(expected),
            "recovered_bytes":sum(r["bytes"] for r in expected.values()),
            "manifest_sha256":hashlib.sha256(original).hexdigest(),
            "compact_apk_bytes":proof["compact_apk_bytes"], "clinical_approval":False}


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--compact", type=Path, required=True)
    p.add_argument("--excluded", type=Path, required=True)
    p.add_argument("--lock", type=Path, required=True)
    p.add_argument("--html", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--manifest-sha256", required=True, help="Trusted digest from independently preserved original manifest")
    a=p.parse_args()
    print(json.dumps(recover(a.compact,a.excluded,read_lock(a.lock),hidden_files(a.html),a.out,a.manifest_sha256)))
