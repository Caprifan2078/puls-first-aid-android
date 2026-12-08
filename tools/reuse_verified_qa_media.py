#!/usr/bin/env python3
"""Rebuild UI-only QA changes using exact media from an already tested APK."""
import argparse
import hashlib
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from audit_media_rights import require
from restore_complete_qa import restore_main, verify_pins
from restore_review_media import restore
from verify_media_preservation import read_inventory
from verify_native_assets import canonical_assets, verify as verify_native
from exact_media_coverage import array, audit
from generate_review_previews import verify as verify_previews

ROOT=Path(__file__).resolve().parents[1]
MAIN=ROOT/"app/src/main/assets"
DEBUG=ROOT/"app/src/debug/assets/media"
PREVIEW="assets/media/review-previews/"
MANIFEST=PREVIEW+"manifest.json"

def reuse_previews(apk, review, destination):
    require(not destination.exists() and not destination.is_symlink(),"preview destination must be new")
    production=MAIN.resolve()
    target=destination.resolve()
    require(target!=production and production not in target.parents,"never restore pending previews into production assets")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".puls-preview-reuse-",dir=destination.parent) as temp:
        stage=Path(temp)/"previews";stage.mkdir()
        with zipfile.ZipFile(apk) as z:
            require(len(z.namelist())==len(set(z.namelist())),"duplicate APK entries")
            require(z.getinfo(MANIFEST).file_size<=8_000_000,"oversized preview manifest")
            raw=z.read(MANIFEST);data=json.loads(raw)
            require(data.get("schema")==1 and isinstance(data.get("items"),list),"invalid preview inventory")
            require(0<len(data["items"])<=1900,"invalid preview count")
            names=set()
            for row in data["items"]:
                name=row["file"]
                require(re.fullmatch(r"[a-f0-9]{40}\.jpg",name) is not None and name not in names,"unsafe or duplicate preview")
                names.add(name)
                size=row["bytes"]
                require(type(size) is int and 0<size<=2_000_000 and z.getinfo(PREVIEW+name).file_size==size,"invalid preview length")
                with z.open(PREVIEW+name) as stream,(stage/name).open("xb") as target:
                    shutil.copyfileobj(stream,target,1024*1024)
            require({n for n in z.namelist() if n.startswith(PREVIEW) and not n.endswith("/")}=={MANIFEST}|{PREVIEW+n for n in names},"unregistered preview entries")
            (stage/"manifest.json").write_bytes(raw)
        checked=verify_previews(review,stage)
        require(not destination.exists() and not destination.is_symlink(),"preview destination appeared")
        stage.rename(destination)
    return {"previews":len(checked)-1,"preview_bytes":sum(row["bytes"] for row in data["items"]),"reencoded":0}

def prepare(apk,main=MAIN,debug=DEBUG):
    old=read_inventory(apk)
    require(len(old)==1224,"unexpected QA baseline")
    with zipfile.ZipFile(apk) as z:
        before=z.read("assets/index.html").decode("utf-8")
        after=(main/"index.html").read_text(encoding="utf-8")
        require(canonical_assets(before)==canonical_assets(after) and array(before,"MEDICINES")==array(after,"MEDICINES"),"canonical corpus changed")
        restore_main(z,main)
    report=restore(apk,debug/"review")
    rows=json.loads((debug/"review/manifest.json").read_text(encoding="utf-8"))["review_only"]
    report["inline_bindings"]=verify_pins(rows,debug/"review",main/"index.html")
    report.update(reuse_previews(apk,debug/"review",debug/"review-previews"))
    return report

def media_digests(apk):
    with zipfile.ZipFile(apk) as z:
        require(len(z.namelist())==len(set(z.namelist())),"duplicate APK entries")
        found={}
        for name in z.namelist():
            if name.startswith("assets/media/") and not name.endswith("/"):
                with z.open(name) as stream:
                    digest=hashlib.file_digest(stream,"sha256").hexdigest()
                found[name]=(z.getinfo(name).file_size,digest)
        return found

# An explicit QA-only transition, reviewed against the sampled candidate video.
# The original and all labels, hashes, attribution and rights remain in the archive.
REVIEWED_HIDES = {
    "05ef0efb41752dc7065b7b7d9962c46e0fac88c1.mp4": {
        "label": "guide:dka",
        "sha256": "c2640ff171db7badb58a9289dcecd238b521a38274ac24c4a8f1d903d9457fdc",
        "reason": "unrelated cinematic footage; no clinical approval",
    },
    "9fee00e06b91c279a8ec641b59524869181d471c.mp4": {
        "label": "guide:traffic-collision",
        "sha256": "62982f917c248147b53137b390b5a48ecc17b172e081432454238d599748299a",
        "reason": "street surveillance footage; sampled frames show no first-aid demonstration",
    },
}

def verify_coverage(baseline, apk, inventory, allowed_hidden=()):
    allowed = set(allowed_hidden)
    require(allowed <= REVIEWED_HIDES.keys(), "unknown reviewed hide")
    before = audit(baseline)
    after = audit(apk)
    require(not before["issues"] and not after["issues"], "exact coverage audit issues")
    old_hidden = set(before["hidden_files"])
    new_hidden = set(after["hidden_files"])
    added = new_hidden - old_hidden
    require(not (old_hidden - new_hidden) and added <= allowed,
            "unexpected hidden-file change")
    changes = []
    for name in sorted(added):
        policy = REVIEWED_HIDES[name]
        require(name in inventory and policy["label"] in inventory[name]["labels"]
                and inventory[name].get("sha256") == policy["sha256"],
                "reviewed hide is not bound to the verified original")
        changes.append({"file": name, **policy})
    # Recompute the baseline with ONLY the explicitly reviewed visibility change.
    # A full report comparison still rejects every other loss or approval change.
    expected = audit(baseline, additional_hidden=added) if added else before
    require(not expected["issues"] and expected == after, "exact coverage changed")
    return after, changes, before["summary"]

def verify(baseline,apk,html=MAIN/"index.html", *, allowed_hidden=()):
    old=read_inventory(baseline)
    require(len(old)==1224 and read_inventory(apk)==old,"review inventory changed")
    old_media=media_digests(baseline);new_media=media_digests(apk)
    require(old_media==new_media,"packaged media or metadata changed: "+str(sorted(k for k in set(old_media)|set(new_media) if old_media.get(k)!=new_media.get(k))[:10]))
    verify_native(apk,html)
    b,changes,before_summary=verify_coverage(baseline,apk,old,allowed_hidden)
    return {"passed":True,"review_originals":len(old),"media_entries_unchanged":len(old_media),"media_bytes":sum(x[0] for x in old_media.values()),"coverage":b["summary"],"baseline_coverage":before_summary,"reviewed_visibility_changes":changes,"apk_bytes":apk.stat().st_size,"clinical_approval_count":0}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["prepare","verify"])
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--apk",type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--allow-reviewed-hide",action="append",choices=sorted(REVIEWED_HIDES),default=[],help="Permit only this independently reviewed visibility transition; never changes media bytes")
    a=p.parse_args()
    require(not a.out.exists(),"report destination exists")
    if a.mode=="prepare":
        require(not a.allow_reviewed_hide,"reviewed hide applies only to verification")
        result=prepare(a.baseline)
    else:
        require(a.apk is not None,"compiled APK required")
        result=verify(a.baseline,a.apk,allowed_hidden=a.allow_reviewed_hide)
    a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(result,ensure_ascii=False))
