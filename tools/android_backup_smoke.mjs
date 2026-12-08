// Debug APK only. Real Android WebView restore via CDP, no emergency call.
import assert from "node:assert/strict";
import {execFileSync} from "node:child_process";
import {readFileSync,writeFileSync} from "node:fs";
import {setTimeout as delay} from "node:timers/promises";
const pkg=process.env.PULS_QA_PACKAGE||"com.puls.firstaid.rebuild.ui83",origin="https://appassets.androidplatform.net/assets/index.html";
assert.ok(["com.puls.firstaid.rebuild.ui83","com.puls.firstaid.rebuild.ui83.liteqa"].includes(pkg),"Unsupported QA application ID");
const adb=(...args)=>execFileSync("adb",args,{timeout:30000,maxBuffer:16*1024*1024});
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
 const mode=process.argv[2];assert.ok(["import","restore","snapshot"].includes(mode));
 const pid=String(adb("shell","pidof",pkg)).trim();assert.match(pid,/^\d+$/);
 port=String(adb("forward","tcp:0","localabstract:webview_devtools_remote_"+pid)).trim();assert.match(port,/^\d+$/);
 const target=await until(async()=>{
  const r=await fetch("http://127.0.0.1:"+port+"/json/list",{signal:AbortSignal.timeout(3000)});
  return (await r.json()).find(t=>t.type==="page"&&t.url.startsWith(origin)&&t.webSocketDebuggerUrl)
 },"debug APK WebView target");
 const url=new URL(target.webSocketDebuggerUrl);cdp=await CDP.connect("ws://127.0.0.1:"+port+url.pathname+url.search);
 await until(()=>cdp.eval("!!document.querySelector('#app h1')&&typeof makeBackup==='function'"),"main UI");
 stage="check starting settings";
 if(mode==="snapshot"){
  const raw=await cdp.eval("localStorage.getItem('puls3.settingsSnapshotV1')");
  assert.equal(typeof raw,"string");
  const parsed=JSON.parse(raw);
  assert.ok(Number.isSafeInteger(parsed.rev)&&parsed.rev>0);
  assert.equal(await cdp.eval("validRecoveredSettings(JSON.parse(localStorage.getItem('puls3.settingsSnapshotV1')).values)"),true);
  writeFileSync("native-local-snapshot-fixture.json",raw);
  console.log("PASS Android: intact synthetic WebView snapshot observed before corruption");
 }else{
 const original=await cdp.eval("makeBackup()");
 if(pkg.endsWith(".liteqa")){
  await cdp.eval("location.hash='#/review'");
  await until(()=>cdp.eval("!!document.querySelector('[data-lite-archive-note]')"),"explicit Lite gallery omission");
  const gallery=await cdp.eval("({note:document.querySelector('[data-lite-archive-note]').textContent,retry:!!document.querySelector('#review-retry'),results:!!document.querySelector('#review-results')})");
  assert.match(gallery.note,/Lite QA/);assert.match(gallery.note,original.lang==="en"?/not included/:/не включена/);
  assert.equal(gallery.retry,false);assert.equal(gallery.results,false);
  await cdp.eval("location.hash='#/more'");
  await until(()=>cdp.eval("!!document.querySelector('#review-link-slot [data-lite-archive-note]')"),"Lite omission in tools");
  assert.equal(await cdp.eval("!!document.querySelector('#review-link-slot a[href^=\"#/review\"]')"),false);
  console.log("PASS Android Lite: intentional omitted media, no false retry, language="+original.lang);
 }
 let incoming;
 if(mode==="import"){
  assert.equal(original.num,"112");assert.equal(original.lang,"ru");
  writeFileSync("native-backup-fixture.json",JSON.stringify(original));
  incoming={...original,lang:"en",num:"999",saved:["cpr"],check:{"home:0":true}};
 }else{
  assert.equal(original.num,"999");assert.equal(original.lang,"en");
  assert.deepEqual(original.saved,["cpr"]);assert.equal(original.check["home:0"],true);
  incoming=JSON.parse(readFileSync("native-backup-fixture.json","utf8"));
 }
 // Before any import, Android must persist the complete current snapshot.
 if(mode==="import"){
  stage="verify ordinary native settings before any import";
  const first=await until(()=>cdp.eval("JSON.parse(localStorage.getItem('puls3.settingsSnapshotV1')||'null')"),"initial complete snapshot");
  assert.ok(Number.isSafeInteger(first.rev));assert.equal(first.values.num,original.num);
  assert.equal(first.values.lang,original.lang);assert.equal(Object.keys(first.values).length,13);
  const verifyMirror=async revision=>until(()=>{
   const xml=String(adb("shell","run-as",pkg,"cat","shared_prefs/puls_emergency.xml"));
   return xml.includes('name="settings_snapshot"')&&xml.includes('name="settings_revision" value="'+revision+'"');
  },"ordinary full native settings revision",15000);
  await verifyMirror(first.rev);
  await cdp.eval("location.hash='#/more'");
  await until(()=>cdp.eval("!!document.querySelector('#num')"),"number preference control");
  const changeNumber=async number=>{
   const result=await cdp.eval("(()=>{const input=document.querySelector('#num');input.value="+JSON.stringify(number)+";input.dispatchEvent(new Event('change',{bubbles:true}));return {num:makeBackup().num,snapshot:JSON.parse(localStorage.getItem('puls3.settingsSnapshotV1'))}})()",true);
   assert.equal(result.num,number);assert.equal(result.snapshot.values.num,number);
   await verifyMirror(result.snapshot.rev);return result.snapshot.rev;
  };
  const changed=await changeNumber("123");assert.ok(changed>first.rev);
  assert.ok(await changeNumber(original.num)>changed);
  console.log("PASS Android ordinary settings: full initial native mirror and number edits before any backup");
 }
 stage="open actual backup UI";
 await cdp.eval("location.hash='#/more'");
 await until(()=>cdp.eval("!!document.querySelector('#backup-text')"),"backup controls");
 // Confirmation behavior is covered in real browser tests. Here isolate Android storage and bridge.
 const result=await cdp.eval("(()=>{const original=window.confirm;let count=0;window.confirm=()=>{count++;return true};try{document.querySelector('#backup').open=true;document.querySelector('#backup-text').value="+JSON.stringify(JSON.stringify(incoming))+";document.querySelector('[data-action=backup-import]').click();return {count,backup:makeBackup(),stored:store.get('num',''),toast:document.querySelector('#puls-toast').textContent}}finally{window.confirm=original}})()",true);
 assert.equal(result.count,1);assert.deepEqual(result.backup,incoming);assert.equal(result.stored,incoming.num);
 stage="verify native emergency mirror";
 await until(()=>{
  const xml=String(adb("shell","run-as",pkg,"cat","shared_prefs/puls_emergency.xml"));
  return xml.includes('<string name="num">'+incoming.num+'</string>')&&xml.includes('<string name="lang">'+incoming.lang+'</string>')&&xml.includes('name="settings_snapshot"')&&xml.includes('name="settings_revision"');
 },"native emergency preferences persisted",15000);
 console.log("PASS Android backup "+mode+": WebView state, storage and native mirror match");
 }
}finally{cdp?.close();if(port)adb("forward","--remove","tcp:"+port)}
