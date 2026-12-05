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

def verify(baseline,apk,html=MAIN/"index.html"):
    old=read_inventory(baseline)
    require(len(old)==1224 and read_inventory(apk)==old,"review inventory changed")
    old_media=media_digests(baseline);new_media=media_digests(apk)
    require(old_media==new_media,"packaged media or metadata changed: "+str(sorted(k for k in set(old_media)|set(new_media) if old_media.get(k)!=new_media.get(k))[:10]))
    verify_native(apk,html)
    a=audit(baseline);b=audit(apk)
    require(not a["issues"] and not b["issues"] and a==b,"exact coverage changed")
    return {"passed":True,"review_originals":len(old),"media_entries_unchanged":len(old_media),"media_bytes":sum(x[0] for x in old_media.values()),"coverage":b["summary"],"apk_bytes":apk.stat().st_size,"clinical_approval_count":0}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["prepare","verify"])
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--apk",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    require(not a.out.exists(),"report destination exists")
    if a.mode=="prepare": result=prepare(a.baseline)
    else:
        require(a.apk is not None,"compiled APK required")
        result=verify(a.baseline,a.apk)
    a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(result,ensure_ascii=False))
