#!/usr/bin/env python3
"""Curated equipment-only photos. No claims of clinical approval or identity."""
import json,time
from pathlib import Path
import collect_first_aid_review as collector
ROOT=Path(__file__).resolve().parents[1]
out=ROOT/"app/src/main/assets/media/context"
out.mkdir(parents=True,exist_ok=True);collector.OUT=out
rows=[];failed=[]
for spec in json.loads((ROOT/"context-photos-20261128.json").read_text()):
    try:
        row=collector.collect(spec)
        if row["file"]!=spec["id"]+".jpg":raise ValueError("expected still photo")
        if row.get("restrictions_notice"):raise ValueError("additional restrictions require review")
        row.update(role="equipment-context",clinical_approval=False,rights_review="pending",visual_review="pending",topic=None,ru=spec["ru"],en=spec["en"],publication="QA equipment context only")
        rows.append(row)
    except Exception as e:
        (out/(spec["id"]+".jpg")).unlink(missing_ok=True)
        failed.append({"id":spec["id"],"error":str(e)[:300]})
    time.sleep(2)
(out/"manifest.json").write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps({"photos":len(rows),"failed":failed},ensure_ascii=False),flush=True)
if not rows:raise SystemExit("no contextual photo verified")
