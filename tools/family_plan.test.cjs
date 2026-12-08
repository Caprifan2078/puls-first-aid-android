const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const {moreScreen}=require("./render_contract_helpers.cjs");
const html=fs.readFileSync(path.join(__dirname,"../app/src/main/assets/index.html"),"utf8");
const policy=html.split("/* PULS_FAMILY_PLAN_POLICY_BEGIN */")[1].split("/* PULS_FAMILY_PLAN_POLICY_END */")[0];
const clean=vm.runInNewContext(policy+"; cleanFamilyPlan");
test("allowlisted fields, whitespace and length limits",()=>{
 const result=clean({near:"  Park  ",outside:"a".repeat(300),unknown:"ignore",contact:42,pets:"Cat"});
 assert.equal(result.near,"Park");assert.equal(result.outside.length,240);
 assert.equal(result.contact,"");assert.equal(result.pets,"Cat");
 assert.deepEqual(Object.keys(result),["near","outside","contact","support","pets","notes"]);
});
test("malformed persisted state becomes empty plan",()=>{
 for(const raw of [null,undefined,42,"bad",[],false]){
  assert.equal(Object.values(clean(raw)).join(""),"");
 }
});
test("keeps Unicode and user text without executing it",()=>{
 const text='</textarea><script>alert(1)</script>';
 assert.equal(clean({notes:text}).notes,text);
 assert.equal(clean({support:"Помощь семье"}).support,"Помощь семье");
});
test("render escapes saved text and uses explicit save and clear",()=>{
 assert.ok(html.includes("esc(data[id])"));
 assert.ok(html.includes('store.set("familyPlanV1",data)'));
 assert.ok(html.includes('store.set("familyPlanV1",{})'));
 assert.ok(html.includes("window.confirm("));
});
test("plan separate from study and general backup",()=>{
 for(const lang of ["ru","en"]){
  const normal=moreScreen(html,"#/more",lang),study=moreScreen(html,"#/more/study",lang);
  assert.match(normal,/\[family\]\[evac\]/);
  assert.match(normal,/\[study-entry\]/);
  assert.doesNotMatch(normal,/\[study\]/);
  assert.match(study,/\[study\]/);
  assert.doesNotMatch(study,/\[family\]|\[evac\]|\[study-entry\]|settings-panel/);
 }
 const backup=html.split("function makeBackup(){")[1].split("function showBackup(){")[0];
 assert.ok(!backup.includes("familyPlanV1"));
 const sos=html.split("function renderSos(){")[1].split("\nfunction ")[0];
 assert.ok(!sos.includes("renderFamilyPlan"));
});
