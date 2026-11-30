import assert from "node:assert/strict";
import {chromium} from "playwright";
import {createServer} from "node:http";
import {readFile} from "node:fs/promises";
const html=await readFile("app/src/main/assets/index.html");
const server=createServer((req,res)=>{if(req.url.split("?")[0]==="/index.html"){res.writeHead(200,{"Content-Type":"text/html; charset=utf-8"});res.end(html)}else{res.writeHead(404);res.end()}});
await new Promise(r=>server.listen(0,"127.0.0.1",r));let browser;
try{
 browser=await chromium.launch({headless:true,args:["--no-sandbox"]});
 const url="http://127.0.0.1:"+server.address().port;
 const context=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
 const page=await context.newPage(),errors=[],external=[];page.on("pageerror",e=>errors.push(e.message));await context.route("**/*",r=>r.request().url().startsWith(url+"/")?r.continue():(external.push(r.request().url()),r.abort()));
 await page.goto(url+"/index.html#/kits");
 await page.locator(".personal-supplies summary").first().click();
 await page.locator('#supply-form [name=name]').fill("QA bandage");
 await page.locator('#supply-form button').click();
 await page.locator("[data-supply-expiry]").fill("2027-02-01");await page.locator("[data-supply-expiry]").press("Tab");
 await page.locator(".supply-backup summary").click();await page.locator('[data-supply-backup=export]').click();
 const backup=await page.locator("#supply-backup-text").inputValue();assert.equal(JSON.parse(backup).items[0].expiry,"2027-02-01");
 await page.locator("#supply-backup-text").fill("invalid");await page.locator('[data-supply-backup=import]').click();assert.equal(await page.locator(".supply-row").count(),1);
 await page.locator("#supply-backup-text").fill(backup);page.once("dialog",d=>d.accept());await page.locator('[data-supply-backup=import]').click();assert.equal(await page.locator(".supply-row").count(),1);
 await page.goto(url+"/index.html#/more");await page.locator(".study-section > summary").click();await page.locator(".study-checklist > summary").click();await page.locator('[data-study-read=cpr]').check();await page.reload();await page.locator(".study-section > summary").click();await page.locator(".study-checklist > summary").click();assert.equal(await page.locator('[data-study-read=cpr]').isChecked(),true);assert.equal(await page.locator(".study-row").count(),12);
 assert.deepEqual(errors,[]);assert.deepEqual(external,[]);console.log("PASS: supply date edit, backup validation and restore, study persistence");
}finally{await browser?.close();await new Promise(r=>server.close(r))}
