const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const html=fs.readFileSync(path.join(__dirname,"../app/src/main/assets/index.html"),"utf8");
const extract=(a,b)=>{
 const start=html.indexOf(a),end=html.indexOf(b,start);
 assert.ok(start>=0&&end>start,"missing source anchor "+a);
 return html.slice(start,end);
};
const engine=vm.runInNewContext(extract("const PAGES=",";\nconst NAV=")+";\n"+
 extract("const norm=","const dial=")+extract("function oneEdit(","let toastHide;")+
 extract("const SEARCH_PHRASES=","function sosMatches(")+"\n;({PAGES,searchTopicRows,norm})");
const {PAGES,searchTopicRows,norm}=engine;
test("every exact bilingual guide title ranks its own guide first",()=>{
 assert.ok(PAGES.length>=162);
 for(const p of PAGES)for(const lang of ["ru","en"])
  assert.equal(searchTopicRows(p[lang])[0]?.id,p.id,p[lang]);
});
test("specific conversational phrases and typo results retain intended first guide",()=>{
 for(const [q,id] of [["ребенок не дышит","child-cpr"],["не дышит","cpr"],["без сознания но дышит","unconscious"],["baby choking","infant-choking"],["кровь не останавливается","bleeding"],["инслуьт","stroke"],["tsroke","stroke"]])
  assert.equal(searchTopicRows(q)[0]?.id,id,q);
});
test("canonical Unicode equivalence",()=>{
 assert.equal(norm("и\u0306од"),norm("йод"));
 assert.equal(norm("е\u0308"),norm("ё"));
});
test("category and emergency constraints for every title",()=>{
 for(const p of PAGES){
  const restricted=searchTopicRows(p.ru,p.category);
  assert.equal(restricted[0]?.id,p.id);
  assert.ok(restricted.every(x=>x.category===p.category));
  const critical=searchTopicRows(p.en,"all",true);
  assert.ok(critical.every(x=>x.level==="critical"));
  if(p.level==="critical")assert.equal(critical[0]?.id,p.id);
 }
});
test("search cache returns independent result arrays and stays bounded",()=>{
 const rows=searchTopicRows("stroke");assert.ok(rows.length);
 rows.length=0;assert.ok(searchTopicRows("stroke").length);
 for(const p of PAGES)searchTopicRows(p.en);
 assert.ok(searchTopicRows.cache.size<=64);
 assert.equal(searchTopicRows(" ").length,0);
 assert.equal(searchTopicRows("x").length,0);
});


test("all terms must match in noncurated searches and oversized input is rejected without caching",()=>{
 for(const term of ["thermometer","ankle","повязка","saline","antiseptic"]){
  const query=Array(8).fill(term).join(" ")+" qzxvplmn";
  assert.equal(searchTopicRows(query).length,0,query);
 }
 assert.equal(searchTopicRows("stroke"+" ".repeat(506))[0]?.id,"stroke");
 assert.equal(searchTopicRows("stroke"+" ".repeat(507)).length,0);
 const count=searchTopicRows.cache.size;
 for(const q of ["stroke"+"x".repeat(1000000)," ".repeat(100000), "ankle ".repeat(10000)])assert.equal(searchTopicRows(q).length,0);
 assert.equal(searchTopicRows.cache.size,count);
});
