import {chromium} from "playwright";
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {readFile} from "node:fs/promises";
import {createHash} from "node:crypto";
const main="app/src/main/assets/",debug="app/src/debug/assets/";
const photo="55c4924b3c7800d4c241b8ac6035185f9310991f.jpg";
const digest="04a6ff5149985e83ce3f41a0ea8a752e90e95efc81b2519ed6258eac489c28e9";
const bytes=await readFile(debug+"media/review/"+photo);
assert.equal(createHash("sha256").update(bytes).digest("hex"),digest);
const server=createServer(async(req,res)=>{
 try{
  const url=new URL(req.url,"http://127.0.0.1"),p=decodeURIComponent(url.pathname).slice(1);
  if(!/^[a-zA-Z0-9./_-]+$/.test(p)||p.includes(".."))throw Error("path");
  let data;try{data=await readFile(debug+p)}catch{data=await readFile(main+p)}
  res.writeHead(200,{"Content-Type":p.endsWith(".json")?"application/json":p.endsWith(".jpg")?"image/jpeg":p.endsWith(".html")?"text/html; charset=utf-8":"application/octet-stream"});res.end(data);
 }catch{res.writeHead(404);res.end()}
});
await new Promise(r=>server.listen(0,"127.0.0.1",r));let browser;
try{
 browser=await chromium.launch({headless:true,args:["--no-sandbox"]});
 const page=await browser.newPage({viewport:{width:360,height:780},isMobile:true,hasTouch:true});
 const base="http://127.0.0.1:"+server.address().port,errors=[],external=[];
 page.on("pageerror",e=>errors.push(e.message));
 await page.route("**/*",r=>{if(r.request().url().startsWith(base+"/"))return r.continue();external.push(r.request().url());return r.abort()});
 await page.goto(base+"/index.html#/topic/unconscious");
 const pic=page.locator(".guide-step-examples[data-example-index=\"1\"] img");
 await pic.waitFor({state:"visible",timeout:20000});
 await page.waitForFunction(()=>document.querySelector(".guide-step-examples[data-example-index=\"1\"] img")?.naturalWidth>0);
 assert.equal(await pic.getAttribute("src"),"media/review/"+photo);
 assert.equal(await pic.evaluate(e=>!!e.closest("details:not([open])")),false);
 assert.ok(await page.evaluate(()=>document.querySelector(".step-list").compareDocumentPosition(document.querySelector("#topic-media"))&Node.DOCUMENT_POSITION_FOLLOWING));
 assert.ok(await page.locator(".avoid").isVisible());
 assert.equal(await page.locator("#topic-media video[src*='82689beb']").count(),0);
 assert.ok(await page.locator("#topic-media a[href*='redcross.org.uk']").isVisible());
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
 await pic.scrollIntoViewIfNeeded();
 await page.screenshot({path:"puls-recovery-guide-inline.png",animations:"disabled"});
 assert.equal(await page.locator(".guide-options").evaluate(e=>e.open),false);
 assert.equal(await page.locator(".step-cue,.guide-visual").count(),0);
 assert.equal(await page.locator(".step").first().evaluate(e=>getComputedStyle(e).borderRadius),"0px");
 await page.screenshot({path:"puls-recovery-clean.png",fullPage:true,animations:"disabled"});
 await page.goto(base+"/index.html#/topic/bleeding");
 await page.locator(".bleeding-recognition").waitFor({state:"visible"});
 assert.match(await page.locator(".bleeding-danger").innerText(),/ОПАСНО/);
 assert.equal(await page.locator(".bleeding-danger strong").evaluate(e=>getComputedStyle(e).color),"rgb(255, 129, 137)");
 assert.equal(await page.locator(".guide-options").evaluate(e=>e.open),false);
 await page.screenshot({path:"puls-bleeding-clean.png",fullPage:true,animations:"disabled"});
 await page.goto(base+"/index.html#/topic/burn");
 assert.equal(await page.locator(".bleeding-recognition").count(),0);
 assert.equal(await page.locator(".step-cue,.guide-visual").count(),0);
 await page.screenshot({path:"puls-burn-clean.png",fullPage:true,animations:"disabled"});
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 console.log("PASS actual recovery-guide photograph decoded offline inside step two; unrelated video excluded; online video labelled.");
}finally{await browser?.close();await new Promise(r=>server.close(r))}
