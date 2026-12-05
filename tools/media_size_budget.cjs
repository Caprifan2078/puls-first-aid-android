"use strict";
// Read-only analysis of a completed media audit; never edits originals.
const fs=require("node:fs");
function sizeBudget(report){
 if(!report||report.schema!==1||!Array.isArray(report.records)||!report.records.length||report.summary?.files!==report.records.length||report.summary?.decode_errors!==0)throw Error("invalid or unsuccessful media audit");
 const seen=new Set(),groups=new Map(),types=new Map(),rows=[];
 let total=0;
 function add(map,key,bytes){const value=map.get(key)||{files:0,bytes:0};value.files++;value.bytes+=bytes;map.set(key,value)}
 for(const r of report.records){
  if(!r||!["review","firstaid","medicines","kits"].includes(r.category)||typeof r.file!=="string"||! /^[a-zA-Z0-9_-]+\.(jpg|mp4)$/.test(r.file)||!Number.isSafeInteger(r.bytes)||r.bytes<=0||r.error!==null||typeof r.sha256!=="string"||! /^[a-f0-9]{64}$/.test(r.sha256))throw Error("invalid media audit row");
  const key=r.category+"/"+r.file;if(seen.has(key))throw Error("duplicate media path");seen.add(key);
  total+=r.bytes;if(!Number.isSafeInteger(total))throw Error("size overflow");
  const type=r.file.endsWith(".mp4")?"video":"photo";
  add(groups,r.category,r.bytes);add(types,type,r.bytes);
  rows.push({path:key,type,bytes:r.bytes,sha256:r.sha256});
 }
 rows.sort((a,b)=>b.bytes-a.bytes||(a.path<b.path?-1:a.path>b.path?1:0));
 const summarize=map=>Object.fromEntries([...map.entries()].sort(([a],[b])=>a<b?-1:a>b?1:0).map(([k,v])=>[k,{...v,percent:Number((100*v.bytes/total).toFixed(2))}]));
 const top=rows.filter(r=>r.type==="video").slice(0,20);
 const topBytes=top.reduce((sum,r)=>sum+r.bytes,0);
 return {schema:1,notice:"Original media bytes only; not APK compressed size. Largest videos are optimization candidates, not approved for removal or replacement.",files:rows.length,total_bytes:total,by_category:summarize(groups),by_type:summarize(types),largest_video_candidates:top,largest_video_candidates_bytes:topBytes,largest_video_candidates_percent:Number((100*topBytes/total).toFixed(2)),largest_files:rows.slice(0,20)};
}
module.exports={sizeBudget};
if(require.main===module){
 const [input,output]=process.argv.slice(2);
 if(!input||!output)throw Error("usage: node tools/media_size_budget.cjs audit-report.json output.json");
 const result=sizeBudget(JSON.parse(fs.readFileSync(input,"utf8")));
 fs.writeFileSync(output,JSON.stringify(result,null,2)+"\n",{flag:"wx"});
 console.log(JSON.stringify({files:result.files,total_bytes:result.total_bytes,by_category:result.by_category,by_type:result.by_type,largest_video_candidates_bytes:result.largest_video_candidates_bytes}));
}
