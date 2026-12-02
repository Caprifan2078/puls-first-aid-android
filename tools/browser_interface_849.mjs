import {chromium} from "playwright";
import assert from "node:assert/strict";
import {createServer} from "node:http";
import {readFile} from "node:fs/promises";
const html=await readFile("app/src/main/assets/index.html");
const server=createServer((req,res)=>{if(req.url.split("?")[0]==="/index.html"){res.writeHead(200,{"Content-Type":"text/html; charset=utf-8"});res.end(html)}else{res.writeHead(404);res.end()}});
await new Promise(r=>server.listen(0,"127.0.0.1",r));let browser;
try{
 browser=await chromium.launch({headless:true,args:["--no-sandbox"]});
 const base="http://127.0.0.1:"+server.address().port;let checked=0;
 for(const [width,height] of [[320,568],[390,844],[720,480]])for(const lang of ["ru","en"])for(const light of [false,true]){
  const context=await browser.newContext({viewport:{width,height},isMobile:true,hasTouch:true,reducedMotion:"reduce"});
  await context.addInitScript(({lang,light})=>{localStorage.setItem("puls3.lang",JSON.stringify(lang));localStorage.setItem("puls3.light",JSON.stringify(light))},{lang,light});
  const p=await context.newPage(),errors=[];p.on("pageerror",e=>errors.push(e.message));
  for(const route of ["home","sos","catalog","kits","kits/medicines","more","more/study"]){
   await p.goto(base+"/index.html#/"+route);await p.waitForFunction(r=>renderedHash==="#/"+r,route);
   assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),route+" overflow "+width);
   if(route==="home"||route==="catalog"){
    const placeholderFits=await p.locator("#search").evaluate(input=>{
     const style=getComputedStyle(input),ctx=document.createElement("canvas").getContext("2d");
     ctx.font=style.font||style.fontSize+" "+style.fontFamily;
     return ctx.measureText(input.placeholder).width<=input.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)+1;
    });
    assert.ok(placeholderFits,route+" search prompt clipped at "+width+" "+lang);
   }
   if(route==="home"){
    const adult=await p.locator("#home-browse > .emergency-grid .emergency-tile").evaluateAll(nodes=>nodes.map(a=>a.getAttribute("href")));
    const child=await p.locator("#home-browse .child-quick-access .emergency-tile").evaluateAll(nodes=>nodes.map(a=>a.getAttribute("href")));
    assert.deepEqual(adult,["cpr","unconscious","bleeding","choking","stroke","heart","anaphylaxis","seizure"].map(id=>"#/topic/"+id));
    assert.deepEqual(child,["child-cpr","infant-choking"].map(id=>"#/topic/"+id));
    assert.equal(await p.locator("#home-browse [data-child-catalog]").getAttribute("href"),"#/catalog/children");
    assert.equal(await p.locator("#home-browse .emergency-tile").count(),10);
    assert.equal(await p.locator('.home-links a[href="#/kits/medicines"]').count(),1);
    assert.equal(await p.locator('.home-links a[href="#/favorites"]').count(),1);
    assert.equal(await p.locator('.navitem[href="#/catalog"]').innerText(),lang==="ru"?"Темы":"Library");
   }
   if(route==="sos"){
    const icon=await p.locator(".scene-safety-link > svg").boundingBox();
    assert.ok(icon&&icon.width<=30&&icon.height<=30,"scene safety icon must not crowd the screen");
   }
   if(route==="catalog"){
    await p.waitForFunction(()=>aidManifestState!=="loading");
    assert.ok(await p.locator("#catalog-media-filter").isDisabled(),"no reviewed illustrations: do not offer empty filters");
    const chips=await p.locator(".chiprow").evaluate(e=>({visible:e.clientWidth,total:e.scrollWidth}));assert.ok(chips.total<=chips.visible+1,"category buttons must not require horizontal scrolling");
   }
   const search=p.locator(".clearable-search input").first();
   if(await search.count()){
    await search.fill("zznotfound123");
    const clear=p.locator(".clearable-search .search-clear").first();
    assert.ok(await clear.isVisible());
    assert.ok((await clear.boundingBox()).width>=44);
    await clear.click();assert.equal(await search.inputValue(),"");assert.equal(await clear.isVisible(),false);
   }
   if(route==="kits"){
    const before=await p.locator(".kit-readiness progress").getAttribute("value");
    const home=p.locator("[data-kit=home]");
    // Home is expanded by default; only open it when necessary.
    if(await home.getAttribute("aria-expanded")!=="true")await home.click();
    assert.equal(await home.getAttribute("aria-expanded"),"true");
    const item=p.locator('[data-check^="home:"]').first();
    await item.waitFor({state:"visible"});
    assert.equal(await item.isChecked(),false);
    await item.check();
    assert.equal(Number(await p.locator(".kit-readiness progress").getAttribute("value")),Number(before)+1);
    await item.uncheck();
   }
   if(route==="kits/medicines"){
    await p.locator("#medicine-search").fill("paracetamol");
    assert.ok(await p.locator("[data-med-id=paracetamol]").isVisible());
    await p.locator("[data-med-id=paracetamol] .med-info summary").click();
    assert.ok(await p.locator("[data-med-id=paracetamol] .med-info").evaluate(d=>d.open));
   }
   if(route==="more"){
    assert.ok(await p.locator("#review-link-slot").evaluate(el=>el.nextElementSibling.classList.contains("settings-panel")));
    assert.equal(await p.locator(".settings-panel").evaluate(e=>e.open),false);
    await p.locator(".settings-panel > summary").click();
    assert.ok(await p.locator(".settings-panel").evaluate(e=>e.open));
    assert.equal(await p.locator(".settings-panel [role=switch]").count(),3);
    assert.equal(await p.locator('[data-action="theme"]').getAttribute("aria-checked"),String(light));
    await p.locator(".settings-panel > summary").click();
   }
   if(route==="more/study"){
    assert.ok(await p.locator(".study-section").evaluate(e=>e.open));assert.equal(await p.locator(".settings-panel").evaluate(e=>e.open),false);
    const labels=p.locator(".memory-overview > div > span");
    assert.deepEqual(await labels.allTextContents(),lang==="ru"?["Новые","К повтору","По плану"]:["New","Review due","Scheduled"]);
    const readable=await labels.evaluateAll(nodes=>nodes.every(el=>{
     const style=getComputedStyle(el),ctx=document.createElement("canvas").getContext("2d");ctx.font=style.font||style.fontSize+" "+style.fontFamily;
     return el.textContent.split(/\s+/).every(word=>ctx.measureText(word).width<=el.clientWidth+1);
    }));
    assert.ok(readable,"Memory label word clipped at "+width+" "+lang);
   }
   if(width===390&&lang==="ru"&&!light)await p.screenshot({path:"puls-interface-"+route.replaceAll("/","-")+".png",animations:"disabled",fullPage:true});
   if((width===320||width===390)&&lang==="ru"&&!light&&["home","more/study"].includes(route)){await p.evaluate(()=>window.scrollTo(0,0));await p.screenshot({path:"puls-interface-viewport-"+width+"-"+route.replaceAll("/","-")+".png",animations:"disabled"});}
   checked++;
  }
  assert.deepEqual(errors,[]);await context.close();
 }

 // A synthetic manifest exercises direct study-to-gallery navigation without relying on a large media download.
 const mediaContext=await browser.newContext({viewport:{width:320,height:568},isMobile:true,hasTouch:true});
 const mediaPage=await mediaContext.newPage(),mediaErrors=[];
 mediaPage.on("pageerror",e=>mediaErrors.push(e.message));
 const candidate=(n,id)=>({file:n.repeat(40)+".mp4",title:"Fixture "+id,author:"QA",license:"CC0",source:"https://commons.wikimedia.org/wiki/File:Fixture.webm",clinical_approval:false,rights_review:"pending",visual_review:"pending",labels:[{id:"guide:"+id,group:"guide",ru:id,en:id}]});
 await mediaPage.route("**/media/review/manifest.json",r=>r.fulfill({json:{schema:1,review_only:[candidate("a","cpr"),candidate("b","burn")]}}));
 await mediaPage.goto(base+"/index.html#/more/study/cpr");
 await mediaPage.locator('[data-memory="reveal"]').click();
 const studyLink=mediaPage.locator('.study-review-link[href="#/review/guide/cpr"]');
 await studyLink.waitFor();
 assert.match(await studyLink.innerText(),/0 фото · 1 видео|0 photos · 1 videos/);
 await studyLink.click();
 await mediaPage.waitForFunction(()=>renderedHash==="#/review/guide/cpr"&&document.querySelector("#review-topic")?.value==="guide:cpr");
 assert.equal(await mediaPage.locator(".review-card").count(),1);
 assert.match(await mediaPage.locator(".review-card strong").innerText(),/Fixture cpr/);
 await mediaPage.locator("#langbtn").click();
 assert.equal(await mediaPage.locator("#review-topic").inputValue(),"guide:cpr");
 await mediaPage.goBack();
 await mediaPage.waitForFunction(()=>renderedHash==="#/more/study/cpr"&&!!document.querySelector(".memory-answer"));
 assert.ok(await mediaPage.locator(".memory-answer").isVisible());
 await mediaPage.goto(base+"/index.html#/review/guide/burn");
 await mediaPage.waitForFunction(()=>document.querySelector("#review-topic")?.value==="guide:burn");
 assert.equal(await mediaPage.locator(".review-card").count(),1);
 await mediaPage.locator('#nav a[href="#/sos"]').click();
 await mediaPage.waitForFunction(()=>renderedHash==="#/sos");
 assert.equal(await mediaPage.locator(".review-card,.study-review-link").count(),0);
 assert.deepEqual(mediaErrors,[]);
 await mediaContext.close();
 console.log("PASS: direct topic media route, bilingual filter, retained study answer, cold reload, no candidates in SOS");
 console.log("PASS: "+checked+" interface screens, clear controls, wrapped categories, study hierarchy and settings states");
}finally{await browser?.close();await new Promise(r=>server.close(r))}
