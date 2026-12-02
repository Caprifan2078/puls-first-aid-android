#!/usr/bin/env python3
"""Compare the actual packaged candidate dossier with the last successful QA inventory."""
import argparse,json
from pathlib import Path

MINIMUM={"photos":1018,"videos":224}
GUIDES=162
MIN_PHOTO_GUIDES=159
MIN_VIDEO_GUIDES=109

def audit(dossier,coverage):
    counts=dossier["coverage"]
    rows=dossier["rows"]
    if len(counts)!=GUIDES:raise ValueError("guide inventory regression")
    if coverage.get("approved")!=0:raise ValueError("quarantine approval state changed")
    for key,value in MINIMUM.items():
        if coverage.get(key,0)<value:raise ValueError("media inventory regression: "+key)
    if any(r["decision"]!="pending" for r in rows):raise ValueError("dossier must not contain automatic approvals")
    actual={topic:{"photo":0,"video":0} for topic in counts}
    seen=set()
    for row in rows:
        key=(row["topic"],row["file"])
        if key in seen:raise ValueError("duplicate media-topic association")
        seen.add(key)
        actual[row["topic"]][row["format"]]+=1
    if actual!=counts:raise ValueError("coverage differs from actual dossier")
    photo=[t for t,c in actual.items() if not c["photo"]]
    video=[t for t,c in actual.items() if not c["video"]]
    if GUIDES-len(photo)<MIN_PHOTO_GUIDES or GUIDES-len(video)<MIN_VIDEO_GUIDES:raise ValueError("guide coverage regression")
    return {"guide_count":GUIDES,"photo_candidate_topics":GUIDES-len(photo),"video_candidate_topics":GUIDES-len(video),"missing_photo_topics":sorted(photo),"missing_video_topics":sorted(video),"candidate_associations":len(rows),"independently_approved":0,"media_library":{k:coverage[k] for k in MINIMUM}}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--dossier",type=Path,required=True);p.add_argument("--coverage",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    result=audit(json.loads(a.dossier.read_text()),json.loads(a.coverage.read_text()))
    a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps(result,ensure_ascii=False))
