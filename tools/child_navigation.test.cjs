const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const html=fs.readFileSync(path.join(__dirname,"../app/src/main/assets/index.html"),"utf8");
const pages=JSON.parse(html.split("const PAGES=")[1].split(";\nconst NAV=")[0]);
const policy=html.split("/* PULS_CHILD_NAV_BEGIN */")[1].split("/* PULS_CHILD_NAV_END */")[0];
const {childGuideRows,childEmergencyIds}=vm.runInNewContext(policy+";({childGuideRows,childEmergencyIds})");
test("all child guides appear exactly once, in urgency order",()=>{
 const rows=childGuideRows(pages),expected=pages.filter(p=>p.category==="children");
 assert.equal(rows.length,expected.length);
 assert.ok(rows.length>=20);
 assert.equal(new Set(rows.map(p=>p.id)).size,expected.length);
 const rank={critical:0,urgent:1,common:2};
 for(let i=1;i<rows.length;i++)assert.ok(rank[rows[i-1].level]<=rank[rows[i].level]);
 for(const p of expected)assert.ok(rows.some(x=>x.id===p.id));
});
test("fast links target existing critical pediatric guides only",()=>{
 const ids=childEmergencyIds(pages);
 assert.equal(ids.join(","),"child-cpr,infant-choking");
 for(const id of ids){
  const p=pages.find(p=>p.id===id);
  assert.equal(p.category,"children");
  assert.equal(p.level,"critical");
 }
 assert.equal(childEmergencyIds([{id:"child-cpr",category:"children",level:"urgent"}]).length,0);
 assert.equal(childEmergencyIds([{id:"infant-choking",category:"emergency",level:"critical"}]).length,0);
});
test("SOS quick tiles and remaining groups do not duplicate or lose critical guides",()=>{
 const main=JSON.parse(html.split("const SOS_ORDER=")[1].split(";")[0]);
 const quick=childEmergencyIds(pages);
 const rest=pages.filter(p=>p.level==="critical"&&!main.includes(p.id)&&!quick.includes(p.id)).map(p=>p.id);
 const all=[...main,...quick,...rest];
 assert.equal(all.length,new Set(all).size);
 assert.equal(all.length,pages.filter(p=>p.level==="critical").length);
 for(const p of pages.filter(p=>p.level==="critical"))assert.ok(all.includes(p.id));
});
test("quick access resets filters and keeps search path unchanged",()=>{
 assert.ok(html.includes('state.q="";catalogOffset=0;catalogMediaFilter="all";'));
 assert.ok(html.includes('href="#/catalog/children"'));
 assert.ok(html.includes('emergencyGrid(SOS_ORDER)+renderChildQuickAccess()'));
 assert.ok(html.includes('state.q.trim()?searchTopicRows(state.q,state.cat):state.cat==="children"?childGuideRows(PAGES)'));
});
