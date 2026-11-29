#!/usr/bin/env python3
"""Third pass: specifically target the remaining guide-format gaps in review-only storage."""
import argparse,json
from pathlib import Path
from unittest.mock import patch
import collect_guide_gaps as gap
import collect_guide_media as base

ROOT=base.ROOT
PRIOR_ALTERNATIVES=gap.alternatives
# Additional terms intentionally distinct from earlier searches. Still require visual review.
TERMS={
"infant-choking":["baby choking back blows mannequin","infant choking chest thrust mannequin","Säugling Fremdkörper Atemwege","étouffement nourrisson premiers secours"],
"head-injury-anticoagulant":["anticoagulant traumatic intracranial bleeding","head trauma blood thinners","Schädel Hirn Trauma Antikoagulation","traumatisme crânien anticoagulants"],
"battery-ear-nose":["button battery lodged nose radiograph","button battery ear canal","Knopfzelle Nase Fremdkörper","pile bouton nez oreille"],
"child-green-vomit":["neonatal bilious emesis","green vomiting newborn malrotation","bilious vomiting pediatric","vomissements bilieux nourrisson"],
"contact-lens-eye":["contact lens related microbial keratitis","contact lens corneal ulcer","Kontaktlinsen Keratitis","kératite lentilles contact"],
"bronchiolitis":["respiratory syncytial virus bronchiolitis infant","infant bronchiolitis breathing","Säugling Bronchiolitis","bronchiolite nourrisson"],
"cord-prolapse":["obstetric cord prolapse simulation","Nabelschnurvorfall","prolapsus cordon ombilical"],
"epiglottitis":["supraglottitis","Kehldeckelentzündung","épiglottite"],
"diabetic-foot-wound":["diabetic foot ulcer care","diabetisches Fußsyndrom","pied diabétique"],
"hand-foot-mouth":["enterovirus hand foot mouth","Hand Fuß Mund Krankheit","syndrome pieds mains bouche"],
"infant-dehydration":["pediatric dehydration","Dehydratation Säugling","déshydratation nourrisson"],
"motion-sickness":["seasickness","Reisekrankheit","mal des transports"],
"septic-joint":["infectious arthritis","septische Arthritis","arthrite septique"],
"wound-infection":["wound infection signs","Wundinfektion","infection plaie"],
"acute-pancreatitis":["acute pancreatic inflammation","akute Pankreatitis","pancréatite aiguë"],
"testicular-pain":["testicular torsion animation","Hodentorsion","torsion testiculaire"],
"child":["infant assessment warning signs","pediatric emergency assessment","évaluation nourrisson urgence"],
"mushroom-poisoning":["poisonous mushroom intoxication","Pilzvergiftung","intoxication champignons"],
"pregnancy-bleeding":["antepartum hemorrhage","Blutung Schwangerschaft","hémorragie grossesse"],
"wrist-fracture":["Colles fracture","Handgelenkfraktur","fracture poignet"],
"adrenal-crisis":["Addisonian crisis","Addison Krise","crise addisonienne"],
"child-asthma":["pediatric inhaler technique","Asthma Kind Inhalation","asthme enfant"],
"croup":["pseudocroup","Pseudokrupp","laryngite striduleuse"],
"gi-bleeding":["hematemesis melena","gastrointestinale Blutung","hémorragie digestive"],
"intussusception":["bowel invagination","Darminvagination","invagination intestinale"],
"severe-hypoglycaemia":["glucagon injection training","schwere Hypoglykämie","hypoglycémie sévère"],
"thunderclap":["sudden severe headache","Donnerschlagkopfschmerz","céphalée coup de tonnerre"],
"breast-abscess":["mammary abscess","Brustabszess","abcès mammaire"],
"needlestick":["needle stick injury prevention","Nadelstichverletzung","accident exposition sang"],
"priapism":["Priapismus","priapisme"],
"shingles-eye":["ophthalmic shingles","Herpes zoster ophthalmicus animation","zona ophtalmique"],
"battery-ingestion":["button battery swallowing","Knopfzelle verschluckt","ingestion pile bouton"],
"child-cpr":["pediatric basic life support","Kinderreanimation","réanimation cardiopulmonaire enfant"],
"newborn-jaundice":["neonatal hyperbilirubinemia","Neugeborenengelbsucht","ictère néonatal"],
"rabies-exposure":["rabies prevention bite exposure","Tollwut Biss","rage morsure"],
"shoulder-dislocation":["glenohumeral dislocation","Schulterluxation","luxation épaule"],
"tourniquet":["tourniquet training mannequin","Abbindesystem Erste Hilfe","garrot hémostatique"],
"broken-tooth":["dental crown fracture","Zahnfraktur","fracture dentaire"],
"dvt":["venous thrombosis","tiefe Venenthrombose","thrombose veineuse profonde"],
"finger-fracture":["phalangeal fracture","Fingerfraktur","fracture doigt"],
"kneecap-dislocation":["patella dislocation","Patellaluxation","luxation rotule"],
"nose-ear-object":["nasal foreign body","Fremdkörper Nase Ohr","corps étranger nez oreille"],
"rectal-bleeding":["hematochezia","rektale Blutung","rectorragie"],
"sprain":["ligament injury ankle","Sprunggelenkdistorsion","entorse cheville"],
"uveitis-warning":["anterior uveitis","Iritis","uvéite antérieure"],
"smoke-inhalation":["inhalation burn","Rauchgasinhalation","inhalation fumée"],
"reduced-fetal-movement":["decreased fetal activity","verminderte Kindsbewegungen","diminution mouvements foetaux"],
"ankle-fracture":["malleolar fracture","Sprunggelenkfraktur","fracture cheville"],
"cellulitis":["bacterial skin infection cellulitis","érysipèle cellulite infectieuse"],
"dental-abscess":["periapical abscess","Zahnabszess","abcès dentaire"],
"eardrum-injury":["perforated eardrum","Trommelfellperforation","perforation tympan"],
"friction-blister":["skin friction blister","Reibungsblase","ampoule frottement"],
"whooping-cough":["pertussis cough infant","Keuchhusten Säugling","coqueluche nourrisson"],
"angioedema":["Quincke edema","Quincke Ödem","œdème Quincke"],
"compartment":["acute compartment syndrome","Kompartmentsyndrom","syndrome des loges"],
"hip-fracture":["femoral neck fracture","Schenkelhalsfraktur","fracture col fémur"],
"chemo-fever":["chemotherapy neutropenic sepsis","neutropenisches Fieber","neutropénie fébrile"],
"dentalavulsion":["avulsed tooth","Zahnavulsion","avulsion dentaire"],
"hyperglycemia":["high blood glucose","Hyperglykämie","hyperglycémie"],
"mastoiditis":["mastoid infection","Mastoiditis","mastoïdite"],
"paracetamol-overdose":["acetaminophen toxicity","Paracetamolvergiftung","intoxication paracétamol"],
"rib-injury":["rib fracture trauma","Rippenfraktur","fracture côte"],
"swallowed-object":["ingested foreign body","Fremdkörper verschluckt","ingestion corps étranger"]
}
def terms(row):
    prior={base.search_terms(row),*PRIOR_ALTERNATIVES(row)}
    return list(dict.fromkeys(t for t in TERMS.get(row["id"],[]) if t not in prior))
def run(shard,out,previous):
    with patch.object(gap,"alternatives",side_effect=terms):
        return gap.run(shard,out,previous)
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--baseline",type=Path,required=True);p.add_argument("--shard",type=int);p.add_argument("--merge",type=Path);a=p.parse_args();old=gap.baseline(a.baseline)
    if a.merge:
        result=gap.merge(old,a.merge)
        (ROOT/"guide-media-final-coverage.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
        print(json.dumps({k:v for k,v in result.items() if k!="topics"},ensure_ascii=False))
    elif a.shard is not None and 0<=a.shard<gap.SHARDS:
        missing=[r for r in old.values() if not r["photo"] or not r["video"]]
        by_id={r["id"]:r for r in base.topics()}
        if any(not terms(by_id[r["topic"].removeprefix("guide:")]) for r in missing):
            raise ValueError("missing targeted search terms")
        run(a.shard,ROOT/"guide-final-review"/str(a.shard),old)
    else:p.error("specify shard or merge")
