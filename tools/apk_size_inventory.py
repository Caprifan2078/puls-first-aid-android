#!/usr/bin/env python3
"""Read APK central directory without extraction; report actual packaged sizes."""
import argparse, json, zipfile
from pathlib import Path, PurePosixPath

def category(name):
    if name.startswith("assets/media/"):
        parts=name.split("/")
        return "media/"+parts[2] if len(parts)>3 else "media/other"
    if name.startswith("assets/"):return "other assets"
    if name.startswith("lib/"):return "native libraries"
    if name.endswith(".dex"):return "DEX"
    if name.startswith("res/") or name=="resources.arsc":return "resources"
    return "other package entries"

def video_budget(entries, apk_bytes):
    """Read-only planning data: no transcoding, removal or approval of media."""
    videos=sorted((r for r in entries if r["name"].startswith("assets/media/") and
                   PurePosixPath(r["name"]).suffix.lower()==".mp4"),
                  key=lambda r:(-r["compressed_bytes"],r["name"]))
    total=sum(r["compressed_bytes"] for r in videos)
    bands={}
    for label,lower,upper in (("under_5MB",0,5_000_000),("5_to_10MB",5_000_000,10_000_000),
                             ("10_to_20MB",10_000_000,20_000_000),("20MB_plus",20_000_000,None)):
        rows=[r for r in videos if r["compressed_bytes"]>=lower and
              (upper is None or r["compressed_bytes"]<upper)]
        bands[label]={"entries":len(rows),"bytes":sum(r["compressed_bytes"] for r in rows)}
    goals=[]
    for target in (1_000_000_000,750_000_000,500_000_000):
        reduction=max(0,apk_bytes-target)
        goals.append({"target_apk_bytes":target,"required_reduction_bytes":reduction,
                      "required_video_reduction_pct":round(100*reduction/total,2) if total else None,
                      "possible_from_video_bytes_alone":reduction<=total})
    return {"entries":len(videos),"bytes":total,"share_of_apk_pct":round(100*total/apk_bytes,2) if apk_bytes else 0,
            "size_bands":bands,"largest_video_candidates":videos[:50],"hypothetical_targets":goals,
            "note":"Arithmetic planning only; originals retained; no quality, feasibility or clinical approval asserted."}

def inspect(apk):
    groups={}; entries=[]; names=set(); media_formats={}
    with zipfile.ZipFile(apk) as z:
        for i in z.infolist():
            name=i.filename
            if name in names:raise ValueError("duplicate ZIP entry: "+name)
            names.add(name)
            if name.startswith("/") or "\\" in name or ".." in PurePosixPath(name).parts:raise ValueError("unsafe ZIP path: "+name)
            if i.is_dir():continue
            group=category(name)
            row=groups.setdefault(group,{"entries":0,"compressed_bytes":0,"uncompressed_bytes":0})
            row["entries"]+=1;row["compressed_bytes"]+=i.compress_size;row["uncompressed_bytes"]+=i.file_size
            if name.startswith("assets/media/"):
                ext=PurePosixPath(name).suffix.lower() or "(none)"
                fmt=media_formats.setdefault(ext,{"entries":0,"compressed_bytes":0,"uncompressed_bytes":0})
                fmt["entries"]+=1;fmt["compressed_bytes"]+=i.compress_size;fmt["uncompressed_bytes"]+=i.file_size
            entries.append({"name":name,"compressed_bytes":i.compress_size,"uncompressed_bytes":i.file_size})
    payload=sum(r["compressed_bytes"] for r in groups.values())
    total=apk.stat().st_size
    return {"apk_bytes":total,"zip_payload_bytes":payload,"zip_overhead_bytes":total-payload,"groups":dict(sorted(groups.items(),key=lambda x:-x[1]["compressed_bytes"])),"media_formats":dict(sorted(media_formats.items(),key=lambda x:-x[1]["compressed_bytes"])),"largest_entries":sorted(entries,key=lambda x:-x["compressed_bytes"])[:25],"video_budget":video_budget(entries,total)}

def main():
    p=argparse.ArgumentParser();p.add_argument("--apk",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    result=inspect(a.apk)
    a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k not in ("largest_entries","video_budget")},ensure_ascii=False))
if __name__=="__main__":main()
