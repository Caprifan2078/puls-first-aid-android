import { chromium } from "playwright";
import assert from "node:assert/strict";
import { createServer } from "node:http";
import { createReadStream } from "node:fs";
import { stat, readFile } from "node:fs/promises";
import { resolve, extname, sep } from "node:path";
const main=resolve("app/src/main/assets"),debug=resolve("app/src/debug/assets");
const rows=JSON.parse(await readFile(debug+"/media/review/manifest.json","utf8")).review_only;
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
 await page.goto(url+"/index.html#/more");
 await page.locator('a[href="#/review"]').click();
 await page.locator("#review-results").waitFor();
 assert.equal(await page.locator(".review-card").count(),Math.min(12,rows.length));
 await page.locator("#review-kind").selectOption("photo");
 await page.waitForFunction(()=>document.querySelector(".review-card img")?.naturalWidth>0);
 const firstPhoto=page.locator(".review-card img").first();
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
 await page.locator("#review-topic").selectOption("");
 await page.locator("#review-group").selectOption("");
 await page.locator("#review-kind").selectOption("video");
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
