import {chromium} from "playwright";
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {readFile} from "node:fs/promises";
const html=await readFile("app/src/main/assets/index.html");
const server=createServer((req,res)=>{if(req.url.split("?")[0]==="/index.html"){res.writeHead(200,{"Content-Type":"text/html; charset=utf-8"});res.end(html)}else{res.writeHead(404);res.end()}});
await new Promise(r=>server.listen(0,"127.0.0.1",r));let browser;
try{
 browser=await chromium.launch({headless:true,args:["--no-sandbox"]});
 const page=await browser.newPage({viewport:{width:320,height:568},isMobile:true,hasTouch:true});
 const errors=[];page.on("pageerror",e=>errors.push(e.message));
 let attempts=0;
 await page.route("**/media/firstaid/qa-failure.jpg",route=>{attempts++;return attempts===1?route.fulfill({status:404,body:"missing"}):route.fulfill({status:200,contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180"><rect width="320" height="180" fill="gray"/></svg>'})});
 await page.goto("http://127.0.0.1:"+server.address().port+"/index.html#/topic/cpr");
 await page.waitForFunction(()=>aidManifestState!=="loading");
 await page.evaluate(()=>{const target=document.querySelector(".step-media");target.innerHTML=renderAidFigure({file:"qa-failure.jpg",ru:"Тестовая подпись",en:"Test caption",author:"QA",license:"Test",source:"https://example.invalid",license_url:"https://example.invalid"});});
 const figure=page.locator(".step-media .aid-figure").first();
 await figure.scrollIntoViewIfNeeded();
 await figure.locator(".media-recovery").waitFor({state:"visible"});
 assert.match(await figure.locator("figcaption").textContent(),/Тестовая подпись/);
 assert.equal(await figure.locator(".aid-credit").count(),1);
 assert.ok(await figure.locator("img").isHidden());
 await figure.locator(".media-recovery button").click();
 await figure.locator("img").waitFor({state:"visible"});
 await page.waitForFunction(()=>document.querySelector(".step-media img")?.naturalWidth===320);
 assert.equal(await figure.locator(".media-recovery").count(),0);
 await figure.locator("[data-aid-zoom]").click();
 assert.equal(await figure.locator("[data-aid-zoom]").getAttribute("aria-pressed"),"true");
 assert.ok(await figure.locator(".aid-photo-viewport").evaluate(e=>e.scrollWidth>e.clientWidth));
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
 await page.screenshot({path:"puls-media-zoom.png",animations:"disabled"});
 await figure.locator("[data-aid-zoom]").click();
 assert.equal(await figure.locator(".aid-photo-viewport").evaluate(e=>e.scrollLeft),0);
 await page.evaluate(()=>{const holder=document.querySelector(".step-media");holder.insertAdjacentHTML("beforeend",renderAidFigure({file:"qa-failure.mp4",ru:"Тест видео",en:"Test video",author:"QA",license:"Test",source:"https://example.invalid",license_url:"https://example.invalid"}));const video=holder.querySelector("video");video.dispatchEvent(new Event("error"));});
 const video=page.locator(".step-media .aid-figure").nth(1);
 assert.ok(await video.locator(".media-recovery").isVisible());
 assert.match(await video.locator("figcaption").textContent(),/Тест видео/);
 assert.ok(await page.locator(".emergency-bar .redbtn").isVisible());
 assert.ok(await page.locator(".avoid").isVisible());
 assert.deepEqual(errors,[]);
 console.log("Media error, retry, zoom, caption/credit and emergency UI checks passed",attempts);

 // Real gallery route with valid metadata but a missing thumbnail and a failed original.
 for(const lang of ["ru","en"]){
  const ctx=await browser.newContext({viewport:{width:320,height:568},isMobile:true,hasTouch:true});
  await ctx.addInitScript(lang=>localStorage.setItem("puls3.lang",JSON.stringify(lang)),lang);
  const p=await ctx.newPage(),issues=[],requests={preview:0,original:0,video:0};
  p.on("pageerror",e=>issues.push(e.message));
  const photo="a".repeat(40)+".jpg",clip="b".repeat(40)+".mp4";
  const common={author:"QA",license:"CC BY-SA 3.0",license_url:"https://creativecommons.org/licenses/by-sa/3.0/",source:"https://commons.wikimedia.org/wiki/File:QA.jpg",clinical_approval:false,rights_review:"pending",visual_review:"pending",modifications:"QA fixture",credit_line:"QA source credit",labels:[{id:"guide:cpr",group:"guide",ru:"Тест",en:"Test"}]};
  const original={...common,file:photo,title:"QA photo",sha256:"c".repeat(64)};
  const videoRow={...common,file:clip,title:"QA video",sha256:"d".repeat(64)};
  const preview={...original,original_sha256:original.sha256,sha256:"e".repeat(64),bytes:1200,width:200,height:100};
  await p.route("**/media/review/manifest.json",r=>r.fulfill({json:{schema:1,review_only:[original,videoRow]}}));
  await p.route("**/media/review-previews/manifest.json",r=>r.fulfill({json:{schema:1,items:[preview]}}));
  await p.route("**/media/review-previews/"+photo,r=>{requests.preview++;return r.fulfill({status:404,headers:{"Cache-Control":"no-store"},body:"missing thumbnail"})});
  await p.route("**/media/review/"+photo,r=>{requests.original++;return requests.original===1?r.fulfill({status:404,headers:{"Cache-Control":"no-store"},body:"missing original"}):r.fulfill({status:200,headers:{"Cache-Control":"no-store"},contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180"><rect width="320" height="180" fill="gray"/></svg>'})});
  await p.route("**/media/review/"+clip,r=>{requests.video++;return r.fulfill({status:404,body:"missing video"})});
  await p.goto("http://127.0.0.1:"+server.address().port+"/index.html#/review");
  const photoCard=p.locator(".review-card").filter({hasText:"QA photo"}),img=photoCard.locator("img");
  await photoCard.scrollIntoViewIfNeeded();
  await photoCard.locator(".media-recovery").waitFor({state:"visible"});
  assert.equal(await img.getAttribute("src"),"media/review/"+photo);
  assert.equal(await img.getAttribute("width"),null);
  assert.equal(await img.getAttribute("height"),null);
  assert.equal(requests.preview,1);
  assert.equal(requests.original,1);
  assert.equal(await p.evaluate(file=>reviewPreviewFiles.has(file)||reviewPreviewDimensions.has(file),photo),false);
  assert.ok(await photoCard.locator("strong").isVisible());
  assert.match(await photoCard.textContent(),/QA source credit/);
  assert.ok(await img.isHidden());
  assert.ok(await photoCard.locator("[data-review-original]").isHidden());
  await img.evaluate(i=>i.dispatchEvent(new Event("error")));
  assert.equal(await photoCard.locator(".media-recovery").count(),1);
  await p.screenshot({path:"puls-media-gallery-error-"+lang+".png",animations:"disabled"});
  await photoCard.locator(".media-recovery button").click();
  await p.waitForFunction(()=>document.querySelector(".review-card img")?.naturalWidth===320);
  assert.equal(await photoCard.locator(".media-recovery").count(),0);
  assert.ok(await photoCard.locator("[data-review-original]").isVisible());
  await photoCard.locator("[data-review-original]").click();
  await photoCard.locator("[data-review-original]").click();
  assert.equal(await img.getAttribute("src"),"media/review/"+photo);
  assert.equal(requests.preview,1);
  await p.locator("#review-kind").selectOption("video");
  const videoCard=p.locator(".review-card").filter({hasText:"QA video"}),broken=videoCard.locator("video");
  assert.equal(await broken.getAttribute("aria-label"),"QA video");
  await broken.scrollIntoViewIfNeeded();
  await broken.evaluate(v=>v.load());
  await videoCard.locator(".media-recovery").waitFor({state:"visible"});
  assert.ok(await broken.isHidden());
  assert.ok(requests.video>=1);
  await p.locator("#review-kind").selectOption("photo");
  await p.waitForFunction(()=>document.querySelector(".review-card img")?.naturalWidth===320);
  assert.equal(requests.preview,1,"failed preview must stay excluded after filtering");
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  assert.deepEqual(issues,[]);
  console.log("PASS: real gallery missing thumbnail/original, retry, repeated error, video failure, no re-request",lang,requests);
  await ctx.close();
 }

 // A transient manifest failure must not lock the gallery until app restart.
 for(const lang of ["ru","en"]){
  const ctx=await browser.newContext({viewport:{width:320,height:568},isMobile:true,hasTouch:true});
  await ctx.addInitScript(lang=>localStorage.setItem("puls3.lang",JSON.stringify(lang)),lang);
  const p=await ctx.newPage(),issues=[];let calls=0,previews=0;
  p.on("pageerror",e=>issues.push(e.message));
  const file="c".repeat(40)+".jpg";
  const original={file,title:"Manifest retry QA",author:"QA",license:"CC BY-SA 3.0",license_url:"https://creativecommons.org/licenses/by-sa/3.0/",source:"https://commons.wikimedia.org/wiki/File:QA.jpg",clinical_approval:false,rights_review:"pending",visual_review:"pending",sha256:"d".repeat(64),labels:[]};
  await p.route("**/media/review/manifest.json",r=>{calls++;return calls===1?r.fulfill({status:503,body:"temporary error"}):r.fulfill({json:{schema:1,review_only:[original]}})});
  await p.route("**/media/review-previews/manifest.json",r=>{previews++;return r.fulfill({status:404,body:"optional index absent"})});
  await p.route("**/media/review/"+file,r=>r.fulfill({contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="90"><rect width="160" height="90" fill="gray"/></svg>'}));
  await p.goto("http://127.0.0.1:"+server.address().port+"/index.html#/review");
  const retry=p.locator("#review-retry");
  await retry.waitFor({state:"visible"});
  assert.equal(calls,1);
  assert.match(await retry.innerText(),lang==="ru"?/Повторить/:/Retry/);
  assert.doesNotMatch(await p.locator("#app").innerText(),/доступны офлайн|available offline/);
  // A normal rerender must not trigger an automatic retry storm.
  await p.evaluate(()=>route(true));
  assert.equal(calls,1);
  await retry.click();
  await p.locator(".review-card").waitFor();
  await p.locator(".review-card img").scrollIntoViewIfNeeded();
  await p.waitForFunction(()=>document.querySelector(".review-card img")?.naturalWidth===160);
  assert.equal(calls,2);assert.equal(previews,1);
  assert.equal(await retry.count(),0);
  assert.equal(await p.locator(".review-card img").getAttribute("src"),"media/review/"+file);
  // Test actual AbortController handling without waiting for the production timeout.
  await p.route("**/qa-hung-manifest",async r=>{try{await new Promise(resolve=>setTimeout(resolve,200));await r.fulfill({json:{}})}catch{}});
  assert.equal(await p.evaluate(async()=>{try{await fetchReviewManifest("qa-hung-manifest",20);return "unexpected success"}catch(e){return e.name}}),"AbortError");
  assert.deepEqual(issues,[]);
  console.log("PASS: explicit gallery manifest retry, optional index failure, bounded request",lang);
  await ctx.close();
 }

 // Missing thumbnail alone must never show an error for a healthy original.
 for(const lang of ["ru","en"]){
  const ctx=await browser.newContext({viewport:{width:320,height:568},isMobile:true,hasTouch:true});
  await ctx.addInitScript(lang=>localStorage.setItem("puls3.lang",JSON.stringify(lang)),lang);
  const p=await ctx.newPage(),issues=[];let thumbnails=0,originals=0;
  p.on("pageerror",e=>issues.push(e.message));
  const file="f".repeat(40)+".jpg";
  const original={file,title:"Healthy original QA",author:"QA",license:"CC BY-SA 3.0",license_url:"https://creativecommons.org/licenses/by-sa/3.0/",source:"https://commons.wikimedia.org/wiki/File:QA.jpg",clinical_approval:false,rights_review:"pending",visual_review:"pending",sha256:"a".repeat(64),labels:[]};
  const preview={...original,original_sha256:original.sha256,sha256:"b".repeat(64),bytes:900,width:200,height:100};
  await p.route("**/media/review/manifest.json",r=>r.fulfill({json:{schema:1,review_only:[original]}}));
  await p.route("**/media/review-previews/manifest.json",r=>r.fulfill({json:{schema:1,items:[preview]}}));
  await p.route("**/media/review-previews/"+file,r=>{thumbnails++;return r.fulfill({status:404,body:"missing thumbnail"})});
  await p.route("**/media/review/"+file,r=>{originals++;return r.fulfill({contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180"><rect width="320" height="180" fill="gray"/></svg>'})});
  await p.goto("http://127.0.0.1:"+server.address().port+"/index.html#/review");
  const card=p.locator(".review-card"),img=card.locator("img");
  await img.scrollIntoViewIfNeeded();
  await p.waitForFunction(()=>document.querySelector(".review-card img")?.naturalWidth===320);
  assert.equal(await img.getAttribute("src"),"media/review/"+file);
  assert.ok(await img.isVisible(),"healthy original was hidden by a second error handler");
  assert.equal(await card.locator(".media-recovery").count(),0);
  assert.ok(await card.locator("[data-review-original]").isVisible());
  assert.equal(thumbnails,1);assert.equal(originals,1);
  assert.deepEqual(issues,[]);
  await p.screenshot({path:"puls-media-gallery-original-"+lang+".png",animations:"disabled"});
  console.log("PASS: missing thumbnail with healthy original never shows false error",lang);
  await ctx.close();
 }

 // Entering the gallery during a delayed preview index must not expose a partial snapshot.
 {
  const ctx=await browser.newContext({viewport:{width:320,height:568},isMobile:true,hasTouch:true});
  const p=await ctx.newPage(),issues=[];p.on("pageerror",e=>issues.push(e.message));
  const file="d".repeat(40)+".jpg";
  const original={file,title:"Atomic gallery QA",author:"QA",license:"CC BY-SA 3.0",license_url:"https://creativecommons.org/licenses/by-sa/3.0/",source:"https://commons.wikimedia.org/wiki/File:QA.jpg",clinical_approval:false,rights_review:"pending",visual_review:"pending",sha256:"a".repeat(64),labels:[]};
  const preview={...original,original_sha256:original.sha256,sha256:"b".repeat(64),bytes:900,width:200,height:100};
  let release,requested;
  const gate=new Promise(r=>release=r),waiting=new Promise(r=>requested=r);
  let manifests=0,previews=0,originalRequests=0;
  await p.route("**/media/review/manifest.json",r=>{manifests++;return r.fulfill({json:{schema:1,review_only:[original]}})});
  await p.route("**/media/review-previews/manifest.json",async r=>{requested();await gate;await r.fulfill({json:{schema:1,items:[preview]}})});
  const svg='<svg xmlns="http://www.w3.org/2000/svg" width="200" height="100"><rect width="200" height="100" fill="gray"/></svg>';
  await p.route("**/media/review-previews/"+file,r=>{previews++;return r.fulfill({contentType:"image/svg+xml",body:svg})});
  await p.route("**/media/review/"+file,r=>{originalRequests++;return r.fulfill({contentType:"image/svg+xml",body:svg})});
  try{
   await p.goto("http://127.0.0.1:"+server.address().port+"/index.html#/more");
   await waiting;
   await p.evaluate(()=>{location.hash="#/review"});
   await p.waitForFunction(()=>renderedHash==="#/review");
   assert.equal(await p.evaluate(()=>reviewMedia===null&&reviewLoading),true,"partially loaded gallery must not expose cards");
   assert.equal(await p.locator(".review-card").count(),0);
   assert.equal(manifests,1);
  }finally{release()}
  await p.locator(".review-card").waitFor();
  await p.locator(".review-card img").scrollIntoViewIfNeeded();
  await p.waitForFunction(()=>document.querySelector(".review-card img")?.naturalWidth===200);
  assert.equal(await p.locator(".review-card img").getAttribute("src"),"media/review-previews/"+file);
  assert.equal(previews,1);assert.equal(originalRequests,0);
  assert.deepEqual(issues,[]);
  console.log("PASS: delayed optional manifest publishes one complete gallery snapshot");
  await ctx.close();
 }

 // Direct topic entry must not construct unrelated media; equivalent visible results retain the DOM.
 for(const lang of ["ru","en"]){
  const ctx=await browser.newContext({viewport:{width:320,height:568},isMobile:true,hasTouch:true});
  await ctx.addInitScript(lang=>localStorage.setItem("puls3.lang",JSON.stringify(lang)),lang);
  const p=await ctx.newPage(),issues=[],requests=[];
  p.on("pageerror",e=>issues.push(e.message));
  const common={author:"QA",license:"CC BY-SA 3.0",license_url:"https://creativecommons.org/licenses/by-sa/3.0/",source:"https://commons.wikimedia.org/wiki/File:QA.jpg",clinical_approval:false,rights_review:"pending",visual_review:"pending",sha256:"c".repeat(64)};
  const unrelated={...common,file:"a".repeat(40)+".jpg",title:"Unrelated",labels:[{id:"guide:burn",group:"guide",ru:"Ожог",en:"Burn"}]};
  const rows=Array.from({length:25},(_,i)=>({...common,file:(i+2).toString(16).padStart(40,"0")+".jpg",title:i<12?"Alpha Beta":"Alpha Gamma",labels:[{id:"guide:cpr",group:"guide",ru:"СЛР",en:"CPR"}]}));
  await p.route("**/media/review/manifest.json",r=>r.fulfill({json:{schema:1,review_only:[unrelated,...rows]}}));
  await p.route("**/media/review-previews/manifest.json",r=>r.fulfill({status:404}));
  await p.route("**/media/review/*.jpg",r=>{requests.push(r.request().url());return r.fulfill({contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="90"><rect width="160" height="90" fill="gray"/></svg>'})});
  await p.goto("http://127.0.0.1:"+server.address().port+"/index.html#/review/guide/cpr");
  await p.locator(".review-card").first().waitFor();
  assert.equal(await p.locator(".review-card").count(),12);
  assert.equal(await p.locator("#review-topic").inputValue(),"guide:cpr");
  assert.ok(!requests.some(url=>url.endsWith(unrelated.file)));
  await p.evaluate(()=>{window.originalCard=document.querySelector(".review-card");window.originalImage=document.querySelector(".review-card img")});
  await p.locator("#review-q").fill("Alpha");
  await p.locator("#review-q").fill("Alpha Beta");
  assert.equal(await p.evaluate(()=>window.originalCard===document.querySelector(".review-card")&&window.originalImage===document.querySelector(".review-card img")),true);
  assert.match(await p.locator("#review-count").innerText(),/12/);
  assert.ok(await p.locator("#review-next").isHidden());
  await p.locator("#review-q").fill("Alpha Gamma");
  assert.equal(await p.evaluate(()=>window.originalCard===document.querySelector(".review-card")),false);
  assert.ok(await p.locator("#review-next").isVisible());
  await p.locator("#review-next").click();
  assert.equal(await p.locator(".review-card").count(),1);
  assert.ok(await p.locator("#review-next").isHidden());
  await p.locator("#review-prev").click();
  assert.equal(await p.locator(".review-card").count(),12);
  assert.deepEqual(issues,[]);
  await p.screenshot({path:"puls-media-stable-page-"+lang+".png",animations:"disabled"});
  console.log("PASS: direct topic first render, stable DOM on equivalent visible results, counts and pagination",lang);
  await ctx.close();
 }

 // Missing manifest in More must expose the same recovery route, not a dead end.
 for(const lang of ["ru","en"]){
  const ctx=await browser.newContext({viewport:{width:320,height:568},isMobile:true,hasTouch:true});
  await ctx.addInitScript(lang=>localStorage.setItem("puls3.lang",JSON.stringify(lang)),lang);
  const p=await ctx.newPage(),issues=[];let attempts=0;
  p.on("pageerror",e=>issues.push(e.message));
  const file="e".repeat(40)+".jpg";
  const row={file,title:"Recovered gallery",author:"QA",license:"CC BY-SA 3.0",license_url:"https://creativecommons.org/licenses/by-sa/3.0/",source:"https://commons.wikimedia.org/wiki/File:QA.jpg",clinical_approval:false,rights_review:"pending",visual_review:"pending",sha256:"c".repeat(64),labels:[]};
  await p.route("**/media/review/manifest.json",r=>{attempts++;return attempts===1?r.fulfill({status:503}):r.fulfill({json:{schema:1,review_only:[row]}})});
  await p.route("**/media/review-previews/manifest.json",r=>r.fulfill({status:404}));
  await p.route("**/media/review/"+file,r=>r.fulfill({contentType:"image/svg+xml",body:'<svg xmlns="http://www.w3.org/2000/svg" width="160" height="90"><rect width="160" height="90" fill="gray"/></svg>'}));
  await p.goto("http://127.0.0.1:"+server.address().port+"/index.html#/more");
  const link=p.locator('#review-link-slot a[href="#/review"]');
  await link.waitFor({state:"visible"});
  assert.match(await link.innerText(),lang==="ru"?/недоступна/:/unavailable/);
  assert.equal(attempts,1);
  await link.click();
  await p.locator("#review-retry").click();
  await p.locator(".review-card").waitFor();
  assert.equal(attempts,2);
  await p.locator('#nav a[href="#/sos"]').click();
  await p.waitForFunction(()=>renderedHash==="#/sos");
  assert.equal(await p.locator("#review-link-slot,#review-retry,.review-card").count(),0);
  await p.locator('#nav a[href="#/more"]').click();
  await link.waitFor({state:"visible"});
  assert.doesNotMatch(await link.innerText(),/недоступна|unavailable/);
  assert.equal(attempts,2);
  assert.deepEqual(issues,[]);
  console.log("PASS: missing gallery entry in More can recover, no SOS clutter",lang);
  await ctx.close();
 }
}finally{await browser?.close();await new Promise(r=>server.close(r))}
