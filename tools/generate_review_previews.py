#!/usr/bin/env python3
"""Generate and audit local QA-only previews without changing the original files."""
import argparse, hashlib, json, re, tempfile
from pathlib import Path
from PIL import Image,ImageOps
from package_review_media import verify as verify_originals
from audit_media_rights import require

def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def originals(root):
    expected=verify_originals(root)
    rows=json.loads((root/"manifest.json").read_text(encoding="utf-8"))["review_only"]
    return {r["file"]:r for r in rows if r["file"].endswith(".jpg")}

def generate(root,out):
    require(not out.exists() and not out.is_symlink(),"preview destination must be new")
    photos=originals(root)
    out.parent.mkdir(parents=True,exist_ok=True)
    # Never publish an incomplete preview pack; failed validation can be retried.
    with tempfile.TemporaryDirectory(prefix=".puls-preview-",dir=out.parent) as temp:
        staging=Path(temp)/"previews"
        staging.mkdir()
        items=[]
        for name,row in sorted(photos.items()):
            with Image.open(root/name) as src:
                img=ImageOps.exif_transpose(src).convert("RGB")
                img.thumbnail((640,640),Image.Resampling.LANCZOS)
                dest=staging/name
                img.save(dest,"JPEG",quality=78,optimize=True)
                items.append({"file":name,"original_sha256":row["sha256"],"sha256":digest(dest),"bytes":dest.stat().st_size,"width":img.width,"height":img.height,"author":row["author"],"source":row["source"],"license":row["license"],"license_url":row["license_url"],"modifications":"Downscaled JPEG preview of quarantined QA candidate","clinical_approval":False,"rights_review":"pending","visual_review":"pending"})
        (staging/"manifest.json").write_text(json.dumps({"schema":1,"items":items},ensure_ascii=False),encoding="utf-8")
        verify(root,staging)
        require(not out.exists() and not out.is_symlink(),"preview destination appeared during generation")
        staging.rename(out)
    print(json.dumps({"original_photos":len(photos),"previews":len(items),"preview_bytes":sum(r["bytes"] for r in items)},ensure_ascii=False))

def verify(root,out):
    photos=originals(root)
    manifest=out/"manifest.json"
    data=json.loads(manifest.read_text(encoding="utf-8"))
    require(data.get("schema")==1 and isinstance(data.get("items"),list),"bad preview manifest")
    found={}
    for r in data["items"]:
        name=r["file"]
        require(re.fullmatch(r"[a-f0-9]{40}\.jpg",name) and name in photos and name not in found,"invalid preview filename")
        src=photos[name];p=out/name
        require(p.is_file() and not p.is_symlink(),"missing preview")
        require(r["original_sha256"]==src["sha256"] and all(r[k]==src[k] for k in ("author","source","license","license_url")),"preview provenance mismatch")
        require(r["clinical_approval"] is False and r["rights_review"]=="pending" and r["visual_review"]=="pending","preview approval state changed")
        require(r["bytes"]==p.stat().st_size and digest(p)==r["sha256"],"preview checksum mismatch")
        with Image.open(p) as img:
            require(img.format=="JPEG" and img.size==(r["width"],r["height"]) and max(img.size)<=640,"invalid preview dimensions")
            img.load()
        found[name]=r["sha256"]
    require(set(found)==set(photos),"incomplete previews")
    require({p.name for p in out.iterdir()}==set(found)|{"manifest.json"},"unregistered previews")
    return {"assets/media/review-previews/"+n:d for n,d in found.items()}|{"assets/media/review-previews/manifest.json":digest(manifest)}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();generate(a.root,a.out)
