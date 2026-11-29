#!/usr/bin/env python3
"""Recover exact, unapproved offline review media from an already downloaded QA APK."""
import argparse, hashlib, json, shutil, tempfile, zipfile
from pathlib import Path
from verify_media_preservation import read_inventory, PREFIX, MANIFEST, require

ROOT=Path(__file__).resolve().parents[1]

def restore(apk,destination):
    apk=apk.resolve();destination=destination.resolve()
    production=ROOT/"app/src/main/assets"
    require(destination!=production and production not in destination.parents,"never restore review candidates into production assets")
    require(not destination.exists(),"destination already exists; refusing to overwrite")
    inventory=read_inventory(apk)
    require(bool(inventory),"empty review inventory")
    destination.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".puls-recover-",dir=destination.parent) as temp:
        staging=Path(temp)/"review";staging.mkdir()
        with zipfile.ZipFile(apk) as z:
            manifest=z.read(MANIFEST)
            for name,record in inventory.items():
                target=staging/name
                with z.open(PREFIX+name) as source,target.open("xb") as out:
                    shutil.copyfileobj(source,out,1024*1024)
                with target.open("rb") as stream:
                    require(hashlib.file_digest(stream,"sha256").hexdigest()==record["sha256"],"copy digest mismatch: "+name)
                require(target.stat().st_size==record["bytes"],"copy size mismatch: "+name)
            (staging/"manifest.json").write_bytes(manifest)
        require({p.name for p in staging.iterdir()}==set(inventory)|{"manifest.json"},"unexpected restored files")
        require(not destination.exists(),"destination appeared during restore")
        staging.rename(destination)
    return {"restored":len(inventory),"photos":sum(n.endswith(".jpg") for n in inventory),"videos":sum(n.endswith(".mp4") for n in inventory),"bytes":sum(r["bytes"] for r in inventory.values()),"review_only":True}

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--apk",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(restore(a.apk,a.out),ensure_ascii=False))
