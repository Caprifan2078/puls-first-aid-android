const test=require("node:test");
const assert=require("node:assert/strict");
const {triage,readPolicy}=require("./media_relevance_queue.cjs");
const row=(n,title,video=true,labels=[{group:"guide",id:"guide:cpr"}])=>({category:"review",file:n.toString(16).padStart(40,"0")+(video?".mp4":".jpg"),title,labels,bytes:n+1,sha256:"a".repeat(64),error:null});
const report=records=>({schema:1,summary:{files:records.length,decode_errors:0},records});
const policy=names=>"const REVIEW_HIDDEN_FILES="+JSON.stringify(names)+";";
test("specific title signals rank ahead of ambiguous associations; no automatic removal",()=>{
 const rows=[row(1,"Synthesis of Aspirin Lab"),row(2,"CPR training"),row(3,"Live concert"),row(4,"Clinical training",false,[]),row(5,"Opening ceremony")];
 const original=JSON.stringify(rows);
 const r=triage(report(rows),policy([rows[4].file]));
 assert.equal(r.summary.review_files,5);
 assert.equal(r.summary.review_videos,4);
 assert.equal(r.summary.hidden_files,1);
 assert.equal(r.summary.hidden_bytes,6);
 assert.equal(r.summary.flagged_visible_files,3);
 assert.deepEqual(r.queue.map(x=>x.file),[rows[2].file,rows[0].file,rows[3].file]);
 assert.ok(r.queue.every(x=>x.decision==="pending"));
 assert.equal(JSON.stringify(rows),original);
});
test("invalid or absent policy and inconsistent evidence fail closed",()=>{
 const rows=[row(1,"CPR")];
 for(const p of ["",policy(["../bad.mp4"]),policy([rows[0].file,rows[0].file]),policy([row(2,"other").file])])assert.throws(()=>triage(report(rows),p));
 assert.throws(()=>triage(report([{...rows[0],labels:null}]),policy([])));
 assert.throws(()=>triage(report([{...rows[0],error:"decode"}]),policy([])));
});
test("word boundaries and normalization avoid broad false matches",()=>{
 const rows=[row(1,"Aspirin tablets"),row(2,"Police first aid training"),row(3,"Music therapy"),row(4,"official_music_video"),row(5,"Election campaign")];
 const r=triage(report(rows),policy([]));
 assert.deepEqual(r.queue.map(x=>x.file),[rows[4].file,rows[3].file]);
 assert.equal(r.summary.flagged_visible_bytes,11);
});
test("full-size synthetic audit is deterministic and does not alter source",()=>{
 const rows=Array.from({length:1242},(_,i)=>row(i+1,i%10===0?"Press conference":"CPR training",i<224));
 const r=triage(report(rows),policy([]));
 assert.equal(r.summary.review_files,1242);
 assert.equal(r.summary.review_videos,224);
 assert.equal(r.queue.length,125);
 assert.deepEqual(r,triage(report([...rows].reverse()),policy([])));
});

test("shared equipment is not mistaken for unrelated medical topics",()=>{
 const kitLabels=["home:2","home:9","outdoor:9","travel:2","travel:9"].map(id=>({group:"equipment",id:"equipment:"+id}));
 const tape=row(1,"Adhesive surgical paper tape",false,kitLabels);
 const broad=row(2,"Clinical overview",true,Array.from({length:5},(_,i)=>({group:"medicine",id:"medicine:m"+i})));
 const r=triage(report([tape,broad]),policy([]));
 assert.equal(r.queue.length,1);
 assert.equal(r.queue[0].file,broad.file);
 assert.deepEqual(r.queue[0].reasons,["many_topic_associations"]);
 assert.equal(r.summary.hidden_files,0);
});
