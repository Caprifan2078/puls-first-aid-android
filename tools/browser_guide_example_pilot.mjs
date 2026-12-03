import {chromium} from "playwright";
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {readFile} from "node:fs/promises";
import {createHash} from "node:crypto";
const main="app/src/main/assets/",debug="app/src/debug/assets/";
const html=await readFile(main+"index.html","utf8");
const pins=JSON.parse(html.match(/const GUIDE_STEP_EXAMPLES=(\[[^\n]*\]);/)[1]);
for(const pin of pins){
 const data=await readFile(debug+"media/review/"+pin.file);
 assert.equal(createHash("sha256").update(data).digest("hex"),pin.sha256);
}
const server=createServer(async(req,res)=>{
 try{
 const p=decodeURIComponent(new URL(req.url,"http://127.0.0.1").pathname).slice(1);
 if(!/^[a-zA-Z0-9./_-]+$/.test(p)||p.includes(".."))throw Error("path");
 let data;try{data=await readFile(debug+p)}catch{data=await readFile(main+p)}
 const type=p.endsWith(".json")?"application/json":p.endsWith(".jpg")?"image/jpeg":p.endsWith(".mp4")?"video/mp4":p.endsWith(".html")?"text/html; charset=utf-8":"application/octet-stream";
 const range=req.headers.range?.match(/^bytes=(\d+)-(\d*)$/);
 if(range){const start=Number(range[1]),end=Math.min(range[2]?Number(range[2]):data.length-1,data.length-1);
 if(start>=data.length||end<start){res.writeHead(416,{"Content-Range":"bytes */"+data.length});res.end();return}
 res.writeHead(206,{"Content-Type":type,"Accept-Ranges":"bytes","Content-Range":"bytes "+start+"-"+end+"/"+data.length,"Content-Length":end-start+1});res.end(data.subarray(start,end+1));return}
 res.writeHead(200,{"Content-Type":type,"Content-Length":data.length,"Accept-Ranges":"bytes"});res.end(data);
 }catch{res.writeHead(404);res.end()}
});
await new Promise(r=>server.listen(0,"127.0.0.1",r));
let browser;
try{
 browser=await chromium.launch({channel:"chrome",headless:true,args:["--no-sandbox"]});
 const page=await browser.newPage({viewport:{width:360,height:780},isMobile:true,hasTouch:true});
 const base="http://127.0.0.1:"+server.address().port,errors=[],external=[];
 page.on("pageerror",e=>errors.push(e.message));
 await page.route("**/*",r=>{if(r.request().url().startsWith(base+"/"))return r.continue();external.push(r.request().url());return r.abort()});
 for(const topic of new Set(pins.map(p=>p.topic))){
  await page.goto(base+"/index.html#/topic/"+topic);
  const expected=pins.filter(p=>p.topic===topic);
  await page.waitForFunction(n=>document.querySelectorAll(".guide-step-example").length===n,expected.length);
  // One-tap compact mode must preserve all actions and the exact media nodes.
  const textToggle=page.locator("#guide-text-only");
  const stepsBefore=await page.locator(".step-list .step-text").evaluateAll(nodes=>nodes.map(n=>n.firstChild?.textContent));
  await page.evaluate(()=>{window.__pulsStep=document.querySelector(".step-list .step");window.__pulsFigure=document.querySelector(".guide-step-example")});
  await textToggle.click();
  assert.equal(await textToggle.getAttribute("aria-pressed"),"true");
  assert.equal(await page.locator(".guide-step-example").first().isVisible(),false);
  assert.equal(await page.locator("#media-jump").isVisible(),false);
  assert.deepEqual(await page.locator(".step-list .step-text").evaluateAll(nodes=>nodes.map(n=>n.firstChild?.textContent)),stepsBefore);
  assert.equal(await page.locator(".avoid").isVisible(),true);
  await textToggle.click();
  assert.equal(await textToggle.getAttribute("aria-pressed"),"false");
  assert.equal(await page.locator(".guide-step-example").first().isVisible(),true);
  assert.equal(await page.evaluate(()=>window.__pulsStep===document.querySelector(".step-list .step")&&window.__pulsFigure===document.querySelector(".guide-step-example")),true);
  await page.locator("#media-jump").click();
  await page.waitForFunction(()=>{
   const first=document.querySelector(".guide-step-examples .aid-figure");
   if(!first)return false;
   const r=first.getBoundingClientRect();
   return r.top>=-1 && r.top<innerHeight*0.7;
  },null,{timeout:5000});

  for(const pin of expected){
   const fig=page.locator('.guide-step-examples[data-example-index="'+pin.step_index+'"] .guide-step-example[data-example-file="'+pin.file+'"]');
   await fig.scrollIntoViewIfNeeded();
   assert.equal(await fig.evaluate(e=>!!e.closest("details:not([open])")),false);
   const media=fig.locator(pin.file.endsWith(".mp4")?"video":"img");
   assert.equal(await media.getAttribute("src"),"media/review/"+pin.file);
   if(pin.file.endsWith(".mp4")){
    await media.evaluate(async el=>{el.muted=true;await el.play()});
    await page.waitForFunction(()=>[...document.querySelectorAll(".guide-step-example video")].some(v=>v.currentTime>0.15));
    await textToggle.click();
     assert.equal(await media.evaluate(el=>el.paused),true);
     await textToggle.click();
     assert.equal(await media.evaluate(el=>el.paused),true);
     await fig.scrollIntoViewIfNeeded();
   }else{
    await page.waitForFunction(file=>[...document.images].some(im=>im.src.endsWith(file)&&im.naturalWidth>0),pin.file);
    assert.deepEqual(await media.evaluate(im=>[im.naturalWidth,im.naturalHeight]),[pin.width,pin.height]);
    assert.deepEqual(await media.evaluate(im=>[Number(im.getAttribute("width")),Number(im.getAttribute("height"))]),[pin.width,pin.height]);
    await fig.locator("[data-aid-zoom]").waitFor();
   }
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
   await page.screenshot({path:"puls-pilot-"+topic+"-"+pin.step_index+".png",animations:"disabled"});
  }
 }

 // A failed manifest must be recoverable from the guide itself, without reloading or losing the text.
 for(const lang of ["ru","en"]){
  let requests=0;
  const pattern="**/media/review/manifest.json";
  const failOnce=async route=>{requests++;if(requests===1)return route.fulfill({status:503,body:"unavailable"});return route.fallback()};
  await page.route(pattern,failOnce);
  await page.goto(base+"/index.html?qa=retry-"+lang+"#/topic/cpr");
  await page.waitForFunction(()=>document.querySelector("#guide-example-retry"));
  assert.equal(requests,1,"fresh document must issue the intercepted manifest request");
  if(await page.locator("html").getAttribute("lang")!==lang)await page.locator("#langbtn").click();
  const retry=page.locator("#guide-example-retry");
  await retry.waitFor();
  assert.match(await retry.innerText(),lang==="ru"?/Повторить/:/Retry/);
  const stepCount=await page.locator(".step-list .step").count();
  assert.equal(stepCount,5);
  await page.evaluate(()=>{window.__pulsOriginalStep=document.querySelector(".step-list .step")});
  await retry.click();
  const image=page.locator(".guide-step-example img");
  await image.scrollIntoViewIfNeeded();
  await page.waitForFunction(()=>document.querySelector(".guide-step-example img")?.naturalWidth>0);
  assert.equal(await page.locator("#guide-example-retry").count(),0);
  assert.equal(await page.locator(".step-list .step").count(),stepCount);
  assert.equal(await page.evaluate(()=>window.__pulsOriginalStep===document.querySelector(".step-list .step")),true);
  assert.equal(requests,2);
  await page.screenshot({path:"puls-pilot-retry-"+lang+".png",animations:"disabled"});
  await page.waitForFunction(()=>reviewLoading===false);
  await page.unroute(pattern,failOnce);
  console.log("PASS guide manifest recovery "+lang);
 }

 // A slow optional thumbnail manifest cannot block the original inside a guide.
 const previewPattern="**/media/review-previews/manifest.json";
 let releasePreview,previewFinished=false,previewStarted=false;
 const previewGate=new Promise(resolve=>{releasePreview=resolve});
 const heldPreview=async route=>{previewStarted=true;await previewGate;previewFinished=true;await route.fulfill({status:404,body:"no previews"})};
 await page.route(previewPattern,heldPreview);
 try{
  await page.goto(base+"/index.html?qa=held-preview#/topic/cpr");
  await page.locator(".guide-step-example img").scrollIntoViewIfNeeded({timeout:5000});
  await page.waitForFunction(()=>document.querySelector(".guide-step-example img")?.naturalWidth>0,null,{timeout:5000});
  assert.equal(previewStarted,true);assert.equal(previewFinished,false);
  await page.evaluate(()=>{window.__pulsOriginalImage=document.querySelector(".guide-step-example img")});
  releasePreview();
  await page.waitForFunction(()=>reviewLoading===false);
  assert.equal(await page.evaluate(()=>window.__pulsOriginalImage===document.querySelector(".guide-step-example img")),true);
 }finally{releasePreview();await page.unroute(previewPattern,heldPreview)}
 console.log("PASS guide originals before optional previews");

 // Hold the real original image until its loading status and disabled zoom are visible.
 const photoPattern="**/media/review/"+pins[0].file;
 let releasePhoto,photoRequests=0;
 const photoGate=new Promise(resolve=>{releasePhoto=resolve});
 const delayPhoto=async route=>{photoRequests++;if(photoRequests===1){await photoGate;return route.fulfill({status:503,body:"unavailable"})}return route.fallback()};
 await page.route(photoPattern,delayPhoto);
 try{
  await page.goto(base+"/index.html?qa=photo-state#/topic/cpr",{waitUntil:"domcontentloaded"});
  const figure=page.locator(".guide-step-example");
  await figure.scrollIntoViewIfNeeded();
  await page.waitForFunction(()=>document.querySelector(".example-photo-progress:not([hidden])"));
  assert.equal(await figure.locator("[data-aid-zoom]").isDisabled(),true);
  assert.equal(await figure.locator(".aid-photo-viewport").getAttribute("aria-busy"),"true");
  releasePhoto();
  await figure.locator(".media-recovery button").waitFor();
  assert.equal(await figure.locator(".example-photo-progress").isVisible(),false);
  await figure.locator(".media-recovery button").click();
  await page.waitForFunction(()=>{const img=document.querySelector(".guide-step-example img");return img?.naturalWidth>0&&!img.hidden});
  assert.equal(await figure.locator("[data-aid-zoom]").isEnabled(),true);
  assert.equal(await figure.locator(".aid-photo-viewport").getAttribute("aria-busy"),"false");
  assert.equal(await figure.locator(".example-photo-progress").isVisible(),false);
  assert.equal(await page.locator(".step-list .step").count(),5);
  assert.ok(photoRequests>=2);
  console.log("PASS actual photo loading, failure, retry and zoom readiness");
 }finally{releasePhoto();await page.unroute(photoPattern,delayPhoto)}
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 console.log("PASS real archived images decoded and video played inside all bound steps with no external requests");
}finally{await browser?.close();await new Promise(r=>server.close(r))}
