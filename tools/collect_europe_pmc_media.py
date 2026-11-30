#!/usr/bin/env python3
"""Bounded Europe PMC acquisition: article-level CC BY/CC0, exact asset binding, quarantine only."""
import argparse, hashlib, io, json, re, subprocess, tempfile, time, zipfile
from pathlib import Path, PurePosixPath
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from xml.etree import ElementTree as ET
from collect_guide_media import topics, search_terms
ROOT=Path(__file__).resolve().parents[1]
API="https://www.ebi.ac.uk/europepmc/webservices/rest/"
SHARDS=8
MAX_ARTICLE_ZIP=45_000_000
MAX_MEDIA=20_000_000
MAX_SHARD_BYTES=90_000_000
LICENSE=re.compile(r"^https?://creativecommons\.org/(?:licenses/by/(?:2\.0|2\.5|3\.0|4\.0)|publicdomain/zero/1\.0)/?$")
EXCLUDED=re.compile(r"\b(?:reproduced|reprinted|adapted from|third.party|permission|copyright|courtesy|all rights reserved|patient photograph|identifiable patient)\b",re.I)
PHOTO_HINT=re.compile(r"\b(?:photograph\w*|photo\w*|clinical image\w*|mannequin|manikin|simulation|demonstrat\w*|illustration\w*|diagram\w*|radiograph\w*|ultrasound|image\w*)\b",re.I)
VIDEO_HINT=re.compile(r"\b(?:video\w*|movie\w*|animation\w*|demonstrat\w*)\b",re.I)
XLINK="{http://www.w3.org/1999/xlink}href"
def checked_url(url):
    p=urlsplit(url)
    if p.scheme!="https" or p.hostname!="www.ebi.ac.uk" or p.username or p.password or p.port not in (None,443) or not p.path.startswith("/europepmc/webservices/rest/"):raise ValueError("untrusted API URL")
    return url
class NoForeignRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return super().redirect_request(req,fp,code,msg,headers,checked_url(newurl))
def get(url,limit):
    req=Request(checked_url(url),headers={"User-Agent":"PULS educational medical media review/1.0"})
    with build_opener(NoForeignRedirect()).open(req,timeout=40) as r:
        checked_url(r.geturl());data=r.read(limit+1)
        if len(data)>limit:raise ValueError("response limit exceeded")
        return data
def xml(data):
    if b"<!ENTITY" in data.upper():raise ValueError("XML entity declarations not permitted")
    return ET.fromstring(data)
def plain(node):
    return " ".join(" ".join(node.itertext()).split()) if node is not None else ""
def licence(root):
    perms=root.findall("./front/article-meta/permissions/license")
    links=[n.get(XLINK,"") for n in perms]
    if not links or any(not LICENSE.fullmatch(x) for x in links):raise ValueError("no explicit allowed article-level CC BY or CC0 licence")
    return links[0]
def media_bindings(root,kind):
    result=[]
    # Only explicitly captioned and linked assets, no arbitrary files or patient identifiers in UI.
    for node in root.findall(".//fig")+root.findall(".//supplementary-material"):
        cap=plain(node.find("caption"))
        if not cap or EXCLUDED.search(plain(node)):continue
        if node.findall(".//permissions"):continue
        if not (PHOTO_HINT if kind=="photo" else VIDEO_HINT).search(cap):continue
        for el in node.iter():
            href=el.get(XLINK,"")
            if not href or "/" in href or "\\" in href or not re.fullmatch(r"[A-Za-z0-9_.-]{1,180}",href):continue
            ext=PurePosixPath(href).suffix.lower()
            if ext not in ((".jpg",".jpeg",".png") if kind=="photo" else (".mp4",".webm",".mov",".avi")):continue
            result.append((href,cap[:700]))
    return list(dict.fromkeys(result))
def read_asset(z,name):
    matches=[i for i in z.infolist() if PurePosixPath(i.filename).name==name and not i.is_dir()]
    if len(matches)!=1:raise ValueError("missing or ambiguous referenced archive asset")
    i=matches[0]
    if i.file_size<1024 or i.file_size>MAX_MEDIA:raise ValueError("media size outside bounds")
    if i.file_size>max(1,i.compress_size)*200:raise ValueError("compression ratio")
    with z.open(i) as f:data=f.read(MAX_MEDIA+1)
    if len(data)!=i.file_size:raise ValueError("asset length mismatch")
    return data
def author(root):
    names=[]
    for n in root.findall("./front/article-meta/contrib-group/contrib"):
        name=plain(n.find("name")) or plain(n.find("collab"))
        if name:names.append(name)
    return "; ".join(names)[:1000]
def acquire(tasks,out):
    out.mkdir(parents=True,exist_ok=True);records=[];unresolved=[];used=0
    for task in tasks:
        target,kind,term=task["target"],task["kind"],task["term"]
        found=False;errors=[]
        try:
            q='TITLE_ABS:"'+term.replace('"','')+'" AND OPEN_ACCESS:Y AND HAS_PMC:Y'
            response=json.loads(get(API+"search?"+urlencode({"query":q,"format":"json","pageSize":8,"resultType":"core"}),2_000_000))
            for paper in response.get("resultList",{}).get("result",[])[:5]:
                if found or used>=MAX_SHARD_BYTES:break
                pmcid=paper.get("pmcid","")
                if not re.fullmatch(r"PMC[0-9]+",pmcid):continue
                if paper.get("pubType","").lower().find("retract")>=0 or "retract" in paper.get("title","").lower():continue
                try:
                    root=xml(get(API+pmcid+"/fullTextXML",5_000_000));lic=licence(root);credit=author(root)
                    if not credit:raise ValueError("missing author")
                    bindings=media_bindings(root,kind)
                    if not bindings:continue
                    # No remote arbitrary URLs; use documented ZIP API with bounded read.
                    rawzip=get(API+pmcid+"/supplementaryFiles?includeInlineImage=true",MAX_ARTICLE_ZIP)
                    with zipfile.ZipFile(io.BytesIO(rawzip)) as z:
                        for href,caption in bindings[:4]:
                            try:
                                raw=read_asset(z,href)
                                if used+len(raw)>MAX_SHARD_BYTES:raise ValueError("shard budget")
                                if kind=="photo" and not raw.startswith((b"\xff\xd8\xff",b"\x89PNG\r\n\x1a\n")):raise ValueError("image signature")
                                digest=hashlib.sha256(raw).hexdigest();name=digest+PurePosixPath(href).suffix.lower()
                                with tempfile.TemporaryDirectory() as d:
                                    p=Path(d)/name;p.write_bytes(raw)
                                    subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(p),"-f","null","-"],check=True,timeout=90)
                                (out/name).write_bytes(raw)
                                records.append({"target":target,"kind":kind,"file":name,"bytes":len(raw),"sha256":digest,"source":"https://europepmc.org/articles/"+pmcid,"article":pmcid,"title":paper.get("title",""),"author":credit,"license_url":lic,"caption_original":caption,"original_filename":href,"clinical_approval":False,"rights_review":"pending","privacy_review":"pending","visual_review":"pending","publication":"external quarantine only"})
                                used+=len(raw);found=True;break
                            except Exception as e:errors.append(str(e)[:140])
                except Exception as e:errors.append(str(e)[:140])
                finally:time.sleep(1)
        except Exception as e:errors.append(str(e)[:140])
        if not found:unresolved.append({"target":target,"kind":kind,"errors":errors[-8:]})
        print(target,kind,"candidate" if found else "unresolved",flush=True)
        (out/"epmc-report.json").write_text(json.dumps({"review_only":records,"unresolved":unresolved,"attempted":len(records)+len(unresolved),"approved":0},ensure_ascii=False,indent=2))
        time.sleep(1)
    if not tasks:(out/"epmc-report.json").write_text(json.dumps({"review_only":[],"unresolved":[],"attempted":0,"approved":0}))
def task_list(baseline):
    data=json.loads(baseline.read_text())
    by_id={r["id"]:r for r in topics()}
    # Every existing guide gets one photo discovery attempt; additionally seek each outstanding guide format.
    work={( "guide:"+r["id"],"photo"):{"target":"guide:"+r["id"],"kind":"photo","term":search_terms(r)} for r in by_id.values()}
    for row in data["unresolved"]:
        target=row["target"];kind=row["kind"]
        if target.startswith("guide:") and target.split(":",1)[1] in by_id:
            r=by_id[target.split(":",1)[1]]
            work[(target,kind)]={"target":target,"kind":kind,"term":search_terms(r)}
    return sorted(work.values(),key=lambda t:(t["kind"]!="video",t["target"]))
def main():
    p=argparse.ArgumentParser();p.add_argument("--baseline",type=Path,required=True);p.add_argument("--shard",type=int,choices=range(SHARDS),required=True);a=p.parse_args()
    work=task_list(a.baseline)
    print("Total discovery targets:",len(work),flush=True)
    acquire(work[a.shard::SHARDS],ROOT/"epmc-external-review"/str(a.shard))
if __name__=="__main__":main()
