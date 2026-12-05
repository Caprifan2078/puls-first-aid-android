#!/usr/bin/env python3
"""Exact-title medicine photo pilot. Isolated output, never edits packaged assets."""
import argparse
import json
import hashlib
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
    entries = array(html, "MEDICINES")
    baseline = coverage["medicines"]
    if not isinstance(entries, list) or not isinstance(baseline, dict) or len(entries) != 534:
        raise ValueError("invalid coverage inventory shape")
    ids = [r.get("id") if isinstance(r, dict) else None for r in entries]
    if any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids) or set(ids) != set(baseline):
        raise ValueError("coverage inventory does not match current catalog")
    if any(t[0] not in baseline for t in TARGETS):
        raise ValueError("pilot target missing from catalog")
    for r in baseline.values():
        if (not isinstance(r, dict) or type(r.get("local_photo")) is not bool
                or type(r.get("candidate_photos")) is not int or r["candidate_photos"] < 0):
            raise ValueError("invalid photo coverage row")
    return [t for t in TARGETS if not baseline[t[0]]["local_photo"] and not baseline[t[0]]["candidate_photos"]]

def collect_candidate(c, out, seen):
    """Only return an intact, pending-review JPEG; never overwrite a prior result."""
    slug = c["id"]
    if not re.fullmatch(r"guide-[0-9a-f]{40}", slug) or slug in seen:
        raise ValueError("duplicate or invalid candidate identity")
    paths = [out / (slug + ext) for ext in (".jpg", ".mp4")]
    if any(p.exists() or p.is_symlink() for p in paths):
        raise ValueError("candidate output already exists")
    try:
        rec = base.collector.collect(c)
        target = paths[0]
        if (rec.get("file") != target.name or rec.get("original_sha1") != c["reviewed_original_sha1"]
                or rec.get("clinical_approval") is not False or rec.get("rights_review") != "pending"
                or rec.get("visual_review") != "pending" or rec.get("review_ref") != ""
                or not target.is_file() or target.is_symlink() or paths[1].exists() or paths[1].is_symlink()
                or type(rec.get("bytes")) is not int or rec["bytes"] <= 0
                or rec["bytes"] != target.stat().st_size
                or rec.get("sha256") != hashlib.sha256(target.read_bytes()).hexdigest()):
            raise ValueError("candidate output failed integrity or review gate")
    except Exception:
        for path in paths:
            path.unlink(missing_ok=True)
        raise
    seen.add(slug)
    return rec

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
    rows=[]; statuses=[]; used=0; seen=set()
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
            rec=collect_candidate(c,a.out,seen)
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
