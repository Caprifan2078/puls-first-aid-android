#!/usr/bin/env python3
"""Retry failed/misleading product photos in the first two completed shards."""
import argparse,json
from pathlib import Path
from close_media_gaps import acquire,tasks,ROOT,SHARDS
def main():
    p=argparse.ArgumentParser();p.add_argument("--baseline",type=Path,required=True);p.add_argument("--shard",type=int,choices=[0,1],required=True);a=p.parse_args()
    report=json.loads(a.baseline.read_text())
    html=(ROOT/"app/src/main/assets/index.html").read_text()
    review=json.loads((ROOT/"research/medicine-photo-visual-triage-20261130.json").read_text())
    keep={x["target"] for x in review["entries"] if x["visual_triage"]=="packaging_candidate_pending_review"}
    selected=[x for x in tasks(report,html)[a.shard::SHARDS] if x["target"].startswith("medicine:") and x["target"] not in keep]
    print("Retry product-photo targets:",len(selected),flush=True)
    acquire(selected,ROOT/"medicine-photo-retry"/str(a.shard))
if __name__=="__main__":main()
