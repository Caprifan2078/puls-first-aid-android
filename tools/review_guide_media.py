#!/usr/bin/env python3
"""Prepare an offline review dossier and stage explicitly reviewed media, never auto-approve."""
import argparse, hashlib, json, re, shutil
from pathlib import Path
from audit_media_rights import require, validate_record, nonempty
from package_review_media import validate as validate_pending

def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))

def write_json(path, value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()).hexdigest()

def guides(html):
    text=html.read_text(encoding="utf-8")
    match=re.search(r"const PAGES\s*=\s*",text)
    require(match is not None,"missing guide database")
    pages,_=json.JSONDecoder().raw_decode(text[match.end():])
    by_id={p["id"]:p for p in pages}
    require(len(by_id)==len(pages),"duplicate guide id")
    return by_id

def candidates(root):
    data=read_json(root/"manifest.json")
    require(data.get("schema")==1 and isinstance(data.get("review_only"),list),"invalid review manifest")
    rows={}
    for r in data["review_only"]:
        name=r.get("file","")
        require(re.fullmatch(r"[a-f0-9]{40}\.(jpg|mp4)",name) and name.split(".")[0]==r.get("original_sha1"),"unsafe candidate file")
        require(name not in rows,"duplicate review file")
        validate_pending(r,root/name)
        rows[name]=r
    return rows

def quarantine_map(html):
    text=html.read_text(encoding="utf-8") if isinstance(html,Path) else html
    m=re.search(r"const REVIEW_QUARANTINE\s*=\s*",text)
    return json.JSONDecoder().raw_decode(text[m.end():])[0] if m else {}

def hidden_files(html):
    text=html.read_text(encoding="utf-8") if isinstance(html,Path) else html
    m=re.search(r"const REVIEW_HIDDEN_FILES\s*=\s*",text)
    return set(json.JSONDecoder().raw_decode(text[m.end():])[0]) if m else set()

def excluded_association(name,topic,quarantine):
    return (topic=="unconscious" and name=="82689bebfa6a3c2fa9d6c7efbf78a5c542d60cb2.mp4") or name[:16] in quarantine.get(topic,[])

def associations(rows,pages,quarantine=None,hidden=None):
    quarantine=quarantine or {}; hidden=hidden or set()
    for name,row in sorted(rows.items()):
        if name in hidden:continue
        topics={label.get("id","")[6:] for label in row.get("labels",[]) if label.get("group")=="guide" and label.get("id","").startswith("guide:")}
        for topic in sorted(topics & pages.keys()):
            # Preserve the original in QA storage, but never offer this misleading
            # recovery video as an eligible first-aid association.
            if excluded_association(name,topic,quarantine):continue
            yield name,topic,row,pages[topic]

def validate_quarantine_matches(rows,pages,quarantine):
    matched=[]
    for topic,prefixes in quarantine.items():
        require(topic in pages,"unknown quarantined topic: "+topic)
        require(len(prefixes)==len(set(prefixes)),"duplicate quarantine prefix")
        for prefix in prefixes:
            require(re.fullmatch(r"[a-f0-9]{16}",prefix) is not None,"invalid quarantine prefix")
            names=[name for name in rows if name.startswith(prefix)]
            require(len(names)==1,"missing or ambiguous quarantine prefix: "+prefix)
            name=names[0];row=rows[name]
            require(any(l.get("group")=="guide" and l.get("id")=="guide:"+topic for l in row.get("labels",[])),
                    "quarantine association missing: "+topic+" "+name)
            matched.append({"topic":topic,"file":name,"title":row["title"],"reason":"irrelevant, misleading or unsuitable for first-aid topic based on source title"})
    return matched

def dossier(review,html,out,require_quarantine_match=False):
    pages=guides(html); rows=candidates(review); quarantine=quarantine_map(html)
    matched=validate_quarantine_matches(rows,pages,quarantine) if require_quarantine_match else []
    hidden=hidden_files(html)
    if require_quarantine_match:require(hidden <= rows.keys(), "missing hidden original")
    result=[]; counts={t:{"photo":0,"video":0} for t in pages}
    for name,topic,row,page in associations(rows,pages,quarantine,hidden):
        kind="photo" if name.endswith(".jpg") else "video"
        counts[topic][kind]+=1
        result.append({"file":name,"topic":topic,"media_sha256":row["sha256"],"guide_sha256":digest(page),"format":kind,"title":row["title"],"source":row["source"],"author":row["author"],"license":row["license"],"license_url":row["license_url"],"copyright_notice":row.get("copyright_notice",""),"restrictions_notice":row.get("restrictions_notice",""),"modifications":row["modifications"],"guide_ru":page["ru"],"guide_en":page["en"],"steps":[{"index":i,"ru":ru,"en":en} for i,(ru,en) in enumerate(zip(page["stepsRu"],page["stepsEn"]))],"decision":"pending","medical_review_ref":"","rights_review_ref":"","visual_review_ref":"","caption_ru":"","caption_en":"","step_index":None})
    result.sort(key=lambda r:(pages[r["topic"]].get("level")!="critical",r["topic"],r["format"],r["file"]))
    write_json(out,{"schema":1,"notice":"Search associations are unverified. Review the actual file, source, current guide and exact step independently. Do not approve a batch by metadata alone.","rows":result,"quarantined":matched,"hidden_files":sorted(hidden),"coverage":counts,"missing_photos":[t for t,c in counts.items() if not c["photo"]],"missing_videos":[t for t,c in counts.items() if not c["video"]]})
    return len(result)

def stage(review,html,decisions,out):
    pages=guides(html); rows=candidates(review); data=read_json(decisions)
    require(data.get("schema")==1 and isinstance(data.get("rows"),list),"invalid decisions schema")
    allowed={(name,topic) for name,topic,_,_ in associations(rows,pages,quarantine_map(html),hidden_files(html))}
    selected=[]; seen=set()
    for d in data["rows"]:
        decision=d.get("decision")
        require(decision in {"pending","rejected","approved"},"unknown decision")
        if decision!="approved":continue
        key=(d.get("file"),d.get("topic"))
        require(key in allowed and key not in seen,"invalid or duplicate media-topic approval")
        seen.add(key)
        name,topic=key; row=rows[name]; page=pages[topic]
        require(d.get("media_sha256")==row["sha256"] and d.get("guide_sha256")==digest(page),"media or guide changed since review")
        for k in ("medical_review_ref","rights_review_ref","visual_review_ref","caption_ru","caption_en"):
            require(nonempty(d.get(k)),"missing reviewer evidence or caption: "+k)
        idx=d.get("step_index")
        require(idx is None or (type(idx) is int and 0<=idx<len(page["stepsRu"]) and idx<len(page["stepsEn"])),"invalid step index")
        stem="approved-"+hashlib.sha256((name+"|"+topic).encode()).hexdigest()[:32]
        record={k:v for k,v in row.items() if k not in {"labels","matches","status","publication","step_index","step_ru","step_en"}}
        record.update(id=stem,file=stem+Path(name).suffix,topic=topic,ru=d["caption_ru"],en=d["caption_en"],clinical_approval=True,rights_review="approved",visual_review="approved",review_ref=d["medical_review_ref"]+" | "+d["rights_review_ref"]+" | "+d["visual_review_ref"],medical_review_ref=d["medical_review_ref"],rights_review_ref=d["rights_review_ref"],visual_review_ref=d["visual_review_ref"])
        if idx is not None:record.update(step_index=idx,step_ru=page["stepsRu"][idx],step_en=page["stepsEn"][idx])
        if row["license"]=="Public domain":
            for k in ("public_domain_basis","jurisdictions"):
                require(nonempty(d.get(k)),"missing public domain review: "+k)
                record[k]=d[k]
        validate_record(record,"firstaid","release")
        selected.append((name,record))
    require(bool(selected),"no independently reviewed decisions supplied")
    require(not out.exists(),"staging destination must be new")
    # Stage only. Never overwrite the live Android library or fabricate a production approval.
    out.mkdir(parents=True)
    for name,record in selected:shutil.copyfile(review/name,out/record["file"])
    write_json(out/"manifest.json",[record for _,record in selected])
    return len(selected)

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["dossier","stage"])
    parser.add_argument("--review",type=Path,required=True)
    parser.add_argument("--html",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--decisions",type=Path)
    parser.add_argument("--require-quarantine-match",action="store_true")
    args=parser.parse_args()
    if args.action=="dossier":print("Pending review associations:",dossier(args.review,args.html,args.out,args.require_quarantine_match))
    else:
        require(args.decisions is not None,"review decisions required")
        print("Staged reviewed records:",stage(args.review,args.html,args.decisions,args.out))
