import { chromium } from "playwright";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { resolve, extname, sep, join } from "node:path";

// Test-only media is served from RAM/temp, never written into Android assets.
const temp=await mkdtemp(join(tmpdir(),"puls-player-test-"));
const root=resolve("app/src/main/assets");
let server,browser;
try {
 const filename=join(temp,"fixture.mp4");
 execFileSync("ffmpeg",["-nostdin","-v","error","-f","lavfi","-i","testsrc2=size=320x180:rate=15","-t","5","-c:v","libx264","-pix_fmt","yuv420p","-movflags","+faststart",filename]);
 const bytes=await readFile(filename);
 const photoFile=join(temp,"fixture.jpg");
 execFileSync("ffmpeg",["-nostdin","-v","error","-i",filename,"-frames:v","1",photoFile]);
 const photoBytes=await readFile(photoFile);
 const record={topic:"cpr",file:"fixture.mp4",sha256:createHash("sha256").update(bytes).digest("hex"),author:"Synthetic QA fixture",license:"CC0 1.0",license_url:"https://creativecommons.org/publicdomain/zero/1.0/",source:"https://commons.wikimedia.org/wiki/File:Test-only-fixture.mp4",ru:"Тестовый ролик",en:"Test clip",clinical_approval:true,visual_review:"approved",rights_review:"approved",review_ref:"SYNTHETIC TEST ONLY"};
 const stepRu="Убедись, что подходить безопасно. Проверь, реагирует ли человек.",stepEn="Make sure it is safe to approach. Check responsiveness.";
 const manifest=[record,{...record,file:"inline.mp4",step_index:0,step_ru:stepRu,step_en:stepEn},{...record,file:"inline.jpg",sha256:createHash("sha256").update(photoBytes).digest("hex"),step_index:0,step_ru:stepRu,step_en:stepEn},{...record,file:"extra-inline.mp4",step_index:0,step_ru:stepRu,step_en:stepEn},{...record,file:"wrong-step.mp4",step_index:0,step_ru:"changed",step_en:stepEn},{...record,file:"second.mp4"},{...record,file:"missing.mp4"},{...record,file:"rejected.mp4",clinical_approval:false}];
 const requests=[];
 server=createServer(async(req,res)=>{
  try {
   const path=new URL(req.url,"http://localhost").pathname;
   if(path==="/media/firstaid/manifest.json"){res.writeHead(200,{"Content-Type":"application/json"});return res.end(JSON.stringify(manifest))}
   if(path==="/media/firstaid/inline.jpg"){res.writeHead(200,{"Content-Type":"image/jpeg"});return res.end(photoBytes)}
   if(path==="/media/firstaid/fixture.mp4"||path==="/media/firstaid/second.mp4"||path==="/media/firstaid/inline.mp4"||path==="/media/firstaid/extra-inline.mp4"){
    requests.push(req.headers.range||"full");
    const header=req.headers.range;
    const range=/^bytes=(\d*)-(\d*)$/.exec(header||"");
    let start=0,end=bytes.length-1;
    if(header){
     if(!range||(!range[1]&&!range[2])){res.writeHead(416,{"Content-Range":"bytes */"+bytes.length});return res.end()}
     if(!range[1]){start=Math.max(0,bytes.length-Number(range[2]))}
     else{start=Number(range[1]);if(range[2])end=Math.min(end,Number(range[2]))}
     if(start>end||start>=bytes.length){res.writeHead(416,{"Content-Range":"bytes */"+bytes.length});return res.end()}
    }
    const headers={"Content-Type":"video/mp4","Accept-Ranges":"bytes","Content-Length":end-start+1};
    if(header)headers["Content-Range"]="bytes "+start+"-"+end+"/"+bytes.length;
    res.writeHead(header?206:200,headers);return res.end(bytes.subarray(start,end+1));
   }
   const file=resolve(root,"."+decodeURIComponent(path));
   if(!file.startsWith(root+sep))throw Error("invalid path");
   const data=await readFile(file);
   res.writeHead(200,{"Content-Type":({".html":"text/html; charset=utf-8",".json":"application/json",".jpg":"image/jpeg"})[extname(file)]||"application/octet-stream"});
   res.end(data);
  }catch{res.writeHead(404);res.end()}
 });
 await new Promise(r=>server.listen(0,"127.0.0.1",r));
 browser=await chromium.launch({channel:"chrome",headless:true,args:["--no-sandbox"]});
 const ctx=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
 const page=await ctx.newPage(),errors=[];
 page.setDefaultTimeout(10000);
 const clickMediaSummary=async()=>{const summary=page.locator(".aid-media-primary > .aid-media > summary");await summary.evaluate(el=>el.scrollIntoView({block:"center",behavior:"instant"}));await summary.click();};
 page.on("pageerror",e=>errors.push(e.message));
 await page.goto("http://127.0.0.1:"+server.address().port+"/index.html#/topic/cpr");
 await page.locator(".aid-media-primary > .aid-media > summary").waitFor({state:"visible"});
 assert.equal(await page.locator(".aid-media-primary video").count(),3,"all three approved topic-level videos must render");
 assert.equal(await page.locator(".aid-media-primary .aid-media video").count(),2,"additional videos are grouped");
 assert.equal(await page.locator('video[src$="rejected.mp4"]').count(),0);
 assert.ok(await page.locator(".step-list").isVisible(),"medical steps remain visible");
 const inline=page.locator('.step-media video[src="media/firstaid/inline.mp4"]');
 assert.equal(await page.locator('.step-media[data-step-index="0"] video').count(),2);
 await page.waitForFunction(()=>document.querySelector('.step-media img')?.naturalWidth>0);
 assert.equal(await inline.evaluate(v=>v.paused),true,"media must not autoplay");
 assert.equal(await page.locator('video[src$="wrong-step.mp4"]').count(),0);
 assert.ok(await page.locator("#media-jump").isVisible());
 await page.locator("#media-jump").click();
 assert.ok(await inline.isVisible(),"primary step video is visible");
 const extraVideo=page.locator('.step-media video[src$="extra-inline.mp4"]');
 assert.ok(!(await extraVideo.isVisible()),"additional video is collapsed");
 const extra=page.locator(".step-media .aid-media > summary");
 await extra.click();
 assert.ok(await extraVideo.isVisible());
 await extraVideo.evaluate(async v=>{v.muted=true;await v.play()});
 await page.waitForFunction(()=>document.querySelector('video[src$="extra-inline.mp4"]').currentTime>0);
 await extra.click();
 await page.waitForFunction(()=>document.querySelector('video[src$="extra-inline.mp4"]').paused);
 await inline.evaluate(async v=>{v.muted=true;await v.play()});
 await clickMediaSummary();
 const video=page.locator('video[src$="fixture.mp4"]');
 await video.evaluate(async v=>{v.muted=true;await v.play()});
 await page.waitForFunction(()=>document.querySelector('.step-media video').paused);
 await page.waitForFunction(()=>document.querySelector('video[src$="fixture.mp4"]').currentTime>0.15);
 const second=page.locator('video[src$="second.mp4"]');
 await second.evaluate(async v=>{v.muted=true;await v.play()});
 await page.waitForFunction(()=>document.querySelector('video[src$="fixture.mp4"]').paused);
 await second.evaluate(v=>v.pause());
 await video.evaluate(v=>{v.pause();v.currentTime=2.5});
 await page.waitForFunction(()=>{const v=document.querySelector('video[src$="fixture.mp4"]');return !v.seeking&&Math.abs(v.currentTime-2.5)<0.25});
 await video.evaluate(async v=>{await v.play()});
 await clickMediaSummary();
 await page.waitForFunction(()=>document.querySelector('video[src$="fixture.mp4"]').paused);
 await clickMediaSummary();
 await video.evaluate(async v=>{v.currentTime=0;await v.play();window.qaOldVideo=v});
 await page.evaluate(()=>{location.hash="#/topic/stroke"});
 await page.waitForURL(u=>u.hash==="#/topic/stroke");
 await page.waitForFunction(()=>!document.querySelector('video[src$="fixture.mp4"]'));
 assert.equal(await page.evaluate(()=>window.qaOldVideo.paused),true,"navigation pauses detached video");
 await page.evaluate(()=>{location.hash="#/topic/cpr"});
 await page.locator(".aid-media-primary > .aid-media > summary").waitFor({state:"visible"});
 await clickMediaSummary();
 const missing=page.locator('video[src$="missing.mp4"]');
 await missing.evaluate(v=>v.load());
 await missing.waitFor({state:"hidden"});
 assert.equal(await page.locator(".aid-media-primary video:visible").count(),2);
 const recovery=page.locator('.aid-media-primary .media-recovery');
 assert.ok(await recovery.isVisible());
 assert.ok(await recovery.getByRole("button").isVisible());
 // A failed primary photo must not remove the remaining step video or the instruction.
 await page.locator('.step-media img').evaluate(img=>img.dispatchEvent(new Event("error")));
 await page.locator('.step-media img').waitFor({state:"hidden"});
 assert.ok(await page.locator(".step-media .media-recovery").isVisible());
 await page.locator("#media-jump").click();
 assert.ok(await page.locator('.step-media video[src="media/firstaid/inline.mp4"]').isVisible());
 assert.equal(await page.locator('.step-media video[src="media/firstaid/inline.mp4"]').evaluate(v=>v.paused),true);
 assert.ok(await page.locator(".step-list").isVisible());
 assert.ok(requests.length>0,"fixture actually requested");
 assert.deepEqual(errors,[]);
 console.log("PASS browser media: playback, seek, collapse pause, route pause, corrupt/missing removal, unapproved hidden");
 // A late photo manifest must not replace a focused medicine search input.
 let releaseManifest,manifestSeen;
 const gate=new Promise(r=>{releaseManifest=r}),seen=new Promise(r=>{manifestSeen=r});
 await page.route("**/media/medicines/manifest.json",async route=>{
  manifestSeen();await gate;
  await route.fulfill({json:[null,{id:"paracetamol",author:"Synthetic QA",license:"CC0 1.0",license_url:"https://creativecommons.org/publicdomain/zero/1.0/",source:"https://commons.wikimedia.org/wiki/File:Test-only-fixture.jpg"}]});
 });
 await page.route("**/media/medicines/paracetamol.jpg",route=>route.fulfill({contentType:"image/jpeg",body:photoBytes}));
 // Query change forces a new document; hash-only navigation never reloads manifests.
 let seenTimer;
 try {
  await page.goto("http://127.0.0.1:"+server.address().port+"/index.html?qa=late-manifest#/kits/medicines",{waitUntil:"domcontentloaded"});
  await Promise.race([seen,new Promise((_,reject)=>{seenTimer=setTimeout(()=>reject(new Error("Medicine manifest request did not start")),10000)})]);
 } catch(error) {releaseManifest();throw error} finally {clearTimeout(seenTimer)}
 await page.locator("#medicine-search").fill("парацетамол");
 await page.locator(".med-info summary").click();
 await page.locator(".medicine-row").evaluate(el=>{window.qaLateMedicineRow=el;window.qaLateMedicineInfo=el.querySelector(".med-info")});
 await page.locator(".med-info > a.link").focus();
 await page.locator(".med-info > a.link").evaluate(el=>{window.qaLateMedicineLink=el});
 releaseManifest();
 await page.waitForFunction(()=>document.querySelector(".medicine-row img")?.naturalWidth>0);
 assert.equal(await page.evaluate(()=>document.activeElement===window.qaLateMedicineLink&&window.qaLateMedicineRow===document.querySelector(".medicine-row")&&window.qaLateMedicineInfo===document.querySelector(".med-info")),true,"late media must retain the focused reference link and row");
 assert.ok(await page.locator(".med-info").evaluate(d=>d.open));
 assert.equal(await page.locator("#medicine-search").inputValue(),"парацетамол");
 assert.deepEqual(errors,[]);
 assert.match(await page.locator(".medicine-photo-status").innerText(),/предварительная проверка|pending review/);
 await page.locator(".medicine-row img").dispatchEvent("error");
 assert.equal(await page.locator(".medicine-row img").count(),0);
 assert.equal(await page.locator(".medicine-row .photo-credit").count(),0);
 assert.match(await page.locator(".medicine-photo-status").innerText(),/недоступно|unavailable/);
 assert.ok(await page.locator('.med-info > a.link[href="https://www.nhs.uk/medicines/paracetamol-for-adults/"]').isVisible());
 assert.deepEqual(errors,[]);
 await page.locator("#medicine-search").fill("регидрон");
 assert.doesNotMatch(await page.locator(".medicine-photo-status").innerText(),/недоступно|unavailable/);
 await page.locator("#medicine-search").fill("парацетамол");
 assert.match(await page.locator(".medicine-photo-status").innerText(),/недоступно|unavailable/);
 assert.equal(await page.locator(".medicine-row img").count(),0);
 assert.equal(await page.locator(".medicine-row .photo-credit").count(),0);
 assert.equal(await page.locator(".medicine-photo-status").getAttribute("data-photo-failed"),"true");
 assert.deepEqual(errors,[]);
 console.log("PASS late medicine media, focus preservation and persistent session error after search");
 // An unrelated late photo must not rebuild the current result or steal focus.
 await page.unroute("**/media/medicines/manifest.json");
 let releaseUnrelated,unrelatedSeen;
 const unrelatedGate=new Promise(r=>{releaseUnrelated=r}),unrelatedStarted=new Promise(r=>{unrelatedSeen=r});
 await page.route("**/media/medicines/manifest.json",async route=>{
  unrelatedSeen();await unrelatedGate;
  await route.fulfill({json:[{id:"paracetamol",author:"Synthetic QA",license:"CC0 1.0",license_url:"https://creativecommons.org/publicdomain/zero/1.0/",source:"https://commons.wikimedia.org/wiki/File:Test-only-fixture.jpg"}]});
 });
 let unrelatedTimer;
 try{
  await page.goto("http://127.0.0.1:"+server.address().port+"/index.html?qa=unrelated-manifest#/kits/medicines",{waitUntil:"domcontentloaded"});
  await Promise.race([unrelatedStarted,new Promise((_,reject)=>{unrelatedTimer=setTimeout(()=>reject(new Error("Unrelated manifest did not start")),10000)})]);
  await page.locator("#medicine-search").fill("регидрон");
  await page.locator(".med-info summary").click();
  await page.locator("#medicine-search").focus();
  await page.locator(".medicine-row").evaluate(el=>{window.qaUnrelatedRow=el;window.qaUnrelatedInfo=el.querySelector(".med-info")});
 }finally{clearTimeout(unrelatedTimer);releaseUnrelated()}
 await page.waitForFunction(()=>!!medicineMedia.paracetamol);
 assert.equal(await page.evaluate(()=>window.qaUnrelatedRow===document.querySelector(".medicine-row")&&window.qaUnrelatedInfo===document.querySelector(".med-info")&&document.activeElement===document.querySelector("#medicine-search")),true);
 assert.ok(await page.locator(".med-info a.link").isVisible());
 await page.locator("#medicine-search").fill("парацетамол");
 await page.waitForFunction(()=>document.querySelector(".medicine-row img")?.naturalWidth>0);
 assert.deepEqual(errors,[]);
 console.log("PASS unrelated late medicine photo preserves DOM and becomes available on matching search");
 // Real image decode and network error: preserve the valid thumbnail, then retry.
 const reviewFile="a".repeat(40)+".jpg";
 const digest=createHash("sha256").update(photoBytes).digest("hex");
 const reviewRecord={file:reviewFile,sha256:digest,title:"QA gallery image",author:"Synthetic QA fixture",license:"CC0 1.0",license_url:"https://creativecommons.org/publicdomain/zero/1.0/",source:"https://commons.wikimedia.org/wiki/File:Test-only-fixture.jpg",clinical_approval:false,rights_review:"pending",visual_review:"pending",labels:[{id:"guide:cpr",group:"guide",ru:"СЛР",en:"CPR"}]};
 const thumb={...reviewRecord,original_sha256:digest,bytes:photoBytes.length,width:320,height:180};
 let originalAttempts=0,originalHealthy=false;
 await page.route("**/media/review/manifest.json",r=>r.fulfill({json:{schema:1,review_only:[reviewRecord]}}));
 let releasePreviews;
 const previewGate=new Promise(r=>{releasePreviews=r});
 await page.route("**/media/review-previews/manifest.json",async r=>{await previewGate;return r.fulfill({json:{schema:1,items:[thumb]}})});
 await page.route("**/media/review-previews/"+reviewFile,r=>r.fulfill({contentType:"image/jpeg",body:photoBytes}));
 await page.route("**/media/review/"+reviewFile,r=>{originalAttempts++;return originalHealthy?r.fulfill({contentType:"image/jpeg",body:photoBytes}):r.fulfill({status:404,body:"test failure"})});
 const card=page.locator(".review-card").first(),photo=card.locator("img"),openOriginal=card.locator("[data-review-original]");
 try{
  await page.goto("http://127.0.0.1:"+server.address().port+"/index.html?qa=gallery-original#/review",{waitUntil:"domcontentloaded"});
  await card.locator(".media-recovery").waitFor({state:"visible"});
  assert.equal(await page.evaluate(()=>reviewMedia===null&&reviewLoading),true);
  assert.equal(await photo.isVisible(),false);
  await card.locator(".media-recovery button").focus();
  await card.evaluate(el=>{window.qaLateGalleryCard=el;window.qaLateGalleryQuery=document.querySelector("#review-q")});
 }finally{releasePreviews()}
 await page.waitForFunction(()=>!reviewLoading&&Array.isArray(reviewMedia)&&reviewPreviewFiles.size===1);
 await page.waitForFunction(()=>{const img=document.querySelector(".review-card img");return img?.getAttribute("src")?.startsWith("media/review-previews/")&&img.naturalWidth>0});
 assert.ok(await photo.isVisible());
 assert.equal(await card.locator(".media-recovery").count(),0);
 assert.equal(await page.evaluate(()=>window.qaLateGalleryCard===document.querySelector(".review-card")&&window.qaLateGalleryQuery===document.querySelector("#review-q")),true);
 assert.equal(await openOriginal.evaluate(el=>el===document.activeElement),true);
 await page.screenshot({path:"puls-gallery-late-preview.png"});
 console.log("PASS delayed preview manifest restores hidden photo without replacing card or search");

 await openOriginal.click();
 await card.locator(".review-original-error").waitFor({state:"visible"});
 await page.waitForFunction(()=>{const img=document.querySelector(".review-card img");return img?.getAttribute("src")?.startsWith("media/review-previews/")&&img.naturalWidth>0});
 assert.ok(await photo.isVisible());
 assert.equal(await openOriginal.getAttribute("aria-pressed"),"false");
 assert.equal(await card.locator(".media-recovery").count(),0);
 assert.match(await card.locator(".review-original-error").innerText(),/Оригинал не открылся|Original could not be opened/);
 originalHealthy=true;
 const beforeRetry=originalAttempts;
 await openOriginal.click();
 await page.waitForFunction(()=>{const img=document.querySelector(".review-card img");return img?.getAttribute("src")?.startsWith("media/review/")&&img.complete&&img.naturalWidth>0});
 assert.ok(originalAttempts>beforeRetry);
 assert.equal(await card.locator(".review-original-error").count(),0);
 assert.equal(await openOriginal.getAttribute("aria-pressed"),"true");
 await openOriginal.click();
 await page.waitForFunction(()=>document.querySelector(".review-card img")?.getAttribute("src")?.startsWith("media/review-previews/"));
 assert.equal(await openOriginal.getAttribute("aria-pressed"),"false");
 assert.deepEqual(errors,[]);
 await page.screenshot({path:"puls-gallery-original-retry.png"});
 console.log("PASS gallery original 404: decoded thumbnail retained, retry succeeds, collapse restored");
 // Late local manifests must not replace an open disclosure or its focused summary.
 const more=await ctx.newPage(),moreErrors=[];
 more.on("pageerror",e=>moreErrors.push(e.message));
 let releaseMedicine,releaseCredits;
 const medicineGate=new Promise(r=>{releaseMedicine=r}),creditsGate=new Promise(r=>{releaseCredits=r});
 const attribution={title:"QA delayed credit",author:"Synthetic QA",license:"CC0",license_url:"https://creativecommons.org/publicdomain/zero/1.0/",source:"https://commons.wikimedia.org/wiki/File:QA.jpg"};
 await more.route("**/media/medicines/manifest.json",async r=>{await medicineGate;return r.fulfill({json:[{...attribution,id:"paracetamol"}]})});
 await more.route("**/media/credits.json",async r=>{await creditsGate;return r.fulfill({json:{items:[attribution]}})});
 await more.route("**/media/kits/manifest.json",r=>r.fulfill({json:[]}));
 try{
  await more.goto("http://127.0.0.1:"+server.address().port+"/index.html?qa=late-more#/more",{waitUntil:"domcontentloaded"});
  const library=more.locator(".library-status"),librarySummary=library.locator("summary");
  await librarySummary.click();await librarySummary.focus();
  await library.evaluate(el=>{window.qaLibrary=el;window.qaLibrarySummary=el.querySelector("summary");window.qaInventory=el.querySelector("#review-inventory-slot")});
  releaseMedicine();
  await more.waitForFunction(()=>[...document.querySelectorAll(".library-coverage p")].some(p=>p.textContent.includes("1 / 534")));
  assert.equal(await more.evaluate(()=>window.qaLibrary===document.querySelector(".library-status")&&window.qaLibrarySummary===document.activeElement&&window.qaLibrary.open&&window.qaInventory===document.querySelector("#review-inventory-slot")),true);
  const credits=more.locator(".media-credits"),creditSummary=credits.locator("summary");
  await creditSummary.click();await creditSummary.focus();
  await credits.evaluate(el=>{window.qaCredits=el;window.qaCreditSummary=el.querySelector("summary")});
  releaseCredits();
  await credits.locator(".credit-item").waitFor({state:"visible"});
  assert.equal(await more.evaluate(()=>window.qaCredits===document.querySelector(".media-credits")&&window.qaCreditSummary===document.activeElement&&window.qaCredits.open),true);
  assert.match(await creditSummary.innerText(),/ · 1$/);
  assert.deepEqual(moreErrors,[]);
  console.log("PASS delayed library coverage and credits preserve focused open disclosures");
 }finally{releaseMedicine();releaseCredits();await more.close()}
 // Hold the first-aid manifest while a real catalogue link owns keyboard focus.
 const catalog=await ctx.newPage(),catalogErrors=[];
 catalog.on("pageerror",e=>catalogErrors.push(e.message));
 let releaseAid;
 const aidGate=new Promise(r=>{releaseAid=r});
 await catalog.route("**/media/firstaid/manifest.json",async r=>{await aidGate;return r.fulfill({json:manifest})});
 try{
  await catalog.goto("http://127.0.0.1:"+server.address().port+"/index.html?qa=late-catalog#/catalog/all",{waitUntil:"domcontentloaded"});
  const link=catalog.locator('#results a[href="#/topic/cpr"]');
  await link.focus();
  await catalog.evaluate(()=>{window.qaCatalogLinks=[...document.querySelectorAll("#results a.tile")];window.qaCatalogFilter=document.querySelector("#catalog-media-filter")});
  releaseAid();
  await link.locator(".catalog-media-label").waitFor({state:"visible"});
  assert.equal(await catalog.evaluate(()=>window.qaCatalogLinks.every((el,i)=>el===document.querySelectorAll("#results a.tile")[i])&&document.activeElement===document.querySelector('#results a[href="#/topic/cpr"]')&&window.qaCatalogFilter===document.querySelector("#catalog-media-filter")),true);
  assert.equal(await catalog.locator("#catalog-media-filter").isEnabled(),true);
  assert.deepEqual(catalogErrors,[]);
  console.log("PASS delayed catalogue manifest preserves focused guide and filter identity");
 }finally{releaseAid();await catalog.close()}
 await ctx.close();
} finally {
 await browser?.close();
 if(server) await new Promise(r=>server.close(r));
 await rm(temp,{recursive:true,force:true});
}
