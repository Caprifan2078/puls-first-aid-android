#!/usr/bin/env python3
"""Topic-first Commons acquisition; isolated candidates, never clinical approval."""
import argparse, hashlib, json, re, time, urllib.parse
from pathlib import Path
from collect_ui_medicine_photos import get, plain, normalize_license
from audit_media_rights import validate_license_metadata
import collect_first_aid_review as collector

ROOT=Path(__file__).resolve().parents[1]
QUEUE=ROOT/"research/guide-media-review-queue-20261127.json"
SHARDS=8
PHOTO_LIMIT=8_000_000
VIDEO_LIMIT=20_000_000
BUDGET=180_000_000
KINDS={"photo":{"image/jpeg","image/png"},"video":{"video/webm","video/ogg","application/ogg","video/mp4"}}
# Condition-specific search vocabulary. No generic first-aid fallback or automatic clinical claims.
TERMS={
"cpr":"cardiopulmonary resuscitation","stroke":"stroke FAST signs","heart":"myocardial infarction symptoms","bleeding":"hemorrhage first aid pressure","choking":"choking first aid","seizure":"epileptic seizure first aid","anaphylaxis":"anaphylaxis epinephrine autoinjector","poison":"poisoning first aid","burn":"thermal burn first aid","wound":"minor wound dressing","asthma":"asthma inhaler spacer","lowbloodsugar":"hypoglycemia symptoms","child":"infant emergency assessment","faint":"syncope first aid","unconscious":"recovery position first aid","headinjury":"head injury first aid","spine":"spinal injury first aid","animalbite":"animal bite wound","insect":"insect sting","tick":"tick removal","vomit":"vomiting","diarrhea":"diarrhea dehydration","abdominal":"abdominal pain","eye":"foreign body eye","chemical":"chemical burn first aid","electric":"electrical injury first aid","cold":"hypothermia","panic":"panic attack","tooth":"toothache","childfever":"child fever thermometer","eyebleeding":"eye trauma","dentalavulsion":"tooth avulsion","infant-choking":"infant choking first aid","child-cpr":"infant child cardiopulmonary resuscitation","co-poison":"carbon monoxide poisoning","battery-ingestion":"button battery ingestion","pulmonary-embolism":"pulmonary embolism","dka":"diabetic ketoacidosis","ectopic":"ectopic pregnancy","testicular-pain":"testicular torsion","shock":"circulatory shock","chest-wound":"open chest wound first aid","opioid-overdose":"opioid overdose naloxone","snakebite":"snakebite first aid","croup":"croup stridor","gi-bleeding":"gastrointestinal bleeding","rabies-exposure":"rabies exposure animal bite","thunderclap":"thunderclap headache","retinal-warning":"retinal detachment","cauda-equina":"cauda equina syndrome","pregnancy-warning":"preeclampsia symptoms","adrenal-crisis":"adrenal crisis","severe-abdominal":"acute abdomen","head-injury-anticoagulant":"head injury anticoagulant","chemical-eye":"eye irrigation chemical injury","dvt":"deep vein thrombosis","dental-abscess":"dental abscess","sudden-hearing":"sudden sensorineural hearing loss","wound-infection":"infected wound","toxic-shock":"toxic shock syndrome","hip-fracture":"hip fracture","shoulder-dislocation":"shoulder dislocation","compartment":"compartment syndrome","rib-injury":"rib fracture","broken-nose":"nasal fracture","hemoptysis":"hemoptysis","bronchiolitis":"infant bronchiolitis","severe-dehydration":"severe dehydration","kidney-infection":"pyelonephritis","acute-pancreatitis":"acute pancreatitis","acute-confusion":"delirium acute confusion","drug-rash":"drug eruption blistering","sickle-crisis":"sickle cell crisis","appendicitis":"appendicitis","battery-ear-nose":"button battery nasal foreign body","postpartum-bleeding":"postpartum hemorrhage","pregnancy-bleeding":"vaginal bleeding pregnancy","newborn-jaundice":"neonatal jaundice","urinary-retention":"urinary retention","embedded-object":"impaled object first aid","wrist-fracture":"distal radius fracture","ankle-fracture":"ankle fracture","intussusception":"intussusception infant","blood-urine":"hematuria","kidney-stone":"kidney stone","hernia-emergency":"incarcerated hernia","swallowed-object":"foreign body ingestion","aed":"automated external defibrillator","tia":"transient ischemic attack","double-vision":"diplopia","angioedema":"angioedema","hives":"urticaria","septic-joint":"septic arthritis","rectal-bleeding":"rectal bleeding","priapism":"priapism medical illustration","marine-sting":"jellyfish sting","nose-ear-object":"nasal ear foreign body","smoke-inhalation":"smoke inhalation injury","needlestick":"needlestick injury","dirty-puncture":"puncture wound","broken-tooth":"tooth fracture","eardrum-injury":"tympanic membrane perforation","contact-lens-eye":"contact lens keratitis","child-green-vomit":"bilious vomiting infant","diabetic-foot-wound":"diabetic foot ulcer","tourniquet":"tourniquet first aid training","imminent-birth":"emergency childbirth","cord-prolapse":"umbilical cord prolapse","reduced-fetal-movement":"reduced fetal movement","kneecap-dislocation":"patellar dislocation","finger-fracture":"finger fracture","toe-fracture":"toe fracture","achilles-rupture":"Achilles tendon rupture","paracetamol-overdose":"paracetamol overdose","bowel-obstruction":"intestinal obstruction","scene-safety":"first aid scene safety","traffic-collision":"road traffic collision first aid","aortic-aneurysm":"abdominal aortic aneurysm","hyperglycemia":"hyperglycemia","whooping-cough":"pertussis infant","child-asthma":"child asthma inhaler","acute-glaucoma":"acute angle closure glaucoma","chemo-fever":"febrile neutropenia","jaw-injury":"mandibular fracture","mushroom-poisoning":"mushroom poisoning","severe-hypoglycaemia":"severe hypoglycemia glucagon","neck-compression":"strangulation injury medical","nonblanching-rash":"non blanching petechial rash","infant-dehydration":"infant dehydration","shingles-eye":"herpes zoster ophthalmicus","uveitis-warning":"uveitis","hand-foot-mouth":"hand foot mouth disease","chickenpox-risk":"varicella chickenpox","cellulitis":"cellulitis skin","breast-abscess":"breast abscess","pneumonia-warning":"pneumonia","ear-infection-warning":"otitis media"
}

def topics(path=QUEUE):
    rows=json.loads(path.read_text(encoding="utf-8"))["records"]
    if len(rows)!=162 or len({r["id"] for r in rows})!=len(rows):raise ValueError("unexpected guide inventory")
    return sorted(rows,key=lambda r:(r["priority"]!="critical",r["id"]))

def search_terms(row):
    return TERMS.get(row["id"],row["id"].replace("-"," "))

def search(row,kind):
    term=search_terms(row)
    query=urllib.parse.urlencode({"action":"query","format":"json","formatversion":2,"generator":"search","gsrnamespace":6,"gsrlimit":12,"gsrsearch":term+" filetype:"+("bitmap" if kind=="photo" else "video"),"prop":"imageinfo","iiprop":"url|mime|size|sha1|extmetadata","maxlag":5})
    data=json.loads(get("https://commons.wikimedia.org/w/api.php?"+query,4_000_000))
    if "error" in data:raise ValueError(str(data["error"])[:200])
    return sorted(data.get("query",{}).get("pages",[]),key=lambda p:p.get("index",999))

def candidate(page,kind):
    info=page["imageinfo"][0]; meta=info["extmetadata"]
    field=lambda k:plain(meta.get(k,{}).get("value",""))
    lic=normalize_license(field("LicenseShortName"))
    if lic.lower()=="cc by-sa 3.0 fr":lic="CC BY-SA 3.0 FR"
    validate_license_metadata(lic,field("LicenseUrl"),lic)
    limit=PHOTO_LIMIT if kind=="photo" else VIDEO_LIMIT
    if info["mime"] not in KINDS[kind] or not 1024<=info["size"]<=limit:raise ValueError("MIME/size")
    if not (field("Attribution") or field("Artist")):raise ValueError("author missing")
    title=page["title"]
    if not title.startswith("File:"):raise ValueError("not a file")
    sha=info["sha1"].lower()
    if not re.fullmatch("[a-f0-9]{40}",sha):sha=format(int(sha,36),"040x")
    if not re.fullmatch("[a-f0-9]{40}",sha):raise ValueError("digest")
    return {"id":"guide-"+sha,"file":title[5:],"license":lic,"reviewed_original_sha1":sha,"max_bytes":info["size"]}

def acquire(shard,out):
    out.mkdir(parents=True,exist_ok=True);collector.OUT=out
    records={};report=[];used=0
    for row in topics()[shard::SHARDS]:
        topic="guide:"+row["id"]
        status={"topic":topic,"priority":row["priority"],"query":search_terms(row),"photo":[],"video":[],"errors":[]}
        for kind in ("photo","video"):
            try: pages=search(row,kind)
            except Exception as exc:
                status["errors"].append(kind+": search: "+str(exc)[:150]);continue
            for page in pages:
                if len(status[kind]) >= (2 if kind=="photo" else 1):break
                try:
                    c=candidate(page,kind);sha=c["reviewed_original_sha1"]
                    # A shared file is counted only once per shard; all associations are retained as unverified.
                    if sha not in records:
                        if used+c["max_bytes"]>BUDGET:raise ValueError("shard budget")
                        used+=c["max_bytes"]
                        try: rec=collector.collect(c)
                        except Exception:
                            for ext in ("jpg","mp4"):(out/(c["id"]+"."+ext)).unlink(missing_ok=True)
                            raise
                        if not rec["file"].endswith(".jpg" if kind=="photo" else ".mp4"):raise ValueError("wrong derivative")
                        records[sha]={**rec,"matches":[],"status":"downloaded_and_decoded"}
                    match={"target":topic,"evidence":"topic_search_unreviewed","query":status["query"]}
                    if match not in records[sha]["matches"]:records[sha]["matches"].append(match)
                    if sha not in status[kind]:status[kind].append(sha)
                except Exception as exc:status["errors"].append(kind+": "+str(exc)[:140])
                time.sleep(1)
            time.sleep(1)
        report.append(status)
        print(topic,"photos",len(status["photo"]),"videos",len(status["video"]),flush=True)
        (out/"report.json").write_text(json.dumps({"review_only":list(records.values()),"topics":report,"attempted_bytes":used},ensure_ascii=False,indent=2),encoding="utf-8")
    return report

def summarize(root):
    reports=[json.loads(p.read_text(encoding="utf-8")) for p in sorted(root.rglob("report.json"))]
    rows=[x for r in reports for x in r["topics"]];expected={ "guide:"+r["id"] for r in topics()}
    if len(rows)!=len(expected) or {r["topic"] for r in rows}!=expected:raise ValueError("incomplete or duplicate shard reports")
    return {"guides":len(rows),"photo_targets":sum(bool(r["photo"]) for r in rows),"video_targets":sum(bool(r["video"]) for r in rows),"critical_photo_targets":sum(r["priority"]=="critical" and bool(r["photo"]) for r in rows),"critical_video_targets":sum(r["priority"]=="critical" and bool(r["video"]) for r in rows),"missing_photos":[r["topic"] for r in rows if not r["photo"]],"missing_videos":[r["topic"] for r in rows if not r["video"]],"clinical_approval":0,"topics":rows}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--shard",type=int);p.add_argument("--summarize",type=Path);a=p.parse_args()
    if a.summarize:
        result=summarize(a.summarize)
        (ROOT/"guide-media-coverage.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps({k:v for k,v in result.items() if isinstance(v,int)}))
    elif a.shard is not None and 0<=a.shard<SHARDS:acquire(a.shard,ROOT/"guide-review"/str(a.shard))
    else:p.error("specify valid shard or summary directory")
