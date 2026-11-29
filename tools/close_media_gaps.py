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
# Metadata only prefilters candidates. Human visual and rights review is still required.
PHOTO_NEGATIVE = re.compile(r"\b(?:ball and stick|ball model|spacefill|space filling|conformer|molecul\w*|structural formula\w*|chemical structure\w*|synthesis|synthetic route|enantiomer\w*|hydrolysis|pharmacokinetic\w*|reaction|diagram|chart|graph|infographic|3d|veterinary|x ray|radiograph)\b")
PHOTO_POSITIVE = re.compile(r"\b(?:packaging|package|pack|box|bottle|blister|ampoule|ampule|vial|tablet\w*|capsule\w*|syringe|injection pen|prefilled pen|carton|drug label|medication label|pill bottle)\b")
# Search synonyms are not proof of product identity.
BRANDS={"gliclazide":["Diamicron","Diabeton"],"acetazolamide":["Diamox"],"bosentan":["Tracleer"],"cilostazol":["Pletal"],"ethambutol":["Myambutol"],"liothyronine":["Cytomel"],"prazosin":["Minipress"],"tolterodine":["Detrol","Detrusitol"],"ambrisentan":["Letairis","Volibris"],"betaxolol":["Betoptic","Kerlone"],"cenobamate":["Xcopri","Ontozry"],"cyclosporine":["Neoral","Sandimmune"],"desipramine":["Norpramin"],"doxylamine":["Unisom SleepTabs","Donormyl"],"flecainide":["Tambocor"],"griseofulvin":["Gris Peg"],"lubiprostone":["Amitiza"],"minoxidil":["Rogaine","Regaine"],"olmesartan":["Benicar","Olmetec"],"posaconazole":["Noxafil"],"raltegravir":["Isentress"],"saxagliptin":["Onglyza"],"tofacitinib":["Xeljanz"],"chloramphenicol":["Chloromycetin"],"solifenacin":["Vesicare"],"alfuzosin":["Uroxatral","Xatral"],"ethosuximide":["Zarontin"],"probenecid":["Benemid"],"ursodiol":["Ursofalk","Actigall","ursodeoxycholic acid"],"aminophylline":["Euphyllin"],"bicalutamide":["Casodex"],"chlorambucil":["Leukeran"],"cyproheptadine":["Periactin"],"desmopressin":["DDAVP","Minirin"],"dronedarone":["Multaq"],"everolimus":["Afinitor","Zortress"],"flurbiprofen":["Ansaid"],"guaifenesin":["Mucinex"],"labetalol":["Trandate"],"macitentan":["Opsumit"],"moxidectin":[],"ondansetron":["Zofran"],"prasugrel":["Effient","Efient"],"ribavirin":["Copegus","Rebetol"],"selegiline":["Eldepryl","Jumex","Emsam"],"torsemide":["Demadex","torasemide"],"zileuton":["Zyflo"]}
def medicine_match(page,name,ident=""):
    meta=page.get("imageinfo",[{}])[0].get("extmetadata",{})
    title=norm(page.get("title","")+" "+base.plain(meta.get("ObjectName",{}).get("value","")))
    description=norm(base.plain(meta.get("ImageDescription",{}).get("value","")))
    if PHOTO_NEGATIVE.search(title):return False
    if re.search(r"\b(?:anipryl|animal use|veterinary use|for dogs|for cats)\b",title+" "+description):return False
    names=[name]+BRANDS.get(ident,[])
    identity=any(norm(n) and (" "+norm(n)+" ") in (" "+title+" "+description+" ") for n in names)
    return bool(identity and (PHOTO_POSITIVE.search(title) or PHOTO_POSITIVE.search(description)))
def medicine_queries(name,ru,ident):
    return list(dict.fromkeys([name+" tablets packaging",name+" medicine box bottle",name+" blister pack",ru+" упаковка"]+[alias+" medication packaging" for alias in BRANDS.get(ident,[])]))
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
            result.append({"target":"medicine:"+m["id"],"kind":"photo","name":n,"queries":medicine_queries(n,m["ru"],m["id"])})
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
                if t["target"].startswith("medicine:") and not medicine_match(page,t["name"],t["target"].split(":",1)[1]):continue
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
