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
 const url="http://127.0.0.1:"+server.address().port;const errors=[];page.on("pageerror",e=>errors.push(e.message));
 await page.goto(url+"/index.html#/topic/cpr");
 const original=await page.locator(".step-text").first().evaluate(e=>parseFloat(getComputedStyle(e).fontSize));
 await page.locator(".guide-options > summary").click();await page.locator(".reading-tools summary").click();await page.locator('[data-reading-scale="200"]').click();await page.locator("[data-reading-spacing]").check();
 const larger=await page.locator(".step-text").first().evaluate(e=>parseFloat(getComputedStyle(e).fontSize));assert.ok(larger>original*1.95);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
 await page.reload();assert.match(await page.locator(".reading-tools summary").textContent(),/200%/);
 assert.ok(await page.locator(".avoid").isVisible());assert.ok(await page.locator(".emergency-bar .redbtn").isVisible());
 await page.locator(".guide-options > summary").click();await page.locator(".guide-explanation summary").click();assert.ok(await page.locator(".guide-explanation p").first().isVisible());
 const bench=await page.evaluate(()=>{const terms=["инсульт","не дышит","кровь","ожог","аллергия","stroke","burn","baby not breathing","судороги","перелом"];const raw=terms.map(q=>computeTopicRows(q).map(p=>p.id).join(","));searchTopicRows.cache?.clear();let start=performance.now();for(let n=0;n<30;n++)for(const q of terms)computeTopicRows(q);const uncached=performance.now()-start;start=performance.now();for(let n=0;n<30;n++)for(const q of terms)searchTopicRows(q);const cached=performance.now()-start;return {queries:300,uncached_ms:uncached,cached_ms:cached,identical:terms.every((q,i)=>searchTopicRows(q).map(p=>p.id).join(",")===raw[i]),entries:searchTopicRows.cache.size}});
 assert.ok(bench.identical);
 const equivalence=await page.evaluate(()=>{const queries=["инсульт","судорги","судорга","ожог","не дышит","строк","строке","chokng","bleed","brething","аллергия","перелом","душит","отравлние","asthma","sugar"];const legacy=(p,q)=>{const query=norm(q).split(" ").filter(w=>w.length>1).slice(0,8);const hay=norm(p.ru+" "+p.en+" "+p.aliases+" "+(p.stepsRu||[]).join(" ")+" "+(p.stepsEn||[]).join(" "));const words=[...new Set(hay.split(" ").filter(w=>w.length>2))];return query.every(w=>hay.includes(w)||(w.length>=4&&words.some(z=>z.startsWith(w.slice(0,4))))||(w.length>=5&&words.some(z=>z[0]===w[0]&&oneEdit(w,z))))};return {count:PAGES.length*queries.length,ok:PAGES.every(p=>queries.every(q=>legacy(p,q)===match(p,q)))}});assert.ok(equivalence.ok);console.log("MATCH EQUIVALENCE "+JSON.stringify(equivalence));assert.ok(bench.entries<=64);console.log("SEARCH BENCHMARK "+JSON.stringify(bench));
 await page.screenshot({path:"puls-reading-200.png",animations:"disabled"});assert.deepEqual(errors,[]);
}finally{await browser?.close();await new Promise(r=>server.close(r))}
