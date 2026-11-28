import {chromium} from "playwright";
import {createServer} from "node:http";
import {readFile,mkdir} from "node:fs/promises";
import {resolve,extname} from "node:path";
import assert from "node:assert/strict";
const root=resolve("app/src/main/assets");
const server=createServer(async(req,res)=>{try{const p=resolve(root,"."+new URL(req.url,"http://127.0.0.1").pathname.replace(/^\/$/,"/index.html"));if(!p.startsWith(root+"/"))throw Error("path");const d=await readFile(p);res.setHeader("Content-Type",({".html":"text/html; charset=utf-8",".json":"application/json",".jpg":"image/jpeg",".mp4":"video/mp4"})[extname(p)]||"application/octet-stream");res.end(d)}catch{res.statusCode=404;res.end()}});
await new Promise(r=>server.listen(0,"127.0.0.1",r));
const origin="http://127.0.0.1:"+server.address().port;
const browser=await chromium.launch({headless:true,args:["--no-sandbox"]});
try{
 const page=await browser.newPage({viewport:{width:393,height:852},deviceScaleFactor:1});
 const external=[],errors=[];page.on("pageerror",e=>errors.push(String(e)));await page.route("**/*",r=>r.request().url().startsWith(origin)?r.continue():(external.push(r.request().url()),r.abort()));
 await page.goto(origin+"/#/topic/cpr");await page.locator(".step-action").first().waitFor();
 assert.equal(await page.locator(".step-action").count(),5);
 assert.equal(await page.locator("#topic-learning a").count(),1);
 assert.equal(await page.locator(".step-action").first().evaluate(e=>Number(getComputedStyle(e).fontWeight)>=600),true);
 await mkdir("inline-screens",{recursive:true});await page.screenshot({path:"inline-screens/cpr.png",fullPage:true});
 const rows=JSON.parse(await readFile(root+"/media/context/manifest.json","utf8"));
 assert.ok(rows.length);
 const id=({ "aed-device":"aed","autoinjector":"anaphylaxis","inhaler":"asthma","thermometer":"fever","glucose-meter":"lowbloodsugar","gauze":"wound"})[rows[0].id];
 await page.goto(origin+"/#/topic/"+id);
 const image=page.locator(".topic-context img").first();await image.scrollIntoViewIfNeeded();await page.waitForFunction(()=>document.querySelector(".topic-context img")?.naturalWidth>0);
 await page.screenshot({path:"inline-screens/equipment.png",fullPage:true});
 assert.equal(await page.locator(".review-card").count(),0);
 assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
 console.log("PASS: visible actions, contextual local photograph, official source link, no external requests");
}finally{await browser.close();server.close()}
