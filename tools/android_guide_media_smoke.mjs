// Real Android WebView media test; requires only Node 22 and adb on the QA runner.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFileSync,writeFileSync} from "node:fs";
import {setTimeout as delay} from "node:timers/promises";
const pkg="com.puls.firstaid.rebuild.ui83";
const origin="https://appassets.androidplatform.net/assets/index.html";
const adb=(...args)=>execFileSync("adb",args,{timeout:30000,maxBuffer:16*1024*1024});
const html=readFileSync("app/src/main/assets/index.html","utf8");
const pins=JSON.parse(html.match(/const GUIDE_STEP_EXAMPLES=(\[[^\n]*\]);/)[1]);
async function until(fn,label,ms=20000){
 const deadline=Date.now()+ms;let last;
 while(Date.now()<deadline){
  try{const result=await fn();if(result)return result}catch(e){last=e}
  await delay(250);
 }
 throw Error("Timed out: "+label+(last?"; "+last.message:""));
}
class CDP{
 constructor(ws){this.ws=ws;this.seq=0;this.pending=new Map();
  ws.addEventListener("message",e=>{const m=JSON.parse(e.data);if(!m.id)return;const p=this.pending.get(m.id);if(!p)return;this.pending.delete(m.id);clearTimeout(p.timer);m.error?p.reject(Error(m.error.message)):p.resolve(m.result)});
  ws.addEventListener("close",()=>{for(const p of this.pending.values()){clearTimeout(p.timer);p.reject(Error("WebView debugger closed"))}this.pending.clear()});
 }
 static async connect(url){const ws=new WebSocket(url);await new Promise((resolve,reject)=>{const timer=setTimeout(()=>{ws.close();reject(Error("CDP connect timeout"))},10000);ws.addEventListener("open",()=>{clearTimeout(timer);resolve()},{once:true});ws.addEventListener("error",()=>{clearTimeout(timer);reject(Error("CDP connection error"))},{once:true})});return new CDP(ws)}
 call(method,params={}){return new Promise((resolve,reject)=>{const id=++this.seq;const timer=setTimeout(()=>{this.pending.delete(id);reject(Error("CDP timeout: "+method+"; stage="+stage))},15000);this.pending.set(id,{resolve,reject,timer});this.ws.send(JSON.stringify({id,method,params}))})}
 async eval(expression,userGesture=false){const r=await this.call("Runtime.evaluate",{expression,returnByValue:true,awaitPromise:true,userGesture});if(r.exceptionDetails)throw Error(r.exceptionDetails.exception?.description||r.exceptionDetails.text);return r.result.value}
 close(){this.ws.close()}
}
let port,cdp,stage="connect";
try{
 // Native recovery smoke has already installed and launched this exact APK.
 const pid=String(adb("shell","pidof",pkg)).trim();
 assert.match(pid,/^\d+$/);
 port=String(adb("forward","tcp:0","localabstract:webview_devtools_remote_"+pid)).trim();
 assert.match(port,/^\d+$/);
 const endpoint="http://127.0.0.1:"+port;
 const target=await until(async()=>{
  const r=await fetch(endpoint+"/json/list",{signal:AbortSignal.timeout(3000)});
  const list=await r.json();return list.find(t=>t.type==="page"&&t.url.startsWith(origin)&&t.webSocketDebuggerUrl)
 },"debug APK WebView target");
 const url=new URL(target.webSocketDebuggerUrl);
 cdp=await CDP.connect("ws://127.0.0.1:"+port+url.pathname+url.search);
 await until(()=>cdp.eval("!!document.querySelector('#app h1') && typeof state!=='undefined'"),"main UI");
 const go=async(topic)=>{
  await cdp.eval("location.hash="+JSON.stringify("#/topic/"+topic));
  const expected=pins.filter(p=>p.topic===topic).length;
  await until(()=>cdp.eval("location.hash==="+JSON.stringify("#/topic/"+topic)+"&&document.querySelectorAll('.guide-step-example').length==="+expected),"exact examples "+topic);
 };
 // Verify all still images in both languages before exercising the less stable emulator video stack.
 for(const phase of ["photos","videos"]){
 for(const lang of ["ru","en"]){
  if(await cdp.eval("document.documentElement.lang")!==lang)await cdp.eval("document.querySelector('#langbtn').click()",true);
  await until(()=>cdp.eval("document.documentElement.lang==="+JSON.stringify(lang)),"language "+lang);
  const selected=pins.filter(p=>p.file.endsWith(".mp4")===(phase==="videos"));
  for(const topic of new Set(selected.map(p=>p.topic))){
   stage="navigate "+lang+" "+topic;
   await go(topic);
   for(const pin of selected.filter(p=>p.topic===topic)){
    console.log("QA Android media "+lang+" "+topic+" "+pin.step_index+" "+pin.file);
    const selector='.guide-step-examples[data-example-index="'+pin.step_index+'"] .guide-step-example[data-example-file="'+pin.file+'"]';
    const find="document.querySelector("+JSON.stringify(selector)+")";
    stage="scroll "+lang+" "+topic+" "+pin.file;
    await cdp.eval(find+".scrollIntoView({block:'center'})");
    stage="visibility "+lang+" "+topic+" "+pin.file;
    assert.equal(await cdp.eval("!!"+find+".closest('details:not([open])')"),false);
    const isVideo=pin.file.endsWith(".mp4");
    if(isVideo){
     stage="unopened video "+lang+" "+topic;
     assert.equal(await cdp.eval("!!"+find+".querySelector('video')"),false,"no video element before explicit request");
     assert.equal(await cdp.eval(find+".querySelector('[data-guide-video]').dataset.guideVideo"),pin.file);
     console.log("PASS Android guide without initializing video");
     stage="explicit video activation "+lang+" "+topic;
     await cdp.eval(find+".querySelector('[data-guide-video]').click()",true);
     console.log("QA Android video activation requested");
     await until(()=>cdp.eval("!!"+find+".querySelector('video')"),"explicitly opened video");
    }
    const media=find+".querySelector("+(isVideo?"'video'":"'img'")+")";
    stage="source "+lang+" "+topic+" "+pin.file;
    assert.equal(await cdp.eval(media+".getAttribute('src')"),"media/review/"+pin.file);
    if(isVideo){
     console.log("QA Android video element present");
     assert.equal(await cdp.eval(media+".paused"),true,"no autoplay");
     // Inspect exact bytes, not just status and length. A nonzero request catches double seeking.
     const original=readFileSync("app/src/debug/assets/media/review/"+pin.file);
     for(const start of [0,128]){
      stage="range "+lang+" "+topic+" "+start;
      console.log("QA Android video range "+start);
      const end=start+31;
      await cdp.eval("(()=>{window.__pulsRange=null;fetch("+media+".src,{headers:{Range:"+JSON.stringify("bytes="+start+"-"+end)+"},signal:AbortSignal.timeout(8000)}).then(async r=>{const bytes=new Uint8Array(await r.arrayBuffer());window.__pulsRange={status:r.status,range:r.headers.get('Content-Range'),hex:Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('')}}).catch(e=>{window.__pulsRange={error:String(e)}});return true})()");
      const range=await until(()=>cdp.eval("window.__pulsRange"),"local MP4 range "+start,12000);
      assert.equal(range.error,undefined);
      assert.equal(range.status,206);
      assert.equal(range.range,"bytes "+start+"-"+end+"/"+original.length);
      assert.equal(range.hex,original.subarray(start,end+1).toString("hex"));
     }
     console.log("PASS Android asset byte range");
     // Do not await a potentially unresolved media Promise in a CDP command.
     // Poll actual progress and expose decoder/network errors rather than timing out opaquely.
     const play=async()=>{
      await cdp.eval("(()=>{const v="+media+";window.__pulsPlayError='';v.muted=true;v.play().catch(e=>{window.__pulsPlayError=String(e)});return true})()",true);
      try{
       const initial=await cdp.eval(media+".currentTime");
       await until(async()=>{
        const state=await cdp.eval("(()=>{const v="+media+";return {time:v.currentTime,paused:v.paused,ready:v.readyState,network:v.networkState,error:v.error?.message||'',code:v.error?.code||0,playError:window.__pulsPlayError||''}})()");
        if(state.error||state.code||state.playError)throw Error(JSON.stringify(state));
        return !state.paused&&state.ready>=2&&state.time>initial+0.15;
       },"actual Android MP4 advancing");
      }catch(e){
       try{console.error("VIDEO STATE",await cdp.eval("(()=>{const v="+media+";return {time:v.currentTime,paused:v.paused,ready:v.readyState,network:v.networkState,error:v.error?.message||'',code:v.error?.code||0,playError:window.__pulsPlayError||'',src:v.currentSrc}})()"))}catch(diagnostic){console.error("Video state unavailable:",diagnostic.message)}
       try{console.error(String(adb("logcat","-d","-t","300","-s","PULS_QA:V","chromium:W","MediaCodec:W","CCodec:W")))}catch(diagnostic){console.error("Android log unavailable:",diagnostic.message)}
       throw e;
      }
     };
     stage="play "+lang+" "+topic;
     await play();
     console.log("PASS Android playback advancing");
     await cdp.eval(media+".pause()");
     const duration=await cdp.eval(media+".duration");
     assert.ok(Number.isFinite(duration)&&duration>1);
     const seek=Math.min(duration*0.65,duration-0.25);
     stage="seek "+lang+" "+topic;
     await cdp.eval(media+".currentTime="+seek);
     await until(()=>cdp.eval("!"+media+".seeking && Math.abs("+media+".currentTime-"+seek+")<0.25 && "+media+".readyState>=2"),"Android MP4 seek");
     console.log("PASS Android video seek");
     await play();
     // A background WebView may suspend the renderer/CDP. Re-enter foreground before querying it.
     adb("shell","input","keyevent","KEYCODE_HOME");
     await delay(1200);
     adb("shell","am","start","-W","-n",pkg+"/com.puls.firstaid.rebuild.MainActivity");
     await until(()=>cdp.eval("!document.hidden"),"foreground recovery");
     assert.equal(await cdp.eval(media+".paused"),true,"no automatic resume");
    }else{
     await until(()=>cdp.eval(media+".naturalWidth>0 && "+media+".naturalHeight>0"),"actual Android image decode");
     const zoom=find+".querySelector('[data-aid-zoom]')";
     await cdp.eval(zoom+".click()",true);
     assert.equal(await cdp.eval(zoom+".getAttribute('aria-pressed')"),"true");
     await cdp.eval(zoom+".click()",true);
     assert.equal(await cdp.eval(zoom+".getAttribute('aria-pressed')"),"false");
     await cdp.eval(media+".scrollIntoView({block:'center'})");
     await until(()=>cdp.eval("(()=>{const e="+media+";const r=e.getBoundingClientRect();return e.complete&&e.naturalWidth>0&&r.width>0&&r.height>0&&r.bottom>0&&r.top<innerHeight})()"),"decoded photo in viewport");
    }
    assert.equal(await cdp.eval("document.documentElement.scrollWidth<=innerWidth+1"),true,"horizontal overflow");
    await cdp.eval("new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true))))");
    const png=adb("exec-out","screencap","-p");
    assert.equal(png.subarray(0,8).toString("hex"),"89504e470d0a1a0a");
    writeFileSync("native-pilot-"+lang+"-"+topic+"-"+pin.step_index+".png",png);
   }
  }
  console.log("PASS actual Android WebView "+phase+": "+lang);
 }
 }
}catch(error){
 console.error("Primary Android media failure at "+stage+":",error);
 try{writeFileSync("native-pilot-failed-stage.txt",stage+"\n"+String(error)+"\n")}catch(diagnostic){console.error("Stage output failed:",diagnostic.message)}
 try{writeFileSync("native-pilot-failure-logcat.txt",adb("logcat","-d","-t","500","-s","PULS_QA:V","chromium:W","MediaCodec:W","CCodec:W","AndroidRuntime:E"))}catch(diagnostic){console.error("Logcat unavailable:",diagnostic.message)}
 try{writeFileSync("native-pilot-adb-state.txt",adb("devices","-l"))}catch(diagnostic){console.error("ADB state unavailable:",diagnostic.message)}
 throw error;
}finally{
 try{cdp?.close()}catch(diagnostic){console.error("CDP cleanup:",diagnostic.message)}
 if(port)try{adb("forward","--remove","tcp:"+port)}catch(diagnostic){console.error("ADB cleanup:",diagnostic.message)}
}
