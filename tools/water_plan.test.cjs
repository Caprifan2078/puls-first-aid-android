const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const {kitsScreen}=require("./render_contract_helpers.cjs");
const html=fs.readFileSync(path.join(__dirname,"../app/src/main/assets/index.html"),"utf8");
const policy=html.split("/* PULS_SUPPLY_PLAN_POLICY_BEGIN */")[1].split("/* PULS_SUPPLY_PLAN_POLICY_END */")[0];
const calculate=vm.runInNewContext(policy+"; supplyPlan");
const plan=(people,days,rate,stock)=>JSON.parse(JSON.stringify(calculate({people,days,rate,stock})));
test("household target and shortfall",()=>{
 assert.deepEqual(plan(4,3,3,20),{target:36,stock:20,missing:16,daysCovered:1.6});
});
test("exact centilitre arithmetic",()=>{
 assert.deepEqual(plan(3,1,0.1,0.29),{target:0.3,stock:0.29,missing:0.01,daysCovered:0.9});
 assert.equal(plan(3,3,2.01,18.09).missing,0);
});
test("excess and empty stock",()=>{
 assert.deepEqual(plan(1,3,2,8),{target:6,stock:8,missing:0,daysCovered:4});
 assert.deepEqual(plan(1,3,2,0),{target:6,stock:0,missing:6,daysCovered:0});
});
test("valid boundaries",()=>{
 assert.equal(plan(50,30,50,100000).target,75000);
 assert.equal(plan(1,1,0.01,0.01).daysCovered,1);
});
test("reject invalid inputs",()=>{
 for(const r of [null,{},[],{people:0,days:3,rate:2,stock:0},
 {people:1.5,days:3,rate:2,stock:0},{people:51,days:3,rate:2,stock:0},
 {people:1,days:31,rate:2,stock:0},{people:1,days:0,rate:2,stock:0},
 {people:1,days:3,rate:0,stock:0},{people:1,days:3,rate:NaN,stock:0},
 {people:1,days:3,rate:0.001,stock:0},{people:1,days:3,rate:2,stock:0.001},
 {people:1,days:3,rate:2,stock:-1},{people:1,days:3,rate:2,stock:Infinity},
 {people:"1",days:3,rate:2,stock:0},{people:1,days:3,rate:2,stock:100001}]){
  assert.equal(calculate(r),null);
 }
});
test("planner isolated from emergency screen and blank rate by default",()=>{
 assert.ok(html.includes('saved=supplyPlan(data)?data:{people:1,days:3,rate:"",stock:0}'));
 for(const lang of ["ru","en"]){
  const kits=kitsScreen(html,"#/kits",lang),medicine=kitsScreen(html,"#/kits/medicines",lang);
  assert.ok(kits.includes("[readiness]")&&kits.includes("[water]")&&kits.includes("[supplies]"));
  assert.ok(kits.indexOf("[readiness]")<kits.indexOf("[water]"));
  assert.match(medicine,/\[medicines\]/);
  assert.doesNotMatch(medicine,/\[water\]|\[readiness\]|\[supplies\]/);
 }
 const sos=html.split("function renderSos(){")[1].split("\nfunction ")[0];
 assert.ok(!sos.includes("renderHouseholdSupplies"));
 assert.ok(html.includes('store.set("householdWaterPlanV1",raw)'));
 assert.ok(html.includes('store.set("householdWaterPlanV1",null)'));
});

test("10000 deterministic arithmetic cases against BigInt oracle",()=>{
 for(let i=0;i<10000;i++){
  const n=1+i%50,d=1+(i*7)%30,r=1+(i*71)%5000,s=(i*17389)%10000001;
  const actual=plan(n,d,r/100,s/100);
  const target=BigInt(n)*BigInt(d)*BigInt(r),missing=target>BigInt(s)?target-BigInt(s):0n;
  assert.equal(actual.target,Number(target)/100);
  assert.equal(actual.missing,Number(missing)/100);
  assert.equal(actual.daysCovered,Number(BigInt(s)*10n/(BigInt(n)*BigInt(r)))/10);
 }
});
