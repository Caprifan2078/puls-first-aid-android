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
    return {"apk_bytes":total,"zip_payload_bytes":payload,"zip_overhead_bytes":total-payload,"groups":dict(sorted(groups.items(),key=lambda x:-x[1]["compressed_bytes"])),"media_formats":dict(sorted(media_formats.items(),key=lambda x:-x[1]["compressed_bytes"])),"largest_entries":sorted(entries,key=lambda x:-x["compressed_bytes"])[:25]}

def main():
    p=argparse.ArgumentParser();p.add_argument("--apk",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    result=inspect(a.apk)
    a.out.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="largest_entries"},ensure_ascii=False))
if __name__=="__main__":main()
