import {chromium} from "playwright";
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {readFile} from "node:fs/promises";
const html=await readFile("app/src/main/assets/index.html");
const server=createServer((req,res)=>{if(req.url.split("?")[0]==="/index.html"){res.writeHead(200,{"Content-Type":"text/html; charset=utf-8"});res.end(html)}else{res.writeHead(404);res.end()}});
await new Promise(r=>server.listen(0,"127.0.0.1",r));let browser;
try{
 browser=await chromium.launch({headless:true,args:["--no-sandbox"]});
 const base="http://127.0.0.1:"+server.address().port,external=[],errors=[];
 const page=await browser.newPage({viewport:{width:360,height:740},isMobile:true,hasTouch:true,reducedMotion:"reduce"});
 page.on("pageerror",e=>errors.push(e.message));
 await page.route("**/*",r=>{if(r.request().url().startsWith(base+"/"))return r.continue();external.push(r.request().url());return r.abort()});
 await page.goto(base+"/index.html#/sos");
 const first=page.locator("#sos-browse .emergency-tile");
 assert.equal(await first.nth(0).getAttribute("href"),"#/topic/cpr");
 assert.equal(await first.nth(1).getAttribute("href"),"#/topic/unconscious");
 assert.match(await first.nth(0).innerText(),/не дышит нормально/);
 assert.match(await first.nth(1).innerText(),/Без сознания, дышит/);
 assert.ok(await first.nth(0).evaluate(e=>e.getBoundingClientRect().height>=44));
 await page.screenshot({path:"puls-human-sos.png",fullPage:true,animations:"disabled"});
 await first.nth(1).click();
 await page.waitForSelector(".clean-guide");
 assert.equal(await page.locator(".guide-options").evaluate(e=>e.open),false);
 assert.equal(await page.locator(".step-cue,.guide-visual,.recall-item").count(),0);
 assert.equal(await page.locator(".action-emphasis").count(),2);
 assert.ok(await page.locator(".immediate-guide-links a[href='#/topic/cpr']").isVisible());
 const h=await page.locator(".step-list .step").first().evaluate(e=>e.getBoundingClientRect().top);
 assert.ok(h<740,"first instruction starts on first viewport");
 await page.screenshot({path:"puls-human-recovery.png",fullPage:true,animations:"disabled"});
 await page.goto(base+"/index.html#/topic/bleeding");
 await page.locator(".bleeding-danger").waitFor();
 assert.ok(await page.locator(".bleeding-danger strong").isVisible());
 assert.ok(await page.locator(".immediate-guide-links a[href='#/topic/tourniquet']").isVisible());
 await page.screenshot({path:"puls-human-bleeding.png",fullPage:true,animations:"disabled"});
 await page.goto(base+"/index.html#/topic/burn");
 assert.equal(await page.locator(".bleeding-danger").count(),0);
 assert.equal(await page.locator(".action-emphasis").count(),1);
 await page.goto(base+"/index.html#/home");
 await page.locator(".home-study-link").click();
 await page.waitForSelector(".recall-section");
 assert.equal(await page.locator(".study-section").evaluate(e=>e.open),true);
 assert.equal(await page.locator(".recall-item").count(),16);
 const recall=page.locator(".recall-item").nth(2);
 await recall.locator(":scope > summary").click();
 assert.equal(await recall.locator(".recall-answer").evaluate(e=>e.open),false);
 assert.ok(await recall.locator(".recall-prompt").isVisible());
 await recall.locator(".recall-answer > summary").click();
 assert.equal(await recall.locator(".recall-answer li").count(),3);
 await page.screenshot({path:"puls-human-study.png",fullPage:true,animations:"disabled"});
 for(const width of [320,360,412]){
  await page.setViewportSize({width,height:740});
  for(const lang of ["ru","en"])for(const light of [false,true]){
   await page.goto(base+"/index.html#/topic/cpr");
   await page.evaluate(({lang,light})=>{state.lang=lang;state.light=light;state.readingScale=200;route(true)},{lang,light});
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"overflow "+width+" "+lang+" "+light);
   assert.ok(await page.locator(".emergency-bar .redbtn").isVisible());
   assert.equal(await page.locator(".step").count(),5);
   assert.equal(await page.locator(".guide-options").evaluate(e=>e.open),false);
   const colors=await page.locator(".stepnum").first().evaluate(e=>{const c=getComputedStyle(e);return [c.color,c.backgroundColor]});
   const luminance=v=>{const rgb=v.match(/\d+/g).slice(0,3).map(Number).map(c=>{c/=255;return c<=.04045?c/12.92:((c+.055)/1.055)**2.4});return .2126*rgb[0]+.7152*rgb[1]+.0722*rgb[2]};
   const a=colors.map(luminance);assert.ok((Math.max(...a)+.05)/(Math.min(...a)+.05)>=4.5,"step number contrast");
  }
 }
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
 console.log("PASS: breathing decision tiles, no emergency study clutter, safe cross-links, recall, 12 mobile/theme/language/200% font combinations, step number contrast, no external calls.");
}finally{await browser?.close();await new Promise(r=>server.close(r))}
