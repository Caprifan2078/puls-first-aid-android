#!/usr/bin/env python3
"""Build a self-contained OFFLINE review workspace from an exact QA APK.
No approval is inferred. All decisions start pending. Never modifies the APK.
"""
import argparse
import hashlib
import html
import json
import re
import shutil
import tempfile
import zipfile
from pathlib import Path
from review_guide_media import digest

PREFIX = "assets/media/review/"
BLOCKED = {("82689bebfa6a3c2fa9d6c7efbf78a5c542d60cb2.mp4", "unconscious")}
STYLE = """
body{font:16px/1.6 system-ui,sans-serif;max-width:980px;margin:auto;padding:20px;background:#101d26;color:#edf4f7}
a{color:#8ed6ff;overflow-wrap:anywhere}h1,h2,h3{line-height:1.25}
article,section{padding:16px;border:1px solid #53636b;border-radius:12px;margin:12px 0}
.warning{border:2px solid #ffbc70;padding:12px;background:#392a20}
img,video{display:block;width:auto;max-width:100%;max-height:70vh;margin:12px 0}
code,li,p{overflow-wrap:anywhere}small{color:#bfcdd3}
"""
def require(ok, message):
    if not ok:
        raise ValueError(message)

def esc(value):
    return html.escape(str(value), quote=True)

def write_page(path, title, body):
    path.write_text(
        '<!doctype html><html lang="ru"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; img-src \'self\' file:; media-src \'self\' file:; style-src \'unsafe-inline\'">'
        '<title>'+esc(title)+'</title><style>'+STYLE+'</style></head><body>'
        +body+'</body></html>', encoding="utf-8")

def guide_array(raw):
    match = re.search(r"const PAGES\s*=\s*", raw)
    require(match is not None, "Missing PAGES")
    pages, _ = json.JSONDecoder().raw_decode(raw[match.end():])
    require(isinstance(pages,list), "Invalid guides")
    result = {}
    for p in pages:
        ident = p["id"]
        require(re.fullmatch(r"[a-z0-9-]+", ident) and ident not in result, "Invalid or duplicate guide ID")
        require(isinstance(p["stepsRu"],list) and isinstance(p["stepsEn"],list) and
                len(p["stepsRu"])==len(p["stepsEn"]) and len(p["stepsRu"])>0, "Invalid bilingual steps")
        result[ident] = p
    return result

def build(apk, dossier, out, critical_only=False):
    require(not out.exists(), "Destination must not exist")
    data = json.loads(dossier.read_text(encoding="utf-8"))
    require(data.get("schema")==1 and isinstance(data.get("rows"),list), "Invalid review dossier")
    out.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(apk) as z, tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp)/"workspace"
        stage.mkdir()
        (stage/"media").mkdir()
        (stage/"guides").mkdir()
        names = z.namelist()
        require(len(names)==len(set(names)), "Duplicate APK paths")
        pages = guide_array(z.read("assets/index.html").decode("utf-8"))
        manifest = json.loads(z.read(PREFIX+"manifest.json"))
        require(manifest.get("schema")==1 and isinstance(manifest.get("review_only"),list), "Invalid packaged manifest")
        records = {}
        for r in manifest["review_only"]:
            name = r["file"]
            require(re.fullmatch(r"[a-f0-9]{40}\.(jpg|mp4)",name) and name not in records, "Unsafe or duplicate media name")
            require(r.get("clinical_approval") is False and r.get("rights_review")=="pending" and r.get("visual_review")=="pending", "Unexpected approval state")
            records[name] = r
        selected = {i:p for i,p in pages.items() if not critical_only or p.get("level")=="critical"}
        groups = {i:[] for i in selected}
        seen = set()
        extracted = set()
        decisions = []
        # Every association is tied to the exact guide and actual local media bytes.
        for row in data["rows"]:
            ident,name = row.get("topic"),row.get("file")
            require(ident in pages and name in records and (name,ident) not in seen, "Unknown or duplicate association")
            require((name,ident) not in BLOCKED, "Blocked media association")
            seen.add((name,ident))
            r,p = records[name],pages[ident]
            require(any(l.get("group")=="guide" and l.get("id")=="guide:"+ident for l in r.get("labels",[])), "Association absent from packaged manifest")
            require(row.get("media_sha256")==r["sha256"] and row.get("guide_sha256")==digest(p), "Stale dossier")
            require(row.get("decision")=="pending", "Workspace accepts pending dossiers only")
            require(row.get("format")==("photo" if name.endswith(".jpg") else "video"), "Media format mismatch")
            if ident not in selected:
                continue
            if name not in extracted:
                info = z.getinfo(PREFIX+name)
                require(info.file_size==r["bytes"] and info.file_size>0, "Media size mismatch")
                dest = stage/"media"/name
                sha = hashlib.sha256()
                with z.open(info) as source, dest.open("wb") as target:
                    for chunk in iter(lambda:source.read(1024*1024),b""):
                        sha.update(chunk)
                        target.write(chunk)
                require(sha.hexdigest()==r["sha256"], "Media digest mismatch: "+name)
                extracted.add(name)
            groups[ident].append((name,r))
            # Only identity and pending state are retained; never copy claimed approvals.
            decisions.append({
                "file":name,"topic":ident,"media_sha256":r["sha256"],"guide_sha256":digest(p),
                "decision":"pending","medical_review_ref":"","rights_review_ref":"","visual_review_ref":"",
                "caption_ru":"","caption_en":"","step_index":None
            })
        expected={(name,l["id"][6:]) for name,r in records.items() for l in r.get("labels",[])
                  if l.get("group")=="guide" and l.get("id","").startswith("guide:") and l["id"][6:] in pages} - BLOCKED
        require(seen==expected, "Dossier omits packaged candidate associations")
        warning = '<p class="warning"><b>НЕ ДЛЯ ОКАЗАНИЯ ПОМОЩИ / NOT FOR FIRST AID.</b> Материалы не прошли независимую проверку. Не считайте совпадение темы доказательством правильности действий. / Pending independent review. A topic match does not establish medical correctness.</p>'
        links=[]
        missing_photo=missing_video=0
        for ident,p in sorted(selected.items(),key=lambda x:(x[1].get("level")!="critical",x[0])):
            rows=groups[ident]
            photos=sum(n.endswith(".jpg") for n,_ in rows)
            videos=len(rows)-photos
            missing_photo+=photos==0
            missing_video+=videos==0
            heading=esc(p["ru"])+" / "+esc(p["en"])
            links.append('<li><a href="guides/'+ident+'.html">'+heading+'</a> · '+esc(p.get("level",""))+' · '+str(photos)+' фото / '+str(videos)+' видео</li>')
            body='<p><a href="../index.html">← Все темы / All topics</a></p>'+warning+'<h1>'+heading+'</h1><h2>Точные шаги / Exact steps</h2><ol>'
            for ru,en in zip(p["stepsRu"],p["stepsEn"]):
                body+='<li>'+esc(ru)+'<br><small lang="en">'+esc(en)+'</small></li>'
            body+='</ol><p><b>Чего нельзя делать / What to avoid:</b> '+esc(p.get("avoidRu",""))+'<br>'+esc(p.get("avoidEn",""))+'</p>'
            body+='<h2>Локальные кандидаты / Local candidates</h2>'
            if not rows:
                body+='<p>Нет кандидатов / No candidates</p>'
            for name,r in rows:
                media=('<img loading="lazy" src="../media/'+name+'" alt="Review candidate">' if name.endswith(".jpg") else
                       '<video controls preload="none" playsinline src="../media/'+name+'"></video>')
                body+='<article><h3>'+esc(r.get("title",name))+'</h3>'+media+'<p><code>'+name+'</code></p>'
                for key in ("author","license","license_url","source","modifications","sha256"):
                    body+='<p><b>'+key+':</b> '+esc(r.get(key,""))+'</p>'
                body+='</article>'
            write_page(stage/"guides"/(ident+".html"),p["ru"],body)
        summary={"guides":len(selected),"unique_media":len(extracted),"associations":len(decisions),
                 "missing_photo_topics":missing_photo,"missing_video_topics":missing_video,"approved":0}
        write_page(stage/"index.html","ПУЛЬС · независимая проверка",warning+
            '<h1>ПУЛЬС · Офлайн-проверка медиа</h1><p>Все файлы открываются локально. Источники указаны текстом. Решения заполняются отдельно в decisions.json; автоматического допуска нет.</p>'+
            '<p>'+esc(json.dumps(summary,ensure_ascii=False))+'</p><ul>'+"".join(links)+'</ul>')
        (stage/"decisions.json").write_text(json.dumps({"schema":1,"rows":decisions},ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        (stage/"summary.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        # Rename only after every check succeeds; no partial workspace is published.
        require(not out.exists(), "Destination appeared during build")
        stage.rename(out)
        return summary

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--apk",type=Path,required=True)
    p.add_argument("--dossier",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--critical-only",action="store_true")
    a=p.parse_args()
    print(json.dumps(build(a.apk,a.dossier,a.out,a.critical_only),ensure_ascii=False))
