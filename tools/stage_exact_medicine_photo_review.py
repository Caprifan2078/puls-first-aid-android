#!/usr/bin/env python3
"""Stage exact medicine-photo candidates for human review, never package as approved."""
import argparse
import hashlib
import json
import re
import shutil
import tempfile
import urllib.parse
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
from package_review_media import validate, require
from exact_media_coverage import array, audit
from verify_media_preservation import read_inventory
from collect_exact_medicine_photo_pilot import TARGETS

def stage(pilot, apk, html, out):
    require(not out.exists() and not out.is_symlink(), "output already exists")
    require(pilot.is_dir() and not pilot.is_symlink(), "invalid pilot directory")
    data=json.loads((pilot/"report.json").read_text(encoding="utf-8"))
    rows=data["review_only"]
    require(data["clinical_approval_count"]==0 and data["downloaded"]==len(rows) and 0<len(rows)<=12, "invalid pilot summary")
    targets={ident:title for ident,title,_ in TARGETS}
    catalog={r["id"]:r for r in array(html.read_text(encoding="utf-8"),"MEDICINES")}
    coverage=audit(apk)
    require(not coverage["issues"] and set(catalog)==set(coverage["medicines"]) and len(catalog)==534, "catalog mismatch")
    old=read_inventory(apk)
    hashes={r["sha256"] for r in old.values()}
    names=set(old)
    seen=set()
    validated=[]
    files=set()
    for r in rows:
        require(isinstance(r,dict) and r.get("status")=="downloaded_and_decoded" and r.get("review_ref")=="", "unexpected candidate state")
        name=r.get("file","")
        require(re.fullmatch(r"guide-[a-f0-9]{40}\.jpg",name) is not None, "unsafe pilot filename")
        require(name=="guide-"+r["original_sha1"]+".jpg", "original identity mismatch")
        require(name not in files,"duplicate pilot filename")
        files.add(name)
        matches=r.get("matches")
        require(isinstance(matches,list) and len(matches)==1,"ambiguous medicine association")
        m=matches[0]
        ident=m.get("target","").removeprefix("medicine:")
        require(ident in targets and ident in catalog and m["target"]=="medicine:"+ident and ident not in seen,"unexpected or duplicate medicine")
        seen.add(ident)
        title=targets[ident]
        require(m.get("query")==title and m.get("evidence")=="exact_file_description_pending_visual_review","source association mismatch")
        source_title=urllib.parse.unquote(r["source"].split("/wiki/File:",1)[1]).replace("_"," ")
        require(source_title==title,"exact source title mismatch")
        source=pilot/name
        validate(r,source)
        with Image.open(source) as image:
            require(image.format=="JPEG" and 0<min(image.size)<=max(image.size)<=1280,"invalid JPEG geometry")
            image.load()
        packed=r["original_sha1"]+".jpg"
        require(packed not in names and r["sha256"] not in hashes,"duplicate archive asset")
        names.add(packed);hashes.add(r["sha256"])
        prior=coverage["medicines"][ident]
        require(not prior["local_photo"] and prior["candidate_photos"]==0,"medicine already has photos")
        med=catalog[ident]
        record={**r,"file":packed,"labels":[{"id":"medicine:"+ident,"group":"medicine","ru":med["ru"],"en":med["en"]}],"publication":"debug-review-only"}
        validated.append((ident,source,record))
    require({p.name for p in pilot.iterdir()}==files|{"report.json"},"unexpected pilot files")
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".puls-photo-review-",dir=out.parent) as temp:
        dest=Path(temp)/"review";dest.mkdir()
        (dest/"files").mkdir()
        canvas=Image.new("RGB",(960,320*((len(validated)+2)//3)), "white")
        draw=ImageDraw.Draw(canvas)
        decisions=[]
        for i,(ident,source,row) in enumerate(sorted(validated)):
            target=dest/"files"/row["file"]
            shutil.copyfile(source,target)
            require(hashlib.sha256(target.read_bytes()).hexdigest()==row["sha256"],"staged checksum mismatch")
            with Image.open(target) as im:
                preview=ImageOps.contain(im.convert("RGB"),(300,260))
                x=(i%3)*320;y=(i//3)*320
                canvas.paste(preview,(x+(320-preview.width)//2,y+(260-preview.height)//2))
            draw.text((x+10,y+270),ident,fill="black")
            draw.text((x+10,y+288),"PENDING REVIEW",fill="black")
            decisions.append({"medicine":ident,"file":row["file"],"sha256":row["sha256"],"source":row["source"],"author":row["author"],"license":row["license"],"license_url":row["license_url"],"decision":"pending","visual_review_ref":"","rights_review_ref":"","medical_review_ref":""})
        canvas.save(dest/"contact-sheet.jpg","JPEG",quality=90)
        result={"schema":1,"notice":"Unreviewed packaging examples; not for drug identification, dosing or treatment decisions.","candidate_count":len(validated),"clinical_approval_count":0,"review_only":[r for _,_,r in validated],"decisions":decisions}
        (dest/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        require(not out.exists() and not out.is_symlink(),"output appeared")
        dest.rename(out)
    print(json.dumps({"candidate_count":len(validated),"new_medicine_targets":len(seen),"bytes":sum(r["bytes"] for _,_,r in validated),"clinical_approval_count":0}))
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("pilot","apk","html","out"):p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    stage(a.pilot,a.apk,a.html,a.out)
