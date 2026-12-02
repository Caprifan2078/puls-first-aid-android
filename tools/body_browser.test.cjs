const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const html=fs.readFileSync(path.join(__dirname,"../app/src/main/assets/index.html"),"utf8");
const pages=JSON.parse(html.split("const PAGES=")[1].split(";\nconst NAV=")[0]);
const start=html.indexOf("/* PULS_BODY_BROWSER_BEGIN */"),end=html.indexOf("function renderCatalog(){",start);
assert.ok(start>=0&&end>start);
const state={lang:"ru"};
const handlers={};
const doc={addEventListener:(type,fn)=>handlers[type]=fn};
const context={PAGES:pages,state,document:doc,esc:v=>String(v).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c])),card:p=>'<a href="#/topic/'+p.id+'">'+p[state.lang]+'</a>'};
const engine=vm.runInNewContext(html.slice(start,end)+";({BODY_REGIONS,bodyRegionRows,renderBodyBrowser,renderBodyRegionResult,select:id=>bodyRegionId=id,request:()=>bodyOpenRequested=true})",context);
const {BODY_REGIONS,bodyRegionRows}=engine;
test("all guides covered by explicit valid references",()=>{
 const valid=new Set(pages.map(p=>p.id)),covered=new Set();
 assert.equal(BODY_REGIONS.length,11);
 assert.equal(new Set(BODY_REGIONS.map(r=>r[0])).size,11);
 for(const [id,ru,en,ids] of BODY_REGIONS){
  assert.ok(id&&ru&&en&&ids.length);assert.equal(ids.length,new Set(ids).size);
  for(const key of ids){assert.ok(valid.has(key),key);covered.add(key)}
 }
 assert.equal(covered.size,pages.length);
});
test("regions are complete and ordered by urgency",()=>{
 const rank={critical:0,urgent:1,common:2};
 for(const [id,,,ids] of BODY_REGIONS){
  const rows=bodyRegionRows(pages,id);
  assert.equal(rows.length,ids.length);
  assert.equal(new Set(rows.map(p=>p.id)).size,ids.length);
  for(let i=1;i<rows.length;i++)assert.ok(rank[rows[i-1].level]<=rank[rows[i].level]);
 }
 assert.equal(bodyRegionRows(pages,"unknown").length,0);
});
test("both languages render all region controls and guide links",()=>{
 for(const lang of ["ru","en"]){
  state.lang=lang;
  engine.select("");engine.request();
  const panel=engine.renderBodyBrowser();
  assert.ok(panel.includes('body-browser" open'));
  assert.ok(panel.includes('aria-controls="body-region-results"'));
  for(const [id,ru,en,ids] of BODY_REGIONS){
   assert.ok(panel.includes('data-body-region="'+id+'"'));
   assert.ok(panel.includes(lang==="ru"?ru:en));
   engine.select(id);
   const result=engine.renderBodyRegionResult();
   for(const key of ids)assert.ok(result.includes('href="#/topic/'+key+'"'));
  }
  assert.ok(!engine.renderBodyBrowser().includes('body-browser" open'));
 }
});
test("navigation remains separate from SOS and restores region safely",()=>{
 assert.ok(html.includes('data-body-catalog href="#/catalog/all"'));
 assert.ok(html.includes('categoryButtons()+renderBodyBrowser()'));
 assert.ok(html.includes('bodyRegionId=BODY_REGIONS.some(r=>r[0]===snapshot.bodyRegionId)?snapshot.bodyRegionId:""'));
 assert.ok(html.includes('if(hash.startsWith("#/catalog"))bodyRegionId=""'));
 const sos=html.split("function renderSos(){")[1].split("\nfunction ")[0];
 assert.ok(!sos.includes("renderBodyBrowser"));
});
