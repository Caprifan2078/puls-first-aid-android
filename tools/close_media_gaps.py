#!/usr/bin/env python3
"""Acquire local, licensed review-only media for the exact missing APK targets."""
import argparse,json,re,time,unicodedata
from pathlib import Path
from unittest.mock import patch
import collect_guide_media as base
import collect_guide_gaps as gaps
import collect_guide_final as final
from exact_media_coverage import array
ROOT=base.ROOT
SHARDS=12
MAX_BYTES=90_000_000
def norm(value):
    return " ".join(re.findall(r"\w+",unicodedata.normalize("NFKC",str(value)).casefold()))
def medicine_match(page,name):
    meta=page.get("imageinfo",[{}])[0].get("extmetadata",{})
    title=page.get("title","")
    desc=" ".join(base.plain(meta.get(k,{}).get("value","")) for k in ("ObjectName","ImageDescription","Categories"))
    needle=norm(name)
    return bool(needle) and (" "+needle+" ") in (" "+norm(title+" "+desc)+" ")
def tasks(report,html):
    pages=array(html,"PAGES");meds=array(html,"MEDICINES")
    result=[]
    for p in pages:
        old=report["guides"].get(p["id"],{})
        row={"id":p["id"],"en":p["en"],"ru":p["ru"]}
        for kind in ("photo","video"):
            if not old.get("candidate_"+kind+"s") and not old.get(kind+"s"):
                term=base.search_terms(row)
                queries=[p["en"],term+" demonstration",term+" training",term+" medical",term+" clinical",p["ru"]]
                queries+=final.TERMS.get(p["id"],[])
                result.append({"target":"guide:"+p["id"],"kind":kind,"name":p["en"],"queries":list(dict.fromkeys(q for q in queries if q.strip()))[:6]})
    for m in meds:
        old=report["medicines"].get(m["id"],{})
        if not old.get("candidate_photos") and not old.get("local_photo"):
            n=m["en"]
            result.append({"target":"medicine:"+m["id"],"kind":"photo","name":n,"queries":list(dict.fromkeys([n+" medication packaging",n+" medicine",n,m["ru"]+" лекарство"]))})
    return result
def acquire(todo,out):
    out.mkdir(parents=True,exist_ok=True);base.collector.OUT=out
    records={};statuses=[];used=0
    for t in todo:
        status={"target":t["target"],"kind":t["kind"],"found":[],"errors":[]}
        seen=set()
        for term in t["queries"]:
            if status["found"] or used>=MAX_BYTES:break
            try:
                with patch.object(base,"search_terms",return_value=term):pages=base.search({},t["kind"])
            except Exception as e:
                status["errors"].append("search: "+str(e)[:180]);time.sleep(3);continue
            for page in pages:
                if t["target"].startswith("medicine:") and not medicine_match(page,t["name"]):continue
                try:
                    c=base.candidate(page,t["kind"]);sha=c["reviewed_original_sha1"]
                    if sha in seen:continue
                    seen.add(sha)
                    if sha not in records:
                        if used+c["max_bytes"]>MAX_BYTES:continue
                        used+=c["max_bytes"]
                        try:r=base.collector.collect(c)
                        except Exception:
                            for ext in (".jpg",".mp4"):(out/(c["id"]+ext)).unlink(missing_ok=True)
                            raise
                        if not r["file"].endswith(".jpg" if t["kind"]=="photo" else ".mp4"):raise ValueError("incorrect format")
                        records[sha]={**r,"matches":[],"status":"downloaded_and_decoded"}
                    association={"target":t["target"],"evidence":"exact_target_search_pending_visual_review","query":term}
                    if association not in records[sha]["matches"]:records[sha]["matches"].append(association)
                    status["found"].append(sha);break
                except Exception as e:status["errors"].append(str(e)[:150])
                finally:time.sleep(1.5)
            time.sleep(2)
        statuses.append(status)
        print(t["target"],t["kind"],"candidate" if status["found"] else "unresolved",flush=True)
        (out/"report.json").write_text(json.dumps({"review_only":list(records.values()),"targets":statuses,"attempted_bytes":used},ensure_ascii=False,indent=2))
    if not todo:(out/"report.json").write_text(json.dumps({"review_only":[],"targets":[],"attempted_bytes":0}))
def summarize(todo,root):
    expected={(t["target"],t["kind"]) for t in todo}
    rows=[t for f in root.rglob("report.json") for t in json.loads(f.read_text())["targets"]]
    actual={(t["target"],t["kind"]) for t in rows}
    if actual!=expected or len(rows)!=len(expected):raise ValueError("partial or duplicate shard results")
    result={}
    for t in rows:
        group=t["target"].split(":")[0]+":"+t["kind"]
        stats=result.setdefault(group,{"attempted":0,"found":0,"unresolved":0})
        stats["attempted"]+=1;stats["found"]+=bool(t["found"]);stats["unresolved"]+=not bool(t["found"])
    return {"summary":result,"unresolved":[t for t in rows if not t["found"]],"targets":rows,"clinically_approved":0}
def main():
    p=argparse.ArgumentParser();p.add_argument("--baseline",type=Path,required=True);p.add_argument("--shard",type=int);p.add_argument("--merge",type=Path);a=p.parse_args()
    todo=tasks(json.loads(a.baseline.read_text()),(ROOT/"app/src/main/assets/index.html").read_text())
    if a.merge:
        result=summarize(todo,a.merge);Path("gap-acquisition-summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps(result["summary"],ensure_ascii=False))
    elif a.shard is not None and 0<=a.shard<SHARDS:acquire(todo[a.shard::SHARDS],ROOT/"gap-acquisition"/str(a.shard))
    else:p.error("specify shard or merge")
if __name__=="__main__":main()
