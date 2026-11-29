#!/usr/bin/env python3
"""Verify exact continuity of packaged offline review media between two QA APKs."""
import argparse, hashlib, json, re, zipfile
from pathlib import Path

PREFIX="assets/media/review/"
MANIFEST=PREFIX+"manifest.json"

def require(ok,message):
    if not ok:raise ValueError(message)

def read_inventory(apk):
    with zipfile.ZipFile(apk) as z:
        names=z.namelist()
        require(len(names)==len(set(names)),"duplicate APK entries")
        data=json.loads(z.read(MANIFEST))
        require(data.get("schema")==1 and isinstance(data.get("review_only"),list),"invalid manifest")
        records={}
        for row in data["review_only"]:
            file=row["file"]
            require(re.fullmatch(r"[a-f0-9]{40}\.(jpg|mp4)",file) and file.split(".")[0]==row["original_sha1"],"unsafe filename")
            require(file not in records,"duplicate candidate")
            require(row["clinical_approval"] is False and row["rights_review"]=="pending" and row["visual_review"]=="pending","review isolation changed")
            info=z.getinfo(PREFIX+file)
            require(info.file_size==row["bytes"],"size mismatch: "+file)
            with z.open(info) as stream:
                sha=hashlib.file_digest(stream,"sha256").hexdigest()
            require(sha==row["sha256"],"digest mismatch: "+file)
            records[file]={"sha256":sha,"bytes":info.file_size,"labels":sorted({x["id"] for x in row.get("labels",[])}),"source":row["source"],"author":row["author"],"license":row["license"],"license_url":row["license_url"]}
        require({n for n in names if n.startswith(PREFIX) and not n.endswith("/")}=={MANIFEST}|{PREFIX+f for f in records},"unregistered review files")
        summary=data["summary"]
        require(summary["photos"]==sum(f.endswith(".jpg") for f in records) and summary["videos"]==sum(f.endswith(".mp4") for f in records) and summary["approved"]==0,"summary mismatch")
        return records

def compare(old,new):
    missing=sorted(set(old)-set(new));added=sorted(set(new)-set(old))
    changed=[];lost_links=[];metadata_changed=[]
    for name in sorted(set(old)&set(new)):
        a,b=old[name],new[name]
        if (a["sha256"],a["bytes"])!=(b["sha256"],b["bytes"]):changed.append(name)
        links=sorted(set(a["labels"])-set(b["labels"]))
        if links:lost_links.append({"file":name,"labels":links})
        if any(a[k]!=b[k] for k in ("source","author","license","license_url")):metadata_changed.append(name)
    return {"baseline_files":len(old),"current_files":len(new),"baseline_photos":sum(n.endswith(".jpg") for n in old),"baseline_videos":sum(n.endswith(".mp4") for n in old),"current_photos":sum(n.endswith(".jpg") for n in new),"current_videos":sum(n.endswith(".mp4") for n in new),"unchanged":len(set(old)&set(new))-len(changed),"missing":missing,"changed":changed,"lost_links":lost_links,"metadata_changed":metadata_changed,"added":added,"passed":not(missing or changed or lost_links or metadata_changed)}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--baseline",type=Path,required=True);p.add_argument("--current",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--snapshot",type=Path,required=True);a=p.parse_args()
    old=read_inventory(a.baseline);new=read_inventory(a.current);result=compare(old,new)
    a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    a.snapshot.write_text(json.dumps({"schema":1,"review_only":True,"files":new},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False))
    require(result["passed"],"media preservation regression")
