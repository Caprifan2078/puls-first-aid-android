const test=require("node:test");
const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const vm=require("node:vm");
const html=fs.readFileSync(path.join(__dirname,"../app/src/main/assets/index.html"),"utf8");
const policy=html.split("/* PULS_RHYTHM_POLICY_BEGIN */")[1].split("/* PULS_RHYTHM_POLICY_END */")[0];
const read=vm.runInNewContext(policy+"; rhythmReading");
const taps=(gap,n=6)=>Array.from({length:n},(_,i)=>i*gap);
test("inclusive adult reference range",()=>{
 for(const [gap,bpm] of [[600,100],[500,120],[550,109]]){const r=read(taps(gap));assert.equal(r.bpm,bpm);assert.equal(r.within,true);}
});
test("outside range even if rounded BPM is at boundary",()=>{
 for(const gap of [601,499,750,400])assert.equal(read(taps(gap)).within,false);
});
test("minimum and maximum sample counts",()=>{
 assert.equal(read(taps(550,5)),null);assert.equal(read(taps(550,22)),null);
 assert.ok(read(taps(550,21)));assert.equal(read(null),null);
});
test("invalid intervals and non-finite times",()=>{
 for(const a of [taps(199),taps(2001),taps(-550),[0,550,1100,1650,2200,NaN]])assert.equal(read(a),null);
});
test("constant and inconsistent timing",()=>{
 assert.equal(read(taps(550)).variation,0);
 assert.ok(read([0,400,1100,1500,2200,2600]).variation>0);
});
test("trainer confined to study and resets on route and background",()=>{
 assert.match(html,/renderRhythmPractice\(\)\+renderMemoryTrainer\(\)/);
 assert.match(html,/function route\(preserveScroll=false\)\{resetRhythmPractice\(\)/);
 assert.match(html,/if\(document\.hidden\)\{pauseAidVideos\(\);stopWebGuideSpeech\(\);resetRhythmPractice\(\)/);
 assert.match(html,/!ev\.isTrusted\|\|document\.hidden\|\|!currentRouteKey\(\)\.startsWith\("#\/more"\)/);
 const sos=html.split("function renderSos(){")[1].split("\nfunction ")[0];
 assert.ok(!sos.includes("renderRhythmPractice"));
});
