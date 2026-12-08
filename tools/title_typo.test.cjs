const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const html=fs.readFileSync(path.join(__dirname,"../app/src/main/assets/index.html"),"utf8");
const policy=html.split("/* PULS_TITLE_TYPO_BEGIN */")[1].split("/* PULS_TITLE_TYPO_END */")[0];
const {typo,score}=vm.runInNewContext(policy+";({typo:titleOneTypo,score:titleTypoScore})");
test("Russian and English typo types",()=>{
 for(const [a,b] of [["инслуьт","инсульт"],["ынсульт","инсульт"],["инсуль","инсульт"],["инсульлт","инсульт"],["tsroke","stroke"],["bleedign","bleeding"],["anaphlyaxis","anaphylaxis"]]){
  assert.equal(typo(a,b),true,a+" / "+b);
  assert.equal(typo(b,a),true,b+" / "+a);
 }
});
test("reject exact, short, mixed script, digits, phrases and multiple edits",()=>{
 for(const [a,b] of [["stroke","stroke"],["burn","burr"],["stroкe","stroke"],["str0ke","stroke"],["stroke now","stroke"],["strokexyz","stroke"],["szzoke","stroke"]])assert.equal(typo(a,b),false,a);
 assert.equal(typo(null,"stroke"),false);
 assert.equal(typo("a".repeat(33),"a".repeat(32)),false);
});
test("literal title token is not given a typo bonus",()=>{
 assert.equal(score("инсульт",["инсульт"]),0);
 assert.equal(score("инслуьт",["инсульт"]),45);
 assert.equal(score("инслуьт сейчас",["инсульт"]),0);
 assert.equal(score("цццццц",["инсульт"]),0);
});
function osa(a,b){
 const d=Array.from({length:a.length+1},(_,i)=>Array.from({length:b.length+1},(_,j)=>i===0?j:j===0?i:0));
 for(let i=1;i<=a.length;i++)for(let j=1;j<=b.length;j++){
  d[i][j]=Math.min(d[i-1][j]+1,d[i][j-1]+1,d[i-1][j-1]+(a[i-1]===b[j-1]?0:1));
  if(i>1&&j>1&&a[i-1]===b[j-2]&&a[i-2]===b[j-1])d[i][j]=Math.min(d[i][j],d[i-2][j-2]+1);
 }
 return d[a.length][b.length];
}
test("10000 deterministic pairs against independent edit-distance oracle",()=>{
 let seed=4813;
 const rand=n=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return (seed>>>8)%n};
 const alphabet="abcdef";
 let positives=0,negatives=0;
 for(let k=0;k<10000;k++){
  const a=Array.from({length:5+rand(10)},()=>alphabet[rand(alphabet.length)]).join("");
  let b=a;
  for(let j=0,count=rand(4);j<count;j++){
   const i=rand(b.length),c=alphabet[rand(alphabet.length)];
   switch(rand(4)){
    case 0:b=b.slice(0,i)+c+b.slice(i);break;
    case 1:b=b.slice(0,i)+b.slice(i+1);break;
    case 2:b=b.slice(0,i)+c+b.slice(i+1);break;
    default:if(i+1<b.length)b=b.slice(0,i)+b[i+1]+b[i]+b.slice(i+2);
   }
  }
  const actual=typo(a,b);
  assert.equal(actual,b.length>=5&&a!==b&&osa(a,b)===1,a+" / "+b);
  if(actual)positives++;else negatives++;
 }
 assert.ok(positives>=1000&&negatives>=1000,"generator must exercise both classes");
});
test("ranking preserves explicit phrase priority and category restrictions",()=>{
 const {extract}=require("./render_contract_helpers.cjs");
 const {PAGES,searchTopicRows,phrasePriorities}=vm.runInNewContext(
  extract(html,"const PAGES=",";\nconst NAV=")+";\n"+
  extract(html,"const norm=","const dial=")+extract(html,"function oneEdit(","let toastHide;")+
  extract(html,"const SEARCH_PHRASES=","function sosMatches(")+"\n;({PAGES,searchTopicRows,phrasePriorities})");
 for(const [q,id] of [["ребенок не дышит","child-cpr"],["не дышит","cpr"],["baby choking","infant-choking"],["без сознания но дышит","unconscious"]]){
  assert.equal(searchTopicRows(q)[0]?.id,id,q);
  assert.ok(phrasePriorities(q).has(id));
 }
 for(const q of ["инслуьт","tsroke","инсульт","stroke"]){
  const p=PAGES.find(p=>p.id==="stroke");
  assert.equal(searchTopicRows(q,p.category,true)[0]?.id,"stroke");
  assert.ok(searchTopicRows(q,p.category,true).every(x=>x.category===p.category&&x.level==="critical"));
  const other=PAGES.find(x=>x.category!==p.category).category;
  assert.ok(searchTopicRows(q,other).every(x=>x.category===other&&x.id!=="stroke"));
 }
 assert.equal(searchTopicRows("zznoresults").length,0);
 assert.ok(html.includes('May include approximate matches'));
});
