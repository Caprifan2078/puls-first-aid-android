#!/usr/bin/env python3
"""Exact-title medicine photo pilot. Isolated output, never edits packaged assets."""
import argparse
import json
import re
import time
import urllib.parse
from pathlib import Path
import collect_guide_media as base
from exact_media_coverage import array

# Source titles from the Commons Czech pharmaceutical-product collection.
# Ingredient match is checked against the current English file description,
# and the collector independently checks license, original SHA-1 and image decoding.
TARGETS = (
    ("cyclosporine", "Equoral 50 mg cps.jpg", ("ciclosporin", "cyclosporine")),
    ("indapamide", "Indap 2,5 mg tbl.jpg", ("indapamide", "indapamid")),
    ("pentoxifylline", "Pentomer 400 mg tbl.jpg", ("pentoxifylline", "pentoxifyllin")),
    ("propafenone", "Propanorm 150 mg tbl.jpg", ("propafenone", "propafenon")),
    ("risedronate", "Risendros 35 mg tbl.jpg", ("risedronate", "risedronic acid", "risedronat")),
    ("rabeprazole", "Zulbex 20 mg tbl.jpg", ("rabeprazole", "rabeprazol")),
    ("calcitriol", "Rocaltrol 0,25 ug tbl.jpg", ("calcitriol",)),
    ("telmisartan", "Telmisartan-ratiopharm 80 mg tbl.jpg", ("telmisartan",)),
    ("levocetirizine", "Zenaro 5 mg tbl.jpg", ("levocetirizine", "levocetirizin")),
    ("pregabalin", "Siranalen 75 mg cps.jpg", ("pregabalin",)),
    ("lansoprazole", "Lanxib 30 mg cps.jpg", ("lansoprazole", "lansoprazol")),
    ("dutasteride", "Adadut 0,5 mg cps.jpg", ("dutasteride", "dutasterid")),
)
MAX_ORIGINAL_BYTES = 48_000_000

def selected(coverage, html):
    catalog = {r["id"]: r for r in array(html, "MEDICINES")}
    baseline = coverage["medicines"]
    if set(catalog) != set(baseline) or len(catalog) != 534:
        raise ValueError("coverage inventory does not match current catalog")
    return [t for t in TARGETS if not baseline[t[0]]["local_photo"] and not baseline[t[0]]["candidate_photos"]]

def query_file(title):
    params = urllib.parse.urlencode({"action":"query","format":"json","formatversion":2,
        "titles":"File:"+title,"prop":"imageinfo","iiprop":"url|mime|size|sha1|extmetadata","maxlag":5})
    response = json.loads(base.get("https://commons.wikimedia.org/w/api.php?"+params, 2_000_000))
    pages = response.get("query",{}).get("pages",[])
    if len(pages)!=1 or pages[0].get("missing") or not pages[0].get("imageinfo"):
        raise ValueError("exact file not available")
    return pages[0]

def match_description(page, words):
    raw = page["imageinfo"][0]["extmetadata"].get("ImageDescription",{}).get("value","")
    text = base.plain(raw).casefold()
    return any(re.search(r"(?<!\w)"+re.escape(w)+r"(?!\w)",text) for w in words)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--baseline",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    if a.out.exists():
        raise ValueError("output must be a new directory")
    todo=selected(json.loads(a.baseline.read_text()),(base.ROOT/"app/src/main/assets/index.html").read_text())
    a.out.mkdir(parents=True)
    base.collector.OUT=a.out
    rows=[]; statuses=[]; used=0
    for ident,title,words in todo:
        status={"target":"medicine:"+ident,"title":title,"status":"unresolved"}
        try:
            page=query_file(title)
            if not match_description(page,words):
                raise ValueError("ingredient absent from description")
            c=base.candidate(page,"photo")
            if used+c["max_bytes"]>MAX_ORIGINAL_BYTES:
                raise ValueError("original byte budget")
            used+=c["max_bytes"]
            rec=base.collector.collect(c)
            if not rec["file"].endswith(".jpg"):
                raise ValueError("not a JPEG derivative")
            rows.append({**rec,"matches":[{"target":"medicine:"+ident,"evidence":"exact_file_description_pending_visual_review","query":title}],"status":"downloaded_and_decoded"})
            status["status"]="candidate"
        except Exception as e:
            status["error"]=str(e)[:250]
        statuses.append(status)
        print(status,flush=True)
        time.sleep(2)
    result={"review_only":rows,"targets":statuses,"selected":len(todo),"downloaded":len(rows),"clinical_approval_count":0,"attempted_original_bytes":used}
    (a.out/"report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k not in ("review_only","targets")}),flush=True)
if __name__=="__main__":
    main()
