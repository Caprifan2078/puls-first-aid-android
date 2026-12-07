"use strict";
// Read-only benchmark using an actual exported media audit. Not an Android FPS test.
const assert=require("node:assert/strict");
const fs=require("node:fs");
const {performance}=require("node:perf_hooks");
const reference="function reviewRows(q=\"\",kind=\"\",group=\"\",target=\"\",source=reviewMedia||guideOriginalRows){\n const terms=q.trim().normalize(\"NFC\").toLowerCase().replaceAll(\"ё\",\"е\").split(/\\s+/).filter(Boolean);\n const cache=reviewRows.cache||(reviewRows.cache=new WeakMap());\n return (source||[]).filter(r=>{if(kind&&!r.file.endsWith(kind===\"video\"?\".mp4\":\".jpg\"))return false;if((group||target)&&!(r.labels||[]).some(x=>(!group||x.group===group)&&(!target||x.id===target)))return false;if(target===\"guide:unconscious\"&&r.file===\"82689bebfa6a3c2fa9d6c7efbf78a5c542d60cb2.mp4\")return false;if(!terms.length)return true;let text=cache.get(r);if(text===undefined){text=[r.title,r.author,...(r.labels||[]).flatMap(x=>[x.ru,x.en])].join(\" \").normalize(\"NFC\").toLowerCase().replaceAll(\"ё\",\"е\");cache.set(r,text)}return terms.every(term=>text.includes(term))})\n}\n";
function compile(source){
 return new Function(source+"\nreturn reviewRows;")();
}
function currentSource(html){
 const start=html.indexOf("function reviewRows("),end=html.indexOf("function reviewCards(",start);
 if(start<0||end<=start)throw Error("missing reviewRows");
 return html.slice(start,end);
}
function benchmark(audit,html){
 if(audit?.schema!==1||!Array.isArray(audit.records))throw Error("invalid audit");
 const rows=audit.records.filter(r=>r.category==="review").map(r=>{
  if(typeof r.file!=="string"||!Array.isArray(r.labels)||r.labels.some(l=>!l||typeof l.id!=="string"))throw Error("invalid audit record");
  return {file:r.file,title:r.title,author:r.author,labels:r.labels};
 });
 if(!rows.length||rows.length>10000)throw Error("invalid corpus size");
 const targets=[...new Set(rows.flatMap(r=>r.labels.map(l=>l.id)))];
 targets.push("guide:unconscious","guide:unknown");
 const queries=targets.flatMap(t=>[["","","",t],["","photo",t.split(":")[0],t],["","video","",t],["first aid","","",t],["помощь","","guide",t]]);
 const old=compile(reference),next=compile(currentSource(html));
 let reads=0;
 const wrapped=rows.map(r=>({...r,get labels(){reads++;return r.labels}}));
 const run=(fn,src)=>{
  reads=0;
  const start=performance.now(),answers=queries.map(q=>fn(...q,src).map(x=>x.file).join(","));
  return {ms:performance.now()-start,reads,answers};
 };
 const baseline=run(old,wrapped),optimized=run(next,wrapped);
 assert.deepEqual(optimized.answers,baseline.answers);
 const times={before:[],after:[]};
 for(let i=0;i<7;i++){
  if(i%2){times.before.push(run(old,rows).ms);times.after.push(run(next,rows).ms)}
  else{times.after.push(run(next,rows).ms);times.before.push(run(old,rows).ms)}
 }
 const median=arr=>[...arr].sort((a,b)=>a-b)[3];
 return {records:rows.length,targets:targets.length,queries:queries.length,orderedParity:true,
  labelAccessesBefore:baseline.reads,labelAccessesAfter:optimized.reads,
  medianBeforeMs:median(times.before),medianAfterMs:median(times.after),samples:times,
  note:"Whole query batch in local Node.js; mixed first/warm runs, median of seven; raw audit, not a device latency or clinical validation."};
}
module.exports={benchmark};
if(require.main===module){
 const [, ,auditPath,htmlPath="app/src/main/assets/index.html"]=process.argv;
 if(!auditPath)throw Error("usage: node tools/benchmark_review_topic_index.cjs full-quality/report.json [index.html]");
 console.log(JSON.stringify(benchmark(JSON.parse(fs.readFileSync(auditPath,"utf8")),fs.readFileSync(htmlPath,"utf8")),null,2));
}
