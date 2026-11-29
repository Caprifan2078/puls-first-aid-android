#!/usr/bin/env python3
"""Collect missing first-aid kit/equipment images based on the actual packaged inventory."""
import argparse,json,zipfile
from pathlib import Path
from close_media_gaps import acquire
from package_review_media import read_targets

# Exact item-specific vocabulary; abstract checklist entries are not fake photographs.
QUERIES={
 "equipment:home:0":["sterile gauze bandage medical dressing","sterile bandage roll"],
 "equipment:home:1":["disposable medical examination gloves","nitrile examination gloves"],
 "equipment:home:2":["adhesive bandages assorted sizes","adhesive wound dressing"],
 "equipment:home:3":["antiseptic wipes first aid","alcohol prep pads packet"],
 "equipment:home:4":["first aid scissors tweezers","medical scissors tweezers"],
 "equipment:home:5":["elastic medical bandage","crepe bandage"],
 "equipment:home:6":["digital clinical thermometer","medical thermometer"],
 "equipment:home:8":["sterile gauze pads","gauze wound dressing"],
 "equipment:home:9":["medical adhesive tape roll","surgical tape roll"],
 "equipment:home:10":["instant cold pack first aid","chemical cold pack"],
 "equipment:home:11":["CPR pocket mask","resuscitation barrier mask"],
 "equipment:travel:0":["sterile wound dressing","medical bandage"],
 "equipment:travel:1":["medical examination gloves","disposable medical gloves"],
 "equipment:travel:2":["adhesive bandage","sticking plaster"],
 "equipment:travel:3":["small medical scissors","bandage scissors"],
 "equipment:travel:4":["sterile saline wound irrigation","saline wound wash"],
 "equipment:travel:5":["emergency foil blanket","rescue space blanket"],
 "equipment:travel:7":["sealed drinking water bottle","emergency drinking water"],
 "equipment:travel:8":["sterile gauze pads","gauze swabs"],
 "equipment:travel:9":["medical adhesive tape","surgical tape roll"],
 "equipment:travel:10":["medical tweezers","splinter forceps"],
 "equipment:travel:11":["digital clinical thermometer","medical thermometer"],
 "equipment:travel:13":["CPR pocket mask","resuscitation barrier mask"],
 "equipment:outdoor:0":["sterile wound dressing","medical bandage"],
 "equipment:outdoor:1":["medical examination gloves","disposable medical gloves"],
 "equipment:outdoor:2":["tick removal fine tipped tweezers","tick removal forceps"],
 "equipment:outdoor:3":["emergency foil blanket","space blanket"],
 "equipment:outdoor:4":["elastic medical bandage","crepe bandage"],
 "equipment:outdoor:5":["sunscreen bottle","sun protection cream"],
 "equipment:outdoor:6":["water bottle mobile phone emergency kit","outdoor emergency communication supplies"],
 "equipment:outdoor:8":["sterile gauze pads","gauze swabs"],
 "equipment:outdoor:9":["medical adhesive tape","surgical tape roll"],
 "equipment:outdoor:10":["blister dressing adhesive bandage","hydrocolloid blister plaster"],
 "equipment:outdoor:11":["first aid scissors","bandage scissors"],
 "equipment:outdoor:12":["sterile saline wound irrigation","saline wound wash"],
 "equipment:outdoor:13":["flashlight spare batteries","torch and batteries"],
 "equipment:outdoor:14":["CPR pocket mask","resuscitation barrier mask"],
 "kit:home":["home first aid kit","household first aid kit"],
 "kit:travel":["travel first aid kit","portable first aid kit"],
 "kit:outdoor":["outdoor first aid kit","hiking first aid kit"],
}
ABSTRACT={"equipment:home:7","equipment:home:12","equipment:travel:6","equipment:travel:12","equipment:outdoor:7"}

def missing(targets,manifest):
    covered={l["id"] for r in manifest.get("review_only",[]) if r.get("file","").endswith(".jpg") for l in r.get("labels",[]) if "id" in l}
    todo=[]; abstract=[]
    for ident,t in targets.items():
        if t["kind"] not in ("equipment","kit") or ident in covered:continue
        if ident in ABSTRACT:
            abstract.append({"target":ident,"reason":"personal/abstract checklist entry: use a clearly labelled checklist icon, not a generic photo"})
            continue
        if ident not in QUERIES:raise ValueError("missing search vocabulary "+ident)
        todo.append({"target":ident,"kind":"photo","name":t["en"],"queries":QUERIES[ident]+[t["ru"]]})
    return todo,abstract

def main():
    p=argparse.ArgumentParser();p.add_argument("--apk",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    with zipfile.ZipFile(a.apk) as z:
        manifest=json.loads(z.read("assets/media/review/manifest.json"))
        names=set(z.namelist())
        manifest["review_only"]=[r for r in manifest["review_only"] if "assets/media/review/"+r["file"] in names and z.getinfo("assets/media/review/"+r["file"]).file_size]
    todo,abstract=missing(read_targets(),manifest)
    acquire(todo,a.out)
    r=json.loads((a.out/"report.json").read_text())
    print(json.dumps({"attempted":len(todo),"new_candidates":sum(bool(t["found"]) for t in r["targets"]),"unresolved":sum(not t["found"] for t in r["targets"]),"abstract":abstract},ensure_ascii=False))
    (a.out/"abstract-checklist.json").write_text(json.dumps(abstract,ensure_ascii=False,indent=2))
if __name__=="__main__":main()
