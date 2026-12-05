const test=require("node:test");
const assert=require("node:assert/strict");
const {sizeBudget}=require("./media_size_budget.cjs");
const row=(file,bytes,category="review")=>({file,bytes,category,sha256:"a".repeat(64),error:null});
const report=records=>({schema:1,summary:{files:records.length,decode_errors:0},records});
test("exact category and type budgets and deterministic largest-first order",()=>{
 const r=sizeBudget(report([row("b.mp4",50),row("a.mp4",50),row("c.jpg",25,"kits")]));
 assert.equal(r.total_bytes,125);
 assert.deepEqual(r.by_type,{photo:{files:1,bytes:25,percent:20},video:{files:2,bytes:100,percent:80}});
 assert.equal(r.by_category.review.bytes,100);
 assert.deepEqual(r.largest_video_candidates.map(x=>x.path),["review/a.mp4","review/b.mp4"]);
 assert.equal(r.largest_video_candidates_percent,80);
});
test("reject malformed and duplicate data, never claim incomplete audit is valid",()=>{
 for(const r of [report([]),report([row("a.jpg",0)]),report([row("../a.jpg",1)]),report([row("a.jpg",1),row("a.jpg",2)]),report([{...row("a.jpg",1),error:"decode"}]),report([{...row("a.jpg",1),sha256:"bad"}]),report([row("a.jpg",1,"unknown")]),{...report([row("a.jpg",1)]),summary:{files:2,decode_errors:0}},report([row("a.jpg",Number.MAX_SAFE_INTEGER),row("b.jpg",1)])])assert.throws(()=>sizeBudget(r));
});
test("bounded top 20 and exact totals over a full-size synthetic inventory",()=>{
 const records=Array.from({length:1264},(_,i)=>row("m"+i+(i<224?".mp4":".jpg"),i+1));
 const r=sizeBudget(report(records));
 assert.equal(r.files,1264);
 assert.equal(r.total_bytes,1264*1265/2);
 assert.equal(r.largest_video_candidates.length,20);
 assert.equal(r.largest_video_candidates[0].bytes,224);
 assert.equal(r.largest_files[0].bytes,1264);
});
