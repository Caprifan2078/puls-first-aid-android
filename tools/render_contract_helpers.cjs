// Execute the actual route renderers; substitute only unrelated nested UI components.
const vm=require("node:vm");
const assert=require("node:assert/strict");
function extract(html,a,b){
 const start=html.indexOf(a),end=html.indexOf(b,start);
 assert.ok(start>=0&&end>start,"missing source anchor "+a);
 return html.slice(start,end);
}
function moreScreen(html,hash,lang){
 const ctx={location:{hash},state:{lang,num:"112",saved:[]},memoryIsStudyRoute:h=>h.startsWith("#/more/study"),title:()=>"",t:String,esc:String,warn:()=>"",
  renderStudy:()=>"[study]",renderMoreStudyEntry:()=>"[study-entry]",renderFamilyPlan:()=>"[family]",renderEvacChecklist:()=>"[evac]",reviewLink:()=>"",renderLibraryStatus:()=>"",renderArchivedMediaLinks:()=>"",renderMediaCredits:()=>""};
 return vm.runInNewContext(extract(html,"function renderMore(){","\nfunction ")+"\nrenderMore()",ctx);
}
function kitsScreen(html,hash,lang){
 const ctx={location:{hash},state:{lang},title:()=>"",t:String,esc:String,warn:()=>"",renderMedicineShelf:()=>"[medicines]",renderKitReadiness:()=>"[readiness]",missingOnly:false,KITS:[{}],renderKit:()=>"[kit]",kitOverview:()=>"[overview]",renderPersonalSupplies:()=>"[supplies]",renderHouseholdSupplies:()=>"[water]",KIT_SOURCE:""};
 return vm.runInNewContext(extract(html,"function renderKits(){","\nfunction loadKitMedia")+"\nrenderKits()",ctx);
}
module.exports={extract,moreScreen,kitsScreen};
