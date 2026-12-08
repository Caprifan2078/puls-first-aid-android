const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
// Isolated function slices may also register browser event handlers at load time.
// Only registration is supported here; real DOM interaction stays in browser tests.
function createSliceContext(globals={}) {
 const document={addEventListener(type,listener){assert.equal(typeof type,'string');assert.equal(typeof listener,'function')}};
 return vm.createContext({document,...globals});
}
const page=fs.readFileSync('app/src/main/assets/index.html','utf8');
const js=page.match(/<script>([\s\S]*?)<\/script>/)[1];
const inventory=vm.runInNewContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const MED_LICENSE_URLS="))+";({medicines:MEDICINES,groups:MED_GROUPS})");
const medicineCount=inventory.medicines.length,groupCount=inventory.groups.length;
const referenceCount=inventory.medicines.filter(m=>m.group==="reference").length;
test('medicine library preserves expansion milestones',()=>{assert.ok(medicineCount>=534);assert.ok(groupCount>=13);assert.ok(referenceCount>=294)});
test('inline script compiles',()=>assert.doesNotThrow(()=>new vm.Script(js)));
test('medicine shelf is grouped, bilingual and has no empty image slots',()=>{
 const chunk=js.slice(js.indexOf('const MEDICINES='),js.indexOf('const KIT_GROUPS='));
 const ctx=createSliceContext({state:{lang:'ru'},esc:v=>String(v),norm:v=>String(v||"").toLowerCase(),t:key=>key});
 vm.runInContext(js.slice(js.indexOf("function searchField("),js.indexOf("const search=()=>searchField")),ctx);
 vm.runInContext(chunk,ctx);
 const ru=vm.runInContext('renderMedicineShelf()',ctx);
 assert.equal((ru.match(/medicine-group/g)||[]).length,groupCount);
 assert.equal((ru.match(/medicine-row/g)||[]).length,medicineCount);
 assert.ok(!ru.includes('<img'));
 assert.ok(ru.includes('Не определяйте препарат по фото'));
 const en=vm.runInContext('state.lang="en";renderMedicineShelf()',ctx);
 assert.ok(en.includes('Never identify medicines by photo'));
});
test('emergency call and saved guide access remain',()=>{
 assert.ok(js.includes('href="tel:'));
 assert.ok(js.includes('href="#/favorites"'));
 assert.ok(page.includes('id="langbtn"'));
 assert.ok(js.includes('id="backup"'));
 assert.ok(js.includes('aria-expanded='));
});

test('malformed topic IDs and stale catalog categories are safe',()=>{
 const ctx=createSliceContext({CATS:[["all"],["injuries"]]});
 vm.runInContext(js.slice(js.indexOf("function safeTopicId"),js.indexOf("function renderMedicineShelf")),ctx);
 assert.equal(vm.runInContext('safeTopicId("%")',ctx),"");
 assert.equal(vm.runInContext('catalogCategory(undefined)',ctx),"all");
 assert.equal(vm.runInContext('catalogCategory("injuries")',ctx),"injuries");
 assert.ok(js.includes('history.replaceState(null,"","#/catalog/"+state.cat)'));
});
test('broken photo disappears and open category is restored after manifest load',()=>{
 assert.ok(js.includes('ev.target.remove()'));
 const groups=[{dataset:{group:'pain'},open:false},{dataset:{group:'skin'},open:true}];const ctx=createSliceContext({document:{querySelectorAll:()=>groups}});vm.runInContext(js.slice(js.indexOf('function restoreMedicineGroups'),js.indexOf('function renderMedicineGroups')),ctx);vm.runInContext('restoreMedicineGroups(["pain"],"")',ctx);assert.deepEqual(groups.map(g=>g.open),[true,false]);vm.runInContext('restoreMedicineGroups([],"test")',ctx);assert.deepEqual(groups.map(g=>g.open),[true,true]);
});

test('all three kit group mappings cover each item exactly once and keep legacy keys',()=>{const kits=vm.runInNewContext(js.slice(js.indexOf('const KITS='),js.indexOf('const I='))+'KITS');const groups=vm.runInNewContext(js.slice(js.indexOf('const KIT_GROUPS='),js.indexOf('const KIT_SOURCE='))+'KIT_GROUPS');assert.deepEqual(Array.from(kits,k=>k.id),['home','travel','outdoor']);for(const k of kits){const ids=Array.from(groups[k.id].flatMap(g=>g[2])).sort((a,b)=>a-b);assert.deepEqual(ids,Array.from({length:k.items.length},(_,i)=>i));assert.ok(k.items.length>=13);}});
test('SOS priority topics are unique and exist',()=>{const pages=vm.runInNewContext(js.slice(js.indexOf('const PAGES='),js.indexOf('const KITS='))+'PAGES');const order=vm.runInNewContext(js.slice(js.indexOf('const SOS_ORDER='),js.indexOf('const SOS_LABELS='))+'SOS_ORDER');assert.equal(new Set(order).size,order.length);for(const id of order)assert.ok(pages.some(p=>p.id===id));});

test('unapproved first-aid media never renders; approved paths are local only',()=>{const ctx=createSliceContext({PAGES:[{id:"cpr"}],MED_LICENSE_URLS:new Set(["https://creativecommons.org/licenses/by-sa/4.0/"]),state:{lang:"ru"},esc:String});vm.runInContext(js.slice(js.indexOf("const AID_MEDIA_LICENSES"),js.indexOf("const AID_REFERENCE")),ctx);const record={topic:"cpr",file:"sample.mp4",sha256:"a".repeat(64),author:"Author",license:"CC BY-SA 4.0",license_url:"https://creativecommons.org/licenses/by-sa/4.0/",source:"https://commons.wikimedia.org/wiki/File:Sample.webm",ru:"Тест",en:"Test",clinical_approval:false,visual_review:"pending",rights_review:"approved",review_ref:"test-only"};ctx.record=record;assert.equal(vm.runInContext("validateAidMedia([record]).length",ctx),0);assert.equal(vm.runInContext('renderAidMedia({id:"cpr"})',ctx),"");record.clinical_approval=true;record.visual_review="approved";assert.equal(vm.runInContext("validateAidMedia([record]).length",ctx),1);assert.ok(vm.runInContext('approvedAidMedia=validateAidMedia([record]);renderAidMedia({id:"cpr"})',ctx).includes('controls playsinline preload="none"'));record.file="../sample.mp4";assert.equal(vm.runInContext("validateAidMedia([record]).length",ctx),0);});

test('medicine search finds generic and aliases, rejects unmatched queries',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);assert.equal(vm.runInContext('medRows("регидрон")[0].id',ctx),"ors");assert.equal(vm.runInContext('medRows("aspirin")[0].id',ctx),"aspirin");assert.equal(vm.runInContext('medRows("zz-no-match").length',ctx),0);assert.equal(vm.runInContext('medRows("").length',ctx),medicineCount);});

test('home search no longer forces navigation or uses invalid search selection API',()=>{const body=js.slice(js.indexOf("function liveSearch()"),js.indexOf('document.addEventListener("error"'));assert.ok(body.includes('syncEmergencySearch($("#home-browse"),$("#home-results")'));assert.ok(!body.includes('location.hash="#/catalog"'));assert.ok(!body.includes("setSelectionRange"));});

test('all medicine cards contain reference classification and source status, no dosing tables',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);assert.equal(vm.runInContext('MEDICINES.filter(m=>MED_DETAILS[m.id]).length',ctx),medicineCount);assert.equal(vm.runInContext('Object.values(MED_DETAILS).filter(m=>m.source).length',ctx),medicineCount);assert.ok(vm.runInContext('renderMedDetails(MEDICINES.find(m=>m.id==="calamine"))',ctx).includes("ссылка требует проверки"));});

test('adult CPR calls immediately and recovery position excludes trauma',()=>{const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");const c=pages.find(p=>p.id==="cpr"),u=pages.find(p=>p.id==="unconscious");assert.ok(c.stepsRu[1].includes("сразу вызови"));assert.ok(c.stepsEn[1].includes("immediately"));assert.ok(u.stepsRu[1].includes("отсутствии травмы"));assert.ok(u.stepsEn[1].includes("no trauma"));assert.ok(c.stepsRu.some(s=>s.includes("30 надавливаний")));});

test('original equipment artwork covers all checklist positions and missing filter works',()=>{const kits=vm.runInNewContext(js.slice(js.indexOf('const KITS='),js.indexOf('const I='))+'KITS');const ctx=createSliceContext({state:{check:{"home:0":true}}});vm.runInContext(js.slice(js.indexOf("const EQUIPMENT_DRAWINGS="),js.indexOf("const KIT_GROUPS=")),ctx);for(const k of kits){ctx.k=k;assert.equal(vm.runInContext("KIT_DRAWINGS[k.id].length",ctx),k.items.length);assert.ok(vm.runInContext("KIT_DRAWINGS[k.id].every(id=>EQUIPMENT_DRAWINGS[id])",ctx));}ctx.k=kits[0];assert.deepEqual(Array.from(vm.runInContext('missingOnly=true;kitVisibleIndices(k,[0,1])',ctx)),[1]);assert.ok(vm.runInContext('equipmentIcon("gauze")',ctx).includes("<svg"));});

test('all expanded guides have unique ids, paired steps and source for new topics',()=>{const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");const refs=vm.runInNewContext(js.slice(js.indexOf("const AID_REFERENCE="),js.indexOf("function aidReference"))+"AID_REFERENCE");assert.equal(pages.length,162);assert.equal(new Set(pages.map(p=>p.id)).size,162);for(const p of pages){assert.equal(p.stepsRu.length,p.stepsEn.length,p.id);assert.ok(p.stepsRu.length&&p.avoidRu&&p.avoidEn,p.id);}for(const id of ["infant-choking","child-cpr","co-poison","battery-ingestion","sepsis","meningitis","pulmonary-embolism","dka","ectopic","testicular-pain"]){assert.ok(pages.some(p=>p.id===id&&p.level==="critical"));const source=new URL(refs[id]);assert.equal(source.protocol,"https:");assert.ok(["www.nhs.uk","www.resus.org.uk","www.cuh.nhs.uk"].includes(source.hostname),id);assert.ok(!source.username&&!source.password,id);}assert.ok(pages.find(p=>p.id==="anaphylaxis").stepsRu.some(s=>s.includes("5 минут")));});

test('new medicine index links and cautions are distinguished from individual sources',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);assert.equal(vm.runInContext('Object.values(MED_DETAILS).filter(m=>m.sourceKind==="index").length',ctx),0);assert.equal(vm.runInContext('Object.values(MED_DETAILS).filter(m=>m.caution).length',ctx),71+referenceCount);assert.ok(vm.runInContext('renderMedDetails(MEDICINES.find(m=>m.id==="paracetamol"))',ctx).includes("med-caution"));assert.ok(vm.runInContext('renderMedDetails(MEDICINES.find(m=>m.id==="mometasone"))',ctx).includes("Форма в источнике:"));});

test('all medicine groups are populated and urgent categories are not lost',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);assert.equal(vm.runInContext('MED_GROUPS.length',ctx),groupCount);assert.ok(vm.runInContext('MED_GROUPS.every(g=>MEDICINES.some(m=>m.group===g[0]))',ctx));assert.equal(vm.runInContext('new Set(MEDICINES.map(m=>m.id)).size',ctx),medicineCount);const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");assert.ok(pages.filter(p=>p.level==="critical").every(p=>["children","injuries","environment","emergency"].includes(p.category)));});

test('interactions have bilingual warnings and source links',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);assert.equal(vm.runInContext('Object.values(MED_DETAILS).filter(m=>m.interaction&&m.interaction.length===2&&m.interactionSource).length',ctx),16);assert.ok(vm.runInContext('renderMedDetails(MEDICINES.find(m=>m.id==="warfarin"))',ctx).includes("Важные сочетания"));});

test('expanded eye category and new guides have matching source records',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);assert.equal(vm.runInContext('MEDICINES.filter(m=>m.group==="eye").length',ctx),10);assert.equal(vm.runInContext('medRows("тимолол").length',ctx),1);assert.ok(vm.runInContext('renderMedDetails(MEDICINES.find(m=>m.id==="timolol"))',ctx).includes("Важные сочетания"));const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");const refs=vm.runInNewContext(js.slice(js.indexOf("const AID_REFERENCE="),js.indexOf("function aidReference"))+"AID_REFERENCE");for(const id of ["hip-fracture","shoulder-dislocation","compartment","rib-injury","broken-nose","hemoptysis","bronchiolitis","severe-dehydration","heat-exhaustion","sunburn","kidney-infection","acute-pancreatitis"]){assert.ok(pages.some(p=>p.id===id));assert.match(refs[id],/^https:\/\/www\.nhs\.uk\//);}});

test('100-guide milestone has source references for every new scenario',()=>{const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");const refs=vm.runInNewContext(js.slice(js.indexOf("const AID_REFERENCE="),js.indexOf("function aidReference"))+"AID_REFERENCE");assert.equal(Object.keys(refs).length,162);for(const id of ["acute-confusion","drug-rash","sickle-crisis","appendicitis","battery-ear-nose","postpartum-bleeding","pregnancy-bleeding","newborn-jaundice","urinary-retention"]){const p=pages.find(x=>x.id===id);assert.ok(p&&p.stepsRu.length>=3&&p.stepsRu.length===p.stepsEn.length);assert.ok(refs[id]?.startsWith("https://"));}});

test('candidate medicine sources are explicitly labeled and guide references cover every topic',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);assert.equal(vm.runInContext('Object.values(MED_DETAILS).filter(m=>m.sourceKind==="candidate").length',ctx),120);assert.ok(vm.runInContext('renderMedDetails(MEDICINES.find(m=>m.id==="metoprolol"))',ctx).includes("ссылка требует проверки"));const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");const refs=vm.runInNewContext(js.slice(js.indexOf("const AID_REFERENCE="),js.indexOf("function aidReference"))+"AID_REFERENCE");assert.ok(pages.every(p=>refs[p.id]));});

test('retired NHS page is replaced and six new scenarios have references',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);assert.ok(vm.runInContext('MED_DETAILS.clotrimazole.source.endsWith("/clotrimazole/")',ctx));assert.ok(vm.runInContext('MED_DETAILS.isotretinoin.source.endsWith("/isotretinoin-roaccutane/")',ctx));assert.ok(vm.runInContext('MED_DETAILS.thiamine.sourceKind==="individual" && MED_DETAILS.thiamine.source.endsWith("/thiamine-vitamin-b1/")',ctx));const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");const refs=vm.runInNewContext(js.slice(js.indexOf("const AID_REFERENCE="),js.indexOf("function aidReference"))+"AID_REFERENCE");for(const id of ["altitude-sickness","marine-sting","friction-blister","nose-ear-object","smoke-inhalation","motion-sickness"]){assert.ok(pages.some(p=>p.id===id));assert.ok(refs[id]);}});

test('all 534 medicine records have a source link with context honestly labeled',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);assert.ok(vm.runInContext('MEDICINES.every(m=>MED_DETAILS[m.id].source)',ctx));assert.ok(vm.runInContext('renderMedDetails(MEDICINES.find(m=>m.id==="povidone-iodine"))',ctx).includes("частный клинический контекст"));const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");const refs=vm.runInNewContext(js.slice(js.indexOf("const AID_REFERENCE="),js.indexOf("function aidReference"))+"AID_REFERENCE");for(const id of ["needlestick","dirty-puncture","human-bite","broken-tooth","eardrum-injury","contact-lens-eye","child-green-vomit","diabetic-foot-wound"]){assert.ok(pages.some(p=>p.id===id)&&refs[id]);}});

test('162-guide library retains paired instructions and prioritizes steps before cross-links',()=>{const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");const refs=vm.runInNewContext(js.slice(js.indexOf("const AID_REFERENCE="),js.indexOf("function aidReference"))+"AID_REFERENCE");assert.equal(pages.length,162);assert.ok(pages.every(p=>refs[p.id]&&p.stepsRu.length===p.stepsEn.length));for(const id of ["tourniquet","imminent-birth","cord-prolapse","reduced-fetal-movement","kneecap-dislocation","finger-fracture","toe-fracture","achilles-rupture","paracetamol-overdose","bowel-obstruction"])assert.ok(pages.some(p=>p.id===id));const code=js.slice(js.indexOf("function renderTopic(p){"),js.indexOf("function drawNav"));assert.ok(code.indexOf("step-list")<code.indexOf("relatedEmergencyLinks(p)"));assert.ok(code.includes('p.level==="critical"')&&code.includes('p.level==="urgent"')&&code.includes("urgent-advice"));});

test('162-guide milestone includes scene safety and distinct pediatric and injury guides',()=>{const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");const refs=vm.runInNewContext(js.slice(js.indexOf("const AID_REFERENCE="),js.indexOf("function aidReference"))+"AID_REFERENCE");assert.equal(pages.length,162);for(const id of ["scene-safety","traffic-collision","aortic-aneurysm","hyperglycemia","whooping-cough","child-asthma","acute-glaucoma","chemo-fever","jaw-injury","mushroom-poisoning"]){assert.ok(pages.some(p=>p.id===id)&&refs[id]);}assert.ok(js.slice(js.indexOf("function renderSos(){"),js.indexOf("function rankedTopics()")).includes("scene-safety-link"));});

test('14 medication red flags link to sources and valid first aid guides; pictograms are original and complete',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");const flags=vm.runInContext('Object.entries(MED_DETAILS).filter(([id,m])=>m.redflag)',ctx);assert.equal(flags.length,14);for(const [id,m] of flags){assert.equal(m.redflag.length,2);assert.match(m.redflagSource,/^https:\/\/www\.nhs\.uk\//);if(m.redflagTopic)assert.ok(pages.some(p=>p.id===m.redflagTopic));}assert.ok(vm.runInContext('renderMedDetails(MEDICINES.find(m=>m.id==="methotrexate"))',ctx).includes("Когда нужна срочная помощь"));vm.runInContext(js.slice(js.indexOf("const GUIDE_PICTOGRAMS="),js.indexOf("function renderTopic(p){")),ctx);assert.equal(vm.runInContext("Object.keys(GUIDE_PICTOGRAMS).length",ctx),10);assert.equal(vm.runInContext("Object.keys(GUIDE_VISUALS).length",ctx),9);assert.ok(vm.runInContext("Object.values(GUIDE_VISUALS).flat().every(row=>GUIDE_PICTOGRAMS[row[0]]&&row[1]&&row[2])",ctx));assert.ok(vm.runInContext('renderGuideVisual({id:"stroke"})',ctx).includes("Краткая памятка"));assert.equal(vm.runInContext('renderGuideVisual({id:"nonexistent"})',ctx),"");});

test('SOS search returns only critical topics and rejects punctuation',()=>{
 const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");
 const ctx=createSliceContext({PAGES:pages,norm:s=>String(s).toLowerCase().trim(),match:(p,q)=>(p.ru+" "+p.en+" "+p.aliases).toLowerCase().includes(q)});
 vm.runInContext(js.slice(js.indexOf("const SEARCH_PHRASES="),js.indexOf("function sosSearchResults(")),ctx);
 assert.ok(vm.runInContext('sosMatches("инсульт").some(p=>p.id==="stroke")',ctx));
 assert.ok(vm.runInContext('sosMatches("инсульт").every(p=>p.level==="critical")',ctx));
 assert.equal(vm.runInContext('sosMatches("").length',ctx),0);
 assert.equal(vm.runInContext('sosMatches("x").length',ctx),0);
});
test('combined kit inventory uses all legacy positions and counts only checked booleans',()=>{
 const kits=vm.runInNewContext(js.slice(js.indexOf('const KITS='),js.indexOf('const I='))+'KITS');
 const ctx=createSliceContext({KITS:kits,state:{lang:"en",check:{"home:0":true,"travel:0":"true"}},esc:String});
 vm.runInContext(js.slice(js.indexOf("function kitOverview("),js.indexOf("function refreshKitOverview(")),ctx);
 const out=vm.runInContext("kitOverview()",ctx);
 assert.ok(out.includes("1 / 42"));assert.equal((out.match(/<li>/g)||[]).length,41);
});

test('step-bound media requires the exact bilingual reviewed step and rights approval',()=>{
 const ctx=createSliceContext({PAGES:[{id:"cpr",stepsRu:["RU"],stepsEn:["EN"]}],MED_LICENSE_URLS:new Set(["https://creativecommons.org/licenses/by-sa/4.0/"]),state:{lang:"ru"},esc:String});
 vm.runInContext(js.slice(js.indexOf("const AID_MEDIA_LICENSES"),js.indexOf("const AID_REFERENCE")),ctx);
 ctx.record={topic:"cpr",file:"fixture.mp4",sha256:"a".repeat(64),author:"Author",license:"CC BY-SA 4.0",license_url:"https://creativecommons.org/licenses/by-sa/4.0/",source:"https://commons.wikimedia.org/wiki/File:Fixture.webm",ru:"Фото",en:"Photo",clinical_approval:true,visual_review:"approved",rights_review:"approved",review_ref:"test-only",step_index:0,step_ru:"RU",step_en:"EN"};
 assert.equal(vm.runInContext("validateAidMedia([record,record]).length",ctx),1);
 assert.ok(vm.runInContext('approvedAidMedia=validateAidMedia([record]);renderStepAidMedia(PAGES[0],0)',ctx).includes("fixture.mp4"));
 assert.equal(vm.runInContext("renderAidMedia(PAGES[0])",ctx),"");
 ctx.record.step_en='changed';assert.equal(vm.runInContext('validateAidMedia([record]).length',ctx),0);ctx.record.step_en='EN';ctx.record.rights_review='pending';assert.equal(vm.runInContext('validateAidMedia([record]).length',ctx),0);
});

test('symbolic step cues map only to existing steps and are decorative',()=>{
 const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");
 const ctx=createSliceContext({state:{lang:"ru"},esc:String});
 vm.runInContext(js.slice(js.indexOf("const GUIDE_PICTOGRAMS="),js.indexOf("function renderTopic(p){")),ctx);
 const mappings=vm.runInContext("STEP_CUES",ctx);
 assert.ok(pages.filter(p=>p.level==='critical').every(p=>mappings[p.id]?.length===p.stepsRu.length&&mappings[p.id].some(Boolean)));
 assert.equal(Object.keys(mappings).length,87);
 for(const [id,icons] of Object.entries(mappings)){
  const p=pages.find(p=>p.id===id);assert.ok(p,id);assert.equal(icons.length,p.stepsRu.length,id);
  ctx.p=p;for(let i=0;i<icons.length;i++)if(icons[i])assert.ok(vm.runInContext("renderStepCue(p,"+i+")",ctx).includes('aria-hidden="true"'));
 }
});

test('real panic search phrases prioritize relevant guides without diagnosis or automatic navigation',()=>{
 const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");
 const ctx=createSliceContext({PAGES:pages});
 const norm=js.split("\n").find(x=>x.startsWith("const norm="));
 const fuzzy=js.split("\n").find(x=>x.startsWith("const match="));
 const edit=js.slice(js.indexOf("function oneEdit("),js.indexOf("\n}",js.indexOf("function oneEdit("))+2);
 vm.runInContext(norm+"\n"+fuzzy+"\n"+edit+"\n"+js.slice(js.indexOf("const SEARCH_PHRASES="),js.indexOf("function sosSearchResults(")),ctx);
 const cases=[["сильно течёт кровь","bleeding"],["потерял сознание","unconscious"],["человек не дышит","cpr"],["ребёнок не дышит","child-cpr"],["младенец подавился","infant-choking"],["не могу вдохнуть","asthma"],["перекосило лицо","stroke"],["болит грудь","heart"],["chest pain","heart"],["baby not breathing","child-cpr"],["без сознания но дышит","unconscious"],["не дышет","cpr"],["ударило током","electric"],["сильное кровотечение после родов","postpartum-bleeding"]];
 for(const [q,id] of cases){ctx.q=q;const got=vm.runInContext("sosMatches(q)",ctx);assert.ok(got.slice(0,2).some(p=>p.id===id),q+" => "+got.slice(0,2).map(p=>p.id));assert.ok(got.every(p=>p.level==="critical"))}
 ctx.q="сильно течет кровь";assert.equal(vm.runInContext("sosMatches(q)[0].id",ctx),"bleeding");
 ctx.q="ребенок не дышит";assert.equal(vm.runInContext("sosMatches(q)[0].id",ctx),"child-cpr");
 ctx.q="chest pain";assert.equal(vm.runInContext("sosMatches(q)[0].id",ctx),"heart");
 ctx.q="ожог";assert.equal(vm.runInContext("searchTopicRows(q)[0].id",ctx),"burn");
 ctx.q="не дышит";assert.ok(vm.runInContext("sosMatches(q).slice(0,2).some(p=>p.id==='child-cpr')",ctx));
 ctx.q="zzznoresults";assert.equal(vm.runInContext("sosMatches(q).length",ctx),0);
 assert.ok(vm.runInContext("SEARCH_PHRASES.every(([ids,phrases])=>phrases.length&&ids.every(id=>PAGES.some(p=>p.id===id)))",ctx));
});

test('screen awake only in visible emergency mode and respects preference',()=>{
 const ctx=createSliceContext({state:{keepAwake:true},document:{hidden:false,body:{classList:{contains:()=>true}}},window:{PulsDisplay:{postMessage:v=>sent.push(v)}}});
 const sent=[];
 vm.runInContext(js.slice(js.indexOf("function notifyEmergencyAwake("),js.indexOf("function refreshLibraryStatus(")),ctx);
 vm.runInContext("notifyEmergencyAwake()",ctx);assert.equal(sent.at(-1),"on");
 ctx.document.hidden=true;vm.runInContext("notifyEmergencyAwake()",ctx);assert.equal(sent.at(-1),"off");
 ctx.document.hidden=false;ctx.state.keepAwake=false;vm.runInContext("notifyEmergencyAwake()",ctx);assert.equal(sent.at(-1),"off");
});

test('large step media groups show first photo and video without expanding and collapse only extras',()=>{
 const ctx=createSliceContext({PAGES:[{id:"cpr",stepsRu:["RU"],stepsEn:["EN"]}],MED_LICENSE_URLS:new Set(["https://creativecommons.org/licenses/by-sa/4.0/"]),state:{lang:"en"},esc:String});
 vm.runInContext(js.slice(js.indexOf("const AID_MEDIA_LICENSES"),js.indexOf("const AID_REFERENCE")),ctx);
 const row={topic:"cpr",file:"fixture.mp4",sha256:"a".repeat(64),author:"Author",license:"CC BY-SA 4.0",license_url:"https://creativecommons.org/licenses/by-sa/4.0/",source:"https://commons.wikimedia.org/wiki/File:Fixture.webm",ru:"Фото",en:"Photo",clinical_approval:true,visual_review:"approved",rights_review:"approved",review_ref:"test",step_index:0,step_ru:"RU",step_en:"EN"};
 ctx.rows=[row,{...row,file:"first.jpg"},{...row,file:"second.jpg"}];
 const out=vm.runInContext("approvedAidMedia=validateAidMedia(rows);renderStepAidMedia(PAGES[0],0)",ctx);
 assert.ok(out.indexOf("first.jpg")<out.indexOf("fixture.mp4"));
 assert.ok(out.indexOf("fixture.mp4")<out.indexOf('<details class="panel secondary aid-media"'));
 assert.ok(out.indexOf("second.jpg")>out.indexOf('<details class="panel secondary aid-media"'));
});

test('expanded library includes 12 sourced guide drafts and 40 clearly labeled medicine records',()=>{const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");const refs=vm.runInNewContext(js.slice(js.indexOf("const AID_REFERENCE="),js.indexOf("function aidReference"))+"AID_REFERENCE");for(const id of ["severe-hypoglycaemia","neck-compression","nonblanching-rash","infant-dehydration","shingles-eye","uveitis-warning","hand-foot-mouth","chickenpox-risk","cellulitis","breast-abscess","pneumonia-warning","ear-infection-warning"])assert.ok(pages.some(p=>p.id===id)&&refs[id]);const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);for(const id of ["acarbose","glucagon","pregabalin","venlafaxine","trazodone","vortioxetine","moclobemide","lacosamide","brivaracetam","zonisamide","pramipexole","rasagiline","entacapone","rivastigmine","galantamine","sildenafil","tadalafil","sodium-alginate","miconazole","itraconazole","valaciclovir","oseltamivir","rifampicin","isoniazid","co-trimoxazole","salmeterol","formoterol","ipratropium","umeclidinium","brimonidine","dorzolamide","travoprost","bisoprolol-hydrochlorothiazide","hydrochlorothiazide","dabigatran","enoxaparin","fondaparinux","ticagrelor","sacubitril-valsartan","febuxostat"]){ctx.id=id;assert.ok(["individual","external-reference","product-leaflet","product-label"].includes(vm.runInContext("MED_DETAILS[id].sourceKind",ctx)),id);assert.ok(vm.runInContext("MED_DETAILS[id].caution.length===2",ctx));}});

test('backup of the entire guide library round-trips, old schema remains compatible',()=>{
 const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");
 const area={value:""};let message="";
 const state={lang:"ru",light:false,large:true,hicontrast:false,num:"112",saved:pages.map(p=>p.id),recent:[],check:{"home:0":true},keepAwake:false,kitOpen:"home"};
 const ctx=createSliceContext({PAGES:pages,KITS:[{id:"home",items:[1]},{id:"travel",items:[1]}],state,document:{querySelector:()=>area},toastMessage:s=>message=s,t:s=>s,confirm:()=>true,store:{setMany:()=>true},route:()=>{}});
 vm.runInContext(js.slice(js.indexOf("function backupReadingOptions()"),js.indexOf("function quickSuggestions()")),ctx);
 const exported=JSON.parse(vm.runInContext("JSON.stringify(makeBackup())",ctx));
 assert.equal(exported.saved.length,pages.length);assert.equal(exported.keepAwake,false);
 area.value=JSON.stringify(exported);state.saved=[];state.keepAwake=true;state.kitOpen="travel";
 vm.runInContext("importBackup()",ctx);
 assert.equal(message,"backupRestored");assert.equal(state.saved.length,pages.length);assert.equal(state.keepAwake,false);assert.equal(state.kitOpen,"home");
 delete exported.keepAwake;delete exported.kitOpen;area.value=JSON.stringify(exported);state.keepAwake=true;
 vm.runInContext("importBackup()",ctx);assert.equal(message,"backupRestored");assert.equal(state.keepAwake,true);
 exported.keepAwake="false";area.value=JSON.stringify(exported);vm.runInContext("importBackup()",ctx);assert.equal(message,"backupError");assert.equal(state.keepAwake,true);
});

test('reviewed media index matches the manifest, rejects invalid records and refreshes',()=>{
 const PAGES=[{id:"cpr",stepsRu:["r"],stepsEn:["e"]},{id:"stroke",stepsRu:["r"],stepsEn:["e"]}];
 const license="https://creativecommons.org/publicdomain/zero/1.0/";
 const ctx=createSliceContext({PAGES,state:{lang:"ru"},esc:String,MED_LICENSE_URLS:new Set([license])});
 vm.runInContext(js.slice(js.indexOf("const AID_MEDIA_LICENSES"),js.indexOf("const AID_REFERENCE")),ctx);
 const fixture=i=>({topic:i%2?"cpr":"stroke",file:"sample-"+i+".jpg",sha256:"a".repeat(64),author:"Synthetic QA",license:"CC0 1.0",license_url:license,source:"https://commons.wikimedia.org/wiki/File:Sample.jpg",ru:"Тест",en:"Test",clinical_approval:true,visual_review:"approved",rights_review:"approved",review_ref:"TEST ONLY"});
 ctx.records=[null,{...fixture(6000),clinical_approval:false},{...fixture(6001),step_index:0,step_ru:"changed",step_en:"e"},...Array.from({length:5200},(_,i)=>fixture(i)),fixture(0)];
 vm.runInContext("approvedAidMedia=validateAidMedia(records)",ctx);
 assert.equal(vm.runInContext("approvedAidMedia.length",ctx),5000);
 for(const id of ["cpr","stroke"]){ctx.id=id;assert.deepEqual(Array.from(vm.runInContext("topicAidRows({id}).map(a=>a.file)",ctx)),Array.from(vm.runInContext("approvedAidMedia.filter(a=>a.topic===id).map(a=>a.file)",ctx)));}
 ctx.records=[fixture(1)];vm.runInContext("approvedAidMedia=validateAidMedia(records)",ctx);
 assert.equal(vm.runInContext('topicAidRows({id:"cpr"}).length',ctx),1);
 assert.equal(vm.runInContext('topicAidRows({id:"stroke"}).length',ctx),0);
});

test('library status distinguishes photo-only, video-only and full guide coverage',()=>{
 const ctx=createSliceContext({});
 vm.runInContext(js.slice(js.indexOf("function guideMediaCoverage"),js.indexOf("function mediaCoverage")),ctx);
 ctx.pages=[{id:"a",level:"critical"},{id:"b",level:"urgent"},{id:"c",level:"critical"},{id:"d",level:"urgent"}];
 ctx.records=[{topic:"a",file:"one.jpg"},{topic:"a",file:"two.jpg"},{topic:"a",file:"three.mp4"},{topic:"b",file:"four.mp4"},{topic:"d",file:"five.jpg"},{topic:"unknown",file:"six.jpg"}];
 const result=JSON.parse(vm.runInContext("JSON.stringify(guideMediaCoverage(pages,records))",ctx));
 assert.deepEqual(result,{guides:3,critical:1,photoGuides:2,videoGuides:2,both:1,criticalBoth:1,photos:3,videos:2});
 assert.equal(vm.runInContext("guideMediaCoverage(pages,[]).both",ctx),0);
});

test('all 162 bilingual guides and eight primary screens render complete steps and valid topic links',()=>{
 const cut=js.indexOf('window.addEventListener("hashchange",()=>route());');
 assert.ok(cut>0);
 const ctx=createSliceContext({localStorage:{getItem:()=>null,setItem:()=>{}},location:{hash:"#/home"},history:{state:null,replaceState(){}},window:{addEventListener(){}},document:{addEventListener(){},querySelector(){return null},querySelectorAll(){return []},body:{classList:{contains:()=>false}}}});
 vm.runInContext(js.slice(0,cut),ctx);
 const result=JSON.parse(vm.runInContext(`JSON.stringify((()=>{
 const ids=new Set(PAGES.map(p=>p.id));let screens=0,steps=0,unknown=[];
 function scan(html){screens++;if(!html.includes("<h1>"))throw Error("no title");for(const m of html.matchAll(/href="#\\/topic\\/([^"]+)"/g))if(!ids.has(decodeURIComponent(m[1])))unknown.push(m[1]);}
 for(const lang of ["ru","en"]){state.lang=lang;for(const p of PAGES){const html=renderTopic(p);scan(html);const n=(html.match(/class="step"/g)||[]).length;if(n!==(lang==="ru"?p.stepsRu:p.stepsEn).length)throw Error("step mismatch "+p.id);steps+=n;if(p.level==="critical"&&!html.includes('href="tel:112"'))throw Error("missing SOS "+p.id)}
 for(const [hash,render] of [["#/home",renderHome],["#/sos",renderSos],["#/catalog",renderCatalog],["#/kits",renderKits],["#/kits/medicines",renderKits],["#/more",renderMore],["#/more/study",renderMore],["#/favorites",renderFavorites]]){location.hash=hash;scan(render())}}
 return {screens,steps,unknown};
 })())`,ctx));
 assert.deepEqual(result,{screens:340,steps:1008,unknown:[]});
});

test('294 source-only medicine cards use unique MedlinePlus links and omit dosing',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);const result=vm.runInContext('MEDICINES.filter(m=>m.group==="reference").map(m=>({id:m.id,source:MED_DETAILS[m.id].source,kind:MED_DETAILS[m.id].sourceKind,redflag:MED_DETAILS[m.id].redflag,interaction:MED_DETAILS[m.id].interaction}))',ctx);assert.equal(result.length,referenceCount);assert.equal(new Set(result.map(m=>m.source)).size,referenceCount);for(const m of result){assert.match(m.source,/^https:\/\/medlineplus\.gov\/druginfo\/meds\/a\d+\.html$/);assert.equal(m.kind,"external-reference");assert.equal(m.redflag,undefined);assert.equal(m.interaction,undefined)}assert.equal(vm.runInContext('medRows("дезлоратадин")[0].id',ctx),"desloratadine")});

test('review gallery never auto-plays, filters and separates candidates from emergency guide',()=>{
 const a=js.indexOf("let reviewMedia=null"),b=js.indexOf("function notifyEmergencyAwake(",a);
 const ctx=createSliceContext({state:{lang:"ru"},esc:v=>String(v||"").replace(/"/g,"&quot;"),title:v=>"<h1>"+v+"</h1>",document:{addEventListener(){}},fetch:()=>Promise.resolve({ok:false})});
 vm.runInContext(js.slice(a,b),ctx);
 vm.runInContext(js.slice(js.indexOf("function medicineArchiveCounts("),js.indexOf("function renderMedicineGroups(")),ctx);
 ctx.records=[{file:"a".repeat(40)+".jpg",title:"Test image",author:"QA",license:"CC0",labels:[{group:"medicine",ru:"Аптека",en:"Pharmacy"}]},{file:"b".repeat(40)+".mp4",title:"Test video",author:"QA",license:"CC0",labels:[{group:"guide",ru:"Проверка",en:"Review"}]}];
 vm.runInContext("reviewMedia=records",ctx);
 assert.equal(vm.runInContext('reviewRows("аптека","photo","medicine").length',ctx),1);
 assert.equal(vm.runInContext('reviewRows("","video","medicine").length',ctx),0);
 assert.match(vm.runInContext("renderReview()",ctx),/Не проверено врачом/);
 assert.match(vm.runInContext("reviewCards(records)",ctx),/data-review-video=/);
 assert.doesNotMatch(vm.runInContext("reviewCards(records)",ctx),/<video /);
 assert.doesNotMatch(vm.runInContext("reviewCards(records)",ctx),/autoplay/);
 assert.doesNotMatch(js.slice(js.indexOf("function renderTopic("),js.indexOf("function drawNav(")),/reviewMedia|media\/review/);
});

test('expanded gallery keeps a bounded twelve-card window across pages and supports multiword searches',()=>{
 const a=js.indexOf("let reviewMedia=null"),b=js.indexOf("function notifyEmergencyAwake(",a);
 const ctx=createSliceContext({state:{lang:"ru"},esc:v=>String(v||""),document:{addEventListener(){}}});
 vm.runInContext(js.slice(a,b),ctx);
 ctx.records=Array.from({length:826},(_,i)=>({file:i.toString(16).padStart(40,"0")+".jpg",title:"Тест "+i,author:"QA",labels:[{group:"medicine",ru:"Лекарство",en:"Drug"}]}));
 vm.runInContext("reviewMedia=records;reviewOffset=12",ctx);
 const html=vm.runInContext("reviewCards(records)",ctx);
 assert.equal((html.match(/class="panel secondary review-card"/g)||[]).length,12);
 assert.match(html,/<strong>Тест 12<\/strong>/);assert.doesNotMatch(html,/<strong>Тест 0<\/strong>/);
 assert.equal(vm.runInContext('reviewRows("лекарство QA","photo","medicine").length',ctx),826);
});

test('guide photo is visible without opening a disclosure, missing media is explicitly distinguished',()=>{
 const ctx=createSliceContext({PAGES:[{id:"cpr",stepsRu:["RU"],stepsEn:["EN"]}],MED_LICENSE_URLS:new Set(["https://creativecommons.org/licenses/by-sa/4.0/"]),state:{lang:"ru"},esc:String});
 vm.runInContext(js.slice(js.indexOf("const AID_MEDIA_LICENSES"),js.indexOf("const AID_REFERENCE")),ctx);
 const row={topic:"cpr",file:"sample.jpg",sha256:"a".repeat(64),author:"QA fixture",license:"CC BY-SA 4.0",license_url:"https://creativecommons.org/licenses/by-sa/4.0/",source:"https://commons.wikimedia.org/wiki/File:Fixture.jpg",ru:"Фото",en:"Photo",clinical_approval:true,visual_review:"approved",rights_review:"approved",review_ref:"synthetic test only"};
 ctx.rows=[row,{...row,file:"extra.jpg"},{...row,file:"unreviewed.jpg",clinical_approval:false}];
 assert.equal(vm.runInContext("renderTopicMedia(PAGES[0])",ctx),"");
 assert.match(vm.runInContext('aidManifestState="missing";renderTopicMedia(PAGES[0])',ctx),/недоступен/);
 assert.match(vm.runInContext('aidManifestState="ready";renderTopicMedia(PAGES[0])',ctx),/пока не добавлены/);
 const html=vm.runInContext("approvedAidMedia=validateAidMedia(rows);renderTopicMedia(PAGES[0])",ctx);
 assert.ok(html.indexOf("sample.jpg")>=0&&html.indexOf("sample.jpg")<html.indexOf('<details class="panel secondary aid-media"'));
 assert.match(html,/extra\.jpg/);assert.doesNotMatch(html,/unreviewed\.jpg/);
});
test('QA review filters exact instruction ids without exposing candidates in guide',()=>{
 const a=js.indexOf("let reviewMedia=null"),b=js.indexOf("function notifyEmergencyAwake(",a);
 const ctx=createSliceContext({state:{lang:"ru"},esc:String,PAGES:[{id:"cpr",ru:"СЛР"},{id:"child-cpr",ru:"СЛР ребёнка"},{id:"stroke",ru:"Инсульт"}]});
 vm.runInContext(js.slice(a,b),ctx);
 vm.runInContext(js.slice(js.indexOf("function medicineArchiveCounts("),js.indexOf("function renderMedicineGroups(")),ctx);
 ctx.rows=[{file:"a.jpg",labels:[{id:"guide:cpr",group:"guide"}]},{file:"b.jpg",labels:[{id:"guide:child-cpr",group:"guide"}]}];
 assert.equal(vm.runInContext('reviewMedia=rows;reviewRows("","","guide","guide:cpr").length',ctx),1);
 assert.equal(vm.runInContext('reviewRows("","","guide","guide:stroke").length',ctx),0);
 assert.match(vm.runInContext("reviewTopicOptions()",ctx),/Инсульт · нет материалов/);
});

 test('review results expose separate photo and video counts and a clear empty state',()=>{const ctx=createSliceContext({state:{lang:"ru"},reviewOffset:0,esc:String});vm.runInContext(js.slice(js.indexOf("function reviewCards(rows)"),js.indexOf("function updateReviewGallery(reset=true)")),ctx);assert.match(vm.runInContext('reviewResultCount([{file:"x.jpg"},{file:"y.mp4"}])',ctx),/1 фото · 1 видео/);assert.match(vm.runInContext('reviewCards([])',ctx),/Материалов по этим фильтрам нет/);});

test('elapsed timers use elapsed time, stop, reset and reject unsupported topics',()=>{
 const ctx=createSliceContext({});vm.runInContext(js.slice(js.indexOf("const FOCUS_TOPICS="),js.indexOf("function renderTopic(p){")),ctx);
 assert.equal(vm.runInContext('changeElapsed("burn","toggle",1000);elapsedLabel(elapsedMilliseconds(elapsedSessions.get("burn"),62500))',ctx),"01:01");
 assert.equal(vm.runInContext('changeElapsed("burn","toggle",62500);elapsedLabel(elapsedMilliseconds(elapsedSessions.get("burn"),99000))',ctx),"01:01");
 assert.equal(vm.runInContext('changeElapsed("burn","reset",99000);elapsedLabel(elapsedMilliseconds(elapsedSessions.get("burn"),100000))',ctx),"00:00");
 assert.equal(vm.runInContext('changeElapsed("unknown","toggle",10);elapsedSessions.has("unknown")',ctx),false);
});

test('focused mode is available for critical and urgent guides including burns',()=>{const ctx=createSliceContext({});vm.runInContext(js.slice(js.indexOf("const FOCUS_TOPICS="),js.indexOf("function renderTopic(p){")),ctx);assert.equal(vm.runInContext('canFocusGuide({level:"urgent"})&&canFocusGuide({level:"critical"})&&!canFocusGuide({level:"routine"})',ctx),true)});
test('local supply validation rejects invalid dates, duplicate ids and invalid quantities',()=>{const ctx=createSliceContext({store:{get:()=>[]}});vm.runInContext(js.slice(js.indexOf("function localDay("),js.indexOf("function renderKits(){")),ctx);assert.equal(vm.runInContext('validSupplyDate("2028-02-29")&&!validSupplyDate("2027-02-29")&&!validSupplyDate("2027-02-30")',ctx),true);assert.equal(vm.runInContext('cleanSupplies([{id:"x",name:"test",qty:1,expiry:""},{id:"x",name:"duplicate",qty:1,expiry:""},{id:"y",name:"invalid",qty:-1,expiry:""}]).length',ctx),1);assert.equal(vm.runInContext('supplyStatus("2026-11-29","2026-11-29")',ctx),"today");assert.equal(vm.runInContext('supplyStatus("2026-12-29","2026-11-29")',ctx),"soon");assert.equal(vm.runInContext('supplyStatus("2026-12-30","2026-11-29")',ctx),"later")});

test('supply backup rejects malformed or duplicate entries without silently dropping items',()=>{const ctx=createSliceContext({store:{get:()=>[]}});vm.runInContext(js.slice(js.indexOf("function localDay("),js.indexOf("function renderKits(){")),ctx);assert.equal(vm.runInContext('parseSupplyBackup(supplyBackup([{id:"x",name:"Bandage",qty:2,expiry:"2027-01-01"}]))[0].qty',ctx),2);assert.throws(()=>vm.runInContext('parseSupplyBackup(JSON.stringify({format:"puls-supplies",schema:1,items:[{id:"x",name:"a",qty:1,expiry:""},{id:"x",name:"b",qty:1,expiry:""}]}))',ctx),/invalid entries/);assert.equal(vm.runInContext('supplySummary([{qty:0,expiry:"2026-11-29"},{qty:1,expiry:"2026-12-01"}],"2026-11-29").expired',ctx),1)});
test('study checklist accepts only known topics and cannot claim medical certification',()=>{const ctx=createSliceContext({store:{get:()=>[]}});vm.runInContext(js.slice(js.indexOf("const STUDY_IDS="),js.indexOf("function renderMore(){")),ctx);assert.equal(vm.runInContext('cleanStudyProgress(["cpr","cpr","unknown"]).length',ctx),1);const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");ctx.pages=pages;assert.equal(vm.runInContext('STUDY_IDS.every(id=>pages.some(p=>p.id===id))',ctx),true)});

test('review photo uses local preview only when present and retains full image control',()=>{const ctx=createSliceContext({state:{lang:"ru"},reviewOffset:0,reviewPreviewFiles:new Set(["a".repeat(40)+".jpg"]),esc:String});vm.runInContext(js.slice(js.indexOf("function reviewCards(rows)"),js.indexOf("function updateReviewGallery(reset=true)")),ctx);ctx.rows=[{file:"a".repeat(40)+".jpg",title:"QA"}];const output=vm.runInContext("reviewCards(rows)",ctx);assert.match(output,/media\/review-previews\//);assert.match(output,/data-review-original=/);ctx.reviewPreviewFiles.clear();assert.match(vm.runInContext("reviewCards(rows)",ctx),/src="media\/review\//)});

test('gallery filter snapshot retains selected format, group, query and page',()=>{
 const elements={"#review-q":{value:"CPR"},"#review-kind":{value:"photo"},"#review-group":{value:"guide"},"#review-topic":{value:"guide:cpr"}};
 const ctx=createSliceContext({$:id=>elements[id],reviewOffset:24,updateReviewGallery:()=>{}});
 vm.runInContext(js.slice(js.indexOf("function reviewFilterSnapshot()"),js.indexOf("function updateReviewGallery(reset=true)")),ctx);
 const snapshot=vm.runInContext("reviewFilterSnapshot()",ctx);assert.equal(snapshot.offset,24);assert.equal(snapshot.topic,"guide:cpr");elements["#review-q"].value="";ctx.snapshot=snapshot;
 vm.runInContext("restoreReviewFilters(snapshot)",ctx);assert.equal(elements["#review-q"].value,"CPR");assert.equal(ctx.reviewOffset,24);
});

test('reading settings and source-compared guide explanations preserve original step arrays',()=>{const ctx=createSliceContext({state:{lang:"ru",readingScale:175,readingSpacing:true},esc:String});vm.runInContext(js.slice(js.indexOf("const GUIDE_EXPLANATIONS="),js.indexOf("function renderTopic(p){")),ctx);assert.match(vm.runInContext("renderReadingTools()",ctx),/175%/);assert.match(vm.runInContext('renderGuideExplanation({id:"stroke"})',ctx),/транзиторная/);assert.equal(vm.runInContext('renderGuideExplanation({id:"unknown"})',ctx),"");assert.equal(vm.runInContext('Object.values(GUIDE_EXPLANATIONS).every(r=>r.ru.length===r.en.length&&r.source.startsWith("https://"))',ctx),true)});


test('reading depth covers twelve existing guides, with bilingual explanations and 200 percent control',()=>{const ctx=createSliceContext({state:{lang:"ru",readingScale:200,readingSpacing:true},esc:String});vm.runInContext(js.slice(js.indexOf("const GUIDE_EXPLANATIONS="),js.indexOf("function renderTopic(p){")),ctx);assert.match(vm.runInContext("renderReadingTools()",ctx),/200%/);assert.equal(vm.runInContext("Object.keys(GUIDE_EXPLANATIONS).length",ctx),48);for(const id of ["choking","seizure","poison","asthma","lowbloodsugar","drowning","opioid-overdose"]){ctx.id=id;assert.match(vm.runInContext("renderGuideExplanation({id})",ctx),/guide-explanation/);assert.equal(vm.runInContext("GUIDE_EXPLANATIONS[id].ru.length===GUIDE_EXPLANATIONS[id].en.length",ctx),true)}});

test('media review descriptions link only known text guides and remain clearly provisional',()=>{
 const ctx=createSliceContext({state:{lang:"ru"},reviewOffset:0,reviewPreviewFiles:new Set(),PAGES:[{id:"cpr"}],esc:v=>String(v).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;")});
 vm.runInContext(js.slice(js.indexOf("function reviewCards(rows)"),js.indexOf("function updateReviewGallery(reset=true)")),ctx);
 ctx.rows=[{file:"a".repeat(40)+".jpg",title:"QA",labels:[{id:"guide:cpr",ru:"СЛР",en:"CPR"},{id:"guide:unknown",ru:"Неизвестно",en:"Unknown"},{id:"medicine:test",ru:"Препарат",en:"Drug"}]}];
 const ru=vm.runInContext("reviewCards(rows)",ctx);assert.match(ru,/Кандидат на проверку/);assert.match(ru,/href="#\/topic\/cpr"/);assert.doesNotMatch(ru,/href="#\/topic\/unknown"/);assert.match(ru,/предварительная/);
 const en=vm.runInContext('state.lang="en";reviewCards(rows)',ctx);assert.match(en,/Review candidate/);assert.match(en,/read guide text/);
});
test('approved image caption can show exact bound step text without changing instructions',()=>{
 const ctx=createSliceContext({state:{lang:"ru"},esc:String});
 vm.runInContext(js.slice(js.indexOf("function renderAidFigure(a)"),js.indexOf("let indexedAidMedia")),ctx);
 ctx.a={file:"a.jpg",ru:"Подпись",en:"Caption",step_index:2,step_ru:"Проверенный текст шага",step_en:"Reviewed step text",author:"QA",license:"QA",source:"https://example.invalid",license_url:"https://example.invalid"};
 assert.match(vm.runInContext("renderAidFigure(a)",ctx),/Текст шага 3/);assert.match(vm.runInContext('state.lang="en";renderAidFigure(a)',ctx),/Reviewed step text/);assert.doesNotMatch(vm.runInContext("delete a.step_index;renderAidFigure(a)",ctx),/media-step-context/);
});

test('six new guide supplements are bilingual, tied to existing topics and source-compared',()=>{
 const ctx=createSliceContext({state:{lang:"ru"},esc:String});
 vm.runInContext(js.slice(js.indexOf("const GUIDE_EXPLANATIONS="),js.indexOf("function renderTopic(p){")),ctx);
 for(const id of ["nosebleed","faint","heat-exhaustion","heatstroke","cold","tick"]){
  ctx.id=id;assert.equal(vm.runInContext("GUIDE_EXPLANATIONS[id].ru.length===GUIDE_EXPLANATIONS[id].en.length",ctx),true);
  assert.match(vm.runInContext("renderGuideExplanation({id})",ctx),/независимая медицинская экспертиза ещё не проведена/);
  assert.match(vm.runInContext("GUIDE_EXPLANATIONS[id].source",ctx),/^https:\/\/(www\.nhs\.uk|www\.cdc\.gov)\//);
 }
});

test('trauma guide supplements preserve bilingual source and caution labels',()=>{
 const ctx=createSliceContext({state:{lang:"ru"},esc:String});
 vm.runInContext(js.slice(js.indexOf("const GUIDE_EXPLANATIONS="),js.indexOf("function renderTopic(p){")),ctx);
 for(const id of ["aed","wound","headinjury","animalbite","human-bite","frostbite"]){
  ctx.id=id;assert.equal(vm.runInContext("GUIDE_EXPLANATIONS[id].ru.length===GUIDE_EXPLANATIONS[id].en.length",ctx),true);
  assert.match(vm.runInContext("renderGuideExplanation({id})",ctx),/независимая медицинская экспертиза ещё не проведена/);
  assert.match(vm.runInContext("GUIDE_EXPLANATIONS[id].source",ctx),/^https:\/\/(www\.nhs\.uk|www\.resus\.org\.uk)\//);
 }
});

test('bulk guide supplements cover 24 existing topics with bilingual text and NHS links',()=>{
 const ctx=createSliceContext({state:{lang:"ru"},esc:String});
 vm.runInContext(js.slice(js.indexOf("const GUIDE_EXPLANATIONS="),js.indexOf("function renderTopic(p){")),ctx);
 const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const KITS="))+"PAGES");
 ctx.ids=["sprain","wrist-fracture","fracture","dehydration","infant-dehydration","diarrhea","vomit","sepsis","dvt","pulmonary-embolism","croup","bronchiolitis","pneumonia-warning","hand-foot-mouth","sunburn","appendicitis","kidney-stone","dental-abscess","cellulitis","kidney-infection","retinal-warning","vision-loss","ectopic","pregnancy-warning"];
 assert.equal(ctx.ids.length,24);assert.ok(ctx.ids.every(id=>pages.some(p=>p.id===id)));
 assert.equal(vm.runInContext('ids.every(id=>GUIDE_EXPLANATIONS[id].ru.length===2&&GUIDE_EXPLANATIONS[id].en.length===2&&GUIDE_EXPLANATIONS[id].source.startsWith("https://www.nhs.uk/"))',ctx),true);
 assert.equal(vm.runInContext('ids.every(id=>renderGuideExplanation({id}).includes("независимая медицинская экспертиза ещё не проведена"))',ctx),true);
 ctx.state.lang="en";assert.equal(vm.runInContext('ids.every(id=>renderGuideExplanation({id}).includes("not independently clinically reviewed"))',ctx),true);
});

test('exact guide examples appear only beside their bound steps',()=>{
 const ctx=createSliceContext({PAGES:[{id:"unconscious"}],MED_LICENSE_URLS:new Set(),state:{lang:"ru"},esc:String,reviewMedia:[]});
 vm.runInContext(js.slice(js.indexOf("const AID_MEDIA_LICENSES"),js.indexOf("const AID_REFERENCE")),ctx);
 const pins=vm.runInContext("GUIDE_STEP_EXAMPLES",ctx);
 assert.equal(pins.length,16);
 for(const pin of pins){
  ctx.pin=pin;
  vm.runInContext('PAGES[0]={id:pin.topic,stepsRu:[],stepsEn:[]};PAGES[0].stepsRu[pin.step_index]=pin.step_ru;PAGES[0].stepsEn[pin.step_index]=pin.step_en;reviewMedia=[]',ctx);
  assert.equal(vm.runInContext('renderGuideStepExamples(PAGES[0],pin.step_index)',ctx),"");
  vm.runInContext('reviewMedia=[{...pin,clinical_approval:false,rights_review:"pending",visual_review:"pending"}]',ctx);
  const out=vm.runInContext('renderGuideStepExamples(PAGES[0],pin.step_index)',ctx);
  assert.match(out,/guide-step-example/);assert.ok(out.includes(pin.file));
  assert.equal(vm.runInContext('renderGuideStepExamples(PAGES[0],99)',ctx),"");
  vm.runInContext('reviewMedia[0].sha256="wrong"',ctx);
  assert.equal(vm.runInContext('renderGuideStepExamples(PAGES[0],pin.step_index)',ctx),"");
  vm.runInContext('reviewMedia[0].sha256=pin.sha256;PAGES[0].stepsRu[pin.step_index]+=" changed"',ctx);
  assert.equal(vm.runInContext('renderGuideStepExamples(PAGES[0],pin.step_index)',ctx),"");
 }
});
test('guide media is after the complete step list and first video is not in collapsed extras',()=>{
 const body=js.slice(js.indexOf("function renderTopic(p)"),js.indexOf("function drawNav("));
 assert.ok(body.indexOf('class="step-list"')<body.indexOf('id="topic-media"'));
 const ctx=createSliceContext({PAGES:[{id:"unconscious"}],MED_LICENSE_URLS:new Set(["https://creativecommons.org/licenses/by-sa/4.0/"]),state:{lang:"ru"},esc:String});
 vm.runInContext(js.slice(js.indexOf("const AID_MEDIA_LICENSES"),js.indexOf("const AID_REFERENCE")),ctx);
 ctx.rows=[{file:"photo.jpg"},{file:"video.mp4"},{file:"extra.jpg"}];
 const out=vm.runInContext('renderVisibleAidRows(rows.map(r=>({...r,author:"QA",license:"QA",ru:"QA",en:"QA",source:"https://example.invalid",license_url:"https://example.invalid"})))',ctx);
 assert.ok(out.indexOf("photo.jpg")<out.indexOf("video.mp4")&&out.indexOf("video.mp4")<out.indexOf('<details class="panel secondary aid-media"'));
});

test('clean guide keeps only numbered steps and safety alerts ahead of media; optional controls follow',()=>{
 const body=js.slice(js.indexOf("function renderTopic(p){"),js.indexOf("function drawNav("));
 assert.doesNotMatch(body,/renderStepCue\(|renderGuideVisual\(|loadReviewMedia\(/);
 assert.ok(body.indexOf('class="step-list"')<body.indexOf('id="topic-media"'));
 assert.ok(body.indexOf('id="topic-media"')<body.indexOf('class="guide-options"'));
 assert.ok(body.indexOf('class="avoid"')<body.indexOf('id="topic-media"'));
 const ctx=createSliceContext({state:{lang:"ru"}});
 vm.runInContext(js.slice(js.indexOf("function renderBleedingRecognition("),js.indexOf("function renderTopic(p){")),ctx);
 assert.equal(vm.runInContext('renderBleedingRecognition({id:"burn"})',ctx),"");
 const blood=vm.runInContext('renderBleedingRecognition({id:"bleeding"})',ctx);
 assert.match(blood,/Артериальное/);assert.match(blood,/Венозное/);assert.match(blood,/ОПАСНО/);assert.match(blood,/Не трать время на определение сосуда по цвету крови/);
});

test('human factors emphasis preserves exact original phrases in both languages',()=>{
 const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");
 const ctx=createSliceContext({state:{lang:"ru"},esc:String});
 vm.runInContext(js.slice(js.indexOf("const GUIDE_ACTION_EMPHASIS="),js.indexOf("function renderBleedingRecognition(")),ctx);
 const entries=vm.runInContext("GUIDE_ACTION_EMPHASIS",ctx);
 assert.equal(Object.keys(entries).length,16);
 for(const [id,rows] of Object.entries(entries)){
  const p=pages.find(x=>x.id===id);ctx.p=p;
  for(const [i,r,e] of rows){ctx.i=i;
   for(const [lang,part,step] of [["ru",r,p.stepsRu[i]],["en",e,p.stepsEn[i]]]){
    ctx.state.lang=lang;ctx.step=step;
    const out=vm.runInContext("renderActionText(p,i,step)",ctx);
    assert.ok(out.includes(part));assert.equal(out.replace(/<[^>]*>/g,""),step);assert.equal((out.match(/<strong/g)||[]).length,1);
   }
  }
 }
 ctx.p={id:"unknown"};ctx.step="Routine text";ctx.i=0;assert.equal(vm.runInContext("renderActionText(p,i,step)",ctx),"Routine text");
});
test('recall practice remains separate from emergency pages with complete answers for 16 guides',()=>{
 const cut=js.indexOf('window.addEventListener("hashchange",()=>route());');
 const ctx=createSliceContext({localStorage:{getItem:()=>null,setItem:()=>{}},location:{hash:"#/more/study"},history:{state:null,replaceState(){}},window:{addEventListener(){}},document:{addEventListener(){},querySelector(){return null},querySelectorAll(){return []},body:{classList:{contains:()=>false}}}});
 vm.runInContext(js.slice(0,cut),ctx);
 for(const lang of ["ru","en"]){
  ctx.lang=lang;vm.runInContext("state.lang=lang",ctx);
  const html=vm.runInContext("renderRecall()",ctx);assert.equal((html.match(/class="recall-item"/g)||[]).length,16);assert.equal((html.match(/class="recall-answer"/g)||[]).length,16);assert.doesNotMatch(html,/<details class="recall-answer" open/);
  const result=vm.runInContext('RECALL_IDS.every(id=>{const p=PAGES.find(x=>x.id===id);return !!p&&(state.lang==="ru"?p.stepsRu:p.stepsEn).every((step,i)=>renderRecall().includes(renderActionText(p,i,step)))})',ctx);assert.equal(result,true);
  assert.doesNotMatch(vm.runInContext('renderTopic(PAGES.find(p=>p.id==="cpr"))',ctx),/recall-item/);
 }
 assert.deepEqual(Array.from(vm.runInContext("SOS_ORDER.slice(0,2)",ctx)),["cpr","unconscious"]);
});

test('adaptive memory scheduling uses exact guide revisions, validates local rows and prioritizes due reviews',()=>{
 const ctx=createSliceContext({PAGES:[{id:"a",stepsRu:["а"],stepsEn:["a"],avoidRu:"нет",avoidEn:"no",level:"critical"},{id:"b",stepsRu:["б"],stepsEn:["b"],avoidRu:"нет",avoidEn:"no"}],RECALL_IDS:["a","b"],store:{get:()=>({})}});
 vm.runInContext(js.slice(js.indexOf("const MEMORY_DAY="),js.indexOf("function renderMemoryCard(){")),ctx);
 assert.equal(vm.runInContext('memoryQueue(1000)[0].id',ctx),"a");
 assert.equal(vm.runInContext('memoryNext(PAGES[0],"again",1000).due',ctx),601000);
 assert.equal(vm.runInContext('memoryNext(PAGES[0],"partial",1000).due',ctx),86401000);
 assert.equal(vm.runInContext('memoryNext(PAGES[0],"remembered",1000).stage',ctx),1);
 assert.equal(vm.runInContext('memoryRows.a=memoryNext(PAGES[0],"remembered",1000);memoryQueue(1001)[0].id',ctx),"b");
 assert.equal(vm.runInContext('memoryNext(PAGES[0],"remembered",1000).due',ctx),259201000);
 assert.equal(vm.runInContext('memoryQueue(86401000)[0].id',ctx),"a");
 assert.equal(vm.runInContext('Object.keys(cleanMemory({a:{revision:"wrong",stage:1,due:123}},1000)).length',ctx),0);
 assert.equal(vm.runInContext('Object.keys(cleanMemory({a:{revision:memoryRevision(PAGES[0]),stage:99,due:123}},1000)).length',ctx),0);
 assert.equal(vm.runInContext('Object.keys(cleanMemory({a:{revision:memoryRevision(PAGES[0]),stage:1,due:1000+32*MEMORY_DAY}},1000)).length',ctx),0);
 assert.equal(vm.runInContext('PAGES[0].stepsRu=["changed"];Object.keys(cleanMemory(memoryRows,1000)).length',ctx),0);
});

test('memory categories partition progress and free practice does not change the scheduled queue',()=>{
 const ctx=createSliceContext({PAGES:[{id:"a",category:"children",level:"critical",stepsRu:["а"],stepsEn:["a"],avoidRu:"нет",avoidEn:"no"},{id:"b",category:"injuries",level:"urgent",stepsRu:["б"],stepsEn:["b"],avoidRu:"нет",avoidEn:"no"}],RECALL_IDS:["a","b"],store:{get:()=>({})}});
 vm.runInContext(js.slice(js.indexOf("const MEMORY_DAY="),js.indexOf("function renderMemoryCard(){")),ctx);
 assert.equal(vm.runInContext('memoryStats(1000).fresh',ctx),2);
 assert.equal(vm.runInContext('memorySetScope("children");memoryQueue(1000).length',ctx),1);
 assert.equal(vm.runInContext('memoryPracticeTopic("b");memoryPick().id',ctx),"b");
 assert.equal(vm.runInContext('memoryQueue(1000)[0].id',ctx),"a");
 assert.equal(vm.runInContext('Object.keys(memoryRows).length',ctx),0);
 assert.equal(vm.runInContext('memorySetScope("invalid")',ctx),false);
 assert.equal(vm.runInContext('memorySetScope("all");memoryPractice',ctx),"");
 assert.equal(vm.runInContext('memoryRows.a=memoryNext(PAGES[0],"remembered",1000);memoryStats(1001).waiting',ctx),1);
 assert.equal(vm.runInContext('memoryStats(86401000).due',ctx),1);
});

test('sequence exercise uses distinct exact guide steps and a nontrivial permutation',()=>{
 const ctx=createSliceContext({PAGES:[],RECALL_IDS:[],store:{get:()=>({})}});
 vm.runInContext(js.slice(js.indexOf("const MEMORY_DAY="),js.indexOf("function renderMemoryCard(){")),ctx);
 ctx.p={id:"test",stepsRu:["один","два","три"],stepsEn:["one","two","three"]};
 assert.equal(vm.runInContext('memoryOrderEligible(p)',ctx),true);
 assert.equal(vm.runInContext('memoryOrderEligible({stepsRu:["a","a"],stepsEn:["a","b"]})',ctx),false);
 assert.equal(vm.runInContext('memoryOrderEligible({stepsRu:["a","b"],stepsEn:["a"]})',ctx),false);
 assert.equal(vm.runInContext('memoryShuffle(3,()=>0.999).join(",")',ctx),"1,2,0");
 assert.equal(vm.runInContext('memoryShuffle(5,()=>0).slice().sort((a,b)=>a-b).join(",")',ctx),"0,1,2,3,4");
 assert.equal(vm.runInContext('memoryOrderResult([0,2,1],3)',ctx),1);
 assert.equal(vm.runInContext('memoryOrderResult([0,1,2],3)',ctx),3);
 assert.equal(vm.runInContext('memoryOrderResult([0,0,2],3)',ctx),null);
 assert.equal(vm.runInContext('memoryOrderResult([0,1],3)',ctx),null);
});

test('sequence feedback maps reference steps to chosen positions and rejects malformed answers',()=>{
 const ctx=createSliceContext({PAGES:[],RECALL_IDS:[],store:{get:()=>({})}});
 vm.runInContext(js.slice(js.indexOf("const MEMORY_DAY="),js.indexOf("function renderMemoryCard(){")),ctx);
 assert.equal(vm.runInContext('JSON.stringify(memoryOrderFeedback([1,0,2],3))',ctx),'[{"expected":0,"chosen":1,"matches":false},{"expected":1,"chosen":0,"matches":false},{"expected":2,"chosen":2,"matches":true}]');
 assert.equal(vm.runInContext('memoryOrderFeedback([0,1,2],3).every(x=>x.matches)',ctx),true);
 assert.equal(vm.runInContext('memoryOrderFeedback([0,0,2],3)',ctx),null);
 assert.equal(vm.runInContext('memoryOrderFeedback([0,1],3)',ctx),null);
});
test('memory topic lookup handles normalized titles and empty results',()=>{
 const ctx=createSliceContext({PAGES:[{id:"a",ru:"Ожог",en:"Burn",stepsRu:["а"],stepsEn:["a"],avoidRu:"нет",avoidEn:"no"},{id:"b",ru:"Ребёнок",en:"Child",stepsRu:["б"],stepsEn:["b"],avoidRu:"нет",avoidEn:"no"}],RECALL_IDS:[],store:{get:()=>({})}});
 vm.runInContext(js.slice(js.indexOf("const MEMORY_DAY="),js.indexOf("function renderMemoryCard(){")),ctx);
 assert.equal(vm.runInContext('memoryFindTopics("ребенок","ru")[0].id',ctx),"b");
 assert.equal(vm.runInContext('memoryFindTopics(" BURN ","en")[0].id',ctx),"a");
 assert.equal(vm.runInContext('memoryFindTopics("burn","ru").length',ctx),0);
 assert.equal(vm.runInContext('memoryFindTopics("","ru").length',ctx),2);
 assert.equal(vm.runInContext('memoryFindTopics("missing","en").length',ctx),0);
});

test('direct study link accepts only exact known topic ids',()=>{
 const ctx=createSliceContext({PAGES:[{id:"cpr",stepsRu:["а"],stepsEn:["a"],avoidRu:"нет",avoidEn:"no"}],RECALL_IDS:["cpr"],store:{get:()=>({})}});
 vm.runInContext(js.slice(js.indexOf("const MEMORY_DAY="),js.indexOf("function renderMemoryCard(){")),ctx);
 assert.equal(vm.runInContext('memoryRouteTopic("#/more/study/cpr")',ctx),"cpr");
 assert.equal(vm.runInContext('memoryRouteTopic("#/more/study/%63pr")',ctx),"cpr");
 for(const bad of ["#/more/study/unknown","#/more/study/cpr/extra","#/more/study/%","#/topic/cpr","#/more/study"]){ctx.bad=bad;assert.equal(vm.runInContext("memoryRouteTopic(bad)",ctx),"")}
 assert.equal(vm.runInContext('memoryIsStudyRoute("#/more/study")',ctx),true);
 assert.equal(vm.runInContext('memoryIsStudyRoute("#/more/study/cpr")',ctx),true);
 assert.equal(vm.runInContext('memoryIsStudyRoute("#/more/study/unknown")',ctx),false);
});
test('study media status distinguishes loading, absent manifest and no reviewed assets',()=>{
 const ctx=createSliceContext({PAGES:[],RECALL_IDS:[],store:{get:()=>({})},state:{lang:"ru"}});
 vm.runInContext(js.slice(js.indexOf("const MEMORY_DAY="),js.indexOf("function renderMemoryCard(){")),ctx);
 assert.match(vm.runInContext('memoryMediaSummary([],"loading")',ctx),/Загрузка/);
 assert.match(vm.runInContext('memoryMediaSummary([],"missing")',ctx),/недоступен/);
 assert.match(vm.runInContext('memoryMediaSummary([],"ready")',ctx),/не добавлены/);
 assert.match(vm.runInContext('memoryMediaSummary([{file:"a.jpg"},{file:"b.mp4"},{file:"c.jpg"}],"ready")',ctx),/Фото: 2.*Видео: 1/);
 ctx.state.lang="en";assert.match(vm.runInContext('memoryMediaSummary([{file:"b.mp4"}],"ready")',ctx),/Photos: 0.*Videos: 1/);
});

test('bounded study sessions count saved self-ratings and stop at the target',()=>{
 const ctx=createSliceContext({PAGES:[],RECALL_IDS:[],store:{get:()=>({})}});
 vm.runInContext(js.slice(js.indexOf("const MEMORY_DAY="),js.indexOf("function renderMemoryCard(){")),ctx);
 assert.equal(vm.runInContext('memoryStartSession(3)',ctx),false);
 assert.equal(vm.runInContext('memoryStartSession(5)',ctx),true);
 assert.equal(vm.runInContext('memoryRecordSession("invalid")',ctx),false);
 assert.equal(vm.runInContext('memoryRecordSession("again");memoryRecordSession("partial");memoryRecordSession("remembered");memoryRecordSession("remembered");memorySessionDone()',ctx),false);
 assert.equal(vm.runInContext('memoryRecordSession("again");memorySessionDone()',ctx),true);
 assert.equal(vm.runInContext('memoryRecordSession("remembered")',ctx),false);
 assert.equal(vm.runInContext('JSON.stringify(memorySession)',ctx),'{"target":5,"again":2,"partial":1,"remembered":2}');
 assert.equal(vm.runInContext('memorySetScope("children");memorySession',ctx),null);
});
test('weak-topic filter includes only previously self-rated topics at stage zero',()=>{
 const ctx=createSliceContext({PAGES:["a","b","c"].map(id=>({id,stepsRu:["а"],stepsEn:["a"],avoidRu:"нет",avoidEn:"no",category:"children"})),RECALL_IDS:[],store:{get:()=>({})}});
 vm.runInContext(js.slice(js.indexOf("const MEMORY_DAY="),js.indexOf("function renderMemoryCard(){")),ctx);
 assert.equal(vm.runInContext('memorySetScope("weak");memoryQueue(1000).length',ctx),0);
 assert.equal(vm.runInContext('memoryRows.a=memoryNext(PAGES[0],"again",1000);memoryRows.b=memoryNext(PAGES[1],"remembered",1000);memoryStats(1000).total',ctx),1);
 assert.equal(vm.runInContext('memoryQueue(601000).map(p=>p.id).join(",")',ctx),"a");
});

test('study backup round trip, conservative merge, stale revisions and corrupt input',()=>{
 const ctx=createSliceContext({PAGES:["a","b","c"].map(id=>({id,stepsRu:["а"],stepsEn:["a"],avoidRu:"нет",avoidEn:"no"})),RECALL_IDS:[],store:{get:()=>({})}});
 vm.runInContext(js.slice(js.indexOf("const MEMORY_DAY="),js.indexOf("function renderMemoryCard(){")),ctx);
 assert.equal(vm.runInContext('memoryRows.a=memoryNext(PAGES[0],"remembered",1000);memoryRows.b=memoryNext(PAGES[1],"partial",1000);Object.keys(parseMemoryBackup(memoryBackup(memoryRows,1000),1000)).length',ctx),2);
 assert.equal(vm.runInContext('memoryRows.c=memoryNext(PAGES[2],"again",1000);const imported={a:{revision:memoryRevision(PAGES[0]),stage:0,due:2000}};const combined=mergeMemoryBackup(memoryRows,imported,1000);combined.a.stage===0&&combined.a.due===2000&&!!combined.b&&!!combined.c',ctx),true);
 assert.equal(vm.runInContext('JSON.stringify(mergeMemoryBackup(combined,imported,1000))===JSON.stringify(combined)',ctx),true);
 for(const bad of ['','{','{"format":"puls-study","schema":2,"rows":{}}','{"format":"puls-study","schema":1,"rows":[]}','{"format":"puls-study","schema":1,"rows":{"unknown":{"revision":"x","stage":0,"due":1}}}']){ctx.bad=bad;assert.throws(()=>vm.runInContext('parseMemoryBackup(bad,1000)',ctx))}
 assert.throws(()=>vm.runInContext('parseMemoryBackup(JSON.stringify({format:"puls-study",schema:1,rows:{a:{revision:"old",stage:0,due:1000}}}),1000)',ctx));
 assert.throws(()=>vm.runInContext('parseMemoryBackup(JSON.stringify({format:"puls-study",schema:1,rows:{a:{revision:memoryRevision(PAGES[0]),stage:6,due:1000}}}),1000)',ctx));
 assert.throws(()=>vm.runInContext('parseMemoryBackup(JSON.stringify({format:"puls-study",schema:1,rows:{a:{revision:memoryRevision(PAGES[0]),stage:0,due:1000+32*MEMORY_DAY}}}),1000)',ctx));
});

test('catalog media filter preserves default results, order, and exact media types',()=>{
 const ctx=createSliceContext({topicAidRows:p=>p.media||[],aidManifestState:"ready"});
 vm.runInContext(js.slice(js.indexOf("const CATALOG_MEDIA_FILTERS="),js.indexOf("function catalogMediaCard(")),ctx);
 ctx.rows=[{id:"a",media:[{file:"a.jpg"}]},{id:"b",media:[{file:"b.mp4"}]},{id:"c",media:[{file:"c.jpg"},{file:"c.mp4"}]},{id:"d",media:[]}];
 for(const [filter,expected] of [["all","abcd"],["photo","ac"],["video","bc"],["both","c"],["unknown","abcd"]]){ctx.filter=filter;assert.equal(vm.runInContext('catalogMediaRows(rows,filter).map(p=>p.id).join("")',ctx),expected)}
 ctx.aidManifestState="missing";assert.equal(vm.runInContext('catalogMediaRows(rows,"both").length',ctx),4);
 ctx.aidManifestState="loading";assert.equal(vm.runInContext('catalogMediaRows(rows,"photo").length',ctx),4);
});

test('review page restoration clamps offsets and normalizes equivalent queries',()=>{
 const ctx=createSliceContext({state:{lang:"ru"},reviewOffset:0,esc:String});
 vm.runInContext(js.slice(js.indexOf("function reviewCards(rows)"),js.indexOf("function updateReviewGallery(reset=true)")),ctx);
 assert.equal(vm.runInContext('reviewPageOffset(25,99)',ctx),24);
 assert.equal(vm.runInContext('reviewPageOffset(0,24)',ctx),0);
 assert.equal(vm.runInContext('reviewPageOffset(25,-12)',ctx),0);
 assert.equal(vm.runInContext('reviewPageOffset(25,13)',ctx),12);
 assert.equal(vm.runInContext('reviewPageOffset(25,NaN)',ctx),0);
 ctx.rows=Array.from({length:25},(_,i)=>({file:i+".jpg"}));
 assert.equal(vm.runInContext('reviewRenderKey(rows)===reviewRenderKey(rows.slice())',ctx),true);
 assert.equal(vm.runInContext('reviewRenderKey(rows)===reviewRenderKey(rows.slice().reverse())',ctx),false);
});
test('review thumbnail geometry accepts only bounded preview dimensions',()=>{
 const ctx=createSliceContext({state:{lang:"ru"},reviewOffset:0,reviewPreviewFiles:new Set(["a".repeat(40)+".jpg"]),reviewPreviewDimensions:new Map(),esc:String});
 vm.runInContext(js.slice(js.indexOf("function reviewCards(rows)"),js.indexOf("function updateReviewGallery(reset=true)")),ctx);
 ctx.rows=[{file:"a".repeat(40)+".jpg",title:"QA"}];
 assert.doesNotMatch(vm.runInContext("reviewCards(rows)",ctx),/width="640" height="480"/);
 vm.runInContext('reviewPreviewDimensions.set(rows[0].file,{width:640,height:480})',ctx);
 assert.match(vm.runInContext("reviewCards(rows)",ctx),/width="640" height="480"/);
 vm.runInContext('reviewPreviewDimensions.set(rows[0].file,{width:99999,height:480})',ctx);
 assert.doesNotMatch(vm.runInContext("reviewCards(rows)",ctx),/width="99999"/);
});

test('kit readiness counts only explicitly checked checklist positions',()=>{
 const ctx=createSliceContext({});
 vm.runInContext(js.slice(js.indexOf("function kitReadinessTotals("),js.indexOf("function renderKitReadiness(")),ctx);
 const r=JSON.parse(vm.runInContext('JSON.stringify(kitReadinessTotals([{id:"a",items:[1,2,3]},{id:"b",items:[1]}],{"a:0":true,"a:1":"true","b:0":true,"a:9":true}))',ctx));
 assert.deepEqual(r,{total:4,done:2,missing:2});
});
test('medicine disclosure snapshot restores exact record and section only',()=>{
 const make=(id,info,credit)=>({dataset:{medId:id},querySelectorAll:()=>[...(info.open?[{classList:{contains:()=>true}}]:[]),...(credit.open?[{classList:{contains:()=>false}}]:[])],querySelector:s=>s===".med-info"?info:credit});
 const a={open:true},b={open:false},c={open:false},d={open:true};
 const ctx=createSliceContext({root:{querySelectorAll:()=>[make("a",a,b),make("b",c,d)]}});
 vm.runInContext(js.slice(js.indexOf("function medicineDisclosureSnapshot("),js.indexOf("function loadMedicineMedia(")),ctx);
 vm.runInContext("var snapshot=medicineDisclosureSnapshot(root)",ctx);a.open=false;d.open=false;
 vm.runInContext("restoreMedicineDisclosures(root,snapshot)",ctx);
 assert.deepEqual([a.open,b.open,c.open,d.open],[true,false,false,true]);
});

test('local review manifest isolates corrupt labels, duplicate files and excluded associations',()=>{
 const ctx=createSliceContext({});
 vm.runInContext(js.slice(js.indexOf("function sanitizeReviewRows("),js.indexOf("async function fetchReviewManifest(")),ctx);
 const base={file:"a".repeat(40)+".jpg",clinical_approval:false,rights_review:"pending",visual_review:"pending",author:"QA",license:"CC0",source:"https://commons.wikimedia.org/wiki/File:QA.jpg"};
 const excluded="82689bebfa6a3c2fa9d6c7efbf78a5c542d60cb2.mp4";
 ctx.rows=[null,{...base,file:123},{...base,file:"../bad.jpg"},{...base,labels:[null,{}, {group:"guide",id:"medicine:cpr"},{group:"guide",id:"guide:cpr",ru:"СЛР",en:"CPR"},{group:"guide",id:"guide:cpr"},{group:"kit",id:"kit:home"}]},base,{...base,file:"b".repeat(40)+".jpg",labels:[{group:"equipment",id:"equipment:home:12"},{group:"equipment",id:"guide:equipment"},{group:"equipment",id:"equipment:home:bad"}]},{...base,file:excluded,labels:[{group:"guide",id:"guide:unconscious"},{group:"guide",id:"guide:other"}]},{...base,file:"c".repeat(40)+".jpg",clinical_approval:true}];
 const rows=JSON.parse(vm.runInContext("JSON.stringify(sanitizeReviewRows(rows))",ctx));
 assert.equal(rows.length,3);
 assert.deepEqual(rows[0].labels.map(x=>x.id),["guide:cpr","kit:home"]);
 assert.equal(rows[0].labels[1].en,"kit:home");
 assert.deepEqual(rows[1].labels.map(x=>x.id),["equipment:home:12","guide:equipment"]);
 assert.deepEqual(rows[2].labels.map(x=>x.id),["guide:other"]);
 assert.equal(ctx.rows[6].labels.length,2,"source archive association remains untouched");
 ctx.rows=Array.from({length:5000},(_,i)=>({...base,file:i.toString(16).padStart(40,"0")+".jpg",labels:[null,{group:"guide",id:"guide:cpr"}]}));
 assert.equal(vm.runInContext("sanitizeReviewRows(rows).length",ctx),5000);
});

test('review media conflicts are rejected in either order; identical duplicates remain deduplicated',()=>{
 const ctx=createSliceContext({});
 vm.runInContext(js.slice(js.indexOf("function sanitizeReviewRows("),js.indexOf("async function fetchReviewManifest(")),ctx);
 const base={file:"a".repeat(40)+".jpg",clinical_approval:false,rights_review:"pending",visual_review:"pending",author:"QA",license:"CC0",license_url:"https://creativecommons.org/publicdomain/zero/1.0/",source:"https://commons.wikimedia.org/wiki/File:QA.jpg",sha256:"a".repeat(64)};
 for(const conflict of [{sha256:"b".repeat(64)},{author:"Different author"},{license_url:"https://creativecommons.org/licenses/by/4.0/"},{clinical_approval:true}]){
  for(const rows of [[base,{...base,...conflict}],[{...base,...conflict},base]]){
   ctx.rows=rows;assert.equal(vm.runInContext("sanitizeReviewRows(rows).length",ctx),0);
  }
 }
 ctx.rows=[base,{...base}];assert.equal(vm.runInContext("sanitizeReviewRows(rows).length",ctx),1);
});

test('study navigation snapshot restores independent session, answer and exercise state',()=>{
 const ctx=createSliceContext({memoryId:"cpr",memoryRevealed:true,memoryPractice:"cpr",memoryScope:"critical",memorySkipped:new Set(["burn"]),memoryOrder:{id:"cpr",shuffled:[2,1,0],picked:[2]},memorySession:{target:5,again:1,partial:0,remembered:2}});
 vm.runInContext(js.slice(js.indexOf("function studyNavSnapshot()"),js.indexOf("function rememberNav(y)")),ctx);
 ctx.saved=vm.runInContext("studyNavSnapshot()",ctx);
 vm.runInContext("memoryOrder.picked.push(1);memorySession.again++;restoreStudyNav(null)",ctx);
 assert.equal(ctx.memoryRevealed,false);
 vm.runInContext("restoreStudyNav(saved)",ctx);
 assert.equal(ctx.memoryId,"cpr");assert.equal(ctx.memoryRevealed,true);assert.equal(ctx.memoryPractice,"cpr");assert.equal(ctx.memoryScope,"critical");
 assert.deepEqual(Array.from(ctx.memorySkipped),["burn"]);assert.deepEqual(Array.from(ctx.memoryOrder.picked),[2]);assert.equal(ctx.memorySession.again,1);
 vm.runInContext("memoryOrder.picked.push(0);restoreStudyNav(saved)",ctx);assert.deepEqual(Array.from(ctx.memoryOrder.picked),[2]);
});


test('preview selection rejects unbound hashes, duplicates and altered provenance; originals remain available',()=>{
 const ctx=createSliceContext({});
 vm.runInContext(js.slice(js.indexOf("function selectReviewPreviews("),js.indexOf("async function fetchReviewManifest(")),ctx);
 const file="a".repeat(40)+".jpg";
 const original={file,sha256:"b".repeat(64),author:"QA",source:"https://commons.wikimedia.org/wiki/File:QA.jpg",license:"CC BY-SA 3.0",license_url:"https://creativecommons.org/licenses/by-sa/3.0/"};
 const preview={...original,original_sha256:original.sha256,sha256:"c".repeat(64),bytes:1024,width:640,height:480,clinical_approval:false,rights_review:"pending",visual_review:"pending"};
 const result=(rows,items)=>{ctx.rows=rows;ctx.items=items;return JSON.parse(vm.runInContext("JSON.stringify([...selectReviewPreviews(rows,items)])",ctx))};
 assert.deepEqual(result([{file}],[{file}]),[]);
 assert.deepEqual(result([original],[preview]),[[file,{width:640,height:480}]]);
 for(const change of [{original_sha256:undefined},{sha256:"bad"},{original_sha256:"d".repeat(64)},{author:"other"},{source:"https://example.invalid"},{license:"unknown"},{license_url:"bad"},{clinical_approval:true},{rights_review:"approved"},{visual_review:"approved"},{width:641},{height:0},{bytes:0},{bytes:NaN},{width:12.5},{file:"../"+file}]){
  assert.deepEqual(result([original],[{...preview,...change}]),[],JSON.stringify(change));
 }
 assert.deepEqual(result([original],[preview,preview]),[]);
 assert.deepEqual(result([original],[preview,{...preview,sha256:"bad"},preview]),[]);
 const rows=Array.from({length:5000},(_,i)=>({...original,file:i.toString(16).padStart(40,"0")+".jpg"}));
 const items=rows.map(r=>({...preview,file:r.file}));
 assert.equal(result(rows,items).length,5000);
 assert.equal(rows.length,5000);
});


test('gallery Unicode canonical equivalence preserves matching rows and render keys on 5000 records',()=>{
 const ctx=createSliceContext({state:{lang:"ru"},reviewOffset:0});
 ctx.reviewMedia=Array.from({length:5000},(_,i)=>({file:i+".jpg",title:i%2?"Сильный ожёг":"Йод".normalize("NFD"),author:i%3?"Café":"QA",labels:[{ru:"Тест",en:"Test"}]}));
 vm.runInContext(js.slice(js.indexOf("function reviewRows("),js.indexOf("function reviewCards(")),ctx);
 vm.runInContext(js.slice(js.indexOf("function reviewRenderKey("),js.indexOf("function updateReviewGallery(")),ctx);
 for(const [q,count] of [["ожёг",2500],["йод",2500],["café",3333],["тест",5000],["Café TEST",3333]]){
  ctx.q=q;ctx.q2=q.normalize("NFD");
  const a=vm.runInContext('reviewRows(q).map(x=>x.file).join(",")',ctx),b=vm.runInContext('reviewRows(q2).map(x=>x.file).join(",")',ctx);
  assert.equal(a,b);assert.equal(a.split(",").length,count);
  assert.equal(vm.runInContext('reviewRenderKey(reviewRows(q))===reviewRenderKey(reviewRows(q2))',ctx),true);
 }
});


test('gallery updates counts without rebuilding unchanged visible cards',()=>{
 let writes=0,pauses=0;
 const elements={"#review-results":{dataset:{},set innerHTML(value){writes++;this.html=value}},"#review-count":{},"#review-prev":{},"#review-next":{}};
 const ctx=createSliceContext({$:id=>elements[id],state:{lang:"ru"},reviewOffset:0,
  reviewFilterSnapshot:()=>({q:"",kind:"",group:"",topic:""}),
  reviewRows:()=>ctx.rows,reviewCards:rows=>rows.slice(ctx.reviewOffset,ctx.reviewOffset+12).map(x=>x.file).join(","),
  reviewResultCount:rows=>String(rows.length),releaseAidVideos:()=>{pauses++}});
 vm.runInContext(js.slice(js.indexOf("function reviewPageOffset("),js.indexOf("function reviewTopicOptions(")),ctx);
 ctx.rows=Array.from({length:5000},(_,i)=>({file:i+".jpg"}));
 vm.runInContext("updateReviewGallery()",ctx);
 assert.equal(writes,1);
 ctx.rows=ctx.rows.slice(0,100);
 vm.runInContext("updateReviewGallery()",ctx);
 assert.equal(writes,1);assert.equal(pauses,1);assert.equal(elements["#review-count"].textContent,"100");
 ctx.rows=ctx.rows.slice(1);
 vm.runInContext("updateReviewGallery()",ctx);
 assert.equal(writes,2);
 vm.runInContext("reviewOffset=12;updateReviewGallery(false)",ctx);
 assert.equal(writes,3);assert.equal(elements["#review-prev"].disabled,false);
 vm.runInContext('state.lang="en";updateReviewGallery(false)',ctx);
 assert.equal(writes,4);
 ctx.rows=[];vm.runInContext("updateReviewGallery()",ctx);
 assert.equal(writes,5);assert.equal(elements["#review-next"].disabled,true);
});

test('guide media failure is retryable and refresh preserves decoded or zoomed photos',()=>{
 const ctx=createSliceContext({PAGES:[{id:"unconscious"}],MED_LICENSE_URLS:new Set(),state:{lang:"ru"},esc:String,reviewMedia:null,reviewFailed:false});
 vm.runInContext(js.slice(js.indexOf("const AID_MEDIA_LICENSES"),js.indexOf("const AID_REFERENCE")),ctx);
 vm.runInContext('pin=GUIDE_STEP_EXAMPLES[0];p={id:pin.topic,stepsRu:[],stepsEn:[]};p.stepsRu[pin.step_index]=pin.step_ru;p.stepsEn[pin.step_index]=pin.step_en',ctx);
 assert.match(vm.runInContext("renderGuideExampleStatus(p)",ctx),/Загрузка/);
 vm.runInContext("reviewFailed=true",ctx);
 assert.match(vm.runInContext("renderGuideExampleStatus(p)",ctx),/guide-example-retry/);
 ctx.state.lang="en";
 assert.match(vm.runInContext("renderGuideExampleStatus(p)",ctx),/Retry loading materials/);
 vm.runInContext("reviewFailed=false;reviewMedia=[]",ctx);
 assert.match(vm.runInContext("renderGuideExampleStatus(p)",ctx),/absent from this build/);
 vm.runInContext('reviewMedia=[{...pin,clinical_approval:false,rights_review:"pending",visual_review:"pending"}]',ctx);
 assert.equal(vm.runInContext("renderGuideExampleStatus(p)",ctx),"");
 assert.equal(vm.runInContext('renderGuideExampleStatus({id:"unknown"})',ctx),"");
 let writes=0,updates=0;
 const photo={querySelector:q=>q===".aid-figure"?{}:null,dataset:{stepIndex:"0",exampleIndex:"0"},set innerHTML(v){writes++}};
 const status={set innerHTML(v){updates++}};
 ctx.$=q=>q==="#topic-media"?photo:q==="#guide-example-status"?status:null;
 ctx.document.querySelectorAll=()=>[photo];
 ctx.document.querySelector=()=>photo;
 vm.runInContext("refreshTopicMedia(p)",ctx);
 assert.equal(writes,0);assert.equal(updates,1);
});


test('guide archive is accessible before optional previews finish and stays exact',()=>{
 const a=js.indexOf("let reviewMedia=null"),b=js.indexOf("function notifyEmergencyAwake(",a);
 const ctx=createSliceContext({state:{lang:"ru"},esc:String,title:String});
 vm.runInContext(js.slice(a,b),ctx);
 vm.runInContext(js.slice(js.indexOf("function medicineArchiveCounts("),js.indexOf("function renderMedicineGroups(")),ctx);
 ctx.rows=Array.from({length:5000},(_,i)=>({file:i.toString(16).padStart(40,"0")+(i%3?".jpg":".mp4"),title:"Аптека",author:"QA",labels:[{id:i%2?"guide:cpr":"guide:child-cpr",group:"guide"},{id:"medicine:x",group:"medicine"}]}));
 ctx.rows.push({file:"82689bebfa6a3c2fa9d6c7efbf78a5c542d60cb2.mp4",labels:[{id:"guide:unconscious",group:"guide"}]});
 const run=expr=>vm.runInContext(expr,ctx);
 assert.equal(run('renderGuideArchiveLink({id:"cpr"})'),"");
 run("guideOriginalRows=rows;reviewLoading=true");
 for(const lang of ["ru","en"]){
  run('state.lang='+JSON.stringify(lang)+';reviewMedia=null');
  const early=run('renderGuideArchiveLink({id:"cpr"})');
  assert.match(early,/#\/review\/guide\/cpr/);
  assert.match(early,/1667 (фото|photos) · 833 (видео|videos)/);
  assert.equal(run('reviewRows("аптека","photo","medicine").length'),3333);
  assert.match(run('renderReview()'),/id="review-results"/);
  assert.equal(run('renderGuideArchiveLink({id:"unconscious"})'),run('renderGuideArchiveLink({id:"unknown"})'));
  run("reviewMedia=rows");
  assert.equal(run('renderGuideArchiveLink({id:"cpr"})'),early);
  assert.equal(run('reviewRows("аптека","photo","medicine").length'),3333);
  run("reviewMedia=[]");
  assert.doesNotMatch(run('renderGuideArchiveLink({id:"cpr"})'),/#\/review\//);
 }
});


test('review-only archive inventory is separate, bilingual and available before previews',()=>{
 const a=js.indexOf("let reviewMedia=null"),b=js.indexOf("function notifyEmergencyAwake(",a);
 const ctx=createSliceContext({state:{lang:"ru"},esc:String,PAGES:[{id:"cpr"},{id:"stroke"},{id:"unconscious"}]});
 vm.runInContext(js.slice(a,b),ctx);
 const run=expr=>vm.runInContext(expr,ctx);
 assert.equal(run("reviewLink()"),"");
 assert.match(run("renderReviewInventory()"),/проверка наличия/);
 run("reviewFailed=true");
 assert.match(run("renderReviewInventory()"),/недоступен/);
 run("reviewFailed=false");
 ctx.rows=Array.from({length:5000},(_,i)=>({file:i.toString(16).padStart(40,"0")+(i%2?".jpg":".mp4"),labels:[{group:"guide",id:"guide:cpr"},{group:"guide",id:"guide:unknown"},{group:"medicine",id:"guide:stroke"}]}));
 ctx.rows.push({file:"f".repeat(40)+".jpg",labels:[{group:"guide",id:"guide:stroke"}]});
 run("guideOriginalRows=rows");
 assert.deepEqual(JSON.parse(run("JSON.stringify(reviewInventory(PAGES,guideOriginalRows))")),{photos:2501,videos:2500,topics:2});
 for(const lang of ["ru","en"]){
  run("state.lang="+JSON.stringify(lang)+";reviewMedia=null");
  const early=run("reviewLink()"),stats=run("renderReviewInventory()");
  assert.match(early,/#\/review/);
  assert.match(stats,/2501 (фото|photos) · 2500 (видео|videos)/);
  assert.match(stats,/2 \/ 3/);
  assert.match(stats,/Не входят в число проверенных|Not counted as clinically reviewed/);
  run("reviewMedia=rows");
  assert.equal(run("reviewLink()"),early);
  assert.equal(run("renderReviewInventory()"),stats);
  run("reviewMedia=[]");
  assert.equal(run("reviewLink()"),"");
  assert.match(run("renderReviewInventory()"),/0 (фото|photos) · 0 (видео|videos)/);
 }
});
test('archive refresh does not replace identical link or inventory markup',()=>{
 const a=js.indexOf("function refreshReviewAvailability("),b=js.indexOf("function reviewRouteTarget",a);
 let writes=0,studyRefreshes=0;
 const make=()=>({html:"",get innerHTML(){return this.html},set innerHTML(v){writes++;this.html=v}});
 const slots={"#review-link-slot":make(),"#review-inventory-slot":make()};
 const ctx=createSliceContext({$:id=>slots[id],reviewLink:()=>"link",renderReviewInventory:()=>"inventory",memoryRevealed:true,refreshMemoryMedia:()=>{studyRefreshes++}});
 vm.runInContext(js.slice(a,b),ctx);
 vm.runInContext("refreshReviewAvailability();refreshReviewAvailability()",ctx);
 assert.equal(writes,2);
 assert.equal(studyRefreshes,2);
});


test('guide video requires explicit activation, exact local file and no autoplay',()=>{
 const a=js.indexOf("function renderDeferredGuideVideo("),b=js.indexOf("function renderGuideStepExamples(",a);
 const ctx=createSliceContext({state:{lang:"ru"},esc:String});
 vm.runInContext(js.slice(a,b),ctx);
 ctx.file="a".repeat(40)+".mp4";
 const run=expr=>vm.runInContext(expr,ctx);
 for(const lang of ["ru","en"]){
  run("state.lang="+JSON.stringify(lang));
  const html=run('renderDeferredGuideVideo(file,"Training clip")');
  assert.match(html,/data-guide-video/);assert.doesNotMatch(html,/<video|src=|autoplay/);
  assert.match(html,/Открыть видеоплеер|Open video player/);
  assert.equal(run('renderDeferredGuideVideo("../bad.mp4","bad")'),"");
  assert.equal(run('renderDeferredGuideVideo(file+".jpg","bad")'),"");
 }
 let handler,created=0,attached=null;
 const figure={dataset:{exampleFile:ctx.file},querySelector:()=>attached};
 const button={disabled:false,dataset:{guideVideo:ctx.file,videoTitle:"Training clip"},closest:()=>figure,replaceWith:v=>{attached=v}};
 const attrs={};
 const dom={addEventListener:(type,fn)=>{if(type==="click")handler=fn},createElement:tag=>{assert.equal(tag,"video");created++;return {setAttribute:(k,v)=>attrs[k]=v,focus(){}}}};
 const start=js.lastIndexOf('document.addEventListener("click",ev=>{',js.indexOf('const button=ev.target.closest("[data-guide-video]")'));
 const stop=js.indexOf("function activateReviewVideo(",start);
 vm.runInContext(js.slice(start,stop),createSliceContext({document:dom}));
 figure.dataset.exampleFile="b".repeat(40)+".mp4";
 handler({target:{closest:()=>button}});assert.equal(created,0);
 figure.dataset.exampleFile=ctx.file;
 handler({target:{closest:()=>button}});assert.equal(created,1);
 assert.equal(attached.controls,true);assert.equal(attached.playsInline,true);assert.equal(attached.preload,"none");
 assert.equal(attrs.src,"media/review/"+ctx.file);assert.equal(attrs["aria-label"],"Training clip");
 handler({target:{closest:()=>button}});assert.equal(created,1);
});


test('quarantined medical topic associations cannot surface through the visible gallery',()=>{
 const a=js.indexOf("function sanitizeReviewRows("),b=js.indexOf("function selectReviewPreviews(",a);
 const ctx=createSliceContext({});
 vm.runInContext(js.slice(a,b),ctx);
 const file="8ac40dd283778c4b34ac8ab2068a5a176e4909dc.jpg";
 const base={file,clinical_approval:false,rights_review:"pending",visual_review:"pending",author:"QA",license:"CC0",source:"https://commons.wikimedia.org/wiki/File:QA.jpg"};
 const wrong={group:"guide",id:"guide:acute-confusion"},other={group:"guide",id:"guide:other"};
 ctx.rows=[{...base,labels:[wrong]}];
 assert.equal(vm.runInContext("sanitizeReviewRows(rows).length",ctx),0);
 ctx.rows=[{...base,labels:[wrong,other]}];
 assert.deepEqual(JSON.parse(vm.runInContext("JSON.stringify(sanitizeReviewRows(rows)[0].labels.map(x=>x.id))",ctx)),["guide:other"]);
 assert.equal(ctx.rows[0].labels.length,2);
 const map=JSON.parse(js.split("const REVIEW_QUARANTINE=")[1].split(";")[0]);
 assert.equal(Object.keys(map).length,83);
 assert.equal(Object.values(map).flat().length,163);
 ctx.rows=[{...base,file:'2378c2fe47d9d2e3d20f01c52e2d67d7669cde9b.mp4',labels:[{group:'guide',id:'guide:pulmonary-embolism'}]}];
 assert.equal(vm.runInContext('sanitizeReviewRows(rows).length',ctx),0);
 assert.equal(ctx.rows[0].labels.length,1);
});

test('discarded videos release source and decoder, background pause retains source',()=>{
 const a=js.indexOf("function pauseAidVideos("),b=js.indexOf('document.addEventListener("toggle"',a);
 const events=[];
 const video={pause:()=>events.push("pause"),removeAttribute:k=>events.push("remove "+k),load:()=>events.push("load")};
 const root={querySelectorAll:()=>[video]};
 const ctx=createSliceContext({root});
 vm.runInContext(js.slice(a,b),ctx);
 vm.runInContext("pauseAidVideos(root)",ctx);
 assert.deepEqual(events,["pause"]);events.length=0;
 vm.runInContext("releaseAidVideos(root)",ctx);
 assert.deepEqual(events,["pause","remove src","load"]);events.length=0;
 ctx.root={querySelectorAll:()=>[{pause(){throw Error("stale video")}},video]};
 vm.runInContext("releaseAidVideos(root);releaseAidVideos(null)",ctx);
 assert.deepEqual(events,["pause","remove src","load"]);
});

test('gallery activates only one exact local video and releases previous player',()=>{
 const a=js.indexOf("function activateReviewVideo("),b=js.indexOf('document.addEventListener("click",ev=>{const b=ev.target.closest?.("button[data-review-video]")',a);
 const ctx=createSliceContext({});
 let created=0,released=0;
 const hosts=[];
 const root={querySelectorAll:()=>hosts.flatMap(h=>h.video?[h.video]:[])};
 ctx.document={createElement(tag){assert.equal(tag,"video");created++;return {style:{},setAttribute(k,v){this[k]=v},focus(){},closest:()=>null}}};
 ctx.releaseAidVideos=host=>{released++;host.video.src=null};
 function make(file){
  const host={dataset:{reviewFile:file},video:null,closest:()=>root,querySelector(selector){return selector==="video"?this.video:selector==="button[data-review-video]"?this.button:null}};
  const button={dataset:{reviewVideo:file,videoTitle:"QA"},hidden:false,disabled:false,closest:()=>host,after(v){host.video=v;v.closest=()=>host;v.remove=()=>{host.video=null}}};
  host.button=button;hosts.push(host);return host;
 }
 const one=make("a".repeat(40)+".mp4"),two=make("b".repeat(40)+".mp4"),wrong=make("c".repeat(40)+".mp4");
 wrong.button.dataset.reviewVideo="../bad.mp4";
 Object.assign(ctx,{one,two,wrong});
 vm.runInContext(js.slice(a,b),ctx);
 assert.equal(vm.runInContext("activateReviewVideo(wrong.button)",ctx),false);
 assert.equal(created,0);
 assert.equal(vm.runInContext("activateReviewVideo(one.button)",ctx),true);
 assert.equal(one.video.src,"media/review/"+one.dataset.reviewFile);
 assert.equal(one.video.preload,"none");assert.equal(one.video.controls,true);
 assert.equal(one.video.playsInline,true);assert.equal(one.button.hidden,true);
 assert.equal(vm.runInContext("activateReviewVideo(one.button)",ctx),false);
 const old=one.video;
 assert.equal(vm.runInContext("activateReviewVideo(two.button)",ctx),true);
 assert.equal(old.src,null);assert.equal(one.video,null);assert.equal(one.button.hidden,false);
 assert.equal(root.querySelectorAll().length,1);assert.equal(released,1);
 assert.equal(vm.runInContext("activateReviewVideo(one.button)",ctx),true);
 assert.equal(root.querySelectorAll().length,1);assert.equal(two.button.hidden,false);assert.equal(created,3);
});

test('visually unusable black images and unrelated archival items stay hidden across all labels',()=>{
 const a=js.indexOf("function sanitizeReviewRows("),b=js.indexOf("function selectReviewPreviews(",a);
 const ctx=createSliceContext({});vm.runInContext(js.slice(a,b),ctx);
 const hidden=JSON.parse(js.split("const REVIEW_HIDDEN_FILES=")[1].split(";")[0]);
 assert.equal(hidden.length,29);
 assert.equal(new Set(hidden).size,29);
 assert.ok(hidden.includes('05ef0efb41752dc7065b7b7d9962c46e0fac88c1.mp4'));
 assert.ok(hidden.includes('9fee00e06b91c279a8ec641b59524869181d471c.mp4'));
 for(const name of ["1137ad42fb6793f7979a2628123b45211c13bad8.mp4","b170adc1b60c7da70139ace360efa7a51b757883.mp4"])assert.ok(hidden.includes(name));
 for(const name of ["6df2a0bafea166546e7b8802c6c6e0d3033f9259.mp4","78b43190fdc51164a4ac81e8c88b36487df37528.mp4"])assert.ok(hidden.includes(name));
 assert.ok(hidden.includes('ecac292c944649f0e11584eab98a0285aaaa17e0.mp4'));
 const base={clinical_approval:false,rights_review:"pending",visual_review:"pending",author:"QA",license:"CC0",source:"https://commons.wikimedia.org/wiki/File:QA.jpg"};
 for(const file of hidden){
  ctx.rows=[{...base,file,labels:[{group:"medicine",id:"medicine:test"},{group:"equipment",id:"equipment:home:10"}]}];
  assert.equal(vm.runInContext("sanitizeReviewRows(rows).length",ctx),0);
  assert.equal(ctx.rows[0].labels.length,2);
 }
 ctx.rows=[{...base,file:"a".repeat(40)+".jpg",labels:[{group:"medicine",id:"medicine:test"}]}];
 assert.equal(vm.runInContext("sanitizeReviewRows(rows).length",ctx),1);
});

test('redundant medicine photos hidden while same-topic higher quality originals remain',()=>{
 const a=js.indexOf("function sanitizeReviewRows("),b=js.indexOf("function selectReviewPreviews(",a);
 const ctx=createSliceContext({});vm.runInContext(js.slice(a,b),ctx);
 const base={clinical_approval:false,rights_review:"pending",visual_review:"pending",author:"QA",license:"CC0",source:"https://commons.wikimedia.org/wiki/File:QA.jpg"};
 const keep=["4b1e126ab51f4965b411e77ad0fd58e31ceac9a7.jpg","f0bbc37aa1559c3b7ac85aec5508c1a9ea2a6c10.jpg"];
 const hide=["d4a758696390db2a1d663c936d18804b5a49992a.jpg","6fad69fd082179177114e6c9305b67ee899defd9.jpg"];
 ctx.rows=[...keep,...hide].map((file,i)=>({...base,file,labels:[{group:"medicine",id:"medicine:"+(i%2?"bismuth-subsalicylate":"mebendazole")}]}));
 assert.deepEqual(JSON.parse(vm.runInContext("JSON.stringify(sanitizeReviewRows(rows).map(r=>r.file))",ctx)),keep);
 assert.equal(ctx.rows.length,4);
});

test('medicine photo states distinguish missing, pending, reviewed and failed in both languages',()=>{
 const ctx=createSliceContext({state:{lang:'ru'},MED_GROUPS:[['g','Группа','Group']],medicineMedia:{},MED_DETAILS:{},esc:String,renderMedDetails:()=>''});
 vm.runInContext(js.slice(js.indexOf("const norm="),js.indexOf("\n",js.indexOf("const norm="))),ctx);
 vm.runInContext(js.slice(js.indexOf("function medicineExactName("),js.indexOf("const MED_LICENSE_URLS=")),ctx);
 vm.runInContext(js.slice(js.indexOf('function medicinePhotoStatus'),js.indexOf('function renderMedicineShelf')),ctx);
 ctx.rows=[{id:'m',ru:'Тест',en:'Test',group:'g'}];
 for(const lang of ['ru','en']){
  ctx.state.lang=lang;
  vm.runInContext('failedMedicinePhotos.clear()',ctx);
  for(const [mode,metadata] of [['missing',null],['pending',{rights_review:'approved',visual_review:'approved'}],['reviewed',{rights_review:'approved',visual_review:'approved',review_ref:'fixture'}],['unreviewed',{rights_review:'pending',visual_review:'pending'}]]){
   ctx.medicineMedia=metadata?{m:{...metadata,author:'fixture',license:'fixture',source:'fixture',license_url:'fixture'}}:{};
   const expected={ru:{missing:'Фото пока нет',pending:'Фото: предварительная проверка',reviewed:'Фото: проверенный пример',unreviewed:'Фото: предварительная проверка'},en:{missing:'No photo yet',pending:'Photo: pending review',reviewed:'Photo: reviewed example',unreviewed:'Photo: pending review'}}[lang][mode];
   const rendered=vm.runInContext('renderMedicineGroups("x",rows)',ctx);
   assert.ok(rendered.includes(expected),lang+' '+mode);
   assert.ok(rendered.includes('class="medicine-photo-status '+(metadata?'photo-pending':'med-source-type')+'">'));
   assert.equal(rendered.includes('<img'),!!metadata);
   if(mode==='reviewed'){
    const classes=new Set(['photo-pending']);const status={textContent:'',dataset:{},classList:{add:x=>classes.add(x),remove:x=>classes.delete(x)}};let removed=false;
    const row={dataset:{medId:'m'},querySelector:s=>s==='.medicine-photo-status'?status:{remove:()=>{removed=true}}};
    ctx.brokenImage={closest:()=>row};
    vm.runInContext('handleMedicinePhotoError(brokenImage)',ctx);
    assert.equal(status.textContent,lang==='ru'?'Фото недоступно':'Photo unavailable');
    assert.equal(removed,true);
    assert.equal(ctx.medicineMedia.m,undefined);
    const rerendered=vm.runInContext('renderMedicineGroups("x",rows)',ctx);
    assert.ok(!rerendered.includes('<img'));
    assert.ok(rerendered.includes(lang==='ru'?'Фото недоступно':'Photo unavailable'));
    assert.ok(rerendered.includes('class="medicine-photo-status med-source-type" data-photo-failed="true">'));
    assert.deepEqual([...classes],['med-source-type']);
   }
  }
 }
});

test('specific NHS sources retain formulation scope in both languages',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);for(const [id,slug] of [["lidocaine","lidocaine-skin-cream"],["dexamethasone-eye","dexamethasone-eye-drops"],["dexamethasone","dexamethasone-tablets-and-liquid"],["timolol","timolol-eye-drops"]]){ctx.drugId=id;const d=vm.runInContext("MED_DETAILS[drugId]",ctx);assert.equal(d.sourceKind,"individual");assert.equal(d.source,"https://www.nhs.uk/medicines/"+slug+"/");assert.equal(d.sourceForm.length,2);for(const lang of ["ru","en"]){ctx.state.lang=lang;assert.ok(vm.runInContext("renderMedDetails(MEDICINES.find(m=>m.id===drugId))",ctx).includes(lang==="ru"?"Форма в источнике:":"Form covered by source:"))}}});

test('expanded medicine references keep precise identity and formulation and offline cautions',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);for(const [id,slug] of [["acarbose","a696015"],["glucagon","a682480"],["dabigatran","a610024"],["formoterol","a602023"],["rasagiline","a606017"],["itraconazole","a692049"]]){ctx.id=id;const d=vm.runInContext("MED_DETAILS[id]",ctx);assert.equal(d.source,"https://medlineplus.gov/druginfo/meds/"+slug+".html");assert.equal(d.sourceKind,"external-reference");assert.equal(d.sourceForm.length,2);for(const lang of ["ru","en"]){ctx.state.lang=lang;const h=vm.runInContext("renderMedDetails(MEDICINES.find(m=>m.id===id))",ctx);assert.ok(h.includes(lang==="ru"?"Форма в источнике:":"Form covered by source:"));assert.ok(h.includes(d.source));assert.ok(h.includes(d.caution[lang==="ru"?0:1]))}}});

test('specific product references are not described as generic instructions',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);for(const [id,kind,host] of [["moclobemide","product-leaflet","www.medicines.org.uk"],["sodium-alginate","product-leaflet","www.medicines.org.uk"],["bisoprolol-hydrochlorothiazide","product-label","dailymed.nlm.nih.gov"]]){ctx.id=id;const d=vm.runInContext("MED_DETAILS[id]",ctx);assert.equal(d.sourceKind,kind);assert.equal(new URL(d.source).hostname,host);for(const lang of ["ru","en"]){ctx.state.lang=lang;const h=vm.runInContext("renderMedDetails(MEDICINES.find(m=>m.id===id))",ctx);assert.ok(h.includes(d.sourceForm[lang==="ru"?0:1]));assert.ok(h.includes(kind==="product-leaflet"?"eMC:":"DailyMed:"));}}});

test('medicine gallery links count only exact photo associations and preserve review status',()=>{
 const ctx=createSliceContext({state:{lang:"ru"},esc:String,MEDICINES:[{id:"m",ru:"Лекарство",en:"Medicine"},{id:"m-extra",ru:"Другое",en:"Other"},{id:"missing",ru:"Нет",en:"None"}],PAGES:[{id:"m",ru:"Инструкция",en:"Guide"}],location:{hash:"#/review/medicine/m"}});
 vm.runInContext(js.slice(js.indexOf("function medicineArchiveCounts("),js.indexOf("function renderMedicineGroups(")),ctx);
 vm.runInContext(js.slice(js.indexOf("function reviewRouteTarget("),js.indexOf("function reviewCards(")),ctx);
 vm.runInContext(js.slice(js.indexOf("function reviewTopicOptions("),js.indexOf("function renderReview()")),ctx);
 ctx.reviewMedia=[{file:"a.jpg",labels:[{group:"medicine",id:"medicine:m"},{group:"medicine",id:"medicine:m"}]},{file:"b.jpg",labels:[{group:"medicine",id:"medicine:m-extra"}]},{file:"c.mp4",labels:[{group:"medicine",id:"medicine:m"}]},{file:"d.jpg",labels:[{group:"guide",id:"guide:m"}]}];
 ctx.guideOriginalRows=null;
 assert.equal(vm.runInContext('medicineArchiveCounts(reviewMedia).get("m")',ctx),1);
 assert.equal(vm.runInContext('reviewRows("","photo","medicine","medicine:m").map(x=>x.file).join(",")',ctx),"a.jpg");
 assert.match(vm.runInContext('medicineArchiveLink("m",1)',ctx),/на проверке: 1/);
 assert.equal(vm.runInContext('medicineArchiveLink("missing",0)',ctx),"");
 assert.equal(vm.runInContext('reviewRouteTarget(location.hash)',ctx),"medicine:m");
 assert.equal(vm.runInContext('reviewRouteTarget("#/review/medicine/unknown")',ctx),"");
 assert.equal(vm.runInContext('reviewRouteTarget("#/review/medicine/../m")',ctx),"");
 assert.match(vm.runInContext('reviewTopicOptions()',ctx),/value="medicine:m"/);
 ctx.location.hash="#/review/medicine/missing";
 assert.match(vm.runInContext('reviewTopicOptions()',ctx),/value="medicine:missing"[^>]*>Нет · нет материалов/);
 ctx.state.lang="en";
 assert.match(vm.runInContext('medicineArchiveLink("m",1)',ctx),/pending review: 1/);
});

test('medicine navigation snapshot preserves query and identity-based disclosures rather than DOM positions',()=>{
 const make=(id,infoOpen=false,creditOpen=false)=>{
  const info={open:infoOpen,classList:{contains:c=>c==="med-info"}},credit={open:creditOpen,classList:{contains:()=>false}};
  return {dataset:{medId:id},info,credit,querySelectorAll:()=>[info,credit].filter(d=>d.open),querySelector:s=>s===".med-info"?info:credit};
 };
 const a=make("a",true),b=make("b",false,true);let rows=[a,b],groups=[{dataset:{group:"pain"},open:true},{dataset:{group:"skin"},open:false}];
 const root={querySelectorAll:s=>s==="[data-med-id]"?rows:s===".medicine-group[open]"?groups.filter(d=>d.open):groups};
 const ctx=createSliceContext({document:{querySelector:s=>s==="#medicine-results"?root:s==="#medicine-search"?{value:"aspirin"}:null,querySelectorAll:()=>groups},medicineQuery:"aspirin",medicineBrowseGroups:["pain"],root});
 vm.runInContext(js.slice(js.indexOf("function restoreMedicineGroups("),js.indexOf("function medicinePhotoStatus(")),ctx);
 vm.runInContext(js.slice(js.indexOf("function medicineDisclosureSnapshot("),js.indexOf("function loadMedicineMedia(")),ctx);
 vm.runInContext(js.slice(js.indexOf("function medicineNavSnapshot("),js.indexOf("function rememberNav(y)")),ctx);
 vm.runInContext('var snapshot=medicineNavSnapshot();medicineQuery="other";medicineBrowseGroups=["skin"]',ctx);
 const newB=make("b"),newA=make("a"),newC=make("c");rows=[newB,newC,newA];
 vm.runInContext("restoreMedicineNavState(snapshot);restoreMedicineNavView(snapshot)",ctx);
 assert.equal(vm.runInContext("medicineQuery",ctx),"aspirin");
 assert.equal(vm.runInContext("medicineBrowseGroups.join(',')",ctx),"pain");
 assert.equal(newA.info.open,true);assert.equal(newA.credit.open,false);
 assert.equal(newB.info.open,false);assert.equal(newB.credit.open,true);
 assert.equal(newC.info.open,false);assert.equal(newC.credit.open,false);
});

test('medicine archive counts handle malformed metadata and reuse immutable snapshots',()=>{
 const ctx=createSliceContext({});
 vm.runInContext(js.slice(js.indexOf("function medicineArchiveCounts("),js.indexOf("function medicineArchiveLink(")),ctx);
 ctx.rows=[null,{file:"x.jpg",labels:[null,{group:"medicine"},{group:"medicine",id:"medicine:a"},{group:"medicine",id:"medicine:a"},{group:"medicine",id:"medicine:../b"}]},{file:"y.mp4",labels:[{group:"medicine",id:"medicine:a"}]},{file:"bad.jpg",labels:{}}];
 assert.equal(vm.runInContext('medicineArchiveCounts(rows).get("a")',ctx),1);
 assert.equal(vm.runInContext('medicineArchiveCounts(rows).size',ctx),1);
 assert.equal(vm.runInContext('medicineArchiveCounts(rows)===medicineArchiveCounts(rows)',ctx),true);
 assert.equal(vm.runInContext('medicineArchiveCounts([...rows,{file:"z.jpg",labels:[{group:"medicine",id:"medicine:a"}]}]).get("a")',ctx),2);
});

test('ten offline medicine precautions retain bilingual evidence and do not claim independent review',()=>{const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").toLowerCase()});vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);const ids=["cetirizine","loratadine","omeprazole","ramipril","losartan","bisoprolol","atorvastatin","carbimazole","allopurinol","ferrous-sulfate"];for(const id of ids){ctx.id=id;const d=vm.runInContext("MED_DETAILS[id]",ctx);assert.equal(d.safetyNote.length,2,id);assert.match(d.safetySource,/^https:\/\/www\.nhs\.uk\/medicines\//);for(const lang of ["ru","en"]){ctx.state.lang=lang;const h=vm.runInContext("renderMedDetails(MEDICINES.find(m=>m.id===id))",ctx);assert.ok(h.includes(d.safetyNote[lang==="ru"?0:1]));assert.ok(h.includes(d.safetySource));assert.ok(h.includes(lang==="ru"?"независимая медицинская экспертиза не проведена":"independent clinical review pending"));}}});


test('study route is isolated from dashboard and does not initialize the trainer on dashboard',()=>{
 const ctx=createSliceContext({state:{lang:"ru",saved:[],num:"112"},location:{hash:"#/more"},studyProgress:["cpr"],STUDY_IDS:["cpr","stroke"],memoryIsStudyRoute:h=>h==="#/more/study"||h==="#/more/study/cpr",uiIcon:()=>"",esc:String,t:String,title:h=>"<h1>"+h+"</h1>",renderStudy:()=>'<section id="test-trainer">TRAINER</section>',renderFamilyPlan:()=>'<div id="test-family">FAMILY</div>',renderEvacChecklist:()=>'<div id="test-evac">EVAC</div>',reviewLink:()=>"",renderLibraryStatus:()=>'<div id="test-library"></div>',renderArchivedMediaLinks:()=>"",renderMediaCredits:()=>"",warn:()=>""});
 vm.runInContext(js.slice(js.indexOf("function renderMoreStudyEntry()"),js.indexOf("function renderFavorites(")),ctx);
 for(const lang of ["ru","en"]){
  ctx.state.lang=lang;
  ctx.location.hash="#/more";
  const hub=vm.runInContext("renderMore()",ctx);
  for(const needle of ['href="#/more/study"',"1 / 2","settings-panel","test-family","test-evac","test-library",'id="backup"'])assert.ok(hub.includes(needle),needle);
  assert.ok(!hub.includes("test-trainer"));
  for(const hash of ["#/more/study","#/more/study/cpr"]){
   ctx.location.hash=hash;
   const study=vm.runInContext("renderMore()",ctx);
   assert.ok(study.includes("test-trainer"));
   assert.ok(study.includes('href="#/more"'));
   for(const needle of ["settings-panel","test-family","test-evac","test-library",'id="backup"'])assert.ok(!study.includes(needle),needle);
  }
 }
});


test('kit card refresh preserves unrelated form nodes and restores only matching photo disclosure',()=>{
 const photo={open:false};let focused="",renders=0,oldId="home",oldOpen=true;
 const root={get innerHTML(){return ""},set innerHTML(v){renders++;assert.equal(v,"home,travel,")},querySelector(sel){if(sel===".kit-photo[open]")return oldOpen?{closest:()=>({querySelector:()=>({dataset:{kit:oldId}})})}:null;if(sel===".kit-photo")return photo;return {focus:()=>{focused=sel}}}};
 const ctx=createSliceContext({$:id=>id==="#kit-cards"?root:null,KITS:[{id:"home"},{id:"travel"}],state:{kitOpen:"home"},renderKit:k=>k.id+","});
 vm.runInContext(js.slice(js.indexOf("function refreshKitCards("),js.indexOf("function renderKits(){")),ctx);
 assert.equal(vm.runInContext('refreshKitCards("home")',ctx),true);
 assert.equal(renders,1);assert.equal(photo.open,true);assert.equal(focused,'[data-kit="home"]');
 photo.open=false;focused="";ctx.state.kitOpen="travel";
 assert.equal(vm.runInContext('refreshKitCards("travel")',ctx),true);assert.equal(photo.open,false);assert.equal(focused,'[data-kit="travel"]');
 focused="";assert.equal(vm.runInContext('refreshKitCards("bad")',ctx),true);assert.equal(focused,"");
 ctx.$=()=>null;assert.equal(vm.runInContext('refreshKitCards()',ctx),false);
});


test('gallery pagination bounds and labels remain consistent for large inventories',()=>{
 const ctx=createSliceContext({state:{lang:"ru"},reviewOffset:0});
 vm.runInContext(js.slice(js.indexOf("function reviewPageOffset("),js.indexOf("function updateReviewGallery(")),ctx);
 for(let count=0;count<=1264;count++)for(const offset of [0,12,24,9999,-1,NaN]){
  ctx.count=count;ctx.offset=offset;const p=vm.runInContext("reviewPagination(count,offset)",ctx);
  const pages=Math.ceil(count/12),last=Math.max(0,pages-1),page=Math.min(last,Math.max(0,Math.floor((Number.isFinite(offset)?offset:0)/12)));
  assert.equal(p.pages,pages);assert.equal(p.page,count?page+1:0);assert.equal(p.prev,page>0);assert.equal(p.next,page<last);
 }
 assert.match(vm.runInContext("renderReviewPagination(true)",ctx),/review-next-top/);
 ctx.state.lang="en";assert.match(vm.runInContext("renderReviewPagination()",ctx),/Next page/);
});


test('medicine archive availability distinguishes no inline photo and preserves error state',()=>{
 const status={textContent:"Фото пока нет",dataset:{}},slot={dataset:{medicineArchive:"m"},innerHTML:"",closest:()=>({querySelector:()=>status})};
 const ctx=createSliceContext({state:{lang:"ru"},medicineMedia:{},esc:String,document:{querySelectorAll:()=>[slot]},reviewMedia:null,guideOriginalRows:null});
 vm.runInContext(js.slice(js.indexOf("function medicinePhotoStatus("),js.indexOf("function renderMedicineGroups(")),ctx);
 assert.equal(vm.runInContext("medicinePhotoStatus(null,false,3)",ctx),"Фото в карточке нет");
 assert.equal(vm.runInContext("medicinePhotoStatus(null,false,0)",ctx),"Фото пока нет");
 ctx.reviewMedia=[{file:"a.jpg",labels:[{group:"medicine",id:"medicine:m"}]}];
 vm.runInContext("refreshMedicineArchiveLinks()",ctx);
 assert.equal(status.textContent,"Фото в карточке нет");
 assert.match(slot.innerHTML,/на проверке: 1/);
 const unchanged=slot.innerHTML;
 status.dataset.photoFailed="true";status.textContent="Фото недоступно";
 vm.runInContext("refreshMedicineArchiveLinks()",ctx);
 assert.equal(status.textContent,"Фото недоступно");assert.equal(slot.innerHTML,unchanged);
 ctx.state.lang="en";assert.equal(vm.runInContext("medicinePhotoStatus(null,false,1)",ctx),"No inline photo");
 for(const bad of [-1,NaN,Infinity,"1",1.5]){ctx.bad=bad;assert.equal(vm.runInContext("medicinePhotoStatus(null,false,bad)",ctx),"No photo yet")}
});


test('exact bilingual medicine names precede similar names without removing results',()=>{
 const ctx=createSliceContext({state:{lang:"ru"},esc:String,norm:v=>String(v||"").normalize("NFC").toLowerCase().replace(/ё/g,"е").replace(/[^a-zа-я0-9 ]/ig," ").replace(/\s+/g," ").trim()});
 vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS=")),ctx);
 const result=vm.runInContext(`(()=>{
  let checked=0;
  for(const m of MEDICINES)for(const name of [m.ru,m.en]){
   const q=norm(name),rows=medRows(name),expected=MEDICINES.filter(x=>medMatches(x,name));
   if(!rows.length||!medicineExactName(rows[0],q)||!rows.includes(m))throw Error("exact result missing: "+m.id);
   if(rows.length!==expected.length||expected.some(x=>!rows.includes(x)))throw Error("search membership changed");
   const groups=medicineGroupOrder(name,rows,MED_GROUPS).filter(g=>rows.some(x=>x.group===g[0]));
   if(!rows.some(x=>x.group===groups[0][0]&&medicineExactName(x,q)))throw Error("exact group not first");
   checked++;
  }
  return checked;
 })()`,ctx);
 assert.equal(result,medicineCount*2);
 assert.equal(vm.runInContext('medRows("Citalopram")[0].id',ctx),"citalopram");
 assert.equal(vm.runInContext('medRows("Гидрохлоротиазид")[0].id',ctx),"hydrochlorothiazide");
 assert.equal(vm.runInContext('medRows("ofloxacin")[0].id',ctx),"ofloxacin");
 assert.equal(vm.runInContext('medicineGroupOrder("",MEDICINES,MED_GROUPS).map(g=>g[0]).join(",")===MED_GROUPS.map(g=>g[0]).join(",")',ctx),true);
});


test('gallery attribution and warnings stay visible while verbose source details are collapsed',()=>{
 const ctx=createSliceContext({state:{lang:"ru"},reviewOffset:0,reviewPreviewFiles:new Set(),esc:v=>String(v??"").replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;").replaceAll('"',"&quot;")});
 vm.runInContext(js.slice(js.indexOf("function reviewCards(rows)"),js.indexOf("function updateReviewGallery(reset=true)")),ctx);
 ctx.rows=[{file:"a".repeat(40)+".jpg",title:"QA",author:"Author",license:"CC BY",modifications:"Derivative <details>",credit_line:"credit",copyright_notice:"copyright",restrictions_notice:"restriction",source:"https://commons.wikimedia.org/wiki/File:QA.jpg",license_url:"https://creativecommons.org/licenses/by/4.0/"}];
 for(const lang of ["ru","en"]){
  ctx.state.lang=lang;
  const html=vm.runInContext("reviewCards(rows)",ctx),start=html.indexOf('<details class="review-rights">');
  assert.ok(start>0);
  assert.match(html.slice(0,start),/Author · CC BY/);
  assert.match(html.slice(0,start),/Кандидат на проверку|Review candidate/);
  assert.doesNotMatch(html.slice(0,start),/Derivative/);
  assert.match(html.slice(start),/Derivative &lt;details&gt;/);
  assert.match(html.slice(start),/credit copyright restriction/);
  assert.ok(html.slice(start).includes(ctx.rows[0].license_url));
  assert.ok(html.slice(start).includes('href="'+ctx.rows[0].source+'"'));
 }
});


test('gallery group and topic must match the same association and reset clears all fields',()=>{
 const elements={"#review-q":{value:"test",focus:()=>{focused++}},"#review-kind":{value:"video"},"#review-group":{value:"guide"},"#review-topic":{value:"medicine:m"}};
 let focused=0,updates=0;
 const ctx=createSliceContext({$:id=>elements[id],reviewOffset:24,updateReviewGallery:reset=>{assert.equal(reset,false);updates++}});
 vm.runInContext(js.slice(js.indexOf("function reviewRows("),js.indexOf("function reviewCards(")),ctx);
 vm.runInContext(js.slice(js.indexOf("function reviewFilterSnapshot("),js.indexOf("function reviewPageOffset(")),ctx);
 ctx.rows=[{file:"a.jpg",labels:[{group:"guide",id:"guide:g"},{group:"medicine",id:"medicine:m"}]}];
 assert.equal(vm.runInContext('reviewRows("","","guide","medicine:m",rows).length',ctx),0);
 assert.equal(vm.runInContext('reviewRows("","","medicine","medicine:m",rows).length',ctx),1);
 assert.equal(vm.runInContext('reviewRows("","","guide","guide:g",rows).length',ctx),1);
 assert.equal(vm.runInContext('reviewRows("","","","medicine:m",rows).length',ctx),1);
 vm.runInContext("resetReviewFilters()",ctx);
 assert.deepEqual(JSON.parse(vm.runInContext("JSON.stringify(reviewFilterSnapshot())",ctx)),{q:"",kind:"",group:"",topic:"",offset:0});
 assert.equal(focused,1);assert.equal(updates,1);
});


test('original failure retains valid preview and avoids retry loop in both languages',()=>{
 const source=js.slice(js.indexOf("function restoreReviewPreviewAfterOriginalError("),js.indexOf('document.addEventListener("error"',js.indexOf("function handleReviewMediaError(")));
 const setup="const file=\"a\".repeat(40)+\".jpg\";\n const attrs={src:\"media/review/\"+file,width:\"640\",height:\"480\"},button={textContent:\"\",setAttribute(k,v){this[k]=v}};\n let status=null,generic=0;\n const host={querySelector(q){return q===\".review-original-error\"?status:button}};\n const media={tagName:\"IMG\",dataset:{reviewPhoto:file},style:{maxHeight:\"none\"},getAttribute:k=>attrs[k],setAttribute(k,v){attrs[k]=v},removeAttribute(k){delete attrs[k]},closest:()=>host,after(p){status=p}};\n const reviewPreviewFiles=new Set([file]),reviewPreviewDimensions=new Map([[file,{width:320,height:240}]]);\n const document={createElement(){return {setAttribute(k,v){this[k]=v},remove(){status=null}}}};\n const showLocalMediaFailure=()=>generic++;\n const state={lang};\n";
 const assertions="handleReviewMediaError(media);\n check(attrs.src===\"media/review-previews/\"+file,\"thumbnail restored\");\n check(generic===0,\"generic hide avoided\");\n check(button[\"aria-pressed\"]===\"false\",\"toggle reset\");\n check(button.textContent===(lang===\"ru\"?\"Открыть оригинал\":\"Open original\"),\"localized action\");\n check(attrs.width===\"320\"&&attrs.height===\"240\"&&media.style.maxHeight===\"280px\",\"dimensions\");\n check(status?.role===\"status\"&&status.textContent.length>0,\"visible warning\");\n handleReviewMediaError(media);\n check(!reviewPreviewFiles.has(file)&&!reviewPreviewDimensions.has(file)&&status===null,\"bad preview quarantined\");\n check(attrs.src===\"media/review/\"+file,\"single original fallback\");\n handleReviewMediaError(media);\n check(generic===1,\"both files failed: generic recovery\");\n";
 for(const lang of ["ru","en"])new Function("lang","check",setup+source+assertions)(lang,(ok,msg)=>assert.ok(ok,msg));
});


test('late preview manifest recovers hidden originals without rerender or stealing focus',async()=>{
 const load=js.slice(js.indexOf("function loadReviewMedia("),js.indexOf("function reviewLink("));
 const recover=js.slice(js.indexOf("function restoreReviewPreviewAfterOriginalError("),js.indexOf("function handleReviewMediaError("));
 const fixture="const file=\"a\".repeat(40)+\".jpg\",attrs={src:\"media/review/\"+file};\n let focusCount=0,removed=0,status=null,seen=0;\n const retry={},panel={contains(x){return x===retry},remove(){removed++}};\n const button={hidden:true,textContent:\"\",setAttribute(k,v){this[k]=v},focus(){focusCount++}};\n const host={querySelector(q){return q===\".media-recovery\"?panel:q===\".review-original-error\"?status:button}};\n const media={tagName:\"IMG\",hidden:true,dataset:{reviewPhoto:file},style:{},getAttribute:k=>attrs[k],setAttribute(k,v){attrs[k]=v},removeAttribute(k){delete attrs[k]},closest:()=>host,after(p){status=p}};\n const root={querySelectorAll(){seen++;return [media]}};\n const $=q=>q===\"#review-results\"?root:null;\n const state={lang},document={activeElement:focused?retry:null,createElement(){return {setAttribute(k,v){this[k]=v}}}};\n const location={hash:\"#/review\"},isReviewRoute=h=>h===\"#/review\";\n let reviewMedia=null,reviewLoading=false,reviewFailed=false,guideOriginalRows=null,reviewPreviewFiles=new Set(),reviewPreviewDimensions=new Map();\n const sanitizeReviewRows=r=>r,refreshActiveGuideExamples=()=>{},refreshReviewAvailability=()=>{},refreshMedicineArchiveLinks=()=>{},route=()=>{throw Error(\"must not rerender\")};\n const fetchReviewManifest=async path=>path.includes(\"review-previews\")?{schema:1,items:available?[{}]:[]}:{schema:1,review_only:[{file}]};\n const selectReviewPreviews=(rows,items)=>new Map(items.length?[[file,{width:320,height:180}]]:[]);\n";
 const tail="loadReviewMedia();for(let i=0;i<20&&reviewLoading;i++)await Promise.resolve();\n return {hidden:media.hidden,buttonHidden:button.hidden,src:attrs.src,focusCount,removed,seen,warning:status?.textContent||\"\",pressed:button[\"aria-pressed\"],loaded:!reviewLoading&&!reviewFailed&&Array.isArray(reviewMedia)};";
 const AsyncFunction=Object.getPrototypeOf(async function(){}).constructor;
 for(const lang of ["ru","en"])for(const focused of [false,true])for(const available of [false,true]){
  const x=await new AsyncFunction("lang","focused","available",fixture+recover+load+tail)(lang,focused,available);
  assert.equal(x.loaded,true);assert.equal(x.hidden,!available);assert.equal(x.buttonHidden,!available);assert.equal(x.removed,Number(available));assert.equal(x.focusCount,Number(available&&focused));assert.equal(x.src,(available?"media/review-previews/":"media/review/")+"a".repeat(40)+".jpg");assert.ok(available?x.warning.startsWith(lang==="ru"?"Оригинал":"Original"):!x.warning);assert.equal(x.pressed,available?"false":undefined);
 }
});


test('medicine search cache preserves exact ranking and avoids redundant result rebuilds',()=>{
 const fixture="let medicineQuery=\"\",medicineBrowseGroups=[],renders=0,restores=0,updates=0;\n const MEDICINES=[{id:\"a\"},{id:\"b\"}],MED_GROUPS=[[\"g\"]];\n const norm=s=>s.trim().toLowerCase().replace(/\\s+/g,\" \");\n const medRows=q=>!q.trim()?MEDICINES:norm(q)===\"a\"||norm(q)===\"ab\"?[MEDICINES[0]]:norm(q)===\"b\"?[MEDICINES[1]]:[];\n const medicineGroupOrder=()=>MED_GROUPS;\n const group={dataset:{group:\"g\"},open:true};\n const document={querySelectorAll:()=>[group]};\n const results={dataset:{medResultKey:\"browse|g|||a|b\"},set innerHTML(v){renders++}};\n const count={set textContent(v){updates++}};\n const $=q=>q===\"#medicine-results\"?results:count;\n const medicineDisclosureSnapshot=()=>[],renderMedicineGroups=()=>\"\",restoreMedicineGroups=()=>restores++,restoreMedicineDisclosures=()=>{};\n";
 const key=js.slice(js.indexOf("function medicineResultKey("),js.indexOf("const MED_LICENSE_URLS="));
 const update=js.slice(js.indexOf("function updateMedicineSearch("),js.indexOf("function medicineDisclosureSnapshot("));
 const tail="updateMedicineSearch(\" \");updateMedicineSearch(\"a\");updateMedicineSearch(\"A \");updateMedicineSearch(\"ab\");updateMedicineSearch(\"b\");updateMedicineSearch(\"???\");updateMedicineSearch(\"!!!\");updateMedicineSearch(\"\");return {renders,restores,updates,query:medicineQuery};";
 assert.deepEqual(new Function(fixture+key+update+tail)(),{renders:4,restores:4,updates:4,query:""});
 const source=js.slice(js.indexOf("const MEDICINES="),js.indexOf("const MED_LICENSE_URLS="));
 const n=js.split("\n").find(l=>l.startsWith("const norm="));
 const ctx=createSliceContext();vm.runInContext(n+"\n"+source,ctx);
 const result=vm.runInContext("(()=>{let checks=0;for(const m of MEDICINES)for(const name of [m.ru,m.en])for(const q of [name,name.toUpperCase()+\" \",name.slice(0,Math.max(1,Math.floor(name.length/2)))]){const normalized=norm(q),matches=MEDICINES.filter(x=>normalized.split(\" \").filter(Boolean).every(w=>medicineHay(x).includes(w))),exact=x=>norm(x.ru)===normalized||norm(x.en)===normalized;const expected=matches.filter(exact).concat(matches.filter(x=>!exact(x)));const got=medRows(q);if(got.map(x=>x.id).join(\",\")!==expected.map(x=>x.id).join(\",\"))throw Error(\"rank parity \"+q);const groups=medicineGroupOrder(q,got,MED_GROUPS),first=new Set(expected.filter(exact).map(x=>x.group));const expectedGroups=MED_GROUPS.filter(g=>first.has(g[0])).concat(MED_GROUPS.filter(g=>!first.has(g[0])));if(groups.map(g=>g[0]).join(\",\")!==expectedGroups.map(g=>g[0]).join(\",\"))throw Error(\"group parity \"+q);checks++}return checks})()",ctx);
 assert.equal(result,medicineCount*6);
});


test('late medicine media skips unrelated or empty manifest rerenders',async()=>{
 const fixture="const MEDICINES=[{id:\"a\"},{id:\"b\"}],medicineMedia=Object.create(null),medicineQuery=\"a\";\n const valid={id:\"b\",author:\"Fixture\",license:\"CC0\",source:\"https://commons.wikimedia.org/wiki/File:Fixture.jpg\",license_url:\"https://creativecommons.org/publicdomain/zero/1.0/\"};\n const MED_LICENSE_URLS=new Set([valid.license_url]);\n let renders=0,restores=0,library=0,patches=0;\n const results={querySelectorAll:()=>[],set innerHTML(v){renders++}};\n const $=q=>q===\"#medicine-results\"?results:null;\n const location={hash},window={scrollY:0};\n const medRows=()=>MEDICINES.filter(m=>m.id===query);const patchMedicinePhotos=(root,added)=>{if(added.has(query))patches++};\n const medicineDisclosureSnapshot=()=>[],renderMedicineGroups=()=>\"\",restoreMedicineGroups=()=>{},restoreMedicineDisclosures=()=>{},restoreRouteScroll=()=>restores++,refreshLibraryStatus=()=>library++;\n const payload=kind===\"invalid\"?[null,{...valid,id:\"unknown\"},{...valid,license_url:\"https://example.invalid/\"}]:kind===\"valid\"?[valid]:[];\n const fetch=async()=>({ok:kind!==\"missing\",json:async()=>payload});\n";
 const source=js.slice(js.indexOf("function loadMedicineMedia(){"),js.indexOf("// Original PULS equipment pictograms"));
 const tail="loadMedicineMedia();for(let i=0;i<20;i++)await Promise.resolve();return {renders,restores,library,patches,stored:Object.keys(medicineMedia).join(\",\")};";
 const AsyncFunction=Object.getPrototypeOf(async function(){}).constructor;
 for(const kind of ["missing","invalid","valid","empty"])for(const query of ["a","b"])for(const hash of ["#/kits/medicines","#/more","#/home"]){
  const x=await new AsyncFunction("kind","query","hash",fixture+source+tail)(kind,query,hash);
  const expected=Number(kind==="valid"&&query==="b"&&hash==="#/kits/medicines");
  assert.equal(x.renders,0);assert.equal(x.restores,0);assert.equal(x.patches,expected);assert.equal(x.library,Number(kind==="valid"&&hash==="#/more"));assert.equal(x.stored,kind==="valid"?"b":"");
 }
});


test('exact topic index preserves ordering, same-label group matching and replacement archive identity at 5000 rows',()=>{
 const original="function reviewRows(q=\"\",kind=\"\",group=\"\",target=\"\",source=reviewMedia||guideOriginalRows){\n const terms=q.trim().normalize(\"NFC\").toLowerCase().replaceAll(\"ё\",\"е\").split(/\\s+/).filter(Boolean);\n const cache=reviewRows.cache||(reviewRows.cache=new WeakMap());\n return (source||[]).filter(r=>{if(kind&&!r.file.endsWith(kind===\"video\"?\".mp4\":\".jpg\"))return false;if((group||target)&&!(r.labels||[]).some(x=>(!group||x.group===group)&&(!target||x.id===target)))return false;if(target===\"guide:unconscious\"&&r.file===\"82689bebfa6a3c2fa9d6c7efbf78a5c542d60cb2.mp4\")return false;if(!terms.length)return true;let text=cache.get(r);if(text===undefined){text=[r.title,r.author,...(r.labels||[]).flatMap(x=>[x.ru,x.en])].join(\" \").normalize(\"NFC\").toLowerCase().replaceAll(\"ё\",\"е\");cache.set(r,text)}return terms.every(term=>text.includes(term))})\n}\n";
 const current=js.slice(js.indexOf("function reviewRows("),js.indexOf("function reviewCards("));
 const fixture="let reads=0;\n const source=Array.from({length:5000},(_,i)=>{\n  const labels=[{id:\"guide:g\"+(i%162),group:\"guide\",ru:\"Тема\",en:\"Topic\"},{id:\"medicine:m\"+(i%534),group:\"medicine\",ru:\"Лекарство\",en:\"Medicine\"}];\n  if(i%9===0)labels.push(labels[0]);\n  return {file:i.toString(16).padStart(40,\"0\")+(i%3?\".jpg\":\".mp4\"),title:i%2?\"Йод\":\"Café\",author:\"QA\",get labels(){reads++;return labels}};\n });\n source.push({file:\"82689bebfa6a3c2fa9d6c7efbf78a5c542d60cb2.mp4\",labels:[{id:\"guide:unconscious\",group:\"guide\"}]});\n const targets=Array.from({length:162},(_,i)=>\"guide:g\"+i).concat(Array.from({length:534},(_,i)=>\"medicine:m\"+i),[\"guide:unconscious\",\"guide:unknown\"]);\n const queries=targets.flatMap(t=>[[\"\",\"\",\"\",t],[\"йод\",\"photo\",\"\",t],[\"QA\",\"video\",\"guide\",t]]);\n const answers=queries.map(q=>reviewRows(...q,source).map(r=>r.file).join(\",\"));\n const replacement=[{file:\"replacement.jpg\",labels:[{id:\"guide:g0\",group:\"guide\"}]}];\n answers.push(reviewRows(\"\",\"\",\"guide\",\"guide:g0\",replacement).map(r=>r.file).join(\",\"));\n answers.push(reviewRows(\"\",\"\",\"guide\",\"guide:g0\",source).map(r=>r.file).join(\",\"));\n return {answers,reads,queries:queries.length+2};";
 const baseline=new Function(original+fixture)(),optimized=new Function(current+fixture)();
 assert.deepEqual(optimized.answers,baseline.answers);
 assert.equal(optimized.queries,2096);
 assert.ok(optimized.reads<baseline.reads/10);
});


test('pretokenized emergency search retains complete bilingual ordered ranking',()=>{
 const pages=vm.runInNewContext(js.slice(js.indexOf("const PAGES="),js.indexOf("const NAV="))+"PAGES");
 const source=function extract(s){return [s.split("\n").find(x=>x.startsWith("const norm=")).replace("const norm=s=>","const rawNorm=s=>"),"let normCalls=0;const norm=s=>{normCalls++;return rawNorm(s)};",s.split("\n").find(x=>x.startsWith("const match=")),s.slice(s.indexOf("function oneEdit("),s.indexOf("\n}",s.indexOf("function oneEdit("))+2),s.slice(s.indexOf("const SEARCH_PHRASES="),s.indexOf("function sosSearchResults("))].join("\n")};
 const legacy=js.replace("const match=(p,q,query=[...new Set(norm(q).split(\" \").filter(w=>w.length>1))])=>{","const match=(p,q)=>{const query=[...new Set(norm(q).split(\" \").filter(w=>w.length>1))];").replace("const priority=phrasePriorities(normalized),terms=normalized.split(\" \").filter(w=>w.length>1),matchTerms=[...new Set(terms)];","const priority=phrasePriorities(normalized),terms=normalized.split(\" \").filter(w=>w.length>1);").replace("!match(p,normalized,matchTerms))return null;","!match(p,normalized))return null;");
 const driver="const queries=[...SEARCH_PHRASES.flatMap(x=>x[1]),...PAGES.flatMap(p=>[p.ru,p.en,p.id,p.ru.slice(0,6),p.en.slice(0,6)]),\"\",\" \",\"!!!\",\"a\",\"ё\",\"no matches zz\",\"baby not breathing\",\"A B C D E F G H I J\",\"one two three four five six seven eight nine ten\"];\n const answers=[];let checked=0;\n for(const q of queries)for(const [cat,critical] of [[\"all\",false],[\"all\",true],[\"children\",false]]){\n  const rows=searchTopicRows(q,cat,critical);\n  answers.push(rows.map(p=>p.id).join(\",\"));checked++;\n }\n return {answers,checked,normCalls};";
 const run=s=>new Function("PAGES",source(s)+"\n"+driver)(pages);
 const old=run(legacy),next=run(js);
 assert.deepEqual(next.answers,old.answers);assert.equal(next.checked,3039);assert.ok(next.normCalls<old.normCalls/3);
});


test('equivalent home and SOS search inputs keep result DOM and distinguish blank from punctuation',()=>{
 const source=js.slice(js.indexOf("function emergencySearchKey("),js.indexOf("function homeSearchResults("));
 const norm=js.split("\n").find(x=>x.startsWith("const norm="));
 assert.deepEqual(new Function(norm+"\n"+source+"\n"+"let renders=0,writes=0;const browse={hidden:false},result={hidden:true,dataset:{},set innerHTML(x){writes++}};const calls=[];\n const run=(q,lang=\"ru\",context=\"112\")=>{syncEmergencySearch(browse,result,q,emergencySearchKey(q,lang,context),()=>{renders++;return \"result\"});calls.push([browse.hidden,result.hidden,writes,renders])};\n run(\"\");run(\" \");run(\"инсульт\");run(\"ИНСУЛЬТ \");run(\"инсульт!!!\");run(\"ожог\");run(\"ожог\",\"en\");run(\"ожог\",\"en\",\"911\");run(\"!!!\");run(\"???\");run(\"\");run(\" \");\n return calls;")(),[[false,true,1,0],[false,true,1,0],[true,false,2,1],[true,false,2,1],[true,false,2,1],[true,false,3,2],[true,false,4,3],[true,false,5,4],[true,false,6,5],[true,false,6,5],[false,true,7,5],[false,true,7,5]]);
});


test('lazy medicine reference bodies preserve every bilingual detail and hydrate once',()=>{
 const pre=js.split("\n").filter(l=>l.startsWith("const esc=")||l.startsWith("const norm=")).join("\n")+'\nconst state={lang:"ru"},t=k=>k;\n';
 const source=js.slice(js.indexOf("const MEDICINES="),js.indexOf("const KIT_GROUPS="));
 assert.equal(new Function(pre+source+"let count=0;\n for(const lang of [\"ru\",\"en\"]){\n  state.lang=lang;\n  for(const m of MEDICINES){\n   const full=renderMedDetails(m),lazy=renderMedDetails(m,true);let body=\"\",writes=0;\n   const detail={dataset:{medBody:m.id},closest:()=>({dataset:{medId:m.id}}),insertAdjacentHTML(where,html){if(where!==\"beforeend\")throw Error(\"position\");body+=html;writes++}};\n   if(!hydrateMedicineInfo(detail)||hydrateMedicineInfo(detail)||writes!==1)throw Error(\"hydrate \"+m.id);\n   if(lazy.replace(/ data-med-body=\"[^\"]+\"/,\"\").replace(\"</details>\",body+\"</details>\")!==full)throw Error(\"parity \"+lang+\" \"+m.id);\n   count++;\n  }\n }\n return count;")(),1068);
 const counts=new Function(pre+source+"const report=[];for(const lang of [\"ru\",\"en\"]){state.lang=lang;const html=renderMedicineGroups(\"\");report.push({lang,chars:html.length,elements:(html.match(/<[a-z][a-z0-9-]*(?:\\s|>)/g)||[]).length,rows:(html.match(/class=\"medicine-row\"/g)||[]).length})}return report;")();
 assert.equal(counts[0].rows,medicineCount);assert.equal(counts[1].rows,medicineCount);
 assert.ok(counts.every(r=>r.elements<6851));
});


test('medicine hydration rejects cross-card and unknown identifiers without inserting any markup',()=>{
 const ctx=createSliceContext({MEDICINES:[{id:"known"}],renderMedDetails:()=>{throw Error("must not render invalid card")}});
 vm.runInContext(js.slice(js.indexOf("function hydrateMedicineInfo("),js.indexOf("function renderMedicineGroups(")),ctx);
 for(const [id,owner] of [["known","other"],["unknown","unknown"],["","known"],["known",null]]){
  ctx.d={dataset:{medBody:id},closest:()=>owner?{dataset:{medId:owner}}:null,insertAdjacentHTML(){throw Error("invalid insertion")}};
  assert.equal(vm.runInContext("hydrateMedicineInfo(d)",ctx),false);
 }
});


test('late medicine photo patches only matching rows and never replaces controls or duplicates media',()=>{
 const source=js.slice(js.indexOf("function renderMedicinePhoto("),js.indexOf("function renderMedicineGroups("));
 assert.equal(new Function(source+"const state={lang:\"ru\"},esc=x=>String(x??\"\"),medicinePhotoStatus=()=>\"pending\",MEDICINES=[{id:\"a\",ru:\"A\",en:\"A\"},{id:\"b\",ru:\"B\",en:\"B\"}],medicineMedia={b:{author:\"QA\",license:\"CC0\",source:\"https://commons.wikimedia.org/wiki/File:QA.jpg\",license_url:\"https://creativecommons.org/publicdomain/zero/1.0/\"}};\n const make=id=>{const writes=[];let image=false,credit=false;const status={dataset:{photoFailed:\"true\"},classList:{remove(){},add(){}},textContent:\"old\"};const label={insertAdjacentHTML(where,html){writes.push([where,html]);if(where===\"beforebegin\")image=true;else credit=true}};return {dataset:{medId:id},status,writes,querySelector(s){return s===\".med-label\"?label:s===\".medicine-photo-status\"?status:s===\"img\"?image:s===\".photo-credit\"?credit:null}}};\n const first=make(\"a\"),second=make(\"b\"),root={querySelectorAll:()=>[first,second],set innerHTML(v){throw Error(\"whole list rebuilt\")}};\n if(patchMedicinePhotos(root,new Set([\"b\"]))!==1||first.writes.length!==0||second.writes.length!==2||second.status.textContent!==\"pending\"||second.status.dataset.photoFailed!==undefined)throw Error(\"patch\");\n if(patchMedicinePhotos(root,new Set([\"b\"]))!==1||second.writes.length!==2)throw Error(\"duplicate\");\n if(patchMedicinePhotos(root,new Set([\"unknown\"]))!==0||patchMedicinePhotos(null,new Set([\"b\"]))!==0)throw Error(\"unknown\");\n return true;")(),true);
});


test('bottom navigation preserves link identity and active ARIA semantics across routes and languages',()=>{
 const nav=js.split('\n').find(l=>l.startsWith('const NAV='));
 const source=js.slice(js.indexOf('function drawNav('),js.indexOf('\n}',js.indexOf('function drawNav('))+2);
 const fixture="let writes=0,updates=0,emergency=false;\nconst state={lang:\"ru\"},document={body:{classList:{contains:()=>emergency}}},esc=String,uiIcon=String;\nconst root={children:[],set innerHTML(html){\n writes++;\n this.children=[...html.matchAll(/<a href=\"([^\"]+)\" class=\"([^\"]+)\" ([^>]*)><span aria-hidden=\"true\">[^<]*<\\/span><span>([^<]*)<\\/span><\\/a>/g)].map(m=>{\n  const attrs=new Map([[\"href\",m[1]]]),classes=new Set(m[2].trim().split(/\\s+/)),label=m[4];\n  if(m[3].includes('aria-current=\"page\"'))attrs.set(\"aria-current\",\"page\");\n  let value=label;\n  return {getAttribute:k=>attrs.get(k)??null,hasAttribute:k=>attrs.has(k),setAttribute(k,v){updates++;attrs.set(k,v)},removeAttribute(k){updates++;attrs.delete(k)},classList:{contains:k=>classes.has(k),toggle(k,on){updates++;if(on)classes.add(k);else classes.delete(k)}},lastElementChild:{get textContent(){return value},set textContent(v){updates++;value=v}}}\n })\n}};\nconst $=()=>root,states=[];\nlet first,stable=true,unchangedWrites;\nfor(const [route,lang,urgent] of [[\"home\",\"ru\",false],[\"home\",\"ru\",false],[\"sos\",\"ru\",true],[\"topic\",\"ru\",true],[\"topic\",\"ru\",false],[\"catalog\",\"ru\",false],[\"kits\",\"ru\",false],[\"kits\",\"en\",false],[\"review\",\"en\",false],[\"favorites\",\"en\",false],[\"more\",\"en\",false],[\"home\",\"en\",false]]){\n state.lang=lang;emergency=urgent;const before=updates;drawNav(route);\n if(!first)first=[...root.children];else stable=stable&&first.every((link,i)=>link===root.children[i]);\n if(states.length===1)unchangedWrites=updates-before;\n states.push(root.children.map(l=>[l.getAttribute(\"href\"),l.classList.contains(\"active\"),l.getAttribute(\"aria-current\"),l.lastElementChild.textContent]));\n}\nreturn {writes,stable,unchangedWrites,states};";
 const result=new Function(nav+'\n'+source+'\n'+fixture)();
 assert.equal(result.writes,1);assert.equal(result.stable,true);assert.equal(result.unchangedWrites,0);
 const active=['home','home','sos','sos','catalog','catalog','kits','kits','more','more','more','home'];
 for(const [i,rows] of result.states.entries()){assert.equal(rows.length,5);assert.deepEqual(rows.filter(x=>x[1]).map(x=>x[0]),['#/'+active[i]]);assert.deepEqual(rows.filter(x=>x[2]==='page').map(x=>x[0]),['#/'+active[i]]);assert.equal(rows[0][3],i<7?'Главная':'Home');}
});


test('late library counters and media credits patch only changed values and preserve panels',()=>{
 const lib=js.slice(js.indexOf('function libraryMediaLines('),js.indexOf('function renderLibraryStatus('));
 const credits=js.slice(js.indexOf('function mediaCreditsTitle('),js.indexOf('function renderMediaCredits('));
 const extract=name=>{const start=js.indexOf('function '+name+'(');return js.slice(start,js.indexOf('\n}',start)+2)};
 const fixture="let writes=0,creditWrites=0,summaryWrites=0;const state={lang:\"ru\"},PAGES=[{level:\"critical\"}],MEDICINES=[1,2,3],KITS=[1,2,3],approvedAidMedia=[],esc=String;const c={guides:0,critical:0,photos:0,videos:0,photoGuides:0,videoGuides:0,both:0,criticalBoth:0,medicines:0,kits:0};const mediaCoverage=()=>c;let mediaCredits=[];\nconst nodes=libraryMediaLines().map(line=>({get textContent(){return line},set textContent(v){writes++;line=v}}));\nlet title=mediaCreditsTitle(),html=renderMediaCreditItems();\nconst summary={get textContent(){return title},set textContent(v){summaryWrites++;title=v}},items={get innerHTML(){return html},set innerHTML(v){creditWrites++;html=v}};\nconst library={querySelector:()=>nodes[0],querySelectorAll:()=>nodes.slice(1),replaceWith(){throw Error(\"library replaced\")}};\nconst credits={querySelector:s=>s===\"summary\"?summary:items,replaceWith(){throw Error(\"credits replaced\")}};\nconst document={querySelector:s=>s===\".library-status\"?library:credits};\nrefreshLibraryStatus();refreshMediaCredits();if(writes||creditWrites||summaryWrites)throw Error(\"unchanged write\");\nc.medicines=1;refreshLibraryStatus();refreshLibraryStatus();if(writes!==1||!nodes[8].textContent.endsWith(\"1 / 3\"))throw Error(\"coverage update\");\nmediaCredits=[{title:\"QA\",author:\"QA\",license:\"CC0\",source:\"x\",license_url:\"y\",modifications:\"\"}];refreshMediaCredits();refreshMediaCredits();if(creditWrites!==1||summaryWrites!==1||!title.endsWith(\"1\")||!html.includes(\"QA\"))throw Error(\"credit update\");\nreturn [writes,creditWrites,summaryWrites];";
 assert.deepEqual(new Function(lib+credits+extract('refreshLibraryStatus')+extract('refreshMediaCredits')+'\n'+fixture)(),[1,1,1]);
});


test('late catalogue media updates preserve current cards and filter and rebuild changed membership only',()=>{
 const code=js.slice(js.indexOf('function catalogMediaLabel('),js.indexOf('function rankedTopics(')).replace('function catalogResultRows(){return catalogMediaRows(rankedTopics())}','').replace(/function catalogCards\(rows\)\{[^\n]+\}/,'');
 const fixture="const state={lang:\"ru\"},esc=String,card=p=>'<a><span><span class=\"name\">'+p.id+'</span></span><span class=\"arrow\">›</span></a>';let approvedAidMedia=[],aidManifestState=\"loading\",catalogMediaFilter=\"all\",catalogOffset=0;const media=new Map(),topicAidRows=p=>media.get(p.id)||[],t=()=>\"topics\",CATALOG_BATCH=40,CATALOG_MEDIA_FILTERS=[[\"all\",\"Все инструкции\",\"All guides\"],[\"photo\",\"С фото\",\"With photos\"]];let rows=Array.from({length:42},(_,i)=>({id:\"id\"+i}));const catalogResultRows=()=>rows, catalogCards=()=>\"rebuild\";let writes=0,appends=0,removes=0;\nconst make=id=>{let label=null;const parent={querySelector:()=>label,appendChild(node){label=node;appends++;node.remove=()=>{label=null;removes++}}};return {matches:s=>s===\"a.tile\",getAttribute:()=>\"#/topic/\"+id,querySelector:s=>s===\".name\"?{parentElement:parent}:null,label:()=>label}};\nconst links=rows.slice(0,40).map(p=>make(p.id));const slot={children:[...links,{matches:()=>false}],set innerHTML(v){writes++}},select={disabled:true,value:\"all\"},status={textContent:catalogMediaStatus()},controls={querySelector:s=>s===\"#catalog-media-filter\"?select:status,set innerHTML(v){writes++}},summary={textContent:\"\"},count={textContent:\"42 topics\"},$=s=>({\"#results\":slot,\"#catalog-media-controls\":controls,\"#resultcount\":count,\"#catalog-media-summary\":summary}[s]),document={createElement:()=>({})};\naidManifestState=\"ready\";refreshCatalogMedia();if(writes||appends||!select.disabled)throw Error(\"empty readiness rebuilt\");\napprovedAidMedia=[{file:\"x.jpg\"}];media.set(\"id0\",approvedAidMedia);refreshCatalogMedia();if(writes||appends!==1||select.disabled||links[0].label().textContent!==\"Фото: 1 · Видео: 0\")throw Error(\"late photo\");\nrefreshCatalogMedia();if(writes||appends!==1)throw Error(\"duplicate\");\nstate.lang=\"en\";refreshCatalogMedia();if(links[0].label().textContent!==\"Photos: 1 · Videos: 0\")throw Error(\"language\");\nmedia.clear();refreshCatalogMedia();if(removes!==1||writes)throw Error(\"removed label\");\nrows=rows.slice(1);refreshCatalogMedia();if(writes!==1||count.textContent!==\"41 topics\")throw Error(\"membership fallback\");return [writes,appends,removes];";
 assert.deepEqual(new Function(code+'\n'+fixture)(),[1,1,1]);
});


test('backup restore is atomic on quota failure and migrates legacy preferences without losing independent data',()=>{
 const store=js.slice(js.indexOf('const store='),js.indexOf('const state='));
 const restore=js.slice(js.indexOf('function backupReadingOptions('),js.indexOf('function quickSuggestions('));
 const fixture="const PAGES=[{id:\"cpr\"}],KITS=[{id:\"home\",items:[1]}],state={lang:\"ru\",light:false,large:false,hicontrast:false,num:\"112\",saved:[\"cpr\"],recent:[],check:{\"home:0\":true},keepAwake:true,kitOpen:\"home\"};const old=JSON.stringify(state),disk=new Map(Object.entries(state).map(([k,v])=>[\"puls3.\"+k,JSON.stringify(v)]));disk.set(\"puls3.memoryReviewV1\",'{\"cpr\":1}');\nlet fail=true,writes=0,message=\"\",routes=0,confirmed=true;\nconst localStorage={getItem:k=>disk.get(k)??null,setItem(k,v){if(fail)throw Error(\"quota\");disk.set(k,v);writes++}};\nconst area={value:JSON.stringify({format:\"puls-backup\",schema:1,lang:\"en\",light:true,large:true,hicontrast:true,num:\"911\",saved:[],recent:[],check:{}})},document={querySelector:()=>area},confirm=()=>confirmed,t=String,toastMessage=s=>message=s,route=()=>routes++;\nconst initial=JSON.stringify([...disk]);importBackup();if(message!==\"backupFail\"||routes||writes||JSON.stringify(state)!==old||JSON.stringify([...disk])!==initial)throw Error(\"failed import changed data\");\nfail=false;confirmed=false;importBackup();if(writes||routes)throw Error(\"cancel changed data\");confirmed=true;importBackup();if(message!==\"backupRestored\"||routes!==1||writes!==1||state.num!==\"911\"||store.get(\"num\",\"112\")!==\"911\"||store.get(\"lang\",\"ru\")!==\"en\"||store.get(\"saved\",null).length!==0||store.get(\"check\",null)[\"home:0\"]!==undefined)throw Error(\"atomic restore\");\nif(!store.set(\"num\",\"999\")||store.get(\"num\",\"112\")!==\"999\"||store.get(\"lang\",\"ru\")!==\"en\"||disk.get(\"puls3.num\")!=='\"112\"')throw Error(\"subsequent snapshot update\");\nif(!store.set(\"memoryReviewV1\",{cpr:2})||store.get(\"memoryReviewV1\",{}).cpr!==2)throw Error(\"independent store\");\nconst before=JSON.stringify([...disk]);fail=true;const memory=JSON.stringify(state);importBackup();if(message!==\"backupFail\"||routes!==1||JSON.stringify([...disk])!==before||JSON.stringify(state)!==memory)throw Error(\"second failure changed data\");\nfail=false;disk.set(\"puls3.settingsSnapshotV1\",\"{}\");if(store.get(\"num\",\"112\")!==\"112\"||store.set(\"num\",\"911\"))throw Error(\"corrupt snapshot silently overwritten\");\nimportBackup();if(message!==\"backupRestored\"||routes!==2||store.get(\"num\",\"112\")!==\"911\")throw Error(\"explicit restore recovery\");return {writes,routes,legacyUntouched:disk.get(\"puls3.num\")==='\"112\"',snapshotNumber:store.get(\"num\",\"112\")};";
 assert.deepEqual(new Function(store+'\n'+restore+'\n'+fixture)(),{writes:4,routes:2,legacyUntouched:true,snapshotNumber:'911'});
});


test('emergency number and language never change in memory when persistence fails',()=>{
 const helper=js.slice(js.indexOf('function saveEmergencyPreference('),js.indexOf('function quickSuggestions('));
 const num=js.split('\n').find(l=>l.startsWith('document.addEventListener("change",ev=>{if(ev.target.id==="num")'));
 const lang=js.split('\n').find(l=>l.startsWith('document.addEventListener("click",ev=>{let b=ev.target.closest("button");if(!b)return;if(b.id==="langbtn"'));
 const setup="let listeners={},routes=0,fail=true,message=\"\",writes=[];const state={lang:\"ru\",num:\"112\"},store={set(k,v){if(fail)return false;writes.push([k,v]);return true}},document={addEventListener:(type,fn)=>listeners[type]=fn},route=()=>routes++,toastMessage=s=>message=s,alert=()=>{};",fixture="const target={id:\"num\",value:\"999\"},button={target:{closest:()=>({id:\"langbtn\",dataset:{}})}};\nlisteners.change({target});listeners.click(button);\nif(state.num!==\"112\"||state.lang!==\"ru\"||target.value!==\"112\"||routes||writes.length||!message)throw Error(\"failed change mutated state\");\nif(saveEmergencyPreference(\"num\",\"bad\")||saveEmergencyPreference(\"lang\",\"xx\")||saveEmergencyPreference(\"saved\",[]))throw Error(\"accepted invalid field\");\nfail=false;target.value=\"999\";listeners.change({target});listeners.click(button);\nif(state.num!==\"999\"||state.lang!==\"en\"||routes!==2||writes.length!==2)throw Error(\"valid changes failed\");\nreturn {routes,writes};";
 assert.deepEqual(new Function(setup+'\n'+helper+'\n'+num+'\n'+lang+'\n'+fixture)(),{routes:2,writes:[['num','999'],['lang','en']]});
});


test('backup includes reading accessibility preferences and accepts old copies and snapshots',()=>{
 const store=js.slice(js.indexOf('const store='),js.indexOf('const state='));
 const restore=js.slice(js.indexOf('function backupReadingOptions('),js.indexOf('function quickSuggestions('));
 const fixture="const PAGES=[{id:\"cpr\"}],KITS=[{id:\"home\",items:[1]}],state={lang:\"ru\",light:false,large:false,hicontrast:false,num:\"112\",saved:[\"cpr\"],recent:[],check:{\"home:0\":true},keepAwake:true,kitOpen:\"home\",motion:false,readingScale:200,readingSpacing:true};const core=Object.fromEntries(Object.entries(state).filter(([k])=>![\"motion\",\"readingScale\",\"readingSpacing\"].includes(k))),disk=new Map([[\"puls3.settingsSnapshotV1\",JSON.stringify({schema:1,values:core})],[\"puls3.motion\",\"false\"],[\"puls3.readingScale\",\"200\"],[\"puls3.readingSpacing\",\"true\"]]);let writes=0,confirmations=0,fail=false,message=\"\";\nconst localStorage={getItem:k=>disk.get(k)??null,setItem(k,v){if(fail)throw Error(\"quota\");disk.set(k,v);writes++}},area={value:\"\"},document={querySelector:()=>area},toastMessage=s=>message=s,t=String,confirm=()=>{confirmations++;return true},route=()=>{};\nif(store.get(\"readingScale\",100)!==200||store.get(\"motion\",true)!==false||store.get(\"num\",\"\")!==\"112\")throw Error(\"old snapshot migration\");\nif(!store.set(\"motion\",true)||store.get(\"motion\",false)!==true||store.get(\"readingSpacing\",false)!==true||store.get(\"readingScale\",100)!==200)throw Error(\"partial optional migration\");\nconst backup=makeBackup();if(backup.motion!==false||backup.readingScale!==200||backup.readingSpacing!==true)throw Error(\"export missing\");\nconst legacy={...backup};delete legacy.motion;delete legacy.readingScale;delete legacy.readingSpacing;\narea.value=JSON.stringify(legacy);importBackup();if(message!==\"backupRestored\"||state.motion!==false||state.readingScale!==200||state.readingSpacing!==true||store.get(\"readingScale\",0)!==200)throw Error(\"legacy import changed optional fields\");\nconst next={...backup,motion:true,readingScale:115,readingSpacing:false};\nfor(const invalid of [{motion:\"false\"},{readingScale:250},{readingScale:\"115\"},{readingSpacing:null}]){\n const before=JSON.stringify([...disk]),count=confirmations;area.value=JSON.stringify({...next,...invalid});importBackup();\n if(message!==\"backupError\"||confirmations!==count||JSON.stringify([...disk])!==before)throw Error(\"invalid optional accepted\");\n}\nconst before=JSON.stringify([...disk]),memory=JSON.stringify(state);fail=true;area.value=JSON.stringify(next);importBackup();\nif(message!==\"backupFail\"||JSON.stringify([...disk])!==before||JSON.stringify(state)!==memory)throw Error(\"quota failure changed reading data\");\nfail=false;importBackup();if(message!==\"backupRestored\"||store.get(\"motion\",false)!==true||store.get(\"readingScale\",0)!==115||store.get(\"readingSpacing\",true)!==false||state.readingScale!==115||state.readingSpacing!==false)throw Error(\"valid import failed\");\nreturn {writes,confirmations,fields:Object.keys(JSON.parse(disk.get(\"puls3.settingsSnapshotV1\")).values).length};";
 assert.deepEqual(new Function(store+'\n'+restore+'\n'+fixture)(),{writes:3,confirmations:3,fields:13});
});


test('native recovery mirror restores lost snapshot and never replaces newer local settings',()=>{
 const store=js.slice(js.indexOf('const store='),js.indexOf('const state='));
 const validate=js.slice(js.indexOf('function validRecoveredSettings('),js.indexOf('function backupReadingOptions('));
 const fixture="const PAGES=[{id:\"cpr\"}],KITS=[{id:\"home\",items:[1]}],knownKitKeys=new Set([\"home:0\"]),cleanTopicIds=(v,limit)=>[...new Set(v.filter(x=>x===\"cpr\"))].slice(0,limit);\nlet routes=0,fail=false;const disk=new Map(),sent=[],window={PulsDisplay:{postMessage:v=>sent.push(v)}},localStorage={getItem:k=>disk.get(k)??null,setItem(k,v){if(fail)throw Error(\"quota\");disk.set(k,v)}};\nconst state={lang:\"ru\",num:\"112\",light:false,large:false,hicontrast:false,keepAwake:true,kitOpen:\"home\",saved:[],recent:[],check:{},motion:true,readingScale:100,readingSpacing:false},route=()=>routes++;\nconst incoming={...state,lang:\"en\",num:\"999\",saved:[\"cpr\"],check:{\"home:0\":true},readingScale:200};\nif(!store.setMany(incoming))throw Error(\"initial import\");const native=sent.at(-1).slice(9);const rev=JSON.parse(native).rev;\nif(!Number.isSafeInteger(rev)||!native.includes(\"999\"))throw Error(\"mirror missing\");\ndisk.clear();if(!store.recoverNativeSnapshot(native)||state.num!==\"999\"||state.lang!==\"en\"||state.saved[0]!==\"cpr\"||state.readingScale!==200||routes!==1)throw Error(\"recovery failed\");\nif(!store.set(\"num\",\"123\")||JSON.parse(sent.at(-1).slice(9)).rev<=rev)throw Error(\"revision not increasing\");\nif(!store.recoverNativeSnapshot(native)||store.get(\"num\",\"\")!==\"123\"||routes!==1)throw Error(\"stale mirror wins\");\ndisk.clear();fail=true;if(store.recoverNativeSnapshot(native)||routes!==1)throw Error(\"storage failure ignored\");\nfail=false;const bad=JSON.stringify({schema:1,rev:rev+10,values:{...incoming,num:\"bad\"}});if(store.recoverNativeSnapshot(bad)||routes!==1)throw Error(\"invalid mirror accepted\");\nreturn {routes,mirrors:sent.length};";
 assert.deepEqual(new Function(store+'\n'+validate+'\n'+fixture)(),{routes:1,mirrors:2});
});


test('unrelated cinematic DKA search result is globally hidden without deleting the original record',()=>{
 const code=js.slice(js.indexOf('function sanitizeReviewRows('),js.indexOf('function selectReviewPreviews('));
 assert.deepEqual(new Function(code+'\n'+"const file=\"05ef0efb41752dc7065b7b7d9962c46e0fac88c1.mp4\",base={clinical_approval:false,rights_review:\"pending\",visual_review:\"pending\",author:\"QA\",license:\"CC0\",source:\"https://commons.wikimedia.org/wiki/File:QA.mp4\"};const original=[{...base,file,labels:[{group:\"guide\",id:\"guide:dka\"}]}],mixed=[{...base,file,labels:[{group:\"guide\",id:\"guide:dka\"},{group:\"medicine\",id:\"medicine:test\"}]}];return [sanitizeReviewRows(original).length,sanitizeReviewRows(mixed).length,original[0].labels.length,mixed[0].labels.length];")(),[0,0,1,2]);
});


test('legacy snapshot upgrades all reading values before mirroring and corrupt newer storage cannot block valid recovery',()=>{
 const store=js.slice(js.indexOf('const store='),js.indexOf('const state='));
 const validate=js.slice(js.indexOf('function validRecoveredSettings('),js.indexOf('function backupReadingOptions('));
 assert.deepEqual(new Function(store+'\n'+validate+'\n'+"const PAGES=[{id:\"cpr\"}],KITS=[{id:\"home\",items:[1]}],knownKitKeys=new Set([\"home:0\"]),cleanTopicIds=(v,limit)=>[...new Set(v.filter(x=>x===\"cpr\"))].slice(0,limit);\nlet routes=0;const state={lang:\"en\",num:\"999\",light:false,large:false,hicontrast:false,keepAwake:true,kitOpen:\"home\",saved:[],recent:[],check:{},motion:false,readingScale:200,readingSpacing:true},core=Object.fromEntries(Object.entries(state).filter(([k])=>![\"motion\",\"readingScale\",\"readingSpacing\"].includes(k))),disk=new Map([[\"puls3.settingsSnapshotV1\",JSON.stringify({schema:1,values:core})],[\"puls3.motion\",\"false\"],[\"puls3.readingScale\",\"200\"],[\"puls3.readingSpacing\",\"true\"]]),sent=[],window={PulsDisplay:{postMessage:v=>sent.push(v)}},localStorage={getItem:k=>disk.get(k)??null,setItem:(k,v)=>disk.set(k,v)},route=()=>routes++;\nif(!store.set(\"num\",\"123\"))throw Error(\"migration write failed\");\nconst raw=sent.at(-1)?.slice(9),v=JSON.parse(raw).values;\nif(!validRecoveredSettings(v)||v.motion!==false||v.readingScale!==200||v.readingSpacing!==true)throw Error(\"partial mirror\");\ndisk.set(\"puls3.settingsSnapshotV1\",JSON.stringify({schema:1,rev:JSON.parse(raw).rev+10,values:{...v,num:\"broken\"}}));\nif(!store.recoverNativeSnapshot(raw)||state.num!==\"123\"||routes!==1)throw Error(\"corrupt newer local blocks recovery\");\nreturn {routes,fields:Object.keys(v).length,mirrors:sent.length};")(),{routes:1,fields:13,mirrors:1});
});


test('initial hidden guide does not advance local snapshot before native recovery',()=>{
 const code=js.slice(js.indexOf('let initialRecentPending='),js.indexOf('Object.assign(I.ru,{backup:'));
 assert.deepEqual(new Function(code+'\n'+"const state={recent:[\"stroke\"]},writes=[];let fail=false;const store={set(k,v){if(fail)return false;writes.push([...v]);return true}};markRecent(\"cpr\",false);if(writes.length||state.recent[0]!==\"cpr\")throw Error(\"hidden route persisted\");state.recent=[\"cpr\",\"burn\"];fail=true;flushInitialRecent();if(writes.length||!initialRecentPending)throw Error(\"failure ignored\");fail=false;flushInitialRecent();flushInitialRecent();if(writes.length!==1||writes[0].join(\",\")!==\"cpr,burn\")throw Error(\"restored recent not persisted once\");markRecent(\"cpr\");if(writes.length!==1)throw Error(\"unchanged write\");markRecent(\"stroke\");return writes;")(),[['cpr','burn'],['stroke','cpr','burn']]);
});


test('native ready initializes durable settings without requiring a backup import',()=>{
 const store=js.slice(js.indexOf('const store='),js.indexOf('const state='));
 const validate=js.slice(js.indexOf('function validRecoveredSettings('),js.indexOf('function backupReadingOptions('));
 const fixture="const PAGES=[{id:\"cpr\"}],KITS=[{id:\"home\",items:[1]}],knownKitKeys=new Set([\"home:0\"]),cleanTopicIds=(v,limit)=>[...new Set(v.filter(x=>x===\"cpr\"))].slice(0,limit);\nlet routes=0,fail=true,writes=0;const state={lang:\"en\",num:\"999\",light:false,large:true,hicontrast:false,keepAwake:true,kitOpen:\"home\",saved:[\"cpr\"],recent:[\"cpr\"],check:{\"home:0\":true},motion:false,readingScale:175,readingSpacing:true},disk=new Map([[\"puls3.num\",JSON.stringify(\"999\")],[\"puls3.personalSupplies\",\"[]\"]]),sent=[],window={PulsDisplay:{postMessage:v=>sent.push(v)}},localStorage={getItem:k=>disk.get(k)??null,setItem(k,v){if(fail)throw Error(\"quota\");disk.set(k,v);writes++}},route=()=>routes++;\nstore.syncNativeSnapshot();if(sent.length||writes)throw Error(\"failed init mirrored\");\nfail=false;store.syncNativeSnapshot();if(writes!==1||sent.length!==1)throw Error(\"missing initial durable snapshot\");const first=JSON.parse(sent[0].slice(9));if(!validRecoveredSettings(first.values)||first.values.readingScale!==175||first.values.saved[0]!==\"cpr\"||first.values.num!==\"999\")throw Error(\"legacy state lost\");\nstore.syncNativeSnapshot();if(writes!==1||sent.length!==2||JSON.parse(sent[1].slice(9)).rev!==first.rev)throw Error(\"repeated sync rewrites\");\nif(!store.set(\"num\",\"123\")||JSON.parse(sent.at(-1).slice(9)).values.num!==\"123\"||JSON.parse(sent.at(-1).slice(9)).rev<=first.rev)throw Error(\"ordinary preference not mirrored\");\nif(disk.get(\"puls3.num\")!==JSON.stringify(\"999\")||disk.get(\"puls3.personalSupplies\")!==\"[]\")throw Error(\"legacy or independent data altered\");\nconst native=sent.at(-1).slice(9);disk.clear();if(!store.recoverNativeSnapshot(native)||state.num!==\"123\"||state.readingScale!==175||routes!==1)throw Error(\"ordinary preference not recovered\");\nreturn {writes,mirrors:sent.length,routes};";
 assert.deepEqual(new Function(store+'\n'+validate+'\n'+fixture)(),{writes:3,mirrors:3,routes:1});
});

test('failed checklist and bookmark writes never report success; accessibility remains available for the session',()=>{
 const extract=s=>{
 const store=s.slice(s.indexOf("const store="),s.indexOf("const state="));
 const helperStart=s.indexOf("function saveUiPreference(");
 const helpers=helperStart>=0?s.slice(helperStart,s.indexOf("function quickSuggestions(",helperStart)):"";
 const check=s.split("\n").find(l=>l.startsWith('document.addEventListener("change",ev=>{if(ev.target.id==="ui-motion")'));
 const click=s.split("\n").find(l=>l.startsWith('document.addEventListener("click",ev=>{let b=ev.target.closest("button");if(!b)return;if(b.id==="langbtn"'));
 const a=s.indexOf('document.addEventListener("click",e=>{\n const reset='),b=s.indexOf("},true);",a)+8;
 const contrast=s.slice(a,b);
 const scale=s.split("\n").find(l=>l.startsWith('document.addEventListener("click",e=>{const b=e.target.closest("[data-reading-scale]")'));
 const spacing=s.split("\n").find(l=>l.startsWith('document.addEventListener("change",e=>{if(!e.target.matches?.("[data-reading-spacing]")'));
 if(!check||!click||!contrast||!scale||!spacing)throw Error("source not found");
 return [store,helpers,check,contrast,click,scale,spacing].join("\n");
};
 const setup="let fail=true,missingOnly=false,refreshes=0,routes=0,styles=0,awake=0;const messages=[],listeners={},disk=new Map(),KITS=[{id:\"home\",items:[1,2]},{id:\"travel\",items:[]}],knownKitKeys=new Set([\"home:0\",\"home:1\"]),knownTopicIds=new Set([\"cpr\"]),PAGES=[{id:\"cpr\"}],READING_SCALES=[100,115,130,150,175,200];\nconst state={lang,check:{\"home:0\":true},saved:[],kitOpen:\"home\",motion:true,keepAwake:true,light:false,large:false,hicontrast:false,readingScale:100,readingSpacing:false,num:\"112\",recent:[]};\nif(snapshot)disk.set(\"puls3.settingsSnapshotV1\",JSON.stringify({schema:1,rev:1,values:state}));else for(const [k,v] of Object.entries(state))disk.set(\"puls3.\"+k,JSON.stringify(v));\nconst localStorage={getItem:k=>disk.get(k)??null,setItem(k,v){if(fail)throw Error(\"quota\");disk.set(k,v)}};\nconst toastMessage=s=>messages.push(s),refreshKitCards=()=>refreshes++,refreshKitOverview=()=>refreshes++,updateKitProgress=()=>refreshes++,route=()=>routes++,applyReadingStyle=()=>styles++,notifyEmergencyAwake=()=>awake++;\nconst document={addEventListener:(type,fn,capture)=>{(listeners[type]??=[]).push(fn)},body:{classList:{toggle(){}}},querySelectorAll:()=>[]};\nfunction change(target){for(const fn of listeners.change)fn({target})}\nfunction press(b){let stop=false;for(const fn of listeners.click){fn({target:{closest:q=>q===\"button\"||q===\"[data-reading-scale]\"&&b.dataset.readingScale?b:null},stopImmediatePropagation(){stop=true}});if(stop)break}}\nfunction item(key,checked){return {id:\"\",dataset:{check:key},checked,matches:q=>q===\"[data-check]\",closest:()=>({classList:{toggle(){}}})}}\nfunction bookmark(){return {dataset:{save:\"cpr\"},textContent:\"☆\",pressed:\"false\",classList:{toggle(){}},setAttribute(k,v){if(k===\"aria-pressed\")this.pressed=v}}}\n";
 const exercise="const old=JSON.stringify([...disk]);const a=item(\"home:0\",false),b=item(\"home:1\",true),star=bookmark();\nchange(a);missingOnly=true;change(b);press(star);\nif(!a.checked||b.checked||state.check[\"home:0\"]!==true||Object.hasOwn(state.check,\"home:1\")||state.saved.length||star.pressed!==\"false\"||star.textContent!==\"☆\"||refreshes||JSON.stringify([...disk])!==old)throw Error(\"false success on failed durable write\");\nif(messages.length!==3||!messages.every(m=>lang===\"ru\"?m.includes(\"Прежнее\"):m.includes(\"Previous\")))throw Error(\"no durable failure notice\");\npress({dataset:{kit:\"travel\"}});press({dataset:{action:\"theme\"}});press({dataset:{action:\"size\"}});press({dataset:{action:\"hicontrast\"}});press({dataset:{readingScale:\"150\"}});\nchange({id:\"ui-motion\",checked:false,matches:()=>false});change({id:\"keep-awake\",checked:false,matches:()=>false});change({id:\"\",checked:true,matches:q=>q===\"[data-reading-spacing]\"});\nif(state.kitOpen!==\"travel\"||!state.light||!state.large||!state.hicontrast||state.motion||state.keepAwake||state.readingScale!==150||!state.readingSpacing||JSON.stringify([...disk])!==old||messages.length!==11||!messages.slice(3).every(m=>lang===\"ru\"?m.includes(\"до перезапуска\"):m.includes(\"until restart\")))throw Error(\"temporary preference unavailable or reported saved\");\nfail=false;missingOnly=false;change(item(\"home:0\",false));change(item(\"home:1\",true));press(star);\nif(Object.hasOwn(state.check,\"home:0\")||state.check[\"home:1\"]!==true||store.get(\"check\",{})[\"home:1\"]!==true||Object.hasOwn(store.get(\"check\",{}),\"home:0\")||star.pressed!==\"true\"||store.get(\"saved\",[])[0]!==\"cpr\")throw Error(\"valid update failed\");\nfail=true;press(star);if(star.pressed!==\"true\"||state.saved[0]!==\"cpr\")throw Error(\"failed removal was shown\");\nfail=false;press(star);if(star.pressed!==\"false\"||store.get(\"saved\",[]).length)throw Error(\"valid removal failed\");\nreturn {failures:messages.length,accessibility:state.readingScale,checked:store.get(\"check\",{}),saved:store.get(\"saved\",[])};\n";
 for(const snapshot of [false,true])for(const lang of ["ru","en"]){
  const run=new Function("snapshot","lang",setup+"\n"+extract(js)+"\n"+exercise);
  assert.deepEqual(run(snapshot,lang),{failures:12,accessibility:150,checked:{"home:1":true},saved:[]});
 }
});


test('reviewed unrelated CCTV clip is globally hidden without deleting original associations',()=>{
 const code=js.slice(js.indexOf('function sanitizeReviewRows('),js.indexOf('function selectReviewPreviews('));
 assert.deepEqual(new Function(code+'\n'+"const file=\"9fee00e06b91c279a8ec641b59524869181d471c.mp4\",base={clinical_approval:false,rights_review:\"pending\",visual_review:\"pending\",author:\"QA\",license:\"CC0\",source:\"https://commons.wikimedia.org/wiki/File:QA.mp4\"};const original=[{...base,file,labels:[{group:\"guide\",id:\"guide:traffic-collision\"}]}],mixed=[{...base,file,labels:[{group:\"guide\",id:\"guide:traffic-collision\"},{group:\"guide\",id:\"guide:cpr\"}]}];return [sanitizeReviewRows(original).length,sanitizeReviewRows(mixed).length,original[0].labels.length,mixed[0].labels.length];")(),[0,0,1,2]);
});


test('intentional Lite archive omission differs from failed or ordinary empty gallery in RU and EN',async()=>{
 const code=js.slice(js.indexOf("let reviewMedia=null"),js.indexOf("function notifyEmergencyAwake(",js.indexOf("let reviewMedia=null")));
 for(const lang of ["ru","en"]){
  const ctx=createSliceContext({state:{lang},esc:String,PAGES:[{id:"cpr"}],MEDICINES:[],title:(a,b)=>a+" "+b});
  vm.runInContext(code,ctx);
  const run=expr=>vm.runInContext(expr,ctx);
  run("reviewMedia=[];Object.defineProperty(reviewMedia,'liteQaArchiveOmitted',{value:true})");
  assert.match(run("reviewLink()"),/data-lite-archive-note/);
  assert.match(run("renderReviewInventory()"),/Lite QA/);
  assert.match(run("renderReview()"),/data-lite-archive-note/);
  assert.doesNotMatch(run("renderReview()"),/id="review-retry"|id="review-results"/);
  run("reviewMedia=[]");assert.equal(run("reviewLink()"),"");
  assert.match(run("renderReviewInventory()"),/0 (фото|photos)/);
 }
 const load=js.slice(js.indexOf("function loadReviewMedia("),js.indexOf("function reviewLink("));
 const setup='let reviewMedia=null,guideOriginalRows=null,reviewLoading=false,reviewFailed=false,reviewPreviewDimensions=new Map(),reviewPreviewFiles=new Set();const location={hash:"#/home"},isReviewRoute=()=>false,$=()=>null,sanitizeReviewRows=r=>r.slice(),refreshActiveGuideExamples=()=>{},refreshReviewAvailability=()=>{},refreshMedicineArchiveLinks=()=>{},selectReviewPreviews=()=>new Map(),fetchReviewManifest=async path=>path.includes("review-previews")?{schema:1,items:[]}:{schema:1,edition:"lite-qa",review_only:rows};';
 const AsyncFunction=Object.getPrototypeOf(async function(){}).constructor;
 const check=new AsyncFunction("rows",setup+load+';loadReviewMedia();for(let i=0;i<30&&reviewLoading;i++)await Promise.resolve();return [reviewFailed,reviewMedia.length,reviewMedia.liteQaArchiveOmitted===true]');
 assert.deepEqual(await check([]),[false,0,true]);assert.deepEqual(await check([{file:"fixture"}]),[false,1,false]);
});


test('corrupt native mirror repairs only a matching intact nonolder local snapshot; no stale overwrite',()=>{
 const store=js.slice(js.indexOf('const store='),js.indexOf('const state='));
 const validate=js.slice(js.indexOf('function validRecoveredSettings('),js.indexOf('function backupReadingOptions('));
 assert.deepEqual(new Function(store+'\n'+validate+'\n'+"const PAGES=[{id:\"cpr\"}],KITS=[{id:\"home\",items:[1]}],knownKitKeys=new Set([\"home:0\"]),cleanTopicIds=(v,limit)=>v.slice(0,limit);\nlet writes=0,routes=0,fail=false;\nconst state={lang:\"en\",num:\"999\",light:true,large:true,hicontrast:false,keepAwake:true,kitOpen:\"home\",saved:[\"cpr\"],recent:[\"cpr\"],check:{\"home:0\":true},motion:false,readingScale:200,readingSpacing:true},key=\"puls3.settingsSnapshotV1\",disk=new Map(),sent=[],window={PulsDisplay:{postMessage:v=>sent.push(v)}},localStorage={getItem:k=>disk.get(k)??null,setItem(k,v){if(fail)throw Error(\"quota\");disk.set(k,v);writes++}},route=()=>routes++;\nconst initial=JSON.stringify({schema:1,rev:100,values:state}),native={rev:100,lang:\"en\",num:\"999\",languagePending:false};\nconst reset=(raw=initial)=>{disk.clear();if(raw!==null)disk.set(key,raw);disk.set(\"puls3.personalSupplies\",\"[]\");writes=0;routes=0;sent.length=0;fail=false};\n"+'\n'+"reset();const originalState=JSON.stringify(state);\nif(!store.recoverNativeSnapshot(\"{bad\",native))throw Error(\"valid local copy blocked by damaged native envelope\");\nconst repaired=JSON.parse(disk.get(key));if(repaired.rev<=100||JSON.stringify(repaired.values)!==originalState||writes!==1||routes||sent.length!==1||disk.get(\"puls3.personalSupplies\")!==\"[]\")throw Error(\"unsafe repair\");\nconst damaged=JSON.stringify({schema:1,rev:100,values:{...state,num:\"bad\"}});\nreset();if(!store.recoverNativeSnapshot(damaged,native))throw Error(\"invalid native fields block intact local copy\");\nconst rejected=[{rev:101},{num:\"112\"},{lang:\"ru\"},{rev:-1},{rev:Number.MAX_SAFE_INTEGER+1},{lang:\"xx\"}];\nfor(const patch of rejected){reset();if(store.recoverNativeSnapshot(\"{bad\",{...native,...patch})||writes||sent.length||disk.get(key)!==initial)throw Error(\"conflicting mirror accepted \"+JSON.stringify(patch))}\nreset(null);if(store.recoverNativeSnapshot(\"{bad\",native)||writes)throw Error(\"missing local accepted\");\nreset(\"{}\");if(store.recoverNativeSnapshot(\"{bad\",native)||writes)throw Error(\"invalid local accepted\");\nreset();fail=true;if(store.recoverNativeSnapshot(\"{bad\",native)||writes||disk.get(key)!==initial)throw Error(\"storage failure ignored\");\nreset();if(!store.recoverNativeSnapshot(\"{bad\",{...native,lang:\"ru\",languagePending:true}))throw Error(\"pending native language could not recover\");\nconst max=JSON.stringify({schema:1,rev:Number.MAX_SAFE_INTEGER,values:state});\nreset(max);if(store.recoverNativeSnapshot(\"{bad\",native)||store.set(\"num\",\"112\")||writes||disk.get(key)!==max)throw Error(\"revision overflow\");\nreset();if(!store.recoverNativeSnapshot(initial,native)||writes)throw Error(\"valid native unchanged case regressed\");\nreturn {repaired:true,conflictingCases:rejected.length,missingCorruptQuotaRejected:true,revisionOverflowRejected:true};\n")(),{repaired:true,conflictingCases:6,missingCorruptQuotaRejected:true,revisionOverflowRejected:true});
});


test('compact categories preserve exact category identities, selected state and full accessible names',()=>{
 const cats=js.slice(js.indexOf('const CATS='),js.indexOf('const store='));
 const start=js.indexOf('const categoryButtons=');
 const renderer=js.slice(start,js.indexOf('\n};',start)+3);
 const run=new Function('lang','cat',cats+'\nconst state={lang,cat},esc=String;'+renderer+'\nreturn {html:categoryButtons(),CATS}');
 for(const lang of ['ru','en'])for(const selected of ['all','emergency','environment']){
  const {html,CATS}=run(lang,selected);
  assert.equal((html.match(/data-cat=/g)||[]).length,6);
  assert.equal((html.match(/aria-pressed="true"/g)||[]).length,1);
  for(const [id,ru,en] of CATS){
   const b=html.match(new RegExp('<button[^>]*data-cat="'+id+'"[^>]*>[^]*?</button>'))?.[0];
   assert.ok(b,id);assert.ok(b.includes('aria-pressed="'+(id===selected)+'"'));
   assert.ok(b.includes(lang==='ru'?ru:en));assert.match(b,/class="category-short"/);
  }
 }
});


test("live personal supply and recent persistence: quantity",()=>{
 const extract=function extractQty(s){return s.split("\n").find(l=>l.startsWith('document.addEventListener("change",e=>{if(!e.target.matches?.("[data-supply-qty]")'))};
 assert.equal(new Function("let personalSupplies=[{id:\"s-test\",qty:1,expiry:\"\",name:\"QA\"}],fail=false,summary={textContent:\"Нет в наличии: 0\"},message={textContent:\"\"},listener;\nconst state={lang:\"ru\"},$=q=>q===\"#supply-message\"?message:null,document={addEventListener:(type,fn)=>listener=fn};\nconst saveSupplies=next=>{if(fail)return false;personalSupplies=next;return true};\nconst refreshSupplySummary=()=>{summary.textContent=\"Нет в наличии: \"+personalSupplies.filter(x=>x.qty===0).length};\nconst target={matches:q=>q===\"[data-supply-qty]\",dataset:{supplyQty:\"s-test\"},valueAsNumber:0,value:\"0\"};"+'\n'+extract(js)+'\n'+"listener({target});if(personalSupplies[0].qty!==0||summary.textContent!==\"Нет в наличии: 1\")throw Error(\"stock summary stale\");fail=true;target.valueAsNumber=3;target.value=\"3\";listener({target});if(personalSupplies[0].qty!==0||String(target.value)!==\"0\"||summary.textContent!==\"Нет в наличии: 1\")throw Error(\"failed change not reverted\");fail=false;target.valueAsNumber=2;listener({target});if(personalSupplies[0].qty!==2||summary.textContent!==\"Нет в наличии: 0\")throw Error(\"summary not restored\");return true;")(),true);
});


test("live personal supply and recent persistence: draft",()=>{
 const extract=function extractRefresh(s){let a=s.indexOf("function refreshSupplySection(");return s.slice(a,s.indexOf("/* PULS_SUPPLY_PLAN_POLICY_BEGIN */",a))};
 assert.equal(new Function("let replacements=0,resets=0,summaryUpdates=0;const draft={name:\"unsaved\",backup:\"private draft\"},list={innerHTML:\"old\"},msg={textContent:\"\"},old={replaceWith(){replacements++;draft.name=\"\";draft.backup=\"\"}},form={reset(){resets++;draft.name=\"\"}},$=q=>({\".personal-supplies\":old,\"#supply-list\":list,\"#supply-message\":msg,\"#supply-form\":form}[q]),document={createElement:()=>({firstElementChild:{}})},renderPersonalSupplies=()=>\"<details/>\",renderSupplyRows=()=>\"<article/>\",refreshSupplySummary=()=>summaryUpdates++;"+'\n'+extract(js)+'\n'+"refreshSupplySection(\"Updated\");if(replacements||draft.name!==\"unsaved\"||draft.backup!==\"private draft\"||list.innerHTML!==\"<article/>\"||msg.textContent!==\"Updated\"||summaryUpdates!==1)throw Error(\"draft erased by list refresh\");refreshSupplySection(\"Added\",true);if(resets!==1||draft.backup!==\"private draft\")throw Error(\"add form not selectively reset\");return true;")(),true);
});


test("live personal supply and recent persistence: recent",()=>{
 const extract=function extractRecent(s){return s.slice(s.indexOf("let initialRecentPending="),s.indexOf("Object.assign(I.ru,{backup:"))};
 assert.equal(new Function("let fail=true,writes=0;const state={recent:[]},store={set(){writes++;return !fail}};"+'\n'+extract(js)+'\n'+"markRecent(\"cpr\");fail=false;markRecent(\"cpr\");if(writes!==2||initialRecentPending)throw Error(\"failed recent write not retried\");markRecent(\"cpr\");if(writes!==2)throw Error(\"duplicate recent write\");return true;")(),true);
});


test('native recovery reports only fixed diagnostic reasons without exposing settings',()=>{
 const store=js.slice(js.indexOf('const store='),js.indexOf('const state='));
 const validate=js.slice(js.indexOf('function validRecoveredSettings('),js.indexOf('function backupReadingOptions('));
 assert.deepEqual(new Function(store+'\n'+validate+'\n'+"const PAGES=[{id:\"cpr\"}],KITS=[{id:\"home\",items:[1]}],knownKitKeys=new Set([\"home:0\"]),cleanTopicIds=(v,limit)=>v.slice(0,limit);\nlet fail=false;\nconst state={lang:\"ru\",num:\"112\",light:true,large:true,hicontrast:false,keepAwake:true,kitOpen:\"home\",saved:[\"cpr\"],recent:[\"cpr\"],check:{\"home:0\":true},motion:false,readingScale:200,readingSpacing:true},key=\"puls3.settingsSnapshotV1\",disk=new Map(),window={},localStorage={getItem:k=>disk.get(k)??null,setItem(k,v){if(fail)throw Error(\"quota\");disk.set(k,v)}},route=()=>{};\nconst initial=JSON.stringify({schema:1,rev:100,values:state}),native={rev:100,lang:\"ru\",num:\"112\",languagePending:false};\nconst run=(raw,ctx,blocked=false)=>{disk.clear();if(raw!==null)disk.set(key,raw);fail=blocked;const ok=store.recoverNativeSnapshot(\"{bad\",ctx);return [ok,store.nativeRecoveryStatus()]};\nreturn [run(null,native),run(\"bad\",native),run(initial,{...native,rev:101}),run(initial,{...native,num:\"999\"}),run(initial,native,true),run(initial,native),run(initial,null),run(initial,{...native,rev:-1})];")(),[[false,"local-missing-or-malformed"],[false,"local-missing-or-malformed"],[false,"local-older"],[false,"emergency-conflict"],[false,"write-or-render-failed"],[true,"repaired"],[false,"native-context-missing"],[false,"revision-invalid"]]);
});


test("oversized search does not normalize or cache the whole pasted text",()=>{
 const ctx=createSliceContext({state:{lang:"ru"},esc:String,t:String,norm:s=>{if(s.length>512)throw Error("oversized normalization");return s.toLowerCase().trim()}});
 vm.runInContext(js.slice(js.indexOf("const MEDICINES="),js.indexOf("const MED_LICENSE_URLS=")),ctx);
 vm.runInContext(js.slice(js.indexOf("function searchField("),js.indexOf("const search=()=>searchField")),ctx);
 const large="stroke"+" ".repeat(100000);
 ctx.large=large;
 assert.equal(vm.runInContext("medRows(large).length",ctx),0);
 assert.match(vm.runInContext('searchField("search",large,"q","q")',ctx),/aria-invalid="true"/);
 assert.match(vm.runInContext('searchField("search",large,"q","q")',ctx),/Слишком длинный запрос/);
 const key=js.slice(js.indexOf("function emergencySearchKey("),js.indexOf("function syncEmergencySearch("));
 assert.ok(new Function("norm","q",key+"return emergencySearchKey(q,'ru')")(()=>{throw Error("normalized huge query")},large).length<80);
});
