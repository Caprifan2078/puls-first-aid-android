import {chromium} from "playwright";
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {readFile} from "node:fs/promises";
const html=await readFile("app/src/main/assets/index.html");
const server=createServer((req,res)=>{if(req.url.split("?")[0]==="/index.html"){res.writeHead(200,{"Content-Type":"text/html; charset=utf-8"});res.end(html)}else{res.writeHead(404);res.end()}});
await new Promise(r=>server.listen(0,"127.0.0.1",r));let browser;
try{
 browser=await chromium.launch({headless:true,args:["--no-sandbox"]});
 const url="http://127.0.0.1:"+server.address().port;
 const sizes=[[280,653],[320,568],[390,844],[540,720],[720,1024],[844,390],[1024,768],[1440,900],[1920,1080]];
 let screens=0;
 for(const [width,height] of sizes)for(const lang of ["ru","en"])for(const light of [false,true]){
  const large=light, reducedMotion=lang==="ru"?"reduce":"no-preference";
  const context=await browser.newContext({viewport:{width,height},isMobile:width<1100,hasTouch:width<1100,reducedMotion});
  await context.addInitScript(({lang,large,light})=>{for(const [k,v] of Object.entries({lang,large,light}))localStorage.setItem("puls3."+k,JSON.stringify(v))},{lang,large,light});
  const page=await context.newPage(),errors=[];page.on("pageerror",e=>errors.push(e.message));
  for(const route of ["home","sos","topic/cpr","kits","kits/medicines","more"]){
   await page.goto(url+"/index.html#/"+route);await page.locator("#nav a").first().waitFor();
   assert.equal(await page.locator("html").getAttribute("lang"),lang);
   assert.equal(await page.locator("body").evaluate(e=>e.classList.contains("light")),light);
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),route+" overflow "+width+"x"+height+" "+lang);
   assert.ok(await page.evaluate(()=>{const a=document.querySelector('#nav a[href="#/sos"]'),r=a.getBoundingClientRect(),el=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return a.contains(el)}),route+" SOS obscured "+width+"x"+height);
   if(reducedMotion==="reduce"||route==="sos"||route.startsWith("topic/"))assert.equal(await page.locator("#langbtn").evaluate(e=>getComputedStyle(e).transitionDuration),"0s");
   if([280,844,1440].includes(width)&&route==="home"&&lang==="en"&&light)await page.screenshot({path:"puls-universal-"+width+".png",animations:"disabled"});
   screens++;
  }
  assert.deepEqual(errors,[]);await context.close();
 }
 const context=await browser.newContext({viewport:{width:390,height:844},reducedMotion:"no-preference"});
 const page=await context.newPage();
 await page.goto(url+"/index.html#/more");
 const settings=page.locator(".settings-panel");
 if(!(await settings.evaluate(d=>d.open)))await settings.locator("summary").click();
 const motion=page.locator("#ui-motion");assert.ok(await motion.isChecked());await motion.uncheck();
 assert.ok(await page.locator("body").evaluate(e=>e.classList.contains("motion-off")));
 await page.reload();
 if(!(await settings.evaluate(d=>d.open)))await settings.locator("summary").click();
 assert.equal(await page.locator("#ui-motion").isChecked(),false);
 await page.locator("#ui-motion").check();
 await page.goto(url+"/index.html#/home");
 await page.waitForFunction(()=>document.body.classList.contains("nonurgent-ui"));
 assert.notEqual(await page.locator("#langbtn").evaluate(e=>getComputedStyle(e).transitionDuration),"0s");
 await page.setViewportSize({width:844,height:390});
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1));
 await page.locator('#nav a[href="#/sos"]').click();await page.waitForFunction(()=>location.hash==="#/sos"&&!!document.querySelector("#sos-search"));
 assert.equal(await page.locator("#langbtn").evaluate(e=>getComputedStyle(e).transitionDuration),"0s");
 await context.close();
 console.log("PASS: "+screens+" adaptive screen checks, theme, motion preference, rotation and immediate SOS");
}finally{await browser?.close();await new Promise(r=>server.close(r))}
