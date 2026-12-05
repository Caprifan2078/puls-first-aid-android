#!/usr/bin/env python3
"""Independent end-to-end verification of compact QA artifacts against original APK."""
import argparse
import hashlib
import json
import zipfile
from pathlib import Path
from verify_media_preservation import read_inventory, PREFIX, MANIFEST, require
from recover_compact_review import recover
from restore_complete_qa import read_lock
from review_guide_media import hidden_files
from exact_media_coverage import audit

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def verify(baseline, compact, excluded, lock, html, out):
    require(not out.exists(), "output already exists")
    expected=read_lock(lock)
    hidden=hidden_files(html)
    require(read_inventory(baseline)==expected, "independent baseline mismatch")
    with zipfile.ZipFile(baseline) as z, zipfile.ZipFile(compact) as c:
        original=z.read(MANIFEST)
        for name in ("assets/fallback-guides.json","assets/fallback-search-phrases.json"):
            require(z.read(name)==c.read(name), "canonical data changed: "+name)
        require(c.read("assets/index.html")==html.read_bytes(), "compact APK source mismatch")
    source_hashes={k:sha(p) for k,p in (("baseline",baseline),("compact",compact),("excluded",excluded))}
    out.mkdir()
    recovered=out/"recovered"
    report=recover(compact,excluded,expected,hidden,recovered,hashlib.sha256(original).hexdigest())
    require((recovered/"manifest.json").read_bytes()==original,"manifest mismatch")
    # Independent byte comparison of each file, without keeping all media in RAM.
    with zipfile.ZipFile(baseline) as z:
        for name in expected:
            with z.open(PREFIX+name) as a,(recovered/name).open("rb") as b:
                while True:
                    x,y=a.read(1024*1024),b.read(1024*1024)
                    require(x==y,"roundtrip bytes differ: "+name)
                    if not x:break
    for key,path in (("baseline",baseline),("compact",compact),("excluded",excluded)):
        require(sha(path)==source_hashes[key],"input modified: "+key)
    coverage=audit(compact)
    require(not coverage["issues"], "compact coverage audit issues")
    result={**report,"verified_exact_files":len(expected),"input_sha256":source_hashes,
            "original_apk_bytes":baseline.stat().st_size,"compact_apk_bytes":compact.stat().st_size,
            "excluded_zip_bytes":excluded.stat().st_size,"coverage":coverage["summary"],
            "notice":"QA-only; no medical, visual or rights approval implied."}
    (out/"report.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("baseline","compact","excluded","lock","html","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    verify(a.baseline,a.compact,a.excluded,a.lock,a.html,a.out)
