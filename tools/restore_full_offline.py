#!/usr/bin/env python3
"""Recover the entire verified offline QA asset library into a new private folder."""
import argparse,hashlib,json,re,shutil,tempfile,zipfile
from pathlib import Path,PurePosixPath
from audit_media_rights import audit,verify_apk,require
from generate_review_previews import verify as verify_previews

ROOT=Path(__file__).resolve().parents[1]
CATEGORIES={"medicines","kits","firstaid","review","review-previews"}

def destination_safe(destination):
    assets=ROOT/"app/src"
    require(destination!=assets and assets not in destination.parents,"never restore into application source")
    require(not destination.exists(),"destination exists")

def checked_entries(z):
    names=z.namelist()
    require(len(names)==len(set(names)),"duplicate APK entries")
    result=[]
    for info in z.infolist():
        name=info.filename
        if name.endswith("/") or not name.startswith("assets/"):continue
        rel=name.removeprefix("assets/")
        parts=PurePosixPath(rel).parts
        require("\\" not in rel and all(p not in (".","..") for p in parts) and "/".join(parts)==rel,"unsafe asset path")
        allowed=rel in ("index.html","media/credits.json") or (len(parts)==3 and parts[0]=="media" and parts[1] in CATEGORIES and re.fullmatch(r"[a-zA-Z0-9_-]+\.(?:json|jpg|jpeg|png|webp|mp4)",parts[2]))
        require(allowed,"unexpected asset "+rel)
        require(info.file_size<=100_000_000,"oversized entry")
        result.append((info,rel))
    require(sum(i.file_size for i,_ in result)<=2_100_000_000,"asset limit exceeded")
    return result

def restore_full(apk,destination):
    destination=destination.resolve();destination_safe(destination)
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".puls-full-",dir=destination.parent) as tmp:
        stage=Path(tmp)/"assets";stage.mkdir()
        with zipfile.ZipFile(apk) as z:
            for info,rel in checked_entries(z):
                p=stage/rel;p.parent.mkdir(parents=True,exist_ok=True)
                with z.open(info) as src,p.open("xb") as out:shutil.copyfileobj(src,out,1024*1024)
        main=Path(tmp)/"main";main.mkdir()
        shutil.move(stage/"media/review",Path(tmp)/"review")
        shutil.move(stage/"media/review-previews",Path(tmp)/"review-previews")
        try:
            rows=audit(stage,"qa")
            verify_apk(apk,stage,rows,Path(tmp)/"review")
            preview=verify_previews(Path(tmp)/"review",Path(tmp)/"review-previews")
            summary=json.loads((Path(tmp)/"review/manifest.json").read_text())["summary"]
            result={"photos":summary["photos"],"videos":summary["videos"],"previews":len(preview)-1,"registered_core_media":len(rows),"review_only":True}
        finally:
            shutil.move(Path(tmp)/"review",stage/"media/review")
            shutil.move(Path(tmp)/"review-previews",stage/"media/review-previews")
        require(result["photos"]>=978 and result["videos"]>=224 and result["previews"]==result["photos"],"incomplete full library")
        destination_safe(destination)
        stage.rename(destination)
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--apk",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args()
    print(json.dumps(restore_full(a.apk,a.out),ensure_ascii=False))
