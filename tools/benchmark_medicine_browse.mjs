import assert from "node:assert/strict";
import {readFile,writeFile} from "node:fs/promises";
import {chromium} from "playwright";
const [beforePath,afterPath,out="medicine-browse-benchmark.json"]=process.argv.slice(2);
if(!beforePath||!afterPath)throw Error("provide before and after index.html");
const htmls={before:await readFile(beforePath,"utf8"),after:await readFile(afterPath,"utf8")};
const browser=await chromium.launch({headless:true});
const samples={before:[],after:[]};
async function measure(html,lang){
 const context=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:"block"});
 try{
  const page=await context.newPage(),errors=[];
  page.on("pageerror",e=>errors.push(String(e)));
  await page.route("**/*",route=>{
   const url=new URL(route.request().url());
   if(url.origin!=="http://puls.test")return route.abort();
   if(url.pathname==="/index.html")return route.fulfill({contentType:"text/html; charset=utf-8",body:html});
   if(url.pathname.endsWith("/manifest.json")){
    const body=url.pathname.includes("/review")?{schema:1,review_only:[],items:[]}:[];
    return route.fulfill({json:body});
   }
   return route.fulfill({status:404,body:""});
  });
  await page.goto("http://puls.test/index.html#/home",{waitUntil:"domcontentloaded"});
  await page.locator("#home-browse").waitFor({state:"visible"});
  if(lang==="en")await page.locator("#langbtn").click();
  // Hold language, viewport, empty media fixtures and actual route constant.
  const metric=await page.evaluate(()=>new Promise((resolve,reject)=>{
   const link=document.querySelector('#home-browse a[href="#/kits/medicines"]');
   if(!link){reject(Error("missing route"));return}
   const start=performance.now();
   let timer,observer;
   const finish=()=>{
    const root=document.querySelector("#medicine-results");
    if(!root||root.querySelectorAll(".medicine-row").length!==534)return;
    observer.disconnect();
    const domReadyMs=performance.now()-start;
    const elements=root.querySelectorAll("*").length;
    requestAnimationFrame(()=>requestAnimationFrame(()=>{
     clearTimeout(timer);resolve({domReadyMs,frameOpportunityMs:performance.now()-start,elements,rows:root.querySelectorAll(".medicine-row").length});
    }));
   };
   observer=new MutationObserver(finish);
   observer.observe(document.querySelector("#app"),{childList:true,subtree:true});
   timer=setTimeout(()=>{observer.disconnect();reject(Error("medicine route timeout"))},10000);
   link.click();
  }));
  assert.equal(await page.locator("#medicine-count").innerText(),"534 / 534");
  await page.locator('.medicine-group[data-group="pain"] > summary').click();
  const detail=page.locator('[data-med-id="paracetamol"] .med-info');
  await detail.locator("summary").click();
  await detail.locator(':scope > a.link[href="https://www.nhs.uk/medicines/paracetamol-for-adults/"]').waitFor({state:"visible"});
  const reference=await detail.innerHTML();
  assert.deepEqual(errors,[]);
  return {...metric,reference};
 }finally{await context.close()}
}
try{
 for(const lang of ["ru","en"]){
  for(let i=0;i<7;i++){
   const pair={};
   for(const side of i%2?["after","before"]:["before","after"]){
    pair[side]=await measure(htmls[side],lang);
   }
   assert.equal(pair.after.reference,pair.before.reference,"expanded reference changed");
   assert.ok(pair.after.elements<pair.before.elements,"initial DOM not smaller");
   for(const side of ["before","after"]){const {reference,...result}=pair[side];samples[side].push({lang,...result})}
  }
 }
 const median=arr=>[...arr].sort((a,b)=>a-b)[Math.floor(arr.length/2)];
 const summary=Object.fromEntries(["ru","en"].map(lang=>[lang,Object.fromEntries(["before","after"].map(side=>{
  const rows=samples[side].filter(x=>x.lang===lang);
  return [side,{runs:rows.length,elements:median(rows.map(x=>x.elements)),domReadyMs:median(rows.map(x=>x.domReadyMs)),frameOpportunityMs:median(rows.map(x=>x.frameOpportunityMs))}];
 }))]));
 const report={schema:1,notice:"Chromium headless, 390x844, fresh context per trial, empty media fixtures, alternating order; DOM-ready and two animation-frame opportunities, not actual device paint or APK latency.",summary,samples};
 await writeFile(out,JSON.stringify(report,null,2)+"\n");
 console.log(JSON.stringify(report));
}finally{await browser.close()}
