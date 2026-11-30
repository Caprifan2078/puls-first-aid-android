#!/usr/bin/env python3
"""Hash-bound visual triage; retain candidates only, never approve for publication."""
import argparse,hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def digest(data):return hashlib.sha256(data).hexdigest()
def verify(root,policy):
    rules={r["report_sha256"]:r for r in policy["reports"]}
    if len(rules)!=len(policy["reports"]):raise ValueError("duplicate review policy")
    seen=set(); rows=[]; accepted=[]; rejected=[]
    for p in sorted(root.rglob("report.json")):
        b=p.read_bytes(); h=digest(b)
        if h not in rules:raise ValueError("unreviewed or changed report: "+str(p))
        if h in seen:raise ValueError("duplicate report")
        seen.add(h); rule=rules[h]
        records=json.loads(b)["review_only"]
        if len(records)!=rule["unique_files"]:raise ValueError("file inventory changed")
        keep=set(rule["retain_for_review"]); matched=set()
        for r in records:
            f=r["file"]
            if not re.fullmatch(r"[a-z0-9-]+\.(jpg|mp4)",f):raise ValueError("unsafe file")
            path=p.parent/f
            if not path.is_file():path=p.parent/"files"/f
            if not path.is_file() or path.is_symlink() or digest(path.read_bytes())!=r["sha256"]:raise ValueError("media digest mismatch "+f)
            targets={m["target"] for m in r.get("matches",[])}
            for target in sorted(targets):
                row={"target":target,"original_sha1":r["original_sha1"],"sha256":r["sha256"],"source":r["source"],"decision":"pending_independent_review" if target in keep else "rejected_visual_triage"}
                rows.append(row)
                if target in keep:accepted.append(row);matched.add(target)
                else:rejected.append(row)
        if matched!=keep:raise ValueError("retained association absent from inspected report")
    if seen!=set(rules):raise ValueError("missing reviewed reports")
    return {"reports":len(seen),"associations":len(rows),"retained":len(accepted),"rejected":len(rejected),"approved":0,"retained_for_review":accepted,"rejected_associations":rejected}
def main():
    p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    policy=json.loads((ROOT/"research/visual-media-gate-20261130.json").read_text())
    r=verify(a.root,policy);a.out.write_text(json.dumps(r,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in r.items() if isinstance(v,int)}))
if __name__=="__main__":main()
