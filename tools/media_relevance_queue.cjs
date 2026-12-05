"use strict";
// Metadata triage only. Never approves, modifies or automatically removes media.
const fs=require("node:fs");
const {sizeBudget}=require("./media_size_budget.cjs");
const signals=[
 ["political_or_news_event",/\b(?:press conference|political rally|election campaign|inauguration|inaugurazione|telepadania|news report|news conference|parliamentary debate)\b/iu],
 ["real_incident",/\b(?:gets shot|police shooting|bodycam|dashcam|crime scene|fatal crash|surveillance footage|cctv footage)\b/iu],
 ["entertainment",/\b(?:music video|live concert|live performance|sweet mama|official music video|gameplay|film trailer|movie trailer)\b/iu],
 ["laboratory_not_first_aid",/\b(?:synthesis of aspirin|aspirin synthesis|organic chemistry lab|chemical synthesis|laboratory synthesis)\b/iu],
 ["ceremony_or_memorial",/\b(?:memorial service|award ceremony|opening ceremony|ribbon cutting|commemoration ceremony|parade footage)\b/iu]
];
function readPolicy(html){
 const match=/const REVIEW_HIDDEN_FILES\s*=\s*(\[[^\r\n;]*\])\s*;/.exec(html);
 if(!match)throw Error("missing visibility policy");
 const values=JSON.parse(match[1]);
 if(!Array.isArray(values)||values.some(x=>typeof x!=="string"||! /^[a-f0-9]{40}\.(jpg|mp4)$/.test(x))||new Set(values).size!==values.length)throw Error("invalid visibility policy");
 return new Set(values);
}
function triage(report,html){
 sizeBudget(report); // Reuse full technical inventory validation.
 const hidden=readPolicy(html),known=new Set(),queue=[],summary={review_files:0,review_videos:0,hidden_files:0,hidden_bytes:0,flagged_visible_files:0,flagged_visible_bytes:0};
 for(const r of report.records){
  if(r.category!=="review")continue;
  if(! /^[a-f0-9]{40}\.(jpg|mp4)$/.test(r.file)||typeof r.title!=="string"||!Array.isArray(r.labels))throw Error("invalid review metadata");
  known.add(r.file);summary.review_files++;
  const video=r.file.endsWith(".mp4");if(video)summary.review_videos++;
  if(hidden.has(r.file)){summary.hidden_files++;summary.hidden_bytes+=r.bytes;continue;}
  const reasons=signals.filter(([,re])=>re.test(r.title.normalize("NFKC").replace(/_/g," "))).map(([id])=>id);
  const labels=[...new Set(r.labels.map(l=>{
   if(!l||typeof l.id!=="string"||typeof l.group!=="string")throw Error("invalid review label");
   return l.id;
  }))].sort();
  if(!labels.length)reasons.push("no_topic_association");
  // Shared equipment often belongs in multiple kits; count only distinct clinical topics.
  const clinicalLabels=new Set(r.labels.filter(l=>l.group==="guide"||l.group==="medicine").map(l=>l.id));
  if(clinicalLabels.size>=5)reasons.push("many_topic_associations");
  if(!reasons.length)continue;
  summary.flagged_visible_files++;summary.flagged_visible_bytes+=r.bytes;
  const specific=reasons.some(x=>x!=="no_topic_association"&&x!=="many_topic_associations");
  queue.push({file:r.file,sha256:r.sha256,title:r.title,bytes:r.bytes,format:video?"video":"photo",labels,reasons,priority:specific&&video?0:specific?1:video?2:3,decision:"pending"});
 }
 for(const file of hidden)if(!known.has(file))throw Error("hidden file absent from audit: "+file);
 queue.sort((a,b)=>a.priority-b.priority||b.bytes-a.bytes||(a.file<b.file?-1:a.file>b.file?1:0));
 return {schema:1,notice:"Title and association signals are review prompts only, not a medical, visual or rights decision. No file is automatically hidden or approved.",summary,queue};
}
module.exports={triage,readPolicy};
if(require.main===module){
 const [report,html,out]=process.argv.slice(2);
 if(!report||!html||!out)throw Error("usage: node tools/media_relevance_queue.cjs report.json index.html queue.json");
 const result=triage(JSON.parse(fs.readFileSync(report,"utf8")),fs.readFileSync(html,"utf8"));
 fs.writeFileSync(out,JSON.stringify(result,null,2)+"\n",{flag:"wx"});
 console.log(JSON.stringify(result.summary));
 console.log(JSON.stringify(result.queue.slice(0,30).map(({file,title,bytes,reasons,labels})=>({file,title,bytes,reasons,labels}))));
}
