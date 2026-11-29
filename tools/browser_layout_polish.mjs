import {chromium} from "playwright";
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {readFile} from "node:fs/promises";
const html=await readFile("app/src/main/assets/index.html");
const server=createServer((req,res)=>{if(req.url.split("?")[0]==="/index.html"){res.writeHead(200,{"Content-Type":"text/html; charset=utf-8"});res.end(html)}else{res.writeHead(404);res.end()}});
await new Promise(r=>server.listen(0,"127.0.0.1",r));let browser;
try{
 browser=await chromium.launch({headless:true,args:["--no-sandbox"]});
 const url="http://127.0.0.1:"+server.address().port;let screens=0;
 for(const width of [320,390,720])for(const lang of ["ru","en"])for(const large of [false,true]){
  const context=await browser.newContext({viewport:{width,height:844},isMobile:true,hasTouch:true,reducedMotion:"reduce"});
  await context.addInitScript(({lang,large})=>{localStorage.setItem("puls3.lang",JSON.stringify(lang));localStorage.setItem("puls3.large",JSON.stringify(large))},{lang,large});
  const page=await context.newPage(),errors=[];page.on("pageerror",e=>errors.push(e.message));
  for(const route of ["home","sos","topic/cpr","kits","kits/medicines","more"]){
   await page.goto(url+"/index.html#/"+route);await page.locator("#nav a").first().waitFor();
   assert.equal(await page.locator("html").getAttribute("lang"),lang);
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),route+" overflow "+width+" "+lang);
   assert.ok(await page.evaluate(()=>{const a=document.querySelector('#nav a[href="#/sos"]'),r=a.getBoundingClientRect(),el=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);return a.contains(el)}),route+" SOS obscured");
   assert.equal(await page.locator("#langbtn").evaluate(e=>getComputedStyle(e).transitionDuration),"0s");
   if(width===320&&large&&route==="topic/cpr")await page.screenshot({path:"puls-polish-"+lang+".png"});
   screens++;
  }
  assert.deepEqual(errors,[]);await context.close();
 }
 console.log("PASS: "+screens+" screen checks across 320/390/720px, Russian/English, standard/large font, reduced motion");
}finally{await browser?.close();await new Promise(r=>server.close(r))}
