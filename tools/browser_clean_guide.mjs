import {chromium} from "playwright";
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {readFile} from "node:fs/promises";
const html=await readFile("app/src/main/assets/index.html");
const server=createServer((req,res)=>{if(req.url.split("?")[0]==="/index.html"){res.writeHead(200,{"Content-Type":"text/html; charset=utf-8"});res.end(html)}else{res.writeHead(404);res.end()}});
await new Promise(r=>server.listen(0,"127.0.0.1",r));let browser;
try{
 browser=await chromium.launch({headless:true,args:["--no-sandbox"]});
 const page=await browser.newPage({viewport:{width:360,height:780},isMobile:true,hasTouch:true});
 const url="http://127.0.0.1:"+server.address().port+"/index.html";
 for(const id of ["bleeding","unconscious","wound","cpr"]){
  await page.goto(url+"#/topic/"+id);await page.locator(".step-list .step").first().waitFor();
  assert.equal(await page.locator(".step-cue").count(),0);
  const css=await page.locator(".step-list .step").first().evaluate(e=>({border:getComputedStyle(e).borderTopWidth,shadow:getComputedStyle(e).boxShadow,font:parseFloat(getComputedStyle(e.querySelector(".step-text")).fontSize)}));
  assert.equal(css.border,"0px");assert.equal(css.shadow,"none");assert.ok(css.font>=17);
  assert.ok(await page.evaluate(()=>document.querySelector(".step-list").compareDocumentPosition(document.querySelector("#topic-media"))&Node.DOCUMENT_POSITION_FOLLOWING));
  assert.ok(await page.evaluate(()=>document.querySelector("#topic-media").compareDocumentPosition(document.querySelector(".guide-secondary-tools"))&Node.DOCUMENT_POSITION_FOLLOWING));
  assert.equal(await page.locator(".guide-secondary-tools").getAttribute("open"),null);
  assert.equal(await page.locator(".bleeding-recognition").count(),id==="bleeding"?1:0);
  assert.ok(await page.locator(".avoid").isVisible());
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
  if(id==="bleeding"){assert.match(await page.locator(".bleeding-recognition").textContent(),/Не определяй тяжесть только по цвету/);await page.screenshot({path:"puls-clean-bleeding.png",animations:"disabled"});}
  if(id==="unconscious")await page.screenshot({path:"puls-clean-recovery.png",animations:"disabled"});
 }
 console.log("PASS text-first, uncluttered guide screens, selective critical typography, reading controls after media");
}finally{await browser?.close();await new Promise(r=>server.close(r))}
