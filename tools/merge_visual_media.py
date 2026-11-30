#!/usr/bin/env python3
"""Append visually triaged candidates to a debug-only library, preserving every old byte and link."""
import argparse, json, shutil, tempfile
from pathlib import Path
from package_review_media import validate, verify as verify_pack, read_targets, MAX_BYTES, MAX_FILES
from visual_media_gate import verify as verify_triage

def merge(dest, inspected, policy, targets):
    before=verify_pack(dest)
    report=verify_triage(inspected,policy)
    manifest=dest/"manifest.json"
    data=json.loads(manifest.read_text())
    rows=data["review_only"]
    by_original={r["original_sha1"]:r for r in rows}
    by_hash={r["sha256"]:r for r in rows}
    allowed={(r["target"],r["original_sha1"],r["sha256"]) for r in report["retained_for_review"]}
    represented=set()
    used=sum(r["bytes"] for r in rows)
    added=[]
    # Stage everything before writing to the existing media directory.
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage=Path(tmp)
        for p in sorted(inspected.rglob("report.json")):
            for raw in json.loads(p.read_text())["review_only"]:
                matches=[m for m in raw.get("matches",[]) if (m["target"],raw["original_sha1"],raw["sha256"]) in allowed]
                if not matches: continue
                src=p.parent/raw["file"]
                if not src.is_file(): src=p.parent/"files"/raw["file"]
                validate(raw,src)
                record=by_original.get(raw["original_sha1"]) or by_hash.get(raw["sha256"])
                if record is not None and (record["sha256"]!=raw["sha256"] or record["original_sha1"]!=raw["original_sha1"]):
                    raise ValueError("retained candidate conflicts with existing media; manual review required")
                if record is None:
                    if len(rows)>=MAX_FILES or used+raw["bytes"]>MAX_BYTES: raise ValueError("media budget exceeded")
                    name=raw["original_sha1"]+src.suffix
                    if (dest/name).exists() or (stage/name).exists(): raise ValueError("file collision")
                    shutil.copyfile(src,stage/name)
                    record={**raw,"file":name,"labels":[],"matches":[],"clinical_approval":False,"rights_review":"pending","visual_review":"pending","publication":"debug-review-only"}
                    rows.append(record);by_original[raw["original_sha1"]]=record;by_hash[raw["sha256"]]=record
                    used+=raw["bytes"];added.append(name)
                for m in matches:
                    target=m["target"]
                    if target not in targets: raise ValueError("unknown catalog target: "+target)
                    t=targets[target]
                    label={"id":target,"group":target.split(":")[0],"ru":t.get("ru",target),"en":t.get("en",target)}
                    if target not in {l["id"] for l in record["labels"]}: record["labels"].append(label)
                    represented.add((target,raw["original_sha1"],raw["sha256"]))
        if represented!=allowed: raise ValueError("missing retained association")
        coverage={}
        kinds={}
        for r in rows:
            for l in r["labels"]:
                kinds.setdefault(l["id"],set()).add("photo" if r["file"].endswith(".jpg") else "video")
        for key,t in targets.items():
            g=coverage.setdefault(t["kind"],{"targets":0,"photo_targets":0,"video_targets":0,"any_targets":0})
            g["targets"]+=1
            found=kinds.get(key,set())
            g["photo_targets"]+=int("photo" in found);g["video_targets"]+=int("video" in found);g["any_targets"]+=int(bool(found))
        data["summary"].update(coverage=coverage,photos=sum(r["file"].endswith(".jpg") for r in rows),videos=sum(r["file"].endswith(".mp4") for r in rows),bytes=used,approved=0)
        # Verify the entire candidate manifest before touching old files.
        old_manifest=manifest.read_bytes()
        moved=[]
        try:
            for name in added:
                shutil.move(stage/name,dest/name);moved.append(name)
            manifest.write_text(json.dumps(data,ensure_ascii=False))
            after=verify_pack(dest)
            if any(after.get(k)!=v for k,v in before.items() if not k.endswith("/manifest.json")): raise ValueError("old media changed")
            old_rows={r["file"]:r for r in json.loads(old_manifest)["review_only"]}
            now={r["file"]:r for r in rows}
            for name,old in old_rows.items():
                new=now[name]
                if any(old[k]!=new[k] for k in old if k!="labels") or not {l["id"] for l in old["labels"]}<={l["id"] for l in new["labels"]}: raise ValueError("old metadata or association changed")
        except Exception:
            manifest.write_bytes(old_manifest)
            for name in moved:(dest/name).unlink()
            raise
    return {"existing_files_preserved":len(before)-1,"new_files":len(added),"retained_associations":len(allowed),"rejected_associations_not_imported":report["rejected"],"approved":0,"summary":data["summary"]}

def main():
    p=argparse.ArgumentParser();p.add_argument("--dest",type=Path,required=True);p.add_argument("--inspected",type=Path,required=True);p.add_argument("--policy",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    r=merge(a.dest,a.inspected,json.loads(a.policy.read_text()),read_targets())
    a.out.write_text(json.dumps(r,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in r.items() if k!="summary"}))
if __name__=="__main__": main()
