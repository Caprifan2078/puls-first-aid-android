import { chromium } from "playwright";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { createReadStream } from "node:fs";
import { stat, readFile } from "node:fs/promises";
import { resolve, extname, sep } from "node:path";
const main=resolve("app/src/main/assets"),debug=resolve("app/src/debug/assets");
const rawRows=JSON.parse(await readFile(debug+"/media/review/manifest.json","utf8")).review_only;
const quarantineSource=await readFile(main+"/index.html","utf8");
const quarantine=JSON.parse(quarantineSource.split("const REVIEW_QUARANTINE=")[1].split(";")[0]);
const blocked=(r,l)=>l.group==="guide"&&Object.hasOwn(quarantine,l.id.slice(6))&&quarantine[l.id.slice(6)].includes(r.file.slice(0,16));
const hiddenFiles=new Set(JSON.parse(quarantineSource.split("const REVIEW_HIDDEN_FILES=")[1].split(";")[0]));
// Independent expected inventory: enforce the public archive eligibility contract,
// not just the raw manifest count or the application's computed output.
const validFile=r=>r&&typeof r.file==="string"&&/^[a-f0-9]{40}\.(jpg|mp4)$/.test(r.file);
const provenance=r=>JSON.stringify([r.sha256,r.source,r.author,r.license,r.license_url,r.clinical_approval,r.rights_review,r.visual_review]);
const groups=new Map();
for(const r of rawRows.filter(validFile)){
 if(!groups.has(r.file))groups.set(r.file,[]);
 groups.get(r.file).push(r);
}
const rows=[];
for(const [file,entries] of groups){
 if(hiddenFiles.has(file)||new Set(entries.map(provenance)).size!==1)continue;
 const r=entries[0];
 if(r.clinical_approval!==false||r.rights_review!=="pending"||r.visual_review!=="pending"||typeof r.author!=="string"||typeof r.license!=="string"||typeof r.source!=="string"||!r.source.startsWith("https://commons.wikimedia.org/wiki/File:"))continue;
 const valid=(Array.isArray(r.labels)?r.labels:[]).filter(l=>{
  if(!l||typeof l.id!=="string")return false;
  if(l.group==="equipment")return /^(equipment:[a-z0-9-]+(?::[0-9]+)?|guide:equipment)$/.test(l.id);
  return ["guide","medicine","kit"].includes(l.group)&&l.id.startsWith(l.group+":")&&/^[a-z0-9-]+$/.test(l.id.slice(l.group.length+1));
 });
 const labels=[...new Map(valid.filter(l=>!blocked(r,l)&&!(file==="82689bebfa6a3c2fa9d6c7efbf78a5c542d60cb2.mp4"&&l.id==="guide:unconscious")).map(l=>[l.id,l])).values()];
 if(!labels.length&&valid.some(l=>blocked(r,l)))continue;
 rows.push({...r,labels});
}
assert.ok(rows.some(r=>r.file.endsWith(".jpg")));
assert.ok(rows.some(r=>r.file.endsWith(".mp4")));
const server=createServer(async(req,res)=>{
 try{
  const pathname=decodeURIComponent(new URL(req.url,"http://localhost").pathname),root=(pathname.startsWith("/media/review/")||pathname.startsWith("/media/review-previews/"))?debug:main;
  const path=resolve(root,"."+pathname);
  if(!path.startsWith(root+sep))throw Error("bad path");
  const size=(await stat(path)).size,mime={".html":"text/html; charset=utf-8",".json":"application/json",".jpg":"image/jpeg",".mp4":"video/mp4"}[extname(path)]||"application/octet-stream";
  const match=/^bytes=(\d+)-(\d*)$/.exec(req.headers.range||"");
  let start=0,end=size-1;
  if(match){start=Number(match[1]);if(match[2])end=Math.min(end,Number(match[2]));if(start>end){res.writeHead(416,{"Content-Range":"bytes */"+size});return res.end()}}
  const headers={"Content-Type":mime,"Content-Length":end-start+1,"Accept-Ranges":"bytes"};
  if(match)headers["Content-Range"]="bytes "+start+"-"+end+"/"+size;
  res.writeHead(match?206:200,headers);if(req.method==="HEAD")return res.end();createReadStream(path,{start,end}).pipe(res);
 }catch{res.writeHead(404);res.end()}
});
await new Promise(r=>server.listen(0,"127.0.0.1",r));
let browser;
try{
 browser=await chromium.launch({channel:"chrome",headless:true,args:["--no-sandbox"]});
 const context=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
 const url="http://127.0.0.1:"+server.address().port;
 const external=[],errors=[];
 await context.route("**/*",route=>{if(route.request().url().startsWith(url+"/"))return route.continue();external.push(route.request().url());return route.abort()});
 const page=await context.newPage();page.on("pageerror",e=>errors.push(e.message));
 // A slow local media inventory must not rebuild the study UI.
 let releaseManifest,releaseFirstPreview;
 const manifestGate=new Promise(resolve=>{releaseManifest=resolve});
 const firstPreviewGate=new Promise(resolve=>{releaseFirstPreview=resolve});
 const firstPreviewPattern="**/media/review-previews/manifest.json";
 const holdFirstPreview=async route=>{await firstPreviewGate;await route.continue()};
 await page.route(firstPreviewPattern,holdFirstPreview);
 await page.route("**/media/review/manifest.json",async route=>{await manifestGate;await route.continue()});
 await page.goto(url+"/index.html#/more/study");
 await page.locator("#memory-card").waitFor({state:"visible"});
 await page.evaluate(()=>{window.studyBeforeMedia=document.querySelector("#memory-card")});
 try{
  releaseManifest();
  await page.waitForFunction(()=>reviewMedia===null&&Array.isArray(guideOriginalRows));
  assert.equal(await page.evaluate(()=>window.studyBeforeMedia===document.querySelector("#memory-card")),true,"original inventory must not replace the active study card");
  releaseFirstPreview();
  await page.waitForFunction(()=>!reviewLoading&&Array.isArray(reviewMedia));
  assert.equal(await page.evaluate(()=>window.studyBeforeMedia===document.querySelector("#memory-card")),true,"preview arrival must not replace the active study card");
 }finally{releaseManifest();releaseFirstPreview();await page.unroute(firstPreviewPattern,holdFirstPreview)}
 // The dashboard and study workspace are now separate. Start a fresh document
 // to verify the dashboard's early archive link and inventory independently.
 let releaseHubPreview;
 const hubPreviewGate=new Promise(resolve=>{releaseHubPreview=resolve});
 const holdHubPreview=async route=>{await hubPreviewGate;await route.continue()};
 await page.route(firstPreviewPattern,holdHubPreview);
 const gallery=page.locator('#review-link-slot a[href="#/review"]');
 try{
  await page.goto(url+"/index.html?qa=hub#/more");
  await page.locator(".more-study-entry").waitFor({state:"visible"});
  await gallery.waitFor();
  assert.equal(await page.locator("#memory-card").count(),0);
  assert.match(await gallery.innerText(),/фото|photos/);
  assert.match(await gallery.innerText(),/видео|videos/);
  assert.equal(await page.evaluate(()=>reviewMedia===null&&Array.isArray(guideOriginalRows)),true);
  const library=page.locator(".library-status");
  if(!(await library.evaluate(d=>d.open)))await library.locator("summary").click();
  const stats=library.locator(".review-inventory");
  await stats.waitFor();
  const photos=rows.filter(r=>r.file.endsWith(".jpg")).length,videos=rows.filter(r=>r.file.endsWith(".mp4")).length;
  const actualFiles=await page.evaluate(()=>guideOriginalRows.map(r=>r.file).sort());
  const expectedFiles=rows.map(r=>r.file).sort();
  const actualSet=new Set(actualFiles),expectedSet=new Set(expectedFiles);
  assert.deepEqual({missing:expectedFiles.filter(f=>!actualSet.has(f)),unexpected:actualFiles.filter(f=>!expectedSet.has(f))},{missing:[],unexpected:[]},"archive eligibility differs from independent manifest oracle");
  assert.equal(actualFiles.length,expectedFiles.length,"archive must not duplicate records");
  const inventoryText=await stats.innerText();
  assert.ok(inventoryText.split(/\r?\n/).some(line=>line===photos+" фото · "+videos+" видео"||line===photos+" photos · "+videos+" videos"),"incorrect inventory: "+inventoryText);
  assert.match(await stats.innerText(),/Не входят в число проверенных|Not counted as clinically reviewed/);
  await page.evaluate(()=>{window.__archiveLink=document.querySelector("#review-link-slot a");window.__archiveStats=document.querySelector("#review-inventory-slot .review-inventory")});
  releaseHubPreview();
  await page.waitForFunction(()=>!reviewLoading&&Array.isArray(reviewMedia));
  assert.equal(await page.evaluate(()=>window.__archiveLink===document.querySelector("#review-link-slot a")&&window.__archiveStats===document.querySelector("#review-inventory-slot .review-inventory")),true);
  console.log("PASS review-only inventory and gallery link available before optional previews; study card remains stable on its own route");
 }finally{releaseHubPreview();await page.unroute(firstPreviewPattern,holdHubPreview)}
 await gallery.click();
 await page.locator("#review-results").waitFor();
 assert.equal(await page.locator(".review-card").count(),Math.min(12,rows.length));
 const firstPage=await page.locator(".review-card").evaluateAll(cards=>cards.map(c=>c.dataset.reviewFile));
 assert.ok(await page.locator("#review-prev-top").isDisabled());
 assert.ok(await page.locator("#review-next-top").isEnabled());
 await page.locator("#review-next-top").click();
 assert.equal(await page.locator(".review-card").count(),12);
 assert.notDeepEqual(await page.locator(".review-card").evaluateAll(cards=>cards.map(c=>c.dataset.reviewFile)),firstPage);
 assert.equal(await page.locator("#review-page-top").innerText(),await page.locator("#review-page").innerText());
 assert.match(await page.locator("#review-page-top").innerText(),/2 \/ /);
 assert.equal(await page.evaluate(()=>document.activeElement.id),"review-count");
 await page.locator("#review-prev").click();
 assert.deepEqual(await page.locator(".review-card").evaluateAll(cards=>cards.map(c=>c.dataset.reviewFile)),firstPage);
 assert.ok(await page.locator("#review-prev-top").isDisabled());
 assert.ok(await page.locator("#review-prev").isDisabled());
 // Real archive: exact medicine association, independent oracle and safe back navigation.
 const catalog=JSON.parse(quarantineSource.split("const MEDICINES=")[1].split(";\n")[0]);
 const drug=catalog.find(m=>rows.some(r=>r.file.endsWith(".jpg")&&r.labels.some(l=>l.group==="medicine"&&l.id==="medicine:"+m.id)));
 assert.ok(drug,"full archive includes medicine photo candidates");
 const expectedDrug=rows.filter(r=>r.file.endsWith(".jpg")&&r.labels.some(l=>l.group==="medicine"&&l.id==="medicine:"+drug.id));
 await page.goto(url+"/index.html#/kits/medicines");
 await page.locator("#medicine-search").fill(drug.ru);
 const drugLink=page.locator('a[href="#/review/medicine/'+drug.id+'"]');
 await drugLink.waitFor({state:"visible"});
 assert.match(await drugLink.innerText(),/на проверке|pending review/);
 assert.ok((await drugLink.innerText()).endsWith(String(expectedDrug.length)));
 const card=drugLink.locator("xpath=ancestor::div[contains(@class,'medicine-row')]");
 await card.locator(".med-info > summary").click();
 await drugLink.click();
 await page.locator("#review-results").waitFor();
 assert.equal(await page.locator("#review-topic").inputValue(),"medicine:"+drug.id);
 assert.equal(await page.locator("#review-kind").inputValue(),"photo");
 assert.equal(await page.locator("#review-group").inputValue(),"medicine");
 assert.deepEqual(await page.locator(".review-card img").evaluateAll(images=>images.map(img=>img.dataset.reviewPhoto)),expectedDrug.slice(0,12).map(r=>r.file));
 await page.goBack();
 await page.locator("#medicine-search").waitFor();
 assert.equal(await page.locator("#medicine-search").inputValue(),drug.ru);
 assert.ok(await page.locator('[data-med-id="'+drug.id+'"] .med-info').evaluate(d=>d.open));
 // For the isolated photo expansion, test every newly added exact candidate.
 if(process.env.PULS_EXPECT_NEW_MEDICINE_PHOTOS){
  const dossier=JSON.parse(await readFile("photo-dossier/report.json","utf8"));
  const expected=dossier.review_only;
  assert.equal(expected.length,Number(process.env.PULS_EXPECT_NEW_MEDICINE_PHOTOS));
  for(const record of expected){
   assert.equal(record.clinical_approval,false);
   assert.equal(record.visual_review,"pending");
   assert.equal(record.rights_review,"pending");
   const id=record.labels[0].id.slice("medicine:".length);
   const med=catalog.find(m=>m.id===id);
   assert.ok(med);
   await page.goto(url+"/index.html#/kits/medicines");
   await page.locator("#medicine-search").fill(med.ru);
   const link=page.locator('a[href="#/review/medicine/'+id+'"]');
   await link.waitFor({state:"visible"});
   assert.match(await link.innerText(),/на проверке|pending review/);
   assert.ok((await link.innerText()).endsWith("1"));
   const medCard=page.locator('[data-med-id="'+id+'"]');
   assert.match(await medCard.locator(".medicine-photo-status").innerText(),/Фото в карточке нет|No inline photo/);
   await link.click();
   await page.waitForFunction(()=>document.querySelector("#review-results .review-card img")?.naturalWidth>0);
   assert.equal(await page.locator("#review-topic").inputValue(),"medicine:"+id);
   assert.deepEqual(await page.locator(".review-card img").evaluateAll(images=>images.map(img=>img.dataset.reviewPhoto)),[record.file]);
   const image=page.locator(".review-card img");
   await page.locator("[data-review-original]").click();
   await page.waitForFunction(file=>{const img=document.querySelector(".review-card img");return img?.complete&&img.naturalWidth>0&&img.getAttribute("src")==="media/review/"+file},record.file);
   assert.equal(await image.getAttribute("src"),"media/review/"+record.file);
   await page.goBack();
   await page.locator("#medicine-search").waitFor();
   assert.equal(await page.locator("#medicine-search").inputValue(),med.ru);
  }
  console.log("PASS all nine exact medicine photo additions: card status, exact gallery, decoded original, return to query");
 }
 await page.goto(url+"/index.html#/review");
 await page.locator("#review-results").waitFor();
 await page.locator("#review-kind").selectOption("photo");
 await page.waitForFunction(()=>document.querySelector(".review-card img")?.naturalWidth>0);
 const firstPhoto=page.locator(".review-card img").first();
 if(process.env.PULS_CHECK_COMPACT_RIGHTS==="1"){
  const card=page.locator(".review-card").first();
  const rights=card.locator(".review-rights"),summary=rights.locator("summary"),credit=card.locator(".review-attribution");
  assert.ok(await credit.isVisible());
  assert.ok(await card.locator(".media-context").isVisible());
  assert.equal(await rights.evaluate(d=>d.open),false);
  assert.equal(await rights.locator("p").first().isVisible(),false);
  assert.ok((await summary.boundingBox()).height>=44);
  await page.screenshot({path:"puls-pilot-gallery-rights-closed.png"});
  await summary.click();
  assert.equal(await rights.evaluate(d=>d.open),true);
  assert.match(await rights.locator("p").first().innerText(),/Изменения:|Changes:/);
  const filename=await card.getAttribute("data-review-file");
  const original=rows.find(r=>r.file===filename);
  assert.ok(original);
  assert.equal(await rights.locator("a").getAttribute("href"),original.source);
  assert.ok((await rights.innerText()).includes(original.license_url));
  await page.screenshot({path:"puls-pilot-gallery-rights-open.png"});
  await summary.click();
  assert.equal(await rights.evaluate(d=>d.open),false);
  assert.ok(await credit.isVisible());
  console.log("PASS compact gallery: visible warning and attribution, collapsed metadata, source retained, 44px target");
 }
 const preview=await firstPhoto.getAttribute("src");
 if(preview.startsWith("media/review-previews/")){
  assert.ok(await firstPhoto.evaluate(img=>img.naturalWidth<=640&&img.naturalHeight<=640));
  await page.locator("[data-review-original]").first().click();
  await page.waitForFunction(()=>document.querySelector(".review-card img")?.getAttribute("src")?.startsWith("media/review/")&&document.querySelector(".review-card img")?.complete);
  await page.locator("[data-review-original]").first().click();
  assert.equal(await firstPhoto.getAttribute("src"),preview);
 }
 await page.locator("#review-kind").selectOption("photo");
 await page.locator("#review-group").selectOption("guide");
 await page.locator("#review-topic").selectOption("guide:cpr");
 await page.locator("#langbtn").click();
 assert.equal(await page.locator("#review-kind").inputValue(),"photo");
 assert.equal(await page.locator("#review-group").inputValue(),"guide");
 assert.equal(await page.locator("#review-topic").inputValue(),"guide:cpr");
 await page.locator("#langbtn").click();
 assert.equal(await page.locator("#review-topic").inputValue(),"guide:cpr");
 const guideLink=page.locator('.review-card a[href="#/topic/cpr"]').first();
 if(await guideLink.count()){
  const details=guideLink.locator("xpath=ancestor::details[1]");
  if(!(await details.evaluate(d=>d.open)))await details.locator("summary").click();
  const before=await page.evaluate(()=>reviewFilterSnapshot());
  await guideLink.click();
  await page.waitForSelector(".clean-guide");
  await page.goBack();
  await page.waitForSelector("#review-results");
  assert.deepEqual(await page.evaluate(()=>reviewFilterSnapshot()),before);
 }
 await page.locator("#review-q").fill("qa-no-such-title");
 await page.locator("#review-reset").click();
 assert.deepEqual(await page.evaluate(()=>reviewFilterSnapshot()),{q:"",kind:"",group:"",topic:"",offset:0});
 assert.equal(await page.evaluate(()=>document.activeElement.id),"review-q");
 assert.equal(await page.locator(".review-card").count(),Math.min(12,rows.length));
 await page.locator("#review-kind").selectOption("video");
 assert.equal(await page.locator(".review-card video").count(),0,"gallery must not allocate decoders before request");
 const openers=page.locator("button[data-review-video]");
 assert.ok(await openers.count()>=2,"real full archive contains multiple videos");
 await openers.first().click();
 await page.locator(".review-card video").evaluate(v=>{window.__galleryFirstPlayer=v});
 await openers.nth(1).click();
 assert.equal(await page.locator(".review-card video").count(),1);
 assert.equal(await page.evaluate(()=>!window.__galleryFirstPlayer.isConnected&&!window.__galleryFirstPlayer.hasAttribute("src")&&window.__galleryFirstPlayer.paused),true);
 assert.equal(await openers.first().isVisible(),true);
 await openers.first().click();
 assert.equal(await page.locator(".review-card video").count(),1);
 const video=page.locator(".review-card video").first();
 await video.scrollIntoViewIfNeeded();
 assert.equal(await video.evaluate(v=>v.paused),true);
 await video.evaluate(async v=>{v.muted=true;await v.play()});
 await page.waitForFunction(()=>document.querySelector(".review-card video").currentTime>0);
 await video.evaluate(v=>{v.pause();v.currentTime=v.duration/2});
 await page.waitForFunction(()=>{const v=document.querySelector(".review-card video");return !v.seeking&&v.currentTime>0});
 await page.screenshot({path:"puls-review-gallery.png"});
 // Hash navigation schedules rendering asynchronously; test the actual completed transition.
 await video.evaluate(async v=>{window.__reviewExitVideo=v;await v.play()});
 // Check actual mobile hit target after the gallery has loaded real media.
 const sos=page.locator('#nav a[href="#/sos"]');
 await page.waitForFunction(()=>{const a=document.querySelector('#nav a[href="#/sos"]'),r=a.getBoundingClientRect(),el=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return !!el&&a.contains(el)},{},{timeout:15000});
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth+1),"gallery must not widen the mobile viewport");
 await sos.click();
 await page.waitForFunction(()=>location.hash==="#/sos"&&!document.querySelector(".review-card")&&!!document.querySelector("#sos-search"));
 assert.equal(await page.locator(".review-card video").count(),0);
 assert.equal(await page.evaluate(()=>window.__reviewExitVideo.paused),true,"exiting the gallery must pause the playing video");
 await page.goto(url+"/index.html#/topic/burn");
 await page.locator(".guide-options > summary").click();
 await page.locator("[data-guide-focus]").click();
 assert.equal(await page.locator("#app").evaluate(e=>e.classList.contains("focus-guide")),true);
 assert.ok(await page.locator(".step-list").isVisible());assert.ok(await page.locator(".avoid").isVisible());
 await page.locator("[data-guide-focus]").click();
 assert.equal(await page.locator("#app").evaluate(e=>e.classList.contains("focus-guide")),false);
 await page.locator(".guide-timer summary").click();
 await page.locator('[data-elapsed-action="toggle"]').click();
 await page.waitForFunction(()=>document.querySelector("#guide-elapsed").textContent!=="00:00");
 await page.locator('[data-elapsed-action="toggle"]').click();
 const stopped=await page.locator("#guide-elapsed").textContent();
 await page.waitForTimeout(1100);
 assert.equal(await page.locator("#guide-elapsed").textContent(),stopped);
 await page.locator('[data-elapsed-action="reset"]').click();
 assert.equal(await page.locator("#guide-elapsed").textContent(),"00:00");
 await page.screenshot({path:"puls-guide-tools.png"});

 // Test every guide, not merely the pilot topics. Compare the actual archive filter with every entry.
 const source=await readFile(main+"/index.html","utf8");
 const guides=JSON.parse(source.split("const PAGES=")[1].split(";\nconst NAV=")[0]);
 assert.equal(guides.length,162);
 const expected=new Map(guides.map(g=>[g.id,rows.filter(r=>r.labels?.some(l=>l.id==="guide:"+g.id)&&!(g.id==="unconscious"&&r.file==="82689bebfa6a3c2fa9d6c7efbf78a5c542d60cb2.mp4"))]));
 for(const lang of ["ru","en"]){
  if(await page.locator("html").getAttribute("lang")!==lang)await page.locator("#langbtn").click();
  let withArchive=0;
  for(const g of guides){
   await page.evaluate(id=>{location.hash="#/topic/"+id},g.id);
   await page.waitForFunction(id=>location.hash==="#/topic/"+id&&document.querySelector(".clean-guide [data-save]")?.dataset.save===id&&!reviewLoading,g.id);
   assert.equal(await page.locator(".step-list .step").count(),g.stepsRu.length);
   const archive=page.locator("#guide-archive-link a");
   const candidates=expected.get(g.id);
   assert.equal(await archive.count(),candidates.length?1:0,g.id);
   if(candidates.length){
    withArchive++;
    assert.equal(await archive.getAttribute("href"),"#/review/guide/"+g.id);
    assert.deepEqual(await page.evaluate(id=>reviewRows("","","guide","guide:"+id).map(r=>r.file).sort(),g.id),candidates.map(r=>r.file).sort());
   }
  }
  console.log("PASS all 162 guide routes and exact archive associations: "+lang+", "+withArchive+" topics with archive");
 }
 // Retry on a guide without an inline pin, preserving all medical steps.
 const pinnedTopics=new Set(JSON.parse(source.split("const GUIDE_STEP_EXAMPLES=")[1].split(";\n")[0]).map(p=>p.topic));
 const ordinary=guides.find(g=>expected.get(g.id).length&&!pinnedTopics.has(g.id));
 assert.ok(ordinary);
 let requests=0;
 const manifestPattern="**/media/review/manifest.json";
 const failOnce=async route=>{requests++;if(requests===1)return route.fulfill({status:503,body:"unavailable"});return route.fallback()};
 await page.route(manifestPattern,failOnce);
 try{
  await page.goto(url+"/index.html?qa=archive-retry#/topic/"+ordinary.id);
  await page.locator("#guide-example-retry").waitFor();
  await page.evaluate(()=>{window.__ordinaryStep=document.querySelector(".step-list .step")});
  await page.locator("#guide-example-retry").click();
  await page.locator("#guide-archive-link a").waitFor();
  assert.equal(await page.evaluate(()=>window.__ordinaryStep===document.querySelector(".step-list .step")),true);
  assert.equal(requests,2);
  console.log("PASS non-pilot guide archive retry");
 }finally{await page.unroute(manifestPattern,failOnce)}
 // A slow optional preview manifest must not hide an already available exact archive.
 for(const lang of ["ru","en"]){
  const pattern="**/media/review-previews/manifest.json";
  let releasePreview,markPreviewStarted;
  const gate=new Promise(resolve=>{releasePreview=resolve});
  const started=new Promise(resolve=>{markPreviewStarted=resolve});
  const slowPreview=async route=>{markPreviewStarted();await gate;await route.continue()};
  await page.route(pattern,slowPreview);
  try{
   await page.goto(url+"/index.html?qa=early-archive-"+lang+"#/topic/"+ordinary.id);
   if(await page.locator("html").getAttribute("lang")!==lang)await page.locator("#langbtn").click();
   await page.locator("#guide-archive-link a").waitFor({timeout:5000});
   await started;
   assert.equal(await page.evaluate(()=>reviewMedia===null&&Array.isArray(guideOriginalRows)),true);
   assert.equal(await page.locator("#guide-archive-link a").getAttribute("href"),"#/review/guide/"+ordinary.id);
   await page.locator("#guide-archive-link a").click();
   await page.waitForFunction(id=>location.hash==="#/review/guide/"+id,ordinary.id);
   // Original cards, search and pagination must work while previews are still held.
   await page.locator("#review-results .review-card").first().waitFor({timeout:4000});
   assert.equal(await page.evaluate(()=>reviewMedia===null&&Array.isArray(guideOriginalRows)),true);
   assert.deepEqual(await page.evaluate(id=>reviewRows("","","guide","guide:"+id).map(r=>r.file).sort(),ordinary.id),expected.get(ordinary.id).map(r=>r.file).sort());
   await page.evaluate(()=>{window.__earlyCard=document.querySelector("#review-results .review-card");window.__earlyQuery=document.querySelector("#review-q")});
   releasePreview();
   await page.waitForFunction(()=>!reviewLoading&&Array.isArray(reviewMedia));
   assert.equal(await page.evaluate(()=>window.__earlyCard===document.querySelector("#review-results .review-card")&&window.__earlyQuery===document.querySelector("#review-q")),true,"optional previews must not replace active cards or query");
   await page.locator("#review-results").waitFor();
   assert.deepEqual(await page.evaluate(id=>reviewRows("","","guide","guide:"+id).map(r=>r.file).sort(),ordinary.id),expected.get(ordinary.id).map(r=>r.file).sort());
   console.log("PASS exact guide archive opens while optional previews are pending: "+lang);
  }finally{releasePreview();await page.unroute(pattern,slowPreview)}
 }
 await page.goto(url+"/index.html#/kits");
 await page.locator(".personal-supplies > summary").click();
 await page.locator('#supply-form [name="name"]').fill("QA bandage");
 await page.locator('#supply-form [name="qty"]').fill("2");
 await page.locator('#supply-form [name="expiry"]').fill("2027-12-01");
 await page.locator('#supply-form button').click();
 assert.equal(await page.locator(".supply-row").count(),1);
 await page.reload();
 await page.locator(".personal-supplies > summary").click();
 assert.match(await page.locator(".supply-row").textContent(),/QA bandage/);
 assert.equal(await page.locator("[data-supply-qty]").inputValue(),"2");
 await page.locator("[data-supply-qty]").fill("3");
 await page.locator("[data-supply-qty]").press("Tab");
 await page.reload();await page.locator(".personal-supplies > summary").click();
 assert.equal(await page.locator("[data-supply-qty]").inputValue(),"3");
 page.once("dialog",d=>d.accept());
 await page.locator("[data-supply-remove]").click();
 assert.equal(await page.locator(".supply-row").count(),0);
 assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
 console.log("PASS: packaged review photos, video playback/seek, navigation and no external requests");
}finally{await browser?.close();await new Promise(r=>server.close(r))}
