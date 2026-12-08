#!/usr/bin/env python3
"""Exact per-guide, step and medicine inventory from an APK; never approves assets."""
import argparse, csv, hashlib, json, re, zipfile
from pathlib import Path
from review_guide_media import quarantine_map, excluded_association, hidden_files

def array(html, name):
    m=re.search(r"const "+name+r"\s*=\s*", html)
    if not m: raise ValueError("missing "+name)
    return json.JSONDecoder().raw_decode(html[m.end():])[0]

AID_LICENSES={"https://creativecommons.org/"+x for x in ("publicdomain/zero/1.0/","publicdomain/mark/1.0/","licenses/by-sa/4.0/","licenses/by-sa/3.0/","licenses/by-sa/3.0/fr/","licenses/by/2.0/","licenses/by/3.0/","licenses/by/4.0/")}

def valid_aid_metadata(r):
    return (
        isinstance(r,dict) and r.get("clinical_approval") is True
        and r.get("rights_review")=="approved" and r.get("visual_review")=="approved"
        and all(isinstance(r.get(k),str) and r[k].strip() for k in ("review_ref","author","license","ru","en"))
        and isinstance(r.get("file"),str) and re.fullmatch(r"[a-z0-9-]+\.(jpg|mp4)",r["file"])
        and isinstance(r.get("sha256"),str) and re.fullmatch(r"[a-f0-9]{64}",r["sha256"])
        and isinstance(r.get("license_url"),str) and r["license_url"] in AID_LICENSES
        and isinstance(r.get("source"),str) and r["source"].startswith("https://commons.wikimedia.org/wiki/File:")
    )

def valid_review_candidate(r):
    return (
        isinstance(r,dict)
        and isinstance(r.get("file"),str) and re.fullmatch(r"[a-f0-9]{40}\.(jpg|mp4)",r["file"])
        and r.get("clinical_approval") is False and r.get("rights_review")=="pending" and r.get("visual_review")=="pending"
        and all(isinstance(r.get(k),str) for k in ("author","license","source"))
        and r["source"].startswith("https://commons.wikimedia.org/wiki/File:")
    )

def review_queue(report):
    """Missing assets only. Topic candidates are not step evidence or approvals."""
    rows=[]
    for ident,g in report["guides"].items():
        for field,kind in (("photos","photo"),("videos","video")):
            candidates=g["candidate_"+field]
            if not g[field]:
                rows.append({"priority":g["level"],"guide_id":ident,"guide":g["name"],"scope":"guide","step":"","step_text":"","format":kind,"topic_candidates":candidates})
            for step in g["steps"]:
                if not step[field]:
                    rows.append({"priority":g["level"],"guide_id":ident,"guide":g["name"],"scope":"step","step":step["index"]+1,"step_text":step["text"],"format":kind,"topic_candidates":candidates})
    for ident,m in report["medicines"].items():
        if not m["approved_photo"]:
            rows.append({"priority":"medicine","guide_id":ident,"guide":m["name"],"scope":"medicine","step":"","step_text":"","format":"photo","topic_candidates":m["candidate_photos"]})
    priority={"critical":0,"urgent":1,"common":2,"medicine":3}
    return sorted(rows,key=lambda r:(priority.get(r["priority"],3),r["scope"]!="guide",r["topic_candidates"]==0,r["guide_id"],r["step"] or 0,r["format"]))

def write_review_queue(report,path):
    fields=("priority","guide_id","guide","scope","step","step_text","format","topic_candidates")
    with path.open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=fields,delimiter="\t")
        writer.writeheader()
        for row in review_queue(report):
            # Prevent spreadsheet formula interpretation in text fields.
            writer.writerow({k:("'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v) for k,v in row.items()})

def audit(apk, *, additional_hidden=()):
    """Audit the packaged policy; optionally simulate an exact reviewed hide on a baseline."""
    with zipfile.ZipFile(apk) as z:
        names=z.namelist()
        if len(names)!=len(set(names)): raise ValueError("duplicate ZIP entries")
        names=set(names)
        issues=[]
        def manifest(category, default):
            path="assets/media/"+category+"/manifest.json"
            if path not in names:return default
            try:
                value=json.loads(z.read(path))
                if type(value) is not type(default):raise ValueError("unexpected manifest shape")
                return value
            except (ValueError,UnicodeError,RuntimeError,zipfile.BadZipFile):
                issues.append({"category":"manifest","group":category})
                return default
        def physical(category, r, name):
            if not isinstance(name,str) or not re.fullmatch(r"[a-zA-Z0-9_-]+\.(jpg|mp4)",name): return False
            p="assets/media/"+category+"/"+name
            return p in names and z.getinfo(p).file_size>0
        def approved(r, clinical=False):
            return r.get("rights_review")=="approved" and r.get("visual_review")=="approved" and bool(r.get("review_ref")) and (not clinical or r.get("clinical_approval") is True)
        html=z.read("assets/index.html").decode()
        pages=array(html,"PAGES"); meds=array(html,"MEDICINES"); quarantine=quarantine_map(html); hidden=hidden_files(html)|set(additional_hidden)
        quarantined=[]
        guides={p["id"]:{"name":p["ru"],"level":p.get("level","common"),"photos":0,"videos":0,"candidate_photos":0,"candidate_videos":0,"steps":[{"index":i,"text":t,"photos":0,"videos":0} for i,t in enumerate(p["stepsRu"])]} for p in pages}
        medicines={m["id"]:{"name":m["ru"],"local_photo":False,"approved_photo":False,"candidate_photos":0} for m in meds}
        seen=set()
        for r in manifest("firstaid",[]):
            if not isinstance(r,dict):
                issues.append({"category":"firstaid","reason":"invalid row"});continue
            ident=r.get("topic"); name=r.get("file")
            if not isinstance(ident,str) or ident not in guides or not physical("firstaid",r,name) or not valid_aid_metadata(r):
                issues.append({"category":"firstaid","id":ident,"file":name});continue
            key=(ident,name)
            if key in seen: continue
            # A manifest record cannot count if the packaged bytes differ.
            digest=hashlib.sha256()
            with z.open("assets/media/firstaid/"+name) as source:
                for chunk in iter(lambda:source.read(1024*1024),b""):
                    digest.update(chunk)
            if digest.hexdigest()!=r["sha256"]:
                issues.append({"category":"checksum","id":ident,"file":name});continue
            field="photos" if name.endswith(".jpg") else "videos"
            if "step_index" in r:
                i=r["step_index"];p=next(p for p in pages if p["id"]==ident)
                if type(i) is not int or not 0<=i<len(p["stepsRu"]) or i>=len(p["stepsEn"]) or r.get("step_ru")!=p["stepsRu"][i] or r.get("step_en")!=p["stepsEn"][i]:
                    issues.append({"category":"step_binding","id":ident,"file":name});continue
                guides[ident]["steps"][i][field]+=1
            seen.add(key)
            guides[ident][field]+=1
        for r in manifest("medicines",[]):
            if not isinstance(r,dict):
                issues.append({"category":"medicines","reason":"invalid row"});continue
            ident=r.get("id")
            if not isinstance(ident,str) or ident not in medicines or not physical("medicines",r,str(ident)+".jpg"):
                issues.append({"category":"medicines","id":ident});continue
            name="assets/media/medicines/"+ident+".jpg"
            sha=r.get("sha256")
            size=r.get("bytes")
            if not isinstance(sha,str) or not re.fullmatch(r"[a-f0-9]{64}",sha) or type(size) is not int or size!=z.getinfo(name).file_size:
                issues.append({"category":"medicine_metadata","id":ident});continue
            digest=hashlib.sha256()
            with z.open(name) as source:
                for chunk in iter(lambda:source.read(1024*1024),b""):
                    digest.update(chunk)
            if digest.hexdigest()!=sha:
                issues.append({"category":"medicine_checksum","id":ident});continue
            medicines[ident]["local_photo"]=True
            medicines[ident]["approved_photo"]|=approved(r)
        seen=set()
        candidates=manifest("review",{}).get("review_only",[])
        if not isinstance(candidates,list):
            issues.append({"category":"manifest","group":"review","reason":"invalid candidate list"});candidates=[]
        for r in candidates:
            if not valid_review_candidate(r):
                issues.append({"category":"review","reason":"invalid or nonpending candidate"});continue
            name=r["file"]
            if not physical("review",r,name):
                issues.append({"category":"review","file":name});continue
            if name in hidden:continue
            labels=r.get("labels",[])
            if not isinstance(labels,list):
                issues.append({"category":"review_label","file":name});continue
            for label in labels:
                if not isinstance(label,dict) or not isinstance(label.get("group"),str) or not isinstance(label.get("id"),str):
                    issues.append({"category":"review_label","file":name});continue
                group=label["group"];prefix,sep,ident=label["id"].partition(":")
                if not sep or (prefix!=group and not (group=="equipment" and label["id"]=="guide:equipment")):
                    issues.append({"category":"review_label","file":name});continue
                # Match the runtime's explicit exclusion of this misleading recovery video.
                if group=="guide" and excluded_association(name,ident,quarantine):
                    quarantined.append({"topic":ident,"file":name,"title":r.get("title","")});continue
                key=(group,ident,name)
                if key in seen:continue
                seen.add(key)
                if group=="guide" and ident in guides:
                    guides[ident]["candidate_photos" if name.endswith(".jpg") else "candidate_videos"]+=1
                if group=="medicine" and ident in medicines and name.endswith(".jpg"):
                    medicines[ident]["candidate_photos"]+=1
        g=list(guides.values());m=list(medicines.values());steps=[s for r in g for s in r["steps"]]
        summary={"guides":len(g),"steps":len(steps),"medicines":len(m),"guides_with_approved_photo":sum(x["photos"]>0 for x in g),"guides_with_approved_video":sum(x["videos"]>0 for x in g),"guides_with_candidate_photo":sum(x["candidate_photos"]>0 for x in g),"guides_with_candidate_video":sum(x["candidate_videos"]>0 for x in g),"steps_with_approved_photo":sum(x["photos"]>0 for x in steps),"steps_with_approved_video":sum(x["videos"]>0 for x in steps),"medicines_with_local_photo":sum(x["local_photo"] for x in m),"medicines_with_approved_photo":sum(x["approved_photo"] for x in m),"medicines_with_candidate_photo":sum(x["candidate_photos"]>0 for x in m)}
        # A topic-level picture never counts for a specific step, and candidates never count as approved.
        complete=not issues and all(summary[k]==summary[target] for k,target in [("guides_with_approved_photo","guides"),("guides_with_approved_video","guides"),("steps_with_approved_photo","steps"),("steps_with_approved_video","steps"),("medicines_with_approved_photo","medicines")])
        return {"summary":summary,"complete":complete,"issues":issues,"quarantined_associations":quarantined,"hidden_files":sorted(hidden),"guides":guides,"medicines":medicines}
def main():
    p=argparse.ArgumentParser();p.add_argument("--apk",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--require-complete",action="store_true");p.add_argument("--review-queue",type=Path);a=p.parse_args()
    report=audit(a.apk);a.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    if a.review_queue:write_review_queue(report,a.review_queue)
    print(json.dumps(report["summary"],ensure_ascii=False))
    print("Missing guide/step/medicine media review tasks:",len(review_queue(report)))
    if a.require_complete and not report["complete"]:raise SystemExit("Media coverage incomplete; do not publish as complete")
if __name__=="__main__":main()
