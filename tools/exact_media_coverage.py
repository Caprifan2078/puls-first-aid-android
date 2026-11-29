#!/usr/bin/env python3
"""Exact per-guide, step and medicine inventory from an APK; never approves assets."""
import argparse, hashlib, json, re, zipfile
from pathlib import Path

def array(html, name):
    m=re.search(r"const "+name+r"\s*=\s*", html)
    if not m: raise ValueError("missing "+name)
    return json.JSONDecoder().raw_decode(html[m.end():])[0]

def audit(apk):
    with zipfile.ZipFile(apk) as z:
        names=z.namelist()
        if len(names)!=len(set(names)): raise ValueError("duplicate ZIP entries")
        names=set(names)
        def manifest(category, default):
            path="assets/media/"+category+"/manifest.json"
            return json.loads(z.read(path)) if path in names else default
        def physical(category, r, name):
            if not isinstance(name,str) or not re.fullmatch(r"[a-zA-Z0-9_-]+\.(jpg|mp4)",name): return False
            p="assets/media/"+category+"/"+name
            return p in names and z.getinfo(p).file_size>0
        def approved(r, clinical=False):
            return r.get("rights_review")=="approved" and r.get("visual_review")=="approved" and bool(r.get("review_ref")) and (not clinical or r.get("clinical_approval") is True)
        html=z.read("assets/index.html").decode()
        pages=array(html,"PAGES"); meds=array(html,"MEDICINES")
        guides={p["id"]:{"name":p["ru"],"photos":0,"videos":0,"candidate_photos":0,"candidate_videos":0,"steps":[{"index":i,"text":t,"photos":0,"videos":0} for i,t in enumerate(p["stepsRu"])]} for p in pages}
        medicines={m["id"]:{"name":m["ru"],"local_photo":False,"approved_photo":False,"candidate_photos":0} for m in meds}
        issues=[]
        seen=set()
        for r in manifest("firstaid",[]):
            ident=r.get("topic"); name=r.get("file")
            if ident not in guides or not physical("firstaid",r,name) or not approved(r,True):
                issues.append({"category":"firstaid","id":ident,"file":name});continue
            key=(ident,name)
            if key in seen: continue
            seen.add(key)
            field="photos" if name.endswith(".jpg") else "videos"
            if "step_index" in r:
                i=r["step_index"];p=next(p for p in pages if p["id"]==ident)
                if type(i) is not int or not 0<=i<len(p["stepsRu"]) or i>=len(p["stepsEn"]) or r.get("step_ru")!=p["stepsRu"][i] or r.get("step_en")!=p["stepsEn"][i]:
                    issues.append({"category":"step_binding","id":ident,"file":name});continue
                guides[ident]["steps"][i][field]+=1
            guides[ident][field]+=1
        for r in manifest("medicines",[]):
            ident=r.get("id")
            if ident not in medicines or not physical("medicines",r,str(ident)+".jpg"):
                issues.append({"category":"medicines","id":ident});continue
            medicines[ident]["local_photo"]=True
            medicines[ident]["approved_photo"]|=approved(r)
        seen=set()
        for r in manifest("review",{}).get("review_only",[]):
            name=r.get("file")
            if not physical("review",r,name):
                issues.append({"category":"review","file":name});continue
            for label in r.get("labels",[]):
                group=label.get("group"); ident=label.get("id","").partition(":")[2]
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
        return {"summary":summary,"complete":complete,"issues":issues,"guides":guides,"medicines":medicines}
def main():
    p=argparse.ArgumentParser();p.add_argument("--apk",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--require-complete",action="store_true");a=p.parse_args()
    report=audit(a.apk);a.out.write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(report["summary"],ensure_ascii=False))
    if a.require_complete and not report["complete"]:raise SystemExit("Media coverage incomplete; do not publish as complete")
if __name__=="__main__":main()
