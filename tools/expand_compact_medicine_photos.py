#!/usr/bin/env python3
"""Append verified pending candidates to an isolated compact debug review archive."""
import argparse
import hashlib
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from package_review_media import validate, verify as verify_directory, require
from restore_complete_qa import restore_main, verify_pins
from restore_review_media import restore
from verify_media_preservation import read_inventory, MANIFEST
from exact_media_coverage import array, audit
from verify_native_assets import canonical_assets, verify as verify_native
from compact_review_partition import subset_manifest
from review_guide_media import hidden_files
from collect_exact_medicine_photo_pilot import TARGETS

ROOT=Path(__file__).resolve().parents[1]
MAIN=ROOT/"app/src/main/assets"
DEBUG=ROOT/"app/src/debug/assets/media/review"

def validated_additions(dossier, baseline, html):
    data=json.loads((dossier/"report.json").read_text(encoding="utf-8"))
    rows=data["review_only"]
    require(data["schema"]==1 and data["clinical_approval_count"]==0 and data["candidate_count"]==len(rows)==9, "expected nine pending candidates")
    require(len(data["decisions"])==9, "missing decision records")
    decisions={r["file"]:r for r in data["decisions"]}
    require(len(decisions)==9,"duplicate decision record")
    known={r["id"]:r for r in array(html.read_text(encoding="utf-8"),"MEDICINES")}
    targets={ident:title for ident,title,_ in TARGETS}
    coverage=audit(baseline)
    require(not coverage["issues"] and len(known)==534 and set(known)==set(coverage["medicines"]), "catalog mismatch")
    old=read_inventory(baseline)
    require(len(old)==1215, "unexpected compact baseline")
    names=set(old); hashes={r["sha256"] for r in old.values()}; seen=set()
    for r in rows:
        name=r["file"]
        require(re.fullmatch(r"[a-f0-9]{40}\.jpg",name) is not None and name==r["original_sha1"]+".jpg", "invalid original identity")
        require(name not in names and name not in hidden_files(html) and r["sha256"] not in hashes,"duplicate or hidden asset")
        names.add(name);hashes.add(r["sha256"])
        require(r.get("publication")=="debug-review-only" and r.get("review_ref")=="" and r.get("status")=="downloaded_and_decoded","invalid review state")
        require(len(r["labels"])==1 and len(r["matches"])==1, "ambiguous medicine association")
        label=r["labels"][0]; m=r["matches"][0]
        ident=label["id"].removeprefix("medicine:")
        require(ident in known and ident in targets and ident not in seen, "unexpected medicine")
        seen.add(ident)
        med=known[ident]
        require(label=={"id":"medicine:"+ident,"group":"medicine","ru":med["ru"],"en":med["en"]},"label mismatch")
        require(m=={"target":"medicine:"+ident,"evidence":"exact_file_description_pending_visual_review","query":targets[ident]},"source match mismatch")
        d=decisions[name]
        require(d["medicine"]==ident and d["decision"]=="pending" and all(d[k]=="" for k in ("visual_review_ref","rights_review_ref","medical_review_ref")),"decision not pending")
        require(all(d[k]==r[k] for k in ("sha256","source","author","license","license_url")), "decision provenance mismatch")
        prior=coverage["medicines"][ident]
        require(not prior["local_photo"] and prior["candidate_photos"]==0,"not a new photo target")
        validate(r,dossier/"files"/name)
    require(set(decisions)=={r["file"] for r in rows}, "unexpected decision")
    require({p.name for p in (dossier/"files").iterdir()}=={r["file"] for r in rows},"unexpected candidate files")
    return rows,seen

def prepare(baseline,dossier,main=MAIN,debug=DEBUG):
    html=main/"index.html"
    rows,_=validated_additions(dossier,baseline,html)
    with zipfile.ZipFile(baseline) as z:
        old_html=z.read("assets/index.html").decode()
        new_html=html.read_text(encoding="utf-8")
        require(canonical_assets(old_html)==canonical_assets(new_html) and array(old_html,"MEDICINES")==array(new_html,"MEDICINES"),"canonical corpus changed")
        restore_main(z,main)
    require(not debug.exists() and not debug.is_symlink(),"debug destination must be new")
    debug.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".puls-photo-expand-",dir=debug.parent) as temp:
        staging=Path(temp)/"review"
        restore(baseline,staging)
        payload=json.loads((staging/"manifest.json").read_text(encoding="utf-8"))
        original=payload["review_only"]
        for r in rows:
            shutil.copyfile(dossier/"files"/r["file"],staging/r["file"])
        (staging/"manifest.json").write_text(json.dumps(subset_manifest(payload,original+rows),ensure_ascii=False),encoding="utf-8")
        verify_directory(staging)
        pins=verify_pins(original+rows,staging,html)
        require(not debug.exists() and not debug.is_symlink(),"destination appeared")
        staging.rename(debug)
    return {"baseline":len(original),"added":len(rows),"current":len(original)+len(rows),"inline_bindings":pins,"clinical_approval_count":0}

def verify(baseline,apk,dossier,html):
    rows,ids=validated_additions(dossier,baseline,html)
    old=read_inventory(baseline); new=read_inventory(apk)
    require(set(new)==set(old)|{r["file"] for r in rows} and all(new[k]==v for k,v in old.items()),"baseline inventory changed")
    with zipfile.ZipFile(baseline) as a, zipfile.ZipFile(apk) as b:
        before=json.loads(a.read(MANIFEST))["review_only"]
        after=json.loads(b.read(MANIFEST))["review_only"]
        require(after==before+rows,"full record preservation failed")
        for r in rows:
            require(hashlib.sha256(b.read("assets/media/review/"+r["file"])).hexdigest()==r["sha256"],"addition checksum mismatch")
        primary=lambda z:{n for n in z.namelist() if n.startswith(("assets/media/medicines/","assets/media/kits/","assets/media/firstaid/")) and not n.endswith("/")}
        require(primary(a)==primary(b) and all(a.read(n)==b.read(n) for n in primary(a)),"primary media changed")
    verify_native(apk,html)
    a=audit(baseline);b=audit(apk)
    require(not b["issues"] and a["guides"]==b["guides"],"guide coverage changed")
    for ident,row in a["medicines"].items():
        expected={**row,"candidate_photos":row["candidate_photos"]+int(ident in ids)}
        require(b["medicines"][ident]==expected,"unexpected medicine coverage change: "+ident)
    require(b["summary"]["medicines_with_candidate_photo"]==a["summary"]["medicines_with_candidate_photo"]+9,"coverage did not grow by nine")
    return {"passed":True,"baseline_files":len(old),"retained_files":len(old),"added_files":9,"current_files":len(new),"new_medicine_targets":sorted(ids),"coverage":b["summary"],"apk_bytes":apk.stat().st_size,"clinical_approval_count":0}

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=["prepare","verify"])
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--dossier",type=Path,required=True)
    p.add_argument("--apk",type=Path)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    require(not a.out.exists(),"report destination exists")
    if a.mode=="prepare": result=prepare(a.baseline,a.dossier)
    else:
        require(a.apk is not None,"compiled APK required")
        result=verify(a.baseline,a.apk,a.dossier,MAIN/"index.html")
    a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    print(json.dumps(result,ensure_ascii=False))
