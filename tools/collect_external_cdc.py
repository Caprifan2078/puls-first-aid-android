#!/usr/bin/env python3
"""Collect official CDC media in independent quarantine, never publish automatically."""
import argparse,hashlib,json,re,subprocess,tempfile,time
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin,urlsplit
from urllib.request import Request,urlopen,build_opener,HTTPRedirectHandler
ROOT=Path(__file__).resolve().parents[1]
HOSTS={"wwwn.cdc.gov","www.cdc.gov","cdc.gov","wcms-wp.cdc.gov","stacks.cdc.gov","www2c.cdc.gov"}
class Parser(HTMLParser):
    def __init__(self):
        super().__init__();self.links=[];self.text=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        for k in ("src","href","data-src"):
            if a.get(k):self.links.append(a[k])
    def handle_data(self,data):self.text.append(data)
def safe_url(url):
    p=urlsplit(url)
    if p.scheme!="https" or p.hostname not in HOSTS or p.username or p.password or p.port not in (None,443):raise ValueError("untrusted source")
    return url
class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return super().redirect_request(req,fp,code,msg,headers,safe_url(newurl))
def fetch(url,limit):
    req=Request(safe_url(url),headers={"User-Agent":"PULS medical media research/1.0 (public educational candidate review)"})
    with build_opener(Redirect()).open(req,timeout=35) as r:
        safe_url(r.geturl())
        data=r.read(limit+1)
        if len(data)>limit:raise ValueError("download exceeds limit")
        return data
def parse(page):
    p=Parser();p.feed(page.decode("utf-8",errors="replace"));return p
def phil_url(page,source,ident):
    p=parse(page);text=" ".join(" ".join(p.text).split()).lower()
    if "none - this image is in the public domain" not in text:raise ValueError("explicit public-domain statement absent")
    matches=[urljoin(source,x) for x in p.links if re.search(r"/PHIL_Images/"+str(ident)+r"/"+str(ident)+r"_lores\.jpg(?:$|\?)",x,re.I)]
    if not matches:raise ValueError("matching PHIL image not found")
    return safe_url(matches[0])
def video_url(page,source):
    p=parse(page)
    matches=list(dict.fromkeys(urljoin(source,x) for x in p.links if urlsplit(x).path.lower().endswith(".mp4")))
    if len(matches)!=1:raise ValueError("ambiguous or missing MP4 download")
    return safe_url(matches[0])
def digest(b):return hashlib.sha256(b).hexdigest()
def collect(queue,out):
    out.mkdir(parents=True,exist_ok=True)
    result={"review_only":[],"unresolved":[],"policy":"External quarantine; not for publication; item-specific review required"}
    for kind in ("photos","videos"):
        for item in queue[kind]:
            try:
                page=fetch(item["source"],3_000_000)
                url=phil_url(page,item["source"],item["id"]) if kind=="photos" else video_url(page,item["source"])
                raw=fetch(url,8_000_000 if kind=="photos" else 45_000_000)
                if kind=="photos" and not raw.startswith(b"\xff\xd8\xff"):raise ValueError("not JPEG")
                if kind=="videos" and raw[4:8]!=b"ftyp":raise ValueError("not MP4")
                suffix=".jpg" if kind=="photos" else ".mp4"
                name="cdc-"+str(item["id"])+suffix
                with tempfile.TemporaryDirectory() as d:
                    p=Path(d)/name;p.write_bytes(raw)
                    subprocess.run(["ffmpeg","-nostdin","-v","error","-i",str(p),"-f","null","-"],check=True,timeout=120)
                (out/name).write_bytes(raw)
                result["review_only"].append({**item,"file":name,"download_url":url,"bytes":len(raw),"sha256":digest(raw),"source_page_sha256":digest(page),"source_license":"public domain explicitly stated on PHIL page" if kind=="photos" else "CDC downloadable resource; item-specific redistribution not confirmed","clinical_approval":False,"rights_review":"pending","visual_review":"pending","publication":"blocked; external review only"})
                print("CANDIDATE",item["id"],kind,len(raw),flush=True)
            except Exception as e:
                result["unresolved"].append({"id":item["id"],"kind":kind,"error":str(e)[:300]})
                print("UNRESOLVED",item["id"],str(e)[:150],flush=True)
            finally:
                (out/"external-report.json").write_text(json.dumps(result,ensure_ascii=False,indent=2))
                time.sleep(1)
    print(json.dumps({"photos":sum(r["file"].endswith(".jpg") for r in result["review_only"]),"videos":sum(r["file"].endswith(".mp4") for r in result["review_only"]),"unresolved":len(result["unresolved"]),"approved":0}))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args()
    collect(json.loads((ROOT/"research/external-media-sources-20261130.json").read_text()),a.out)
