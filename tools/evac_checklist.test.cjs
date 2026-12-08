const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const {moreScreen}=require("./render_contract_helpers.cjs");
const html=fs.readFileSync(path.join(__dirname,"../app/src/main/assets/index.html"),"utf8");
const policy=html.split("/* PULS_EVAC_POLICY_BEGIN */")[1].split("/* PULS_EVAC_POLICY_END */")[0];
const {ids,clean,progress}=vm.runInNewContext(policy+";({ids:EVAC_ITEMS.map(x=>x[0]),clean:cleanEvacChecklist,progress:evacProgress})");
test("12 unique stable checklist identifiers",()=>{
 assert.equal(ids.length,12);assert.equal(new Set(ids).size,12);
});
test("only own allowlisted strict boolean marks survive",()=>{
 const raw=Object.assign(Object.create({routes:true}),{alerts:true,pets:1,power:"true",notes:true,documents:false});
 assert.deepEqual(Object.keys(clean(raw)),["alerts"]);
 assert.equal(progress(raw).done,1);
});
test("malformed states recover to an empty checklist",()=>{
 for(const raw of [null,undefined,[],true,42,"bad"])assert.equal(progress(raw).done,0);
});
test("all 4096 possible checklist combinations",()=>{
 for(let mask=0;mask<4096;mask++){
  const raw={};let count=0;
  ids.forEach((id,i)=>{if(mask&(1<<i)){raw[id]=true;count++}});
  const r=progress(raw);
  assert.equal(r.done,count);assert.equal(r.total,12);
  assert.equal(Object.keys(clean(raw)).length,count);
 }
});
test("checklist only in preparation screen, with warning and failed-write rollback",()=>{
 for(const lang of ["ru","en"]){
  const normal=moreScreen(html,"#/more",lang),study=moreScreen(html,"#/more/study",lang);
  assert.match(normal,/\[family\]\[evac\]/);
  assert.match(normal,/\[study-entry\]/);
  assert.doesNotMatch(normal,/\[study\]/);
  assert.match(study,/\[study\]/);
  assert.doesNotMatch(study,/\[family\]|\[evac\]|\[study-entry\]|settings-panel/);
 }
 assert.ok(html.includes("do not delay for belongings, checklist items or your phone"));
 assert.ok(html.includes("updateEvacChecklist(panel,ok?next:prev)"));
 assert.ok(html.includes('store.set("evacChecklistV1",{})'));
 const sos=html.split("function renderSos(){")[1].split("\nfunction ")[0];
 assert.ok(!sos.includes("renderEvacChecklist"));
});
