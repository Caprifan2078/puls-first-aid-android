#!/usr/bin/env python3
"""Recover uncovered guide media using alternate searches, preserving review quarantine."""
import argparse,json, time
from pathlib import Path
from unittest.mock import patch
import collect_guide_media as base
from audit_media_rights import require

ROOT=base.ROOT
SHARDS=8
# Alternatives describe the condition or a specific relevant action, not a generic filler.
ALT={
"cpr":["chest compressions mannequin","cardiac arrest resuscitation training"],
"stroke":["cerebrovascular accident","stroke facial droop","BE FAST stroke"],
"heart":["heart attack","myocardial infarction animation"],
"bleeding":["direct pressure bleeding control","hemorrhage control training"],
"choking":["abdominal thrusts mannequin","airway obstruction first aid"],
"infant-choking":["infant airway obstruction","infant choking mannequin"],
"child-cpr":["pediatric resuscitation mannequin","child CPR training"],
"anaphylaxis":["adrenaline autoinjector","anaphylactic shock"],
"burn":["burn injury","burn cooling first aid"],"chemical-eye":["eye wash station","ocular chemical injury"],
"neck-compression":["non fatal strangulation","neck trauma"],"scene-safety":["emergency scene assessment","first responder scene safety"],
"unconscious":["lateral recovery position","recovery position demonstration"],
"tourniquet":["limb tourniquet application","bleeding control tourniquet trainer"],
"wound":["wound bandaging","adhesive bandage application"],
"cold":["accidental hypothermia","hypothermia warming"],
"priapism":["priapism diagram","ischemic priapism"],
"battery-ingestion":["button battery esophagus","button cell foreign body"],
"battery-ear-nose":["button battery nasal cavity","nasal button battery"],
"severe-hypoglycaemia":["glucagon emergency kit","hypoglycemia unconscious"],
"nonblanching-rash":["petechiae","purpura rash"],
"child-green-vomit":["bilious emesis","bilious vomiting neonate"],
"reduced-fetal-movement":["fetal movement monitoring","fetal kick count"],
"cord-prolapse":["umbilical cord prolapse diagram","cord presentation obstetrics"],
"imminent-birth":["out of hospital delivery","emergency delivery training"],
"chemo-fever":["neutropenic fever","febrile neutropenia oncology"],
"head-injury-anticoagulant":["intracranial hemorrhage anticoagulation","traumatic brain injury anticoagulants"],
"pregnancy-warning":["pre-eclampsia","hypertensive disorders of pregnancy"],
"eye":["corneal foreign body","ocular foreign body"],
"severe-eye-pain":["eye pain ophthalmology","ocular pain"],
"acute-glaucoma":["angle closure glaucoma","acute glaucoma"],
"sudden-hearing":["sudden deafness","sensorineural hearing loss"],
"ear-infection-warning":["middle ear infection","acute otitis media"],
"infant-dehydration":["dehydration in infants","infant dehydration clinical signs"],
"hand-foot-mouth":["hand-foot-and-mouth disease","coxsackievirus rash"],
"child-asthma":["pediatric asthma spacer","child inhaler spacer"],
"pneumonia-warning":["pneumonia clinical symptoms","pneumonia lung animation"],
"drug-rash":["cutaneous adverse drug reaction","Stevens Johnson syndrome"],
"croup":["laryngotracheitis","stridor croup"],
"motion-sickness":["kinetosis","motion sickness vestibular"],
"thunderclap":["thunderclap headache","subarachnoid hemorrhage headache"],
"jaw-injury":["jaw fracture","maxillofacial trauma"],
"faint":["syncope","vasovagal syncope"],
"seizure":["epilepsy seizure","tonic clonic seizure first aid"],
"diarrhea":["diarrhoea","oral rehydration solution"],
"snakebite":["snake envenomation","snakebite medical"],
"tick":["tick bite removal","tick forceps"],
"nosebleed":["epistaxis","nasal bleeding"],
"heatstroke":["heat stroke","exertional heat illness"],
"dehydration":["dehydration symptoms","oral rehydration"],
"sepsis":["sepsis medical","septic shock"],
"meningitis":["meningococcal meningitis","meningitis symptoms"],
"tooth":["dental pain","dental caries"],
"sprain":["ankle sprain","ligament sprain"],
"fracture":["bone fracture first aid","fracture immobilization"],
"alcohol-poisoning":["acute ethanol intoxication","alcohol intoxication"],
"opioid-overdose":["naloxone nasal spray","opioid toxicity"],
"mushroom-poisoning":["amatoxin poisoning","toxic mushroom poisoning"],
"electric":["electric injury","electrical burns"],
"chemical":["caustic chemical injury","chemical skin burn"],
"spine":["spinal trauma","spinal motion restriction"]
}

def alternatives(row):
    first=base.search_terms(row)
    title=row.get("en","").strip()
    # Keep exact condition phrases; never substitute unrelated media just to increase coverage.
    terms=ALT.get(row["id"],[])+[title,first+" medical illustration",first+" animation",first+" clinical demonstration",row.get("ru","")]
    return list(dict.fromkeys(x.strip() for x in terms if x and x.strip() and x.strip()!=first))[:6]

def baseline(path):
    data=json.loads(path.read_text(encoding="utf-8")); rows=data["topics"]
    expected={"guide:"+r["id"] for r in base.topics()}
    require(len(rows)==len(expected) and {r["topic"] for r in rows}==expected,"bad baseline topic inventory")
    return {r["topic"]:r for r in rows}

def needs(old,kind):
    return not old[kind]

def run(shard,out,previous):
    out.mkdir(parents=True,exist_ok=True);base.collector.OUT=out
    records={};report=[];used=0
    for row in base.topics()[shard::SHARDS]:
        topic="guide:"+row["id"]; old=previous[topic]
        status={"topic":topic,"priority":row["priority"],"photo":[],"video":[],"errors":[],"queries":[]}
        for kind in ("photo","video"):
            if not needs(old,kind):continue
            visited=set()
            for term in alternatives(row):
                if status[kind]:break
                status["queries"].append({"kind":kind,"term":term})
                try:
                    with patch.object(base,"search_terms",return_value=term):
                        pages=base.search(row,kind)
                except Exception as exc:
                    status["errors"].append(kind+": "+str(exc)[:130]);continue
                for page in pages:
                    try:
                        with patch.object(base,"VIDEO_LIMIT",45_000_000),patch.object(base,"PHOTO_LIMIT",20_000_000):
                            c=base.candidate(page,kind)
                        sha=c["reviewed_original_sha1"]
                        if sha in visited:continue
                        visited.add(sha)
                        if sha not in records:
                            if used+c["max_bytes"]>200_000_000:raise ValueError("shard budget")
                            used+=c["max_bytes"]
                            try:rec=base.collector.collect(c)
                            except Exception:
                                for ext in ("jpg","mp4"):(out/(c["id"]+"."+ext)).unlink(missing_ok=True)
                                raise
                            if not rec["file"].endswith(".jpg" if kind=="photo" else ".mp4"):raise ValueError("unexpected derivative")
                            records[sha]={**rec,"matches":[],"status":"downloaded_and_decoded"}
                        match={"target":topic,"evidence":"alternate_topic_search_unreviewed","query":term}
                        if match not in records[sha]["matches"]:records[sha]["matches"].append(match)
                        status[kind].append(sha);break
                    except Exception as exc:status["errors"].append(kind+": "+str(exc)[:130])
                    finally:time.sleep(1)
                time.sleep(1)
        report.append(status)
        print(topic,"new photos",len(status["photo"]),"new videos",len(status["video"]),flush=True)
        (out/"report.json").write_text(json.dumps({"review_only":list(records.values()),"topics":report,"attempted_bytes":used},ensure_ascii=False,indent=2),encoding="utf-8")
    return report

def merge(previous,root):
    reports=[json.loads(p.read_text(encoding="utf-8")) for p in sorted(root.rglob("report.json"))]
    rows=[x for r in reports for x in r["topics"]]
    require(len(rows)==len(previous) and {r["topic"] for r in rows}==set(previous),"partial or duplicate gap reports")
    result=[]
    for row in rows:
        old=previous[row["topic"]]
        require(old["priority"]==row["priority"],"priority changed")
        result.append({**row,"photo":sorted(set(old["photo"]+row["photo"])),"video":sorted(set(old["video"]+row["video"]))})
    return {"guides":len(result),"photo_targets":sum(bool(r["photo"]) for r in result),"video_targets":sum(bool(r["video"]) for r in result),"both_targets":sum(bool(r["photo"] and r["video"]) for r in result),"critical_photo_targets":sum(r["priority"]=="critical" and bool(r["photo"]) for r in result),"critical_video_targets":sum(r["priority"]=="critical" and bool(r["video"]) for r in result),"missing_photos":[r["topic"] for r in result if not r["photo"]],"missing_videos":[r["topic"] for r in result if not r["video"]],"clinical_approval":0,"topics":result}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--baseline",type=Path,required=True);p.add_argument("--shard",type=int);p.add_argument("--merge",type=Path);a=p.parse_args();old=baseline(a.baseline)
    if a.merge:
        result=merge(old,a.merge)
        (ROOT/"guide-media-gap-coverage.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps({k:v for k,v in result.items() if k!="topics"},ensure_ascii=False))
    elif a.shard is not None and 0<=a.shard<SHARDS:run(a.shard,ROOT/"guide-gap-review"/str(a.shard),old)
    else:p.error("specify shard or merge")
